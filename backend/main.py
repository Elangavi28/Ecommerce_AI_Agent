import os
import sys
import asyncio
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import get_db, async_engine
from database.models import User, Product, Category, Cart, CartItem, Order, ChatSession, ChatMessage
from database.schemas import (
    UserRegister, UserLogin, TokenResponse, UserResponse,
    ProductResponse, CategoryResponse, CartResponse, CartItemCreate, CartItemUpdate,
    OrderResponse, OrderCreateRequest, ChatRequest, AgentResponse, ChatMessageResponse, ChatSessionResponse
)
from database.services import (
    CatalogService, CartService, CheckoutService, OrderService, ChatHistoryService
)
from backend.auth import hash_password, verify_password, create_access_token, get_current_user, require_current_user

app = FastAPI(
    title="E-commerce AI Shopping Assistant API",
    version="1.0.0",
    description="FastAPI gateway orchestrating CrewAI shopping agents with FastMCP tools and PostgreSQL."
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------------------------------------------------
# Root & Health Check Endpoints
# -------------------------------------------------------------

@app.get("/", tags=["Health"])
async def root():
    """Root landing endpoint for Vercel and uptime checks."""
    return {
        "status": "ok",
        "service": "E-commerce AI Shopping Assistant API",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health", tags=["Health"])
async def health_check(session: AsyncSession = Depends(get_db)):
    """Liveness check for API, PostgreSQL database, and services."""
    try:
        await session.execute(select(1))
        db_status = "connected"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "database": db_status,
        "mcp_server": "FastMCP tools integrated",
        "agent_framework": "CrewAI",
        "llm_provider": "Groq"
    }


# -------------------------------------------------------------
# Authentication Endpoints
# -------------------------------------------------------------

@app.post("/auth/register", response_model=TokenResponse, tags=["Auth"])
async def register(req: UserRegister, session: AsyncSession = Depends(get_db)):
    # Check if user exists
    stmt = select(User).where(User.email == req.email.lower().strip())
    res = await session.execute(stmt)
    if res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="An account with this email already exists")

    new_user = User(
        name=req.name.strip(),
        email=req.email.lower().strip(),
        password_hash=hash_password(req.password)
    )
    session.add(new_user)
    await session.commit()
    await session.refresh(new_user)

    token = create_access_token(new_user.id, new_user.email)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(new_user)
    )


@app.post("/auth/login", response_model=TokenResponse, tags=["Auth"])
async def login(req: UserLogin, session: AsyncSession = Depends(get_db)):
    stmt = select(User).where(User.email == req.email.lower().strip())
    res = await session.execute(stmt)
    user = res.scalar_one_or_none()

    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user.id, user.email)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user)
    )


@app.get("/auth/me", response_model=UserResponse, tags=["Auth"])
async def get_me(current_user: User = Depends(require_current_user)):
    """Validate active JWT token and return the signed-in user profile."""
    return UserResponse.model_validate(current_user)


# -------------------------------------------------------------
# AI Chat & CrewAI Endpoints
# -------------------------------------------------------------

