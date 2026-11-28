import os
os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

import litellm
import re
litellm.telemetry = False
litellm.suppress_debug_info = True

# Monkey patch litellm to format tool_calls into CrewAI ReAct actions when content is None
_original_litellm_completion = litellm.completion

def _patched_litellm_completion(*args, **kwargs):
    res = _original_litellm_completion(*args, **kwargs)
    try:
        if hasattr(res, "choices") and res.choices:
            msg = res.choices[0].message
            content = getattr(msg, "content", None)
            
            # 1. When Groq returns tool_calls and empty content, format as clean ReAct without reasoning leakage
            if getattr(msg, "tool_calls", None) and (not content or content.strip() == ""):
                tc = msg.tool_calls[0]
                msg.content = f"Thought: I will use {tc.function.name} to check the store catalog.\nAction: {tc.function.name}\nAction Input: {tc.function.arguments}"
            
            # 2. When content is empty and no tool_calls, check if model embedded an Action in reasoning
            elif not content or content.strip() == "":
                reasoning = getattr(msg, "reasoning", "") or ""
                act_m = re.search(r'["\'](?:Action|action)["\']\s*:\s*["\'](\w+)["\']', reasoning)
                inp_m = re.search(r'["\'](?:Action Input|action_input)["\']\s*:\s*(\{[^}]*\}|"[^"]*")', reasoning)
                if act_m:
                    act = act_m.group(1)
                    inp = inp_m.group(1) if inp_m else "{}"
                    msg.content = f"Thought: I will use {act} to assist the customer.\nAction: {act}\nAction Input: {inp}"
                else:
                    msg.content = "Here are the top products matching your request from our catalog."
    except Exception as e:
        logger.warning(f"Error in litellm patch: {e}")
    return res

litellm.completion = _patched_litellm_completion

def clean_agent_reply(text: str) -> str:
    """Removes any leaked internal ReAct thought, action prompts, or curly JSON blocks."""
    if not text:
        return ""
    text = re.sub(r'\{[^{}]*"(?:Thought|Action)"[^{}]*\}', '', text, flags=re.DOTALL)
    lines = []
    for line in text.splitlines():
        line_s = line.strip()
        if not line_s:
            continue
        if line_s.startswith(("Thought:", "Action:", "Action Input:")):
            continue
        if line_s.startswith("We need to ") and ("Action" in line_s or "tools" in line_s or "category" in line_s):
            continue
        lines.append(line)
    cleaned = "\n".join(lines).strip()
    return cleaned if len(cleaned) > 15 else "Here are the top products matching your request from our catalog:"

from crewai import Agent, Task, Crew, Process, LLM
from agents.tools import (
    current_user_id_ctx,
    current_confirmed_ctx,
    search_products_tool,
    get_product_details_tool,
    list_categories_tool,
    check_stock_tool,
    get_recommendations_tool,
    get_cart_tool,
    add_to_cart_tool,
    update_cart_item_tool,
    remove_from_cart_tool,
    clear_cart_tool,
    validate_cart_tool,
    apply_coupon_tool,
    create_order_tool,
    get_order_status_tool,
    list_orders_tool,
    get_policy_tool,
    search_faq_tool,
    _run_async
)
from database.schemas import AgentResponse
from mcp_server.server import get_cart as mcp_get_cart

logger = logging.getLogger("crewai.ecommerce")

# -------------------------------------------------------------
# LLM Setup via Groq
# -------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", os.getenv("API_KEY", ""))
MANAGER_MODEL = os.getenv("GROQ_MANAGER_MODEL", "groq/openai/gpt-oss-20b")
SPECIALIST_MODEL = os.getenv("GROQ_SPECIALIST_MODEL", "groq/openai/gpt-oss-120b")

manager_llm = LLM(
    model=MANAGER_MODEL,
    api_key=GROQ_API_KEY,
    temperature=0.4
)

specialist_llm = LLM(
    model=SPECIALIST_MODEL,
    api_key=GROQ_API_KEY,
    temperature=0.1
)


# -------------------------------------------------------------
# Specialist Agents Setup
# -------------------------------------------------------------

