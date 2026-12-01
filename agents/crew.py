import os
import tempfile

os.environ["CREWAI_DISABLE_TELEMETRY"] = "true"
os.environ["OTEL_SDK_DISABLED"] = "true"
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
    _writable_tmp = "/tmp" if os.name != "nt" else tempfile.gettempdir()
    # Overwrite HOME & XDG dirs unconditionally because serverless runtimes set HOME to a read-only path
    os.environ["HOME"] = _writable_tmp
    os.environ["XDG_CONFIG_HOME"] = os.path.join(_writable_tmp, ".config")
    os.environ["XDG_DATA_HOME"] = os.path.join(_writable_tmp, ".local", "share")
    os.environ["XDG_CACHE_HOME"] = os.path.join(_writable_tmp, ".cache")
    os.environ["CREWAI_STORAGE_DIR"] = os.path.join(_writable_tmp, "crewai")
import json
import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field

import litellm
import re
litellm.telemetry = False
litellm.suppress_debug_info = True

logger = logging.getLogger("crewai.ecommerce")

# Monkey patch litellm to format tool_calls into CrewAI ReAct actions when content is None
# and recover when Groq rejects native tool calls with tool_use_failed (tool_choice=none).
_original_litellm_completion = litellm.completion


def _normalize_tool_args(raw_args: Any) -> str:
    """Normalize tool arguments into a valid JSON string."""
    if raw_args is None:
        return "{}"
    if isinstance(raw_args, str):
        stripped = raw_args.strip()
        if not stripped:
            return "{}"
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                return json.dumps(parsed)
        except Exception:
            return stripped
        return stripped
    if isinstance(raw_args, dict):
        return json.dumps(raw_args)
    return "{}"


def _parse_tool_call_from_text(text: str) -> Optional[tuple[str, str]]:
    """Extract (tool_name, args_json_str) from JSON, XML, or ReAct text blocks."""
    if not text:
        return None

    decoder = json.JSONDecoder()
    idx = 0
    while idx < len(text):
        brace_pos = text.find("{", idx)
        if brace_pos == -1:
            break
        try:
            obj, end_pos = decoder.raw_decode(text, brace_pos)
            if isinstance(obj, dict):
                tool_name = obj.get("name") or obj.get("tool") or obj.get("Action") or obj.get("action")
                if tool_name and isinstance(tool_name, str):
                    raw_args = (
                        obj["arguments"] if "arguments" in obj
                        else obj["tool_input"] if "tool_input" in obj
                        else obj["Action Input"] if "Action Input" in obj
                        else obj.get("action_input", {})
                    )
                    return tool_name.strip(), _normalize_tool_args(raw_args)
            idx = end_pos
            continue
        except Exception:
            idx = brace_pos + 1

    # Pattern 2: XML-style <function=tool_name>{...}</function>
    m_xml = re.search(r'<function=([a-zA-Z0-9_]+)>\s*(\{.*?\})\s*</function>', text, re.DOTALL)
    if m_xml:
        return m_xml.group(1).strip(), _normalize_tool_args(m_xml.group(2))

    # Pattern 3: Plain-text ReAct Action / Action Input inside reasoning
    m_act = re.search(r'Action:\s*([a-zA-Z0-9_]+)', text)
    if m_act:
        m_inp = re.search(r'Action Input:\s*(\{.*\})', text, re.DOTALL)
        return m_act.group(1).strip(), _normalize_tool_args(m_inp.group(1) if m_inp else "{}")

    return None


def _extract_groq_failed_tool_call(error_text: str) -> Optional[tuple[str, str]]:
    """Extract (tool_name, args_json_str) from Groq's tool_use_failed error payload."""
    if not error_text:
        return None
    if "tool_use_failed" not in error_text and "Tool choice is none" not in error_text:
        return None

    failed_gen = ""
    brace_start = error_text.find("{")
    brace_end = error_text.rfind("}")
    if brace_start != -1 and brace_end > brace_start:
        try:
            err_payload = json.loads(error_text[brace_start:brace_end + 1])
            failed_gen = err_payload.get("error", {}).get("failed_generation", "")
        except Exception:
            pass

    if not failed_gen:
        m_fg = re.search(r'"failed_generation"\s*:\s*"(.*)"\s*\}\s*\}', error_text, re.DOTALL)
        if m_fg:
            failed_gen = m_fg.group(1).encode("utf-8").decode("unicode_escape", errors="ignore")

    return _parse_tool_call_from_text(failed_gen)