@app.post("/chat", response_model=AgentResponse, tags=["AI Chat"])
async def chat(
    req: ChatRequest,
    session_id: Optional[str] = Query(default=None, description="Optional conversation session ID"),
    confirmed: bool = Query(default=False, description="Optional confirmation flag for orders/clearing cart"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Primary chat endpoint routing customer query to CrewAI specialist agents with FastMCP tools."""
    # 1. Resolve or create chat session (safely ignore Swagger placeholder 'string')
    req_extra = getattr(req, "model_extra", None) or {}
    raw_session_id = req_extra.get("session_id") or getattr(req, "session_id", None) or session_id
    clean_session_id = None if raw_session_id in ("string", "", None) else raw_session_id
    chat_sess = await ChatHistoryService.get_or_create_session(
        session=session,
        user_id=current_user.id,
        session_id=clean_session_id
    )

    # 2. Record customer message in DB
    await ChatHistoryService.add_message(
        session=session,
        session_id=chat_sess.id,
        role="user",
        content=req.message
    )

    # 3. Load recent messages for context
    recent_msgs = await ChatHistoryService.get_recent_messages(session=session, session_id=chat_sess.id, limit=6)
    history_list = [{"role": m.role, "content": m.content} for m in recent_msgs]

    is_confirmed = bool(req_extra.get("confirmed") or getattr(req, "confirmed", False) or confirmed)

    # 4. Lazy-import & run CrewAI in worker thread to prevent cold-start crashes and avoid blocking FastAPI's async loop
    from agents.crew import run_shopping_crew
    agent_response = await asyncio.to_thread(
        run_shopping_crew,
        user_id=current_user.id,
        message=req.message,
        session_id=str(chat_sess.id),
        chat_history=history_list,
        confirmed=is_confirmed
    )

    # 5. Record assistant response in DB
    await ChatHistoryService.add_message(
        session=session,
        session_id=chat_sess.id,
        role="assistant",
        content=agent_response.reply,
        metadata={
            "intent": agent_response.intent,
            "data_type": agent_response.data_type
        }
    )

    return agent_response


@app.get("/chat/sessions", response_model=List[ChatSessionResponse], tags=["AI Chat"])
async def list_chat_sessions(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    sessions = await ChatHistoryService.list_sessions(session=session, user_id=current_user.id)
    return [ChatSessionResponse.model_validate(s) for s in sessions]


@app.get("/chat/sessions/{session_id}/messages", response_model=List[ChatMessageResponse], tags=["AI Chat"])
async def get_session_messages(
    session_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    msgs = await ChatHistoryService.get_recent_messages(session=session, session_id=session_id, limit=30)
    return [ChatMessageResponse.model_validate(m) for m in msgs]


# -------------------------------------------------------------
# Direct (Non-AI) Catalog Endpoints
# -------------------------------------------------------------

@app.get("/products", tags=["Catalog"])
async def get_products(
    query: Optional[str] = None,
    category: Optional[str] = None,
    category_id: Optional[int] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: Optional[str] = None,
    limit: int = Query(default=12, le=50),
    session: AsyncSession = Depends(get_db)
):
    """Direct catalog browsing with filters without LLM call."""
    return await CatalogService.search_products(
        session=session,
        query=query,
        category=category,
        category_id=category_id,
        min_price=min_price,
        max_price=max_price,
        sort=sort,
        limit=limit
    )


@app.get("/products/{product_id}", tags=["Catalog"])
async def get_product(product_id: int, session: AsyncSession = Depends(get_db)):
    prod = await CatalogService.get_product_details(session=session, product_id=product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    return prod


@app.get("/categories", tags=["Catalog"])
async def get_categories(session: AsyncSession = Depends(get_db)):
    return await CatalogService.list_categories(session=session)


# -------------------------------------------------------------
# Direct (Non-AI) Cart Endpoints (Shared Service Layer)
# -------------------------------------------------------------

@app.get("/cart", tags=["Cart"])
async def get_cart(
    coupon_code: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    """Get active cart for sidebar or checkout without invoking LLM."""
    return await CartService.get_cart(session=session, user_id=current_user.id, coupon_code=coupon_code)


@app.post("/cart/items", tags=["Cart"])
async def add_item_to_cart(
    req: CartItemCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        cart_data = await CartService.add_to_cart(
            session=session,
            user_id=current_user.id,
            product_id=req.product_id,
            quantity=req.quantity
        )
        return {"success": True, **cart_data}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.patch("/cart/items/{product_id}", tags=["Cart"])
async def update_cart_quantity(
    product_id: int,
    req: CartItemUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        return await CartService.update_cart_item(
            session=session,
            user_id=current_user.id,
            product_id=product_id,
            quantity=req.quantity
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/cart/items/{product_id}", tags=["Cart"])
async def remove_cart_item(
    product_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    return await CartService.remove_from_cart(
        session=session,
        user_id=current_user.id,
        product_id=product_id
    )


@app.post("/cart/clear", tags=["Cart"])
async def clear_cart(
    confirmed: bool = False,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    return await CartService.clear_cart(
        session=session,
        user_id=current_user.id,
        confirmed=confirmed
    )


# -------------------------------------------------------------
# Direct (Non-AI) Orders & Checkout Endpoints
# -------------------------------------------------------------

@app.post("/checkout", tags=["Checkout"])
async def checkout(
    req: OrderCreateRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    try:
        return await CheckoutService.create_order(
            session=session,
            user_id=current_user.id,
            address_id=req.address_id,
            coupon_code=req.coupon_code,
            idempotency_key=req.idempotency_key,
            confirmed=req.confirmed
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/orders", tags=["Orders"])
async def list_orders(
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    return await OrderService.list_orders(session=session, user_id=current_user.id, limit=limit)


@app.get("/orders/{order_id}", tags=["Orders"])
async def get_order_details(
    order_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db)
):
    order = await OrderService.get_order_status(session=session, user_id=current_user.id, order_id=order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


def run():
    import uvicorn
    host = os.getenv("FASTAPI_HOST", "127.0.0.1")
    port = int(os.getenv("FASTAPI_PORT", "8000"))
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    run()