def build_search_agent() -> Agent:
    return Agent(
        role="Product Search Specialist",
        goal="Search and present products accurately from the catalog matching user query, filters, or budget.",
        backstory=(
            "You are a dedicated e-commerce catalog specialist. You never guess product prices, names, or stock quantities. "
            "You always use search_products, get_product_details, list_categories, and check_stock to get truthful facts."
        ),
        tools=[search_products_tool, get_product_details_tool, list_categories_tool, check_stock_tool],
        llm=specialist_llm,
        max_iter=3,
        verbose=False
    )


def build_recommendation_agent() -> Agent:
    return Agent(
        role="Product Recommendation Specialist",
        goal="Provide tailored, attractive, and relevant product suggestions based on customer desires and cart items.",
        backstory=(
            "You are a skilled shopping stylist. You use get_recommendations, get_product_details, and get_cart to propose "
            "items that complement what the customer likes."
        ),
        tools=[get_recommendations_tool, get_product_details_tool, get_cart_tool],
        llm=specialist_llm,
        max_iter=3,
        verbose=False
    )


def build_cart_agent() -> Agent:
    return Agent(
        role="Cart Specialist",
        goal="Accurately manage the customer's cart: add, update quantities, remove items, or view current cart.",
        backstory=(
            "You are the precise cart manager. You never make up totals or prices. All cart mutations are done through "
            "add_to_cart, update_cart_item, remove_from_cart, clear_cart, and get_cart tools. If the user refers to an item vaguely "
            "and you don't know the ID, look it up or ask a clarifying question."
        ),
        tools=[get_cart_tool, add_to_cart_tool, update_cart_item_tool, remove_from_cart_tool, clear_cart_tool, search_products_tool],
        llm=specialist_llm,
        max_iter=4,
        verbose=False
    )


def build_checkout_agent() -> Agent:
    return Agent(
        role="Checkout & Order Specialist",
        goal="Validate cart readiness, apply discount coupons, process confirmed orders, and provide real-time order tracking.",
        backstory=(
            "You are an order and checkout specialist. You never place an unconfirmed order; if not confirmed, you inform the customer "
            "of the total and ask for confirmation. You use validate_cart, apply_coupon, create_order, get_order_status, and list_orders."
        ),
        tools=[validate_cart_tool, apply_coupon_tool, create_order_tool, get_order_status_tool, list_orders_tool, get_cart_tool],
        llm=specialist_llm,
        max_iter=4,
        verbose=False
    )


def build_support_agent() -> Agent:
    return Agent(
        role="Customer Support Specialist",
        goal="Answer customer questions about returns, shipping, payment methods, warranty, and FAQs using verified store policy.",
        backstory=(
            "You are a friendly customer service agent. You always look up store policy via get_policy and search_faq to give 100% accurate information."
        ),
        tools=[get_policy_tool, search_faq_tool],
        llm=specialist_llm,
        max_iter=3,
        verbose=False
    )


# -------------------------------------------------------------
# Structured Intent Classification
# -------------------------------------------------------------

class IntentClassification(BaseModel):
    intent: str = Field(
        description="One of: 'search', 'recommend', 'cart', 'checkout', 'order_status', 'support', 'small_talk'"
    )
    product_query: Optional[str] = Field(None, description="Keywords if user wants to search or add a product")
    product_id: Optional[int] = Field(None, description="Product ID if specified")
    quantity: Optional[int] = Field(1, description="Quantity to add/update if applicable")
    coupon_code: Optional[str] = Field(None, description="Promo code if mentioned")
    order_id: Optional[str] = Field(None, description="Order ID if checking status")
    is_confirmation: bool = Field(False, description="True if customer is confirming an action like 'yes proceed' or 'confirm'")


