import uuid
import re
from decimal import Decimal
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from typing import List, Optional, Dict, Any

# Indian Standard Time (IST, UTC+05:30) for local order timestamps
LOCAL_TZ = ZoneInfo("Asia/Kolkata")


def to_local_datetime(dt: Optional[datetime]) -> Optional[datetime]:
    """Convert UTC naive/aware datetime to local IST datetime."""
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ)


def format_order_datetime(dt: Optional[datetime]) -> str:
    """Format datetime in IST: e.g. '28 Nov 2026, 03:06 PM IST'."""
    local_dt = to_local_datetime(dt)
    if not local_dt:
        return ""
    return local_dt.strftime("%d %b %Y, %I:%M %p IST")


def format_timeline_datetime(dt: Optional[datetime]) -> str:
    """Format timeline datetime in IST: e.g. 'Nov 28, 03:06 PM'."""
    local_dt = to_local_datetime(dt)
    if not local_dt:
        return ""
    return local_dt.strftime("%b %d, %I:%M %p")

from sqlalchemy import select, update, delete, func, or_, and_, cast, String
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database.models import (
    User, Address, Category, Product, Cart, CartItem,
    Coupon, Order, OrderItem, ChatSession, ChatMessage
)
from database.schemas import (
    ProductResponse, CategoryResponse, CartResponse, CartItemResponse,
    OrderResponse, OrderItemResponse, CouponResponse
)


