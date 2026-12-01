import asyncio
import json
import contextvars
from typing import Optional, List, Dict, Any
from crewai.tools import tool

from mcp_server.server import (
    search_products as mcp_search_products,
    get_product_details as mcp_get_product_details,
    list_categories as mcp_list_categories,
    check_stock as mcp_check_stock,
    get_recommendations as mcp_get_recommendations,
    get_cart as mcp_get_cart,
    add_to_cart as mcp_add_to_cart,
    update_cart_item as mcp_update_cart_item,
    remove_from_cart as mcp_remove_from_cart,
    clear_cart as mcp_clear_cart,
    validate_cart as mcp_validate_cart,
    apply_coupon as mcp_apply_coupon,
    create_order as mcp_create_order,
    get_order_status as mcp_get_order_status,
    list_orders as mcp_list_orders,
    get_policy as mcp_get_policy,
    search_faq as mcp_search_faq
)

# Context variables for user scoping and confirmation flags injected by FastAPI
current_user_id_ctx = contextvars.ContextVar("current_user_id", default="demo-user-12345")
current_confirmed_ctx = contextvars.ContextVar("current_confirmed", default=False)


def _run_async(coro):
    """Safely execute an async coroutine from synchronous CrewAI tool invocations."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If in an active event loop (e.g. inside FastAPI worker thread or asyncio)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(lambda: asyncio.run(coro)).result()
        else:
            return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


# -------------------------------------------------------------
# Catalog FastMCP Tools for CrewAI
# -------------------------------------------------------------

@tool("search_products")
def search_products_tool(
    query: str = "",
    category: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None
) -> str:
    """Search products in the catalog by query keywords, category, or price range.
    Returns JSON list of matching items with id, name, price, rating, stock_qty, and image_url."""
    q = query if query.strip() else None
    cat = category if category.strip() else None
    return _run_async(mcp_search_products(query=q, category=cat, min_price=min_price, max_price=max_price, limit=6))


@tool("get_product_details")
def get_product_details_tool(product_id: int) -> str:
    """Get complete specifications, attributes, and stock for a product by its integer ID.
    Returns JSON object with full details."""
    return _run_async(mcp_get_product_details(product_id=product_id))


@tool("list_categories")
def list_categories_tool() -> str:
    """Retrieve all available product categories in the store. Returns JSON list of categories."""
    return _run_async(mcp_list_categories())


@tool("check_stock")
def check_stock_tool(product_id: int, quantity: int = 1) -> str:
    """Check stock availability for a product. Returns JSON with available flag and quantity in stock."""
    return _run_async(mcp_check_stock(product_id=product_id, quantity=quantity))


# -------------------------------------------------------------
# Recommendation FastMCP Tools for CrewAI
# -------------------------------------------------------------

@tool("get_recommendations")
def get_recommendations_tool(
    product_id: Optional[int] = None,
    query: Optional[str] = None,
    limit: int = 4
) -> str:
    """Get product recommendations matching a given product ID, product query, or popular recommendations.
    Returns JSON list of recommended products."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_get_recommendations(product_id=product_id, user_id=uid, query=query, limit=limit))


# -------------------------------------------------------------
# Cart FastMCP Tools for CrewAI (User ID Scoped)
# -------------------------------------------------------------

@tool("get_cart")
def get_cart_tool(coupon_code: Optional[str] = None) -> str:
    """View the current customer's shopping cart items, quantities, subtotal, discount, and total.
    Returns JSON cart data."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_get_cart(user_id=uid, coupon_code=coupon_code))


@tool("add_to_cart")
def add_to_cart_tool(product_id: int, quantity: int = 1) -> str:
    """Add a product ID with quantity (1-10) to the customer's cart. Merges existing lines.
    Returns updated cart JSON."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_add_to_cart(user_id=uid, product_id=product_id, quantity=quantity))


@tool("update_cart_item")
def update_cart_item_tool(product_id: int, quantity: int) -> str:
    """Update quantity of an item in the customer's cart. Setting quantity to 0 removes it.
    Returns updated cart JSON."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_update_cart_item(user_id=uid, product_id=product_id, quantity=quantity))


@tool("remove_from_cart")
def remove_from_cart_tool(product_id: int) -> str:
    """Remove a product line completely from the customer's cart. Returns updated cart JSON."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_remove_from_cart(user_id=uid, product_id=product_id))


@tool("clear_cart")
def clear_cart_tool(confirmed: bool = False) -> str:
    """Clear all items from the customer's cart. Destructive: requires confirmed=True.
    Returns cleared cart or confirmation prompt."""
    uid = current_user_id_ctx.get()
    req_confirmed = confirmed or current_confirmed_ctx.get()
    return _run_async(mcp_clear_cart(user_id=uid, confirmed=req_confirmed))


# -------------------------------------------------------------
# Checkout & Orders FastMCP Tools for CrewAI
# -------------------------------------------------------------

@tool("validate_cart")
def validate_cart_tool() -> str:
    """Validate customer's cart before checkout for stock issues or price discrepancies.
    Returns JSON with valid status and problem list."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_validate_cart(user_id=uid))


@tool("apply_coupon")
def apply_coupon_tool(code: str) -> str:
    """Validate and apply a discount coupon code (e.g. WELCOME10, SAVE20) to the cart.
    Returns discount amount and validation status."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_apply_coupon(user_id=uid, code=code))


@tool("create_order")
def create_order_tool(coupon_code: Optional[str] = None, confirmed: bool = False) -> str:
    """Place and confirm an order for the active cart. Requires confirmed=True.
    Deducts stock and creates an order record in a transaction.
    Returns order confirmation details or asks for confirmation."""
    uid = current_user_id_ctx.get()
    req_confirmed = confirmed or current_confirmed_ctx.get()
    return _run_async(mcp_create_order(user_id=uid, coupon_code=coupon_code, confirmed=req_confirmed))


@tool("get_order_status")
def get_order_status_tool(order_id: str) -> str:
    """Get delivery status, tracking timeline, and items for an order by ID.
    Returns JSON order status details."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_get_order_status(user_id=uid, order_id=order_id))


@tool("list_orders")
def list_orders_tool(limit: int = 5) -> str:
    """List recent orders placed by the customer. Returns JSON list of past orders."""
    uid = current_user_id_ctx.get()
    return _run_async(mcp_list_orders(user_id=uid, limit=limit))


# -------------------------------------------------------------
# Support & FAQ FastMCP Tools for CrewAI
# -------------------------------------------------------------

@tool("get_policy")
def get_policy_tool(topic: str) -> str:
    """Retrieve verified store policy for returns, shipping, payment, or cancellation.
    Returns policy text."""
    return _run_async(mcp_get_policy(topic=topic))


@tool("search_faq")
def search_faq_tool(query: str) -> str:
    """Search store FAQ database for common customer questions and answers."""
    return _run_async(mcp_search_faq(query=query))