def _build_react_model_response(model_name: str, tool_name: str, args_str: str) -> Any:
    """Build a synthetic litellm ModelResponse containing CrewAI ReAct Action text."""
    react_text = (
        f"Thought: I will use {tool_name} to assist the customer.\n"
        f"Action: {tool_name}\n"
        f"Action Input: {args_str}"
    )
    return litellm.ModelResponse(
        id="groq-tool-recovered",
        model=model_name or "groq/openai/gpt-oss-120b",
        choices=[
            litellm.Choices(
                index=0,
                finish_reason="stop",
                message=litellm.Message(role="assistant", content=react_text),
            )
        ],
    )


def _patched_litellm_completion(*args, **kwargs):
    try:
        res = _original_litellm_completion(*args, **kwargs)
    except Exception as exc:
        err_text = str(exc)
        extracted = _extract_groq_failed_tool_call(err_text)
        if extracted:
            tool_name, args_str = extracted
            logger.info(f"Recovered Groq tool_use_failed into ReAct action: {tool_name}")
            return _build_react_model_response(kwargs.get("model", ""), tool_name, args_str)

        # If Groq raised tool_use_failed with unparseable failed_generation, retry once with plain-text ReAct instruction
        if ("tool_use_failed" in err_text or "Tool choice is none" in err_text) and isinstance(kwargs.get("messages"), list):
            retry_kwargs = dict(kwargs)
            retry_msgs = [dict(m) if isinstance(m, dict) else m for m in kwargs["messages"]]
            retry_msgs.append({
                "role": "user",
                "content": (
                    "IMPORTANT: Do NOT use native function/tool calling. "
                    "Respond ONLY in plain text using CrewAI ReAct format: "
                    "'Thought: ...\\nAction: <tool_name>\\nAction Input: <json>' or 'Thought: ...\\nFinal Answer: ...'."
                )
            })
            retry_kwargs["messages"] = retry_msgs
            try:
                res = _original_litellm_completion(*args, **retry_kwargs)
            except Exception as retry_exc:
                extracted_retry = _extract_groq_failed_tool_call(str(retry_exc))
                if extracted_retry:
                    tool_name, args_str = extracted_retry
                    return _build_react_model_response(kwargs.get("model", ""), tool_name, args_str)
                raise retry_exc
        else:
            raise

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
                parsed_action = _parse_tool_call_from_text(reasoning)
                if parsed_action:
                    act, inp = parsed_action
                    msg.content = f"Thought: I will use {act} to assist the customer.\nAction: {act}\nAction Input: {inp}"
                elif "Final Answer:" in reasoning:
                    msg.content = reasoning[reasoning.index("Final Answer:"):]
                else:
                    msg.content = "Final Answer: Here are the matching details from our store."
    except Exception as e:
        logger.warning(f"Error in litellm patch: {e}")
    return res

litellm.completion = _patched_litellm_completion

def clean_agent_reply(text: str) -> str:
    """Removes any leaked internal ReAct thought, action prompts, or curly JSON blocks, and enforces INR (₹)."""
    if not text:
        return ""
    text = re.sub(r'\{[^{}]*"(?:Thought|Action)"[^{}]*\}', '', text, flags=re.DOTALL)
    # Replace any stray USD / dollar signs with Indian Rupee (₹)
    text = text.replace("$", "₹")
    text = re.sub(r'\bUSD\b', 'INR', text, flags=re.IGNORECASE)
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

STORE_MANDATE = (
    "STORE CURRENCY & REAL PRODUCTS MANDATE: "
    "All prices in this Indian store are strictly in Indian Rupees (₹ / INR) — NEVER use '$' or USD. "
    "ONLY present real products returned by your catalog tools; never invent product names or prices."
)


# -------------------------------------------------------------
# Specialist Agents Setup
# -------------------------------------------------------------