class CatalogService:
    @staticmethod
    async def search_products(
        session: AsyncSession,
        query: Optional[str] = None,
        category: Optional[str] = None,
        category_id: Optional[int] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        sort: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        stmt = select(Product).options(selectinload(Product.category)).where(Product.is_active.is_(True))

        joined_cat = False
        if query:
            q_raw = query.strip().lower()
            # Normalize multi-word variations like "t shirt", "t-shirts", "tshirt", "tee" -> "t-shirt"
            q_norm = re.sub(r'\bt[\s\-]*shirts?\b', 't-shirt', q_raw)
            q_norm = re.sub(r'\btees?\b', 't-shirt', q_norm)

            stop_words = {
                "all", "branded", "the", "a", "an", "for", "with", "show", "me", "find",
                "get", "please", "some", "our", "items", "item", "products", "product",
                "collection", "only", "just", "want", "need", "ask", "looking", "buy",
                "search", "top", "best", "good", "in", "stock", "available", "cheap",
                "budget", "price", "under", "below", "above", "of", "to", "i", "any",
                "display", "give", "present", "one", "pair", "type", "types", "kind"
            }
            tokens = re.findall(r'[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*', q_norm)
            words = [w for w in tokens if w not in stop_words and len(w) >= 2]
            if not words:
                words = [t for t in tokens if len(t) >= 2] or [q_norm]

            category_synonyms = {
                "shoes": "footwear",
                "shoe": "footwear",
                "sneakers": "footwear",
                "sneaker": "footwear",
                "footwear": "footwear",
                "kicks": "footwear",
                "clothes": "clothing",
                "clothing": "clothing",
                "apparel": "clothing",
                "wear": "clothing",
                "outfits": "clothing",
                "electronics": "electronics",
                "electronic": "electronics",
                "gadgets": "electronics",
                "tech": "electronics",
                "accessories": "accessories",
                "accessory": "accessories",
                "home": "home & kitchen",
                "kitchen": "home & kitchen",
            }
            item_nouns = {
                "t-shirt", "shirt", "shirts", "hoodie", "hoodies", "jeans",
                "headphones", "headphone", "speaker", "speakers", "watch", "watches",
                "smartwatch", "keyboard", "keyboards", "backpack", "backpacks",
                "sunglasses", "glasses", "wallet", "wallets", "mug", "mugs",
                "bottle", "bottles", "flask", "shoe", "shoes", "sneaker", "sneakers"
            }

            if any(w in category_synonyms for w in words):
                stmt = stmt.join(Product.category)
                joined_cat = True

            def _build_word_clause(w: str):
                if w == "t-shirt":
                    return or_(
                        func.lower(Product.name).like("%t-shirt%"),
                        func.lower(Product.description).like("%t-shirt%"),
                        func.lower(Product.sku).like("%-tee-%"),
                    )
                if w in category_synonyms:
                    cat_target = category_synonyms[w]
                    return or_(
                        func.lower(Category.name) == cat_target,
                        func.lower(Product.name).like(f"%{w}%"),
                        func.lower(Product.description).like(f"%{w}%"),
                    )
                variants = [w]
                if w.endswith("s") and len(w) > 3 and not w.endswith(("ss", "us", "is")) and w != "jeans":
                    variants.append(w[:-1])
                term_conds = []
                for v in variants:
                    term_conds.extend([
                        func.lower(Product.name).like(f"%{v}%"),
                        func.lower(Product.description).like(f"%{v}%"),
                        func.lower(Product.sku).like(f"%{v}%"),
                        func.lower(cast(Product.attributes, String)).like(f"%{v}%"),
                    ])
                return or_(*term_conds)

            word_clauses = [_build_word_clause(w) for w in words]
            noun_clauses = [_build_word_clause(w) for w in words if (w in item_nouns or w in category_synonyms)]
            stmt_strict = stmt.where(and_(*word_clauses))
            strict_applied = True
        else:
            stmt_strict = stmt
            word_clauses = []
            noun_clauses = []
            strict_applied = False

        def _apply_common_filters(base_stmt, has_cat_join: bool):
            if category:
                if not has_cat_join:
                    base_stmt = base_stmt.join(Product.category)
                base_stmt = base_stmt.where(func.lower(Category.name).like(f"%{category.strip().lower()}%"))
            elif category_id:
                base_stmt = base_stmt.where(Product.category_id == category_id)

            if min_price is not None:
                base_stmt = base_stmt.where(Product.price >= Decimal(str(min_price)))
            if max_price is not None:
                base_stmt = base_stmt.where(Product.price <= Decimal(str(max_price)))

            if sort == "price_asc":
                base_stmt = base_stmt.order_by(Product.price.asc())
            elif sort == "price_desc":
                base_stmt = base_stmt.order_by(Product.price.desc())
            elif sort == "rating_desc":
                base_stmt = base_stmt.order_by(Product.rating.desc())
            else:
                base_stmt = base_stmt.order_by(Product.id.asc())

            return base_stmt.limit(limit)

        result = await session.execute(_apply_common_filters(stmt_strict, joined_cat))
        products = result.scalars().all()

        # Fallback only on core product nouns/categories (or OR if no core noun was present)
        if not products and strict_applied and len(word_clauses) > 1:
            fb_clauses = noun_clauses if noun_clauses else word_clauses
            fb_filter = and_(*fb_clauses) if noun_clauses else or_(*fb_clauses)
            res_fb = await session.execute(_apply_common_filters(stmt.where(fb_filter), joined_cat))
            products = res_fb.scalars().all()

        return [
            {
                "id": p.id,
                "name": p.name,
                "sku": p.sku,
                "description": p.description,
                "category_id": p.category_id,
                "category_name": p.category.name if p.category else "",
                "price": float(p.price),
                "stock_qty": p.stock_qty,
                "attributes": p.attributes,
                "rating": float(p.rating),
                "image_url": p.image_url
            }
            for p in products
        ]

    @staticmethod
    async def get_product_details(session: AsyncSession, product_id: int) -> Optional[Dict[str, Any]]:
        stmt = select(Product).options(selectinload(Product.category)).where(Product.id == product_id, Product.is_active.is_(True))
        result = await session.execute(stmt)
        p = result.scalar_one_or_none()
        if not p:
            return None
        return {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "description": p.description,
            "category_id": p.category_id,
            "category_name": p.category.name if p.category else "",
            "price": float(p.price),
            "stock_qty": p.stock_qty,
            "attributes": p.attributes,
            "rating": float(p.rating),
            "image_url": p.image_url,
            "is_active": p.is_active
        }

    @staticmethod
    async def list_categories(session: AsyncSession) -> List[Dict[str, Any]]:
        stmt = select(Category).order_by(Category.id.asc())
        result = await session.execute(stmt)
        categories = result.scalars().all()
        return [{"id": c.id, "name": c.name, "parent_id": c.parent_id} for c in categories]

    @staticmethod
    async def check_stock(session: AsyncSession, product_id: int, quantity: int = 1) -> Dict[str, Any]:
        stmt = select(Product).where(Product.id == product_id)
        result = await session.execute(stmt)
        p = result.scalar_one_or_none()
        if not p:
            return {"product_id": product_id, "available": False, "stock_qty": 0, "message": "Product not found"}
        is_available = p.stock_qty >= quantity
        return {
            "product_id": product_id,
            "name": p.name,
            "available": is_available,
            "requested_quantity": quantity,
            "stock_qty": p.stock_qty,
            "message": "In stock" if is_available else f"Only {p.stock_qty} available in stock"
        }

    @staticmethod
    async def get_recommendations(
        session: AsyncSession,
        product_id: Optional[int] = None,
        user_id: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 4
    ) -> List[Dict[str, Any]]:
        if query and not product_id:
            matched = await CatalogService.search_products(session=session, query=query, sort="rating_desc", limit=limit)
            if matched:
                return [
                    {
                        "id": p["id"],
                        "name": p["name"],
                        "price": float(p["price"]),
                        "rating": float(p.get("rating", 4.5)),
                        "category_name": p.get("category_name", ""),
                        "image_url": p.get("image_url", ""),
                        "reason": f"Top-rated match for '{query}'"
                    }
                    for p in matched
                ]
        # Recommendation logic:
        # 1. If product_id provided, recommend other items in the same category
        # 2. If user_id provided, look at items in cart or past orders and recommend complementary categories
        # 3. Fallback: highest rated active products
        target_category_id = None
        if product_id:
            stmt = select(Product.category_id).where(Product.id == product_id)
            res = await session.execute(stmt)
            target_category_id = res.scalar_one_or_none()

        stmt = select(Product).options(selectinload(Product.category)).where(Product.is_active.is_(True), Product.stock_qty > 0)
        if product_id:
            stmt = stmt.where(Product.id != product_id)
        if target_category_id:
            stmt = stmt.where(Product.category_id == target_category_id)

        stmt = stmt.order_by(Product.rating.desc()).limit(limit)
        res = await session.execute(stmt)
        products = res.scalars().all()

        if not products and target_category_id:
            # Fallback to top rated
            fallback_stmt = select(Product).options(selectinload(Product.category)).where(
                Product.is_active.is_(True), Product.stock_qty > 0
            ).order_by(Product.rating.desc()).limit(limit)
            fallback_res = await session.execute(fallback_stmt)
            products = fallback_res.scalars().all()

        return [
            {
                "id": p.id,
                "name": p.name,
                "price": float(p.price),
                "rating": float(p.rating),
                "category_name": p.category.name if p.category else "",
                "image_url": p.image_url,
                "reason": "Popular pick in this category" if target_category_id else "Top rated recommendation"
            }
            for p in products
        ]


class CartService:
    @staticmethod
    async def get_or_create_active_cart(session: AsyncSession, user_id: str) -> Cart:
        stmt = select(Cart).where(Cart.user_id == user_id, Cart.status == "active").order_by(Cart.created_at.desc())
        result = await session.execute(stmt)
        cart = result.scalar_one_or_none()
        if not cart:
            cart = Cart(user_id=user_id, status="active")
            session.add(cart)
            await session.commit()
            await session.refresh(cart)
        return cart

    @staticmethod
    async def get_cart(session: AsyncSession, user_id: str, coupon_code: Optional[str] = None) -> Dict[str, Any]:
        cart = await CartService.get_or_create_active_cart(session, user_id)
        
        # Load cart items with product info
        stmt = (
            select(CartItem)
            .options(selectinload(CartItem.product))
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.added_at.asc())
        )
        res = await session.execute(stmt)
        items = res.scalars().all()

        subtotal = Decimal("0.00")
        items_data = []
        for it in items:
            prod = it.product
            current_price = prod.price if prod else it.unit_price_snapshot
            line_subtotal = current_price * it.quantity
            subtotal += line_subtotal
            items_data.append({
                "id": it.id,
                "product_id": it.product_id,
                "name": prod.name if prod else "Unknown Product",
                "sku": prod.sku if prod else "",
                "unit_price": float(current_price),
                "price_snapshot": float(it.unit_price_snapshot),
                "price_changed": current_price != it.unit_price_snapshot,
                "quantity": it.quantity,
                "subtotal": float(line_subtotal),
                "image_url": prod.image_url if prod else None,
                "attributes": prod.attributes if prod else {}
            })

        # Effective coupon: passed parameter or cart's stored coupon
        effective_coupon = coupon_code or cart.coupon_code
        discount = Decimal("0.00")
        if effective_coupon:
            stmt_cpn = select(Coupon).where(func.upper(Coupon.code) == effective_coupon.strip().upper())
            res_cpn = await session.execute(stmt_cpn)
            coupon_obj = res_cpn.scalar_one_or_none()
            if coupon_obj and subtotal >= coupon_obj.min_cart_value:
                if coupon_obj.discount_type == "percent":
                    discount = (subtotal * coupon_obj.value) / Decimal("100.0")
                else:
                    discount = coupon_obj.value
                discount = min(discount, subtotal)
                # Persist on cart if not already set
                if cart.coupon_code != coupon_obj.code:
                    cart.coupon_code = coupon_obj.code
                    await session.commit()
            elif cart.coupon_code and subtotal < (coupon_obj.min_cart_value if coupon_obj else Decimal("0.0")):
                cart.coupon_code = None
                await session.commit()

        total = max(Decimal("0.00"), subtotal - discount)

        return {
            "cart_id": str(cart.id),
            "user_id": user_id,
            "status": cart.status,
            "items": items_data,
            "item_count": sum(it["quantity"] for it in items_data),
            "subtotal": float(subtotal),
            "discount": float(discount),
            "total": float(total),
            "coupon_code": cart.coupon_code
        }

    @staticmethod
    async def add_to_cart(session: AsyncSession, user_id: str, product_id: int, quantity: int = 1) -> Dict[str, Any]:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        # Validate product
        stmt = select(Product).where(Product.id == product_id, Product.is_active.is_(True))
        res = await session.execute(stmt)
        product = res.scalar_one_or_none()
        if not product:
            raise ValueError(f"Product with id {product_id} not found")

        cart = await CartService.get_or_create_active_cart(session, user_id)

        # Check existing line
        stmt_item = select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product_id)
        res_item = await session.execute(stmt_item)
        existing_item = res_item.scalar_one_or_none()

        new_total_qty = quantity
        if existing_item:
            new_total_qty += existing_item.quantity

        if product.stock_qty < new_total_qty:
            raise ValueError(f"Insufficient stock. Requested total {new_total_qty}, but only {product.stock_qty} available.")

        if existing_item:
            existing_item.quantity = new_total_qty
            existing_item.unit_price_snapshot = product.price
        else:
            new_item = CartItem(
                cart_id=cart.id,
                product_id=product_id,
                quantity=quantity,
                unit_price_snapshot=product.price
            )
            session.add(new_item)

        await session.commit()
        return await CartService.get_cart(session, user_id)

    @staticmethod
    async def update_cart_item(session: AsyncSession, user_id: str, product_id: int, quantity: int) -> Dict[str, Any]:
        cart = await CartService.get_or_create_active_cart(session, user_id)
        if quantity <= 0:
            return await CartService.remove_from_cart(session, user_id, product_id)

        stmt = select(Product).where(Product.id == product_id)
        res = await session.execute(stmt)
        product = res.scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {product_id} not found")

        if product.stock_qty < quantity:
            raise ValueError(f"Insufficient stock. Requested {quantity}, only {product.stock_qty} available.")

        stmt_item = select(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product_id)
        res_item = await session.execute(stmt_item)
        item = res_item.scalar_one_or_none()
        if not item:
            raise ValueError("Item not found in cart")

        item.quantity = quantity
        item.unit_price_snapshot = product.price
        await session.commit()
        return await CartService.get_cart(session, user_id)

    @staticmethod
    async def remove_from_cart(session: AsyncSession, user_id: str, product_id: int) -> Dict[str, Any]:
        cart = await CartService.get_or_create_active_cart(session, user_id)
        stmt = delete(CartItem).where(CartItem.cart_id == cart.id, CartItem.product_id == product_id)
        await session.execute(stmt)
        await session.commit()
        return await CartService.get_cart(session, user_id)

    @staticmethod
    async def clear_cart(session: AsyncSession, user_id: str, confirmed: bool = False) -> Dict[str, Any]:
        if not confirmed:
            return {
                "success": False,
                "needs_confirmation": True,
                "message": "Please confirm clearing your cart. Respond with 'yes' or confirmed=true."
            }

        cart = await CartService.get_or_create_active_cart(session, user_id)
        cart.coupon_code = None
        stmt = delete(CartItem).where(CartItem.cart_id == cart.id)
        await session.execute(stmt)
        await session.commit()
        return await CartService.get_cart(session, user_id)