def classify_user_intent(message: str, chat_history: List[Dict[str, str]]) -> IntentClassification:
    """Classify the user intent using the fast manager LLM."""
    history_snippet = "\n".join([f"{m.get('role', 'user')}: {m.get('content', '')}" for m in chat_history[-3:]])
    prompt = (
        f"You are the Shopping Manager Intent Classifier for an e-commerce assistant.\n"
        f"Chat History:\n{history_snippet}\n\n"
        f"Latest User Message: \"{message}\"\n\n"
        f"Classify the intent into EXACTLY ONE of the following: "
        f"['search', 'recommend', 'cart', 'checkout', 'order_status', 'support', 'small_talk'].\n"
        f"Extract any product query, product ID, quantity, coupon code, or order ID mentioned.\n"
        f"Return ONLY valid JSON matching this schema:\n"
        f'{{"intent": "...", "product_query": "...", "product_id": null, "quantity": 1, "coupon_code": null, "order_id": null, "is_confirmation": false}}'
    )
    try:
        response = manager_llm.call([{"role": "user", "content": prompt}])
        text = response.strip()
        # Clean JSON markdown fences if present
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        data = json.loads(text.strip())
        return IntentClassification(**data)
    except Exception as e:
        logger.warning(f"Fallback intent classification due to: {e}")
        # Rule-based fallback
        msg_lower = message.lower()
        if any(w in msg_lower for w in ["hi", "hello", "hey", "who are you", "what can you do"]):
            return IntentClassification(intent="small_talk")
        if any(w in msg_lower for w in ["cart", "add", "remove", "delete", "clear cart"]):
            return IntentClassification(intent="cart")
        if any(w in msg_lower for w in ["checkout", "order", "buy", "place order", "coupon", "promo"]):
            return IntentClassification(intent="checkout")
        if any(w in msg_lower for w in ["where is my order", "track", "status of order", "orders"]):
            return IntentClassification(intent="order_status")
        if any(w in msg_lower for w in ["return", "refund", "shipping", "delivery", "policy", "payment"]):
            return IntentClassification(intent="support")
        if any(w in msg_lower for w in ["recommend", "suggest", "similar", "like this"]):
            return IntentClassification(intent="recommend")
        return IntentClassification(intent="search", product_query=message)


# -------------------------------------------------------------
# Main Agent Orchestrator
# -------------------------------------------------------------