def build_search_agent() -> Agent:
    return Agent(
        role="Product Search Specialist",
        goal="Search and present products accurately from the catalog matching user query, filters, or budget in Indian Rupees (₹).",
        backstory=(
            f"{STORE_MANDATE} "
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
        goal="Provide tailored, attractive, and relevant product suggestions from our catalog in Indian Rupees (₹).",
        backstory=(
            f"{STORE_MANDATE} "
            "You are a skilled shopping stylist. You use get_recommendations, search_products, get_product_details, and get_cart to propose "
            "real catalog items that complement what the customer likes."
        ),
        tools=[get_recommendations_tool, search_products_tool, get_product_details_tool, get_cart_tool],
        llm=specialist_llm,
        max_iter=3,
        verbose=False
    )


def build_cart_agent() -> Agent:
    return Agent(
        role="Cart Specialist",
        goal="Accurately manage the customer's cart: add, update quantities, remove items, apply promo coupons, or view current cart in Indian Rupees (₹).",
        backstory=(
            f"{STORE_MANDATE} "
            "You are the precise cart manager. You never make up totals or prices. All cart mutations are done through "
            "add_to_cart, update_cart_item, remove_from_cart, clear_cart, apply_coupon, and get_cart tools. If the user refers to an item vaguely "
            "and you don't know the ID, look it up or ask a clarifying question."
        ),
        tools=[get_cart_tool, add_to_cart_tool, update_cart_item_tool, remove_from_cart_tool, clear_cart_tool, apply_coupon_tool, search_products_tool],
        llm=specialist_llm,
        max_iter=4,
        verbose=False
    )


def build_checkout_agent() -> Agent:
    return Agent(
        role="Checkout & Order Specialist",
        goal="Validate cart readiness, apply discount coupons, process confirmed orders, and provide real-time order tracking in Indian Rupees (₹).",
        backstory=(
            f"{STORE_MANDATE} "
            "You are an order and checkout specialist. You never place an unconfirmed order; if not confirmed, you inform the customer "
            "of the total in Indian Rupees (₹) and ask for confirmation. You use validate_cart, apply_coupon, create_order, get_order_status, and list_orders."
        ),
        tools=[validate_cart_tool, apply_coupon_tool, create_order_tool, get_order_status_tool, list_orders_tool, get_cart_tool],
        llm=specialist_llm,
        max_iter=4,
        verbose=False
    )


def build_support_agent() -> Agent:
    return Agent(
        role="Customer Support Specialist",
        goal="Answer customer questions about returns, shipping across India, payment methods, warranty, and FAQs using verified store policy.",
        backstory=(
            f"{STORE_MANDATE} "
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
        f"Note: Use 'checkout' for applying coupons/promo codes (e.g. 'apply coupon WELCOME10 to my cart') or placing/confirming orders. "
        f"Use 'cart' for adding, updating, removing, clearing, or viewing items in the cart.\n"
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
        if any(w in msg_lower for w in ["checkout", "place order", "coupon", "promo", "discount code"]):
            return IntentClassification(intent="checkout")
        if any(w in msg_lower for w in ["cart", "add", "remove", "delete", "clear cart"]):
            return IntentClassification(intent="cart")
        if any(w in msg_lower for w in ["buy", "order"]) and "where" not in msg_lower and "track" not in msg_lower:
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
                    f"Use search_products or list_categories tools to find ONLY items that strictly match what the customer asked for. "
                    f"If the customer asked for a specific product (e.g., T-shirt), ONLY present matching items and NEVER include unrelated items or categories. "
                    f"Present the matching products with names, prices in Indian Rupees (₹), and brief reasons."
                ),
                expected_output="A helpful, friendly summary of ONLY the matching products found.",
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
                    f"Use get_recommendations, search_products, and get_product_details tools to suggest great items matching their request. "
                    f"If they specified a product type (e.g. T-shirt), recommend ONLY that product type. Explain why each fits their interest in Indian Rupees (₹)."
                ),
                expected_output="Friendly recommendation list with matching product names, prices in Indian Rupees (₹), and highlights.",
                agent=agent
            )
            crew = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False)
            crew_result = crew.kickoff()
            reply_text = str(crew_result)

            try:
                recs_json = get_recommendations_tool.func(
                    product_id=intent_info.product_id,
                    query=intent_info.product_query or message
                )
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
                    f"quantity={intent_info.quantity}, coupon_code='{intent_info.coupon_code}', confirmed={confirmed}.\n"
                    f"If user wants to add an item but gave a name instead of ID, search for it first to get the correct product_id, "
                    f"then call add_to_cart. If a coupon code is mentioned, call apply_coupon. If they want to view cart, call get_cart. "
                    f"Respond with a clear, concise confirmation of the cart state in Indian Rupees (₹)."
                ),
                expected_output="Clear description of the action taken and current cart total in Indian Rupees (₹).",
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
