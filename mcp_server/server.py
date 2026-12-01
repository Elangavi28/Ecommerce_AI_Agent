import os
import sys
import json
from typing import Optional, List, Dict, Any
from fastmcp import FastMCP

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import AsyncSessionLocal
from database.services import (
    CatalogService,
    CartService,
    CheckoutService,
    OrderService,
    SupportService
)

mcp = FastMCP(
    name="EcommerceMCP",
    instructions="E-commerce MCP server providing deterministic tools for catalog, cart, checkout, orders, and support."
)


# ==========================================
# 1. CATALOG TOOLS
# ==========================================

@mcp.tool()
async def search_products(
    query: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: Optional[str] = None,
    limit: int = 8
) -> str:
    """Search catalog products by query string, category name, price filters, and sorting.
    Use this when the customer asks to find, browse, or show products (e.g. 'running shoes under $150').
    Returns a JSON string list of products with id, name, price, rating, stock, and image."""
    async with AsyncSessionLocal() as session:
        results = await CatalogService.search_products(
            session=session,
            query=query,
            category=category,
            min_price=min_price,
            max_price=max_price,
            sort=sort,
            limit=limit
        )
        return json.dumps(results)


@mcp.tool()
async def get_product_details(product_id: int) -> str:
    """Get complete specifications, attributes, brand, price, and stock for a single product by its integer ID.
    Use this when the customer asks specific details about an item (e.g. 'tell me about product 2')."""
    async with AsyncSessionLocal() as session:
        prod = await CatalogService.get_product_details(session=session, product_id=product_id)
        if not prod:
            return json.dumps({"error": f"Product with ID {product_id} was not found."})
        return json.dumps(prod)


@mcp.tool()
async def list_categories() -> str:
    """Retrieve all available product categories in the store.
    Use this when the customer asks what categories, departments, or sections are available."""
    async with AsyncSessionLocal() as session:
        cats = await CatalogService.list_categories(session=session)
        return json.dumps(cats)


@mcp.tool()
async def check_stock(product_id: int, quantity: int = 1) -> str:
    """Check live inventory stock availability for a specific product ID and requested quantity.
    Use this to verify stock before advising the customer or adding to cart."""
    async with AsyncSessionLocal() as session:
        res = await CatalogService.check_stock(session=session, product_id=product_id, quantity=quantity)
        return json.dumps(res)


# ==========================================
# 2. RECOMMENDATION TOOLS
# ==========================================

@mcp.tool()
async def get_recommendations(
    product_id: Optional[int] = None,
    user_id: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 4
) -> str:
    """Get tailored product recommendations based on a current product, search query, or customer context.
    Use when customer asks 'what goes well with this?' or 'recommend something for me'."""
    async with AsyncSessionLocal() as session:
        recs = await CatalogService.get_recommendations(
            session=session,
            product_id=product_id,
            user_id=user_id,
            query=query,
            limit=limit
        )
        return json.dumps(recs)


# ==========================================
# 3. CART TOOLS
# ==========================================

@mcp.tool()
async def get_cart(user_id: str, coupon_code: Optional[str] = None) -> str:
    """Retrieve the customer's active shopping cart with all items, quantities, subtotal, discount, and total.
    Use this when the customer asks 'what is in my cart?' or 'view my cart'."""
    async with AsyncSessionLocal() as session:
        cart = await CartService.get_cart(session=session, user_id=user_id, coupon_code=coupon_code)
        return json.dumps(cart)


@mcp.tool()
async def add_to_cart(user_id: str, product_id: int, quantity: int = 1) -> str:
    """Add a product with specified quantity to the customer's cart. Merges quantity if already present.
    Quantity must be between 1 and 10. Validates stock and snapshots unit price.
    Returns the updated cart JSON."""
    try:
        qty = max(1, min(quantity, 10))
        async with AsyncSessionLocal() as session:
            cart = await CartService.add_to_cart(session=session, user_id=user_id, product_id=product_id, quantity=qty)
            return json.dumps({"success": True, "cart": cart, "message": f"Successfully added {qty} item(s) to cart."})
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@mcp.tool()
async def update_cart_item(user_id: str, product_id: int, quantity: int) -> str:
    """Update the quantity of an item already in the cart. If quantity is 0, the item is removed.
    Returns the updated cart JSON."""
    try:
        async with AsyncSessionLocal() as session:
            cart = await CartService.update_cart_item(session=session, user_id=user_id, product_id=product_id, quantity=quantity)
            return json.dumps({"success": True, "cart": cart})
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