class CheckoutService:
    @staticmethod
    async def validate_cart(session: AsyncSession, user_id: str) -> Dict[str, Any]:
        cart_data = await CartService.get_cart(session, user_id)
        problems = []
        if not cart_data["items"]:
            problems.append("Cart is currently empty")

        for item in cart_data["items"]:
            # Check stock
            stock_check = await CatalogService.check_stock(session, item["product_id"], item["quantity"])
            if not stock_check["available"]:
                problems.append(f"{item['name']}: {stock_check['message']}")
            if item.get("price_changed"):
                problems.append(
                    f"Price for {item['name']} changed from ₹{item['price_snapshot']:.2f} to ₹{item['unit_price']:.2f}"
                )

        return {
            "valid": len(problems) == 0,
            "problems": problems,
            "item_count": cart_data["item_count"],
            "subtotal": cart_data["subtotal"],
            "total": cart_data["total"]
        }

    @staticmethod
    async def apply_coupon(
        session: AsyncSession,
        user_id: str,
        code: str,
        subtotal: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        if not code:
            return {"valid": False, "discount_amount": 0.0, "message": "Coupon code cannot be empty"}

        stmt = select(Coupon).where(func.upper(Coupon.code) == code.strip().upper())
        res = await session.execute(stmt)
        coupon = res.scalar_one_or_none()

        if not coupon:
            return {"valid": False, "discount_amount": 0.0, "message": f"Coupon '{code}' is invalid"}

        now = datetime.utcnow()
        if coupon.valid_to and coupon.valid_to < now:
            return {"valid": False, "discount_amount": 0.0, "message": f"Coupon '{code}' has expired"}

        if subtotal is None:
            cart_info = await CartService.get_cart(session, user_id)
            subtotal = Decimal(str(cart_info["subtotal"]))

        if subtotal < coupon.min_cart_value:
            return {
                "valid": False,
                "discount_amount": 0.0,
                "message": f"Minimum cart value of ₹{float(coupon.min_cart_value):.2f} required for coupon '{coupon.code}'"
            }

        discount = Decimal("0.00")
        if coupon.discount_type == "percent":
            discount = (subtotal * coupon.value) / Decimal("100.0")
        else:
            discount = coupon.value

        discount = min(discount, subtotal)

        # Persist valid coupon on the active cart in the database
        cart = await CartService.get_or_create_active_cart(session, user_id)
        cart.coupon_code = coupon.code
        await session.commit()

        return {
            "valid": True,
            "code": coupon.code,
            "discount_type": coupon.discount_type,
            "discount_amount": float(discount),
            "message": f"Coupon applied: Saved ₹{float(discount):.2f}"
        }

    @staticmethod
    async def create_order(
        session: AsyncSession,
        user_id: str,
        address_id: Optional[int] = None,
        coupon_code: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        confirmed: bool = False
    ) -> Dict[str, Any]:
        if not confirmed:
            return {
                "success": False,
                "needs_confirmation": True,
                "message": "Order placement requires explicit customer confirmation. Please confirm your order."
            }

        # Check idempotency
        if idempotency_key:
            stmt_idem = select(Order).options(selectinload(Order.items)).where(Order.idempotency_key == idempotency_key)
            res_idem = await session.execute(stmt_idem)
            existing_order = res_idem.scalar_one_or_none()
            if existing_order:
                return {
                    "success": True,
                    "order_id": str(existing_order.id),
                    "subtotal": float(existing_order.subtotal),
                    "discount": float(existing_order.discount),
                    "total": float(existing_order.total),
                    "status": existing_order.status,
                    "message": "Order already processed (idempotency key match)"
                }

        # Load active cart
        stmt_cart = select(Cart).where(Cart.user_id == user_id, Cart.status == "active")
        res_cart = await session.execute(stmt_cart)
        cart = res_cart.scalar_one_or_none()
        if not cart:
            raise ValueError("No active cart found to checkout")

        stmt_items = select(CartItem).where(CartItem.cart_id == cart.id)
        res_items = await session.execute(stmt_items)
        cart_items = res_items.scalars().all()
        if not cart_items:
            raise ValueError("Your cart is empty. Add products before checkout.")

        # In one transaction: SELECT ... FOR UPDATE on products, check stock, lock rows
        product_ids = [ci.product_id for ci in cart_items]
        stmt_prods = (
            select(Product)
            .where(Product.id.in_(product_ids))
            .with_for_update()
        )
        res_prods = await session.execute(stmt_prods)
        products_map = {p.id: p for p in res_prods.scalars().all()}

        # Verify stock and compute subtotal
        subtotal = Decimal("0.00")
        for ci in cart_items:
            p = products_map.get(ci.product_id)
            if not p:
                raise ValueError(f"Product {ci.product_id} is no longer available")
            if p.stock_qty < ci.quantity:
                raise ValueError(f"Insufficient stock for '{p.name}'. Only {p.stock_qty} available.")
            subtotal += (p.price * ci.quantity)

        # Discount: check passed coupon or cart's persisted coupon
        effective_coupon = coupon_code or cart.coupon_code
        discount = Decimal("0.00")
        if effective_coupon:
            coupon_check = await CheckoutService.apply_coupon(session, user_id, effective_coupon, subtotal)
            if coupon_check.get("valid"):
                discount = Decimal(str(coupon_check.get("discount_amount", 0.0)))

        total = max(Decimal("0.00"), subtotal - discount)

        # Create Order
        new_order = Order(
            user_id=user_id,
            cart_id=cart.id,
            address_id=address_id,
            subtotal=subtotal,
            discount=discount,
            total=total,
            status="placed",
            idempotency_key=idempotency_key
        )
        session.add(new_order)
        await session.flush()  # populate order.id

        # Create OrderItems and deduct stock
        order_items_data = []
        for ci in cart_items:
            p = products_map[ci.product_id]
            order_item = OrderItem(
                order_id=new_order.id,
                product_id=p.id,
                quantity=ci.quantity,
                unit_price=p.price
            )
            session.add(order_item)
            p.stock_qty -= ci.quantity  # Deduct stock
            order_items_data.append({
                "product_id": p.id,
                "name": p.name,
                "quantity": ci.quantity,
                "unit_price": float(p.price)
            })

        # Mark cart converted
        cart.status = "converted"

        await session.commit()

        return {
            "success": True,
            "order_id": str(new_order.id),
            "status": "placed",
            "items": order_items_data,
            "subtotal": float(subtotal),
            "discount": float(discount),
            "total": float(total),
            "created_at": format_order_datetime(new_order.created_at or datetime.now(timezone.utc)),
            "message": f"Order #{str(new_order.id)[:8]} successfully placed! Total: ₹{float(total):.2f}"
        }


class OrderService:
    @staticmethod
    async def get_order_status(session: AsyncSession, user_id: str, order_id: str) -> Optional[Dict[str, Any]]:
        # Match by full ID or prefix (first 8 chars)
        stmt = (
            select(Order)
            .options(selectinload(Order.items).selectinload(OrderItem.product))
            .where(
                Order.user_id == user_id,
                or_(Order.id == order_id, Order.id.like(f"{order_id}%"))
            )
        )
        res = await session.execute(stmt)
        order = res.scalar_one_or_none()
        if not order:
            return None

        return {
            "order_id": str(order.id),
            "short_id": str(order.id)[:8],
            "status": order.status,
            "subtotal": float(order.subtotal),
            "discount": float(order.discount),
            "total": float(order.total),
            "created_at": format_order_datetime(order.created_at),
            "expected_delivery": "Within 3-5 business days",
            "timeline": [
                {"status": "Order Placed", "time": format_timeline_datetime(order.created_at)},
                {"status": "Payment Confirmed (Mock)", "time": format_timeline_datetime(order.created_at)},
                {"status": "Preparing for Dispatch", "time": "In progress"}
            ],
            "items": [
                {
                    "product_id": it.product_id,
                    "name": it.product.name if it.product else "Product",
                    "quantity": it.quantity,
                    "unit_price": float(it.unit_price)
                }
                for it in order.items
            ]
        }

    @staticmethod
    async def list_orders(session: AsyncSession, user_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        stmt = (
            select(Order)
            .options(selectinload(Order.items).selectinload(OrderItem.product))
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
            .limit(limit)
        )
        res = await session.execute(stmt)
        orders = res.scalars().all()
        return [
            {
                "order_id": str(o.id),
                "short_id": str(o.id)[:8],
                "status": o.status,
                "total": float(o.total),
                "item_count": sum(it.quantity for it in o.items),
                "created_at": format_order_datetime(o.created_at),
                "items": [
                    {"name": it.product.name if it.product else "Item", "quantity": it.quantity, "price": float(it.unit_price)}
                    for it in o.items
                ]
            }
            for o in orders
        ]


class SupportService:
    POLICIES = {
        "returns": (
            "We offer a 30-day hassle-free return policy on all eligible products. "
            "Items must be unused and in original packaging with tags attached. "
            "Once received, refunds are processed within 3-5 business days to your original payment method."
        ),
        "shipping": (
            "We provide standard and express shipping across all states and pin codes in India. "
            "Standard shipping is free on orders over ₹999 and typically arrives in 3-5 business days. "
            "Express 2-day delivery is available for ₹199. Real-time tracking details are provided as soon as your parcel ships."
        ),
        "payment": (
            "We accept all major Indian payment methods: UPI (Google Pay, PhonePe, Paytm, BHIM), Net Banking across 50+ banks, "
            "RuPay, Visa, MasterCard, and Cash on Delivery. All transactions are protected by 256-bit encryption. In MVP mode, payment verification is simulated."
        ),
        "cancellation": (
            "Orders can be cancelled free of charge before dispatch (usually within 2 hours of placement). "
            "To cancel, check your order status or ask our shopping concierge."
        )
    }

    FAQS = [
        {"q": "How can I track my order?", "a": "You can ask 'Where is my order?' in the chat or view the My Orders page."},
        {"q": "Do you offer free delivery in India?", "a": "Yes! All orders above ₹999 qualify for 100% free standard shipping across India."},
        {"q": "How do coupons work?", "a": "Enter a valid promo code (e.g., WELCOME10 for 10% off, SAVE500 for ₹500 off) in your cart or ask the shopping assistant to apply it."},
        {"q": "What payment methods are supported?", "a": "We support UPI, Net Banking, RuPay/Debit/Credit cards, and Net Banking."}
    ]

    @staticmethod
    def get_policy(topic: str) -> str:
        topic_lower = topic.strip().lower()
        for key, text in SupportService.POLICIES.items():
            if key in topic_lower or topic_lower in key:
                return text
        return (
            "Policy overview: 30-day free returns, free standard delivery across India over ₹999 (3-5 days), "
            "and secure UPI/card checkout. Ask about 'returns', 'shipping', or 'payment' for details."
        )

    @staticmethod
    def search_faq(query: str) -> List[Dict[str, str]]:
        q_clean = query.strip().lower()
        matches = []
        for faq in SupportService.FAQS:
            if q_clean in faq["q"].lower() or q_clean in faq["a"].lower():
                matches.append(faq)
        if not matches:
            matches = SupportService.FAQS[:2]
        return matches


class ChatHistoryService:
    @staticmethod
    async def get_or_create_session(session: AsyncSession, user_id: str, session_id: Optional[str] = None) -> ChatSession:
        if session_id:
            stmt = select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user_id)
            res = await session.execute(stmt)
            chat_sess = res.scalar_one_or_none()
            if chat_sess:
                return chat_sess

        new_sess = ChatSession(user_id=user_id, title="Shopping Chat")
        session.add(new_sess)
        await session.commit()
        await session.refresh(new_sess)
        return new_sess

    @staticmethod
    async def add_message(
        session: AsyncSession,
        session_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ChatMessage:
        msg = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            metadata_json=metadata or {}
        )
        session.add(msg)
        # Update last_active_at
        stmt = update(ChatSession).where(ChatSession.id == session_id).values(last_active_at=datetime.utcnow())
        await session.execute(stmt)
        await session.commit()
        await session.refresh(msg)
        return msg

    @staticmethod
    async def get_recent_messages(session: AsyncSession, session_id: str, limit: int = 10) -> List[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc())
            .limit(limit)
        )
        res = await session.execute(stmt)
        msgs = res.scalars().all()
        return list(reversed(msgs))

    @staticmethod
    async def list_sessions(session: AsyncSession, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        stmt = (
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.last_active_at.desc())
            .limit(limit)
        )
        res = await session.execute(stmt)
        sessions = res.scalars().all()
        return [
            {
                "id": str(s.id),
                "title": s.title,
                "started_at": s.started_at.strftime("%Y-%m-%d %H:%M"),
                "last_active_at": s.last_active_at.strftime("%Y-%m-%d %H:%M")
            }
            for s in sessions
        ]