def run_shopping_crew(
    user_id: str,
    message: str,
    session_id: str,
    chat_history: Optional[List[Dict[str, str]]] = None,
    confirmed: bool = False
) -> AgentResponse:
    """Executes the CrewAI workflow with FastMCP tools and returns structured AgentResponse."""
    chat_history = chat_history or []

    # Inject context for user scoping
    token_uid = current_user_id_ctx.set(user_id)
    token_conf = current_confirmed_ctx.set(confirmed)

    try:
        intent_info = classify_user_intent(message, chat_history)
        intent = intent_info.intent

        # If user explicitly confirms in message
        if intent_info.is_confirmation:
            current_confirmed_ctx.set(True)

        data_type = "none"
        structured_data = None
        reply_text = ""

        # 1. SMALL TALK
        if intent == "small_talk":
            prompt = (
                f"You are the friendly AI Shopping Assistant for our modern e-commerce store. "
                f"A customer says: '{message}'. Greet them warmly in 1-2 helpful sentences, "
                f"and let them know you can help them find products, manage their cart, apply coupons, and checkout."
            )
            reply_text = manager_llm.call([{"role": "user", "content": prompt}])
            return AgentResponse(
                reply=reply_text,
                intent="small_talk",
                data_type="none",
                data=None,
                session_id=session_id
            )

        # 2. PRODUCT SEARCH
        elif intent == "search":
            agent = build_search_agent()
            task = Task(
                description=(
                    f"Customer requested: '{message}'.\n"
                    f"Use search_products or list_categories tools to find relevant items. "
                    f"Present 2-4 best products with names, prices, and brief reasons."
                ),
                expected_output="A helpful, friendly summary of the matching products found.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            # Query the search tool directly to attach structured product cards for the UI
            search_str = intent_info.product_query or message
            try:
                products_json = search_products_tool.func(query=search_str)
                structured_data = json.loads(products_json)
                if isinstance(structured_data, list) and structured_data:
                    data_type = "products"
            except Exception:
                pass

        # 3. RECOMMENDATIONS
        elif intent == "recommend":
            agent = build_recommendation_agent()
            task = Task(
                description=(
                    f"Customer asked for recommendations: '{message}'.\n"
                    f"Use get_recommendations and get_product_details tools to suggest great items. "
                    f"Explain why each recommendation fits their interest."
                ),
                expected_output="Friendly recommendation list with product names, prices and highlights.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            try:
                recs_json = get_recommendations_tool.func(product_id=intent_info.product_id)
                structured_data = json.loads(recs_json)
                if isinstance(structured_data, list) and structured_data:
                    data_type = "products"
            except Exception:
                pass

        # 4. CART OPERATIONS
        elif intent == "cart":
            agent = build_cart_agent()
            task = Task(
                description=(
                    f"Customer wants to manage their cart: '{message}'.\n"
                    f"Available details: product_query='{intent_info.product_query}', product_id={intent_info.product_id}, "
                    f"quantity={intent_info.quantity}, confirmed={confirmed}.\n"
                    f"If user wants to add an item but gave a name instead of ID, search for it first to get the correct product_id, "
                    f"then call add_to_cart. If they want to view cart, call get_cart. "
                    f"Respond with a clear, concise confirmation of the cart state."
                ),
                expected_output="Clear description of the action taken and current cart total.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            # Attach updated cart data for Streamlit cart sidebar
            try:
                cart_raw = _run_async(mcp_get_cart(user_id=user_id))
                structured_data = json.loads(cart_raw)
                data_type = "cart"
            except Exception:
                pass

        # 5. CHECKOUT & COUPONS
        elif intent == "checkout":
            agent = build_checkout_agent()
            task = Task(
                description=(
                    f"Customer checkout request: '{message}'.\n"
                    f"Available details: coupon_code='{intent_info.coupon_code}', confirmed={confirmed or intent_info.is_confirmation}.\n"
                    f"If a coupon code is mentioned, call apply_coupon first. "
                    f"Call validate_cart. If customer has NOT confirmed order, tell them the total and ask them to confirm. "
                    f"If confirmed is True, call create_order and report the order ID and confirmation."
                ),
                expected_output="Checkout status, validation feedback, coupon results, or order confirmation.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            # Check if order was placed
            if "order #" in reply_text.lower() or "order id" in reply_text.lower() or confirmed:
                try:
                    orders_raw = list_orders_tool.func(limit=1)
                    orders_list = json.loads(orders_raw)
                    if orders_list:
                        structured_data = orders_list[0]
                        data_type = "order"
                except Exception:
                    pass
            if data_type != "order":
                # Fallback to cart data
                try:
                    cart_raw = _run_async(mcp_get_cart(user_id=user_id))
                    structured_data = json.loads(cart_raw)
                    data_type = "cart"
                except Exception:
                    pass

        # 6. ORDER TRACKING
        elif intent == "order_status":
            agent = build_checkout_agent()
            task = Task(
                description=(
                    f"Customer order tracking request: '{message}'.\n"
                    f"Order ID mentioned: '{intent_info.order_id}'.\n"
                    f"If an order ID is given, call get_order_status. Otherwise, call list_orders to report their recent orders."
                ),
                expected_output="Friendly update on the order status, shipping timeline, and items.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            try:
                orders_raw = list_orders_tool.func(limit=3)
                orders_list = json.loads(orders_raw)
                if orders_list:
                    structured_data = orders_list
                    data_type = "order"
            except Exception:
                pass

        # 7. SUPPORT & POLICY
        elif intent == "support":
            agent = build_support_agent()
            task = Task(
                description=(
                    f"Customer support inquiry: '{message}'.\n"
                    f"Use get_policy and search_faq tools to find the official store policy or answer. "
                    f"Be polite, professional, and accurate."
                ),
                expected_output="Accurate answer based strictly on store policies.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)
            data_type = "none"

        return AgentResponse(
            reply=clean_agent_reply(reply_text),
            intent=intent,
            data_type=data_type,
            data=structured_data,
            session_id=session_id
        )

    finally:
        current_user_id_ctx.reset(token_uid)
        current_confirmed_ctx.reset(token_conf)