@mcp.tool()
async def remove_from_cart(user_id: str, product_id: int) -> str:
    """Remove a specific product line completely from the customer's cart.
    Returns the updated cart JSON."""
    async with AsyncSessionLocal() as session:
        cart = await CartService.remove_from_cart(session=session, user_id=user_id, product_id=product_id)
        return json.dumps({"success": True, "cart": cart, "message": "Item removed from cart."})


@mcp.tool()
async def clear_cart(user_id: str, confirmed: bool = False) -> str:
    """Clear all items from the customer's cart. Requires confirmed=True.
    Destructive action: if confirmed is False, returns a confirmation prompt."""
    async with AsyncSessionLocal() as session:
        res = await CartService.clear_cart(session=session, user_id=user_id, confirmed=confirmed)
        return json.dumps(res)


# ==========================================
# 4. CHECKOUT TOOLS
# ==========================================

@mcp.tool()
async def validate_cart(user_id: str) -> str:
    """Validate cart items, check stock levels for all lines, and verify if any prices have changed since being added.
    Use this prior to checking out."""
    async with AsyncSessionLocal() as session:
        val = await CheckoutService.validate_cart(session=session, user_id=user_id)
        return json.dumps(val)


@mcp.tool()
async def apply_coupon(user_id: str, code: str) -> str:
    """Apply a promotional discount coupon code (e.g., WELCOME10, SAVE20) to calculate savings.
    Returns whether the coupon is valid and the discount amount."""
    async with AsyncSessionLocal() as session:
        res = await CheckoutService.apply_coupon(session=session, user_id=user_id, code=code)
        return json.dumps(res)


@mcp.tool()
async def create_order(
    user_id: str,
    address_id: Optional[int] = None,
    coupon_code: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    confirmed: bool = False
) -> str:
    """Create and place an order from the active cart in a single atomic database transaction.
    Locks inventory rows, deducts stock, records order items, and marks cart as converted.
    Requires confirmed=True. If confirmed=False, prompts for customer confirmation."""
    try:
        async with AsyncSessionLocal() as session:
            res = await CheckoutService.create_order(
                session=session,
                user_id=user_id,
                address_id=address_id,
                coupon_code=coupon_code,
                idempotency_key=idempotency_key,
                confirmed=confirmed
            )
            return json.dumps(res)
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})


# ==========================================
# 5. ORDER TRACKING TOOLS
# ==========================================

@mcp.tool()
async def get_order_status(user_id: str, order_id: str) -> str:
    """Retrieve detailed status, shipping timeline, and items for an order by its order ID or short ID.
    Use when customer asks 'where is my order?' or gives an order number."""
    async with AsyncSessionLocal() as session:
        res = await OrderService.get_order_status(session=session, user_id=user_id, order_id=order_id)
        if not res:
            return json.dumps({"error": f"No order found matching '{order_id}' for your account."})
        return json.dumps(res)


@mcp.tool()
async def list_orders(user_id: str, limit: int = 5) -> str:
    """List recent orders placed by the customer with their status, total, and item summaries.
    Use when customer asks 'show my previous orders'."""
    async with AsyncSessionLocal() as session:
        orders = await OrderService.list_orders(session=session, user_id=user_id, limit=limit)
        return json.dumps(orders)


# ==========================================
# 6. SUPPORT & POLICY TOOLS
# ==========================================

@mcp.tool()
async def get_policy(topic: str) -> str:
    """Get official store policy regarding 'returns', 'shipping', 'payment', or 'cancellation'.
    Use this to answer customer questions about return windows, delivery times, and payment methods."""
    policy = SupportService.get_policy(topic=topic)
    return json.dumps({"topic": topic, "policy": policy})


@mcp.tool()
async def search_faq(query: str) -> str:
    """Search customer support Frequently Asked Questions (FAQ) for answers to common questions."""
    faqs = SupportService.search_faq(query=query)
    return json.dumps({"query": query, "faqs": faqs})


def run_server():
    host = os.getenv("MCP_SERVER_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_SERVER_PORT", "8100"))
    print(f"Starting FastMCP Server on http://{host}:{port}/sse ...")
    # fastmcp supports sse or stdio transports
    mcp.run(transport="sse", host=host, port=port)


if __name__ == "__main__":
    run_server()
