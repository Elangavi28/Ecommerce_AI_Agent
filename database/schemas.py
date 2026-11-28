from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any, Literal
from decimal import Decimal
from datetime import datetime


# Category Schemas
class CategoryResponse(BaseModel):
    id: int
    name: str
    parent_id: Optional[int] = None

    class Config:
        from_attributes = True


# Product Schemas
class ProductResponse(BaseModel):
    id: int
    sku: str
    name: str
    description: str
    category_id: int
    category_name: Optional[str] = None
    price: Decimal
    stock_qty: int
    attributes: Dict[str, Any] = Field(default_factory=dict)
    image_url: Optional[str] = None
    rating: Decimal = Decimal("4.5")
    is_active: bool = True

    class Config:
        from_attributes = True


# Cart Item Schemas
class CartItemCreate(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=10, description="Quantity must be between 1 and 10")


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=10, description="Quantity must be between 1 and 10")


class CartItemResponse(BaseModel):
    id: int
    product_id: int
    name: str
    sku: str
    unit_price: Decimal
    quantity: int
    subtotal: Decimal
    image_url: Optional[str] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        from_attributes = True


class CartResponse(BaseModel):
    cart_id: str
    user_id: str
    status: str
    items: List[CartItemResponse] = Field(default_factory=list)
    subtotal: Decimal = Decimal("0.00")
    discount: Decimal = Decimal("0.00")
    total: Decimal = Decimal("0.00")
    coupon_code: Optional[str] = None


# Coupon Schemas
class CouponApplyRequest(BaseModel):
    code: str


class CouponResponse(BaseModel):
    valid: bool
    code: str
    discount_type: str
    discount_amount: Decimal
    message: str


# Order Schemas
class OrderCreateRequest(BaseModel):
    address_id: Optional[int] = None
    coupon_code: Optional[str] = None
    idempotency_key: Optional[str] = None
    confirmed: bool = False


class OrderItemResponse(BaseModel):
    id: int
    product_id: int
    name: str
    sku: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: str
    user_id: str
    subtotal: Decimal
    discount: Decimal
    total: Decimal
    status: str
    created_at: datetime
    items: List[OrderItemResponse] = Field(default_factory=list)

    class Config:
        from_attributes = True


# User & Auth Schemas
class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=4, description="Password must be at least 4 characters")


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# Chat & Agent Schemas
class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, description="Customer chat message")

    model_config = {
        "extra": "allow",
        "json_schema_extra": {
            "example": {
                "message": "show me shoes collection"
            }
        }
    }


class ChatMessageResponse(BaseModel):
    id: int
    role: str
    content: str
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime

    class Config:
        from_attributes = True


class ChatSessionResponse(BaseModel):
    id: str
    title: str
    started_at: datetime
    last_active_at: datetime

    class Config:
        from_attributes = True


class AgentResponse(BaseModel):
    reply: str
    intent: str = "general"
    data_type: Literal["products", "cart", "order", "none"] = "none"
    data: Optional[Any] = None
    session_id: str
