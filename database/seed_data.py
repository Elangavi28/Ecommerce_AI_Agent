import asyncio
import os
import sys
from decimal import Decimal
import bcrypt
from sqlalchemy import delete, text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import AsyncSessionLocal
from database.models import Category, Product, Coupon, User, Address, Cart, CartItem, Order, OrderItem, ChatSession, ChatMessage


def hash_pw(pw: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pw.encode("utf-8"), salt).decode("utf-8")


DEMO_CATEGORIES = [
    {"id": 1, "name": "Footwear", "parent_id": None},
    {"id": 2, "name": "Clothing", "parent_id": None},
    {"id": 3, "name": "Electronics", "parent_id": None},
    {"id": 4, "name": "Accessories", "parent_id": None},
    {"id": 5, "name": "Home & Kitchen", "parent_id": None},
]

DEMO_PRODUCTS = [
    # Footwear
    {
        "id": 1,
        "sku": "SHOE-RUN-001",
        "name": "Nike Air Zoom Pegasus 40",
        "description": "High-performance responsive road running shoes with breathable engineered mesh and Zoom Air cushioning.",
        "category_id": 1,
        "price": Decimal("10999.00"),
        "stock_qty": 25,
        "attributes": {"brand": "Nike", "color": "White/Red/Black", "sizes": ["UK 8", "UK 9", "UK 10", "UK 11"], "type": "Running"},
        "image_url": "https://images.unsplash.com/photo-1600185365483-26d7a4cc7519?w=600",
        "rating": Decimal("4.8")
    },
    {
        "id": 2,
        "sku": "SHOE-RUN-002",
        "name": "Adidas Ultraboost Light",
        "description": "Epic energy return with Light BOOST midsole, Primeknit upper, and Continental rubber outsole.",
        "category_id": 1,
        "price": Decimal("14999.00"),
        "stock_qty": 18,
        "attributes": {"brand": "Adidas", "color": "Core Black", "sizes": ["UK 7", "UK 8", "UK 9", "UK 10"], "type": "Running"},
        "image_url": "https://images.unsplash.com/photo-1587563871167-1ee9c731aefb?w=600",
        "rating": Decimal("4.7")
    },
    {
        "id": 3,
        "sku": "SHOE-CAS-003",
        "name": "Puma Classic Suede Sneaker",
        "description": "Timeless low-top streetwear sneakers with rich suede upper and comfortable synthetic lining.",
        "category_id": 1,
        "price": Decimal("5499.00"),
        "stock_qty": 40,
        "attributes": {"brand": "Puma", "color": "Navy Blue", "sizes": ["UK 8", "UK 9", "UK 10"], "type": "Casual"},
        "image_url": "https://images.unsplash.com/photo-1595950653106-6c9ebd614d3a?w=600",
        "rating": Decimal("4.5")
    },
    # Clothing
    {
        "id": 4,
        "sku": "CLOTH-TEE-001",
        "name": "Organic Cotton Crewneck T-Shirt",
        "description": "100% certified organic combed ring-spun cotton tee. Ultra-soft, breathable, and pre-shrunk.",
        "category_id": 2,
        "price": Decimal("999.00"),
        "stock_qty": 80,
        "attributes": {"brand": "EcoWear", "color": "Black", "size": "M", "material": "Organic Cotton"},
        "image_url": "https://images.unsplash.com/photo-1618354691373-d851c5c3a990?w=600",
        "rating": Decimal("4.6")
    },
    {
        "id": 5,
        "sku": "CLOTH-TEE-002",
        "name": "Classic White Minimalist T-Shirt",
        "description": "Premium heavyweight cotton essential tee with ribbed collar and tailored fit.",
        "category_id": 2,
        "price": Decimal("799.00"),
        "stock_qty": 65,
        "attributes": {"brand": "Basics Co", "color": "White", "size": "L", "material": "Cotton"},
        "image_url": "https://images.unsplash.com/photo-1583743814966-8936f5b7be1a?w=600",
        "rating": Decimal("4.5")
    },
    {
        "id": 6,
        "sku": "CLOTH-HD-003",
        "name": "Heavyweight Fleece Pullover Hoodie",
        "description": "Cozy 400 GSM brushed fleece hoodie with double-layer hood, kangaroo pocket, and ribbed cuffs.",
        "category_id": 2,
        "price": Decimal("2499.00"),
        "stock_qty": 35,
        "attributes": {"brand": "UrbanLayer", "color": "Heather Grey", "sizes": ["S", "M", "L", "XL"], "material": "Cotton/Poly"},
        "image_url": "https://images.unsplash.com/photo-1556905055-8f358a7a47b2?w=600",
        "rating": Decimal("4.9")
    },
    {
        "id": 7,
        "sku": "CLOTH-JNS-004",
        "name": "Slim Straight Stretch Denim Jeans",
        "description": "Classic 5-pocket denim jeans featuring comfortable 2% elastane flex for all-day freedom.",
        "category_id": 2,
        "price": Decimal("3299.00"),
        "stock_qty": 30,
        "attributes": {"brand": "DenimCraft", "color": "Dark Indigo", "waist": ["30", "32", "34"], "fit": "Slim Straight"},
        "image_url": "https://images.unsplash.com/photo-1541099649105-f69ad21f3246?w=600",
        "rating": Decimal("4.6")
    },
    # Electronics
    {
        "id": 8,
        "sku": "ELEC-HP-001",
        "name": "Sony WH-1000XM5 Wireless Headphones",
        "description": "Industry-leading active noise canceling wireless headphones with crystal-clear hands-free calling and 30-hour battery.",
        "category_id": 3,
        "price": Decimal("29990.00"),
        "stock_qty": 15,
        "attributes": {"brand": "Sony", "color": "Silver", "connectivity": "Bluetooth 5.2", "anc": True},
        "image_url": "https://images.unsplash.com/photo-1546435770-a3e426bf472b?w=600",
        "rating": Decimal("4.9")
    },
    {
        "id": 9,
        "sku": "ELEC-SW-002",
        "name": "Apple Watch Series 9 GPS 45mm",
        "description": "Smartwatch with S9 SiP chip, double tap gesture, always-on Retina display, and advanced health sensors.",
        "category_id": 3,
        "price": Decimal("41900.00"),
        "stock_qty": 12,
        "attributes": {"brand": "Apple", "color": "Midnight", "display": "45mm", "connectivity": "GPS"},
        "image_url": "https://images.unsplash.com/photo-1546868871-7041f2a55e12?w=600",
        "rating": Decimal("4.8")
    },
    {
        "id": 10,
        "sku": "ELEC-SPK-003",
        "name": "JBL Flip 6 Portable Bluetooth Speaker",
        "description": "Powerful 2-way speaker system with IP67 waterproof and dustproof protection and 12 hours playtime.",
        "category_id": 3,
        "price": Decimal("9999.00"),
        "stock_qty": 28,
        "attributes": {"brand": "JBL", "color": "Squad Camo", "battery": "12h", "waterproof": "IP67"},
        "image_url": "https://images.unsplash.com/photo-1545454675-3531b543be5d?w=600",
        "rating": Decimal("4.7")
    },
    {
        "id": 11,
        "sku": "ELEC-KBD-004",
        "name": "Logitech MX Mechanical Wireless Keyboard",
        "description": "Low profile mechanical tactile switches with smart illumination and multi-device Bluetooth connectivity.",
        "category_id": 3,
        "price": Decimal("13995.00"),
        "stock_qty": 20,
        "attributes": {"brand": "Logitech", "switch": "Tactile Quiet", "layout": "Full Size"},
        "image_url": "https://images.unsplash.com/photo-1587829741301-dc798b83add3?w=600",
        "rating": Decimal("4.7")
    },
    # Accessories
    {
        "id": 12,
        "sku": "ACC-BP-001",
        "name": "Bellroy Transit Work Backpack 20L",
        "description": "Water-resistant recycled fabric backpack with dedicated 15-inch laptop pocket and quick-access sunglass pouch.",
        "category_id": 4,
        "price": Decimal("8499.00"),
        "stock_qty": 22,
        "attributes": {"brand": "Bellroy", "color": "Midnight Black", "capacity": "20L", "material": "Recycled Poly"},
        "image_url": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=600",
        "rating": Decimal("4.8")
    },
    {
        "id": 13,
        "sku": "ACC-SUN-002",
        "name": "Ray-Ban Classic Wayfarer Polarized",
        "description": "Iconic sunglasses featuring polished black acetate frames and crystal green polarized UV protection lenses.",
        "category_id": 4,
        "price": Decimal("9890.00"),
        "stock_qty": 14,
        "attributes": {"brand": "Ray-Ban", "frame": "Polished Black", "lens": "Green Classic G-15 Polarized"},
        "image_url": "https://images.unsplash.com/photo-1572635196237-14b3f281503f?w=600",
        "rating": Decimal("4.7")
    },
    {
        "id": 14,
        "sku": "ACC-WLT-003",
        "name": "Slim RFID Leather Bifold Wallet",
        "description": "Full-grain vegetable-tanned leather wallet with RFID blocking layer and capacity for 8 cards plus cash.",
        "category_id": 4,
        "price": Decimal("1499.00"),
        "stock_qty": 50,
        "attributes": {"brand": "Heritage Leather", "color": "Cognac Brown", "rfid": True},
        "image_url": "https://images.unsplash.com/photo-1627123424574-724758594e93?w=600",
        "rating": Decimal("4.6")
    },
    # Home & Kitchen
    {
        "id": 15,
        "sku": "HOME-MUG-001",
        "name": "Ember Temperature Control Smart Mug 2",
        "description": "Keep your coffee or tea at the exact drinking temperature for 80 minutes on a charge or all day on the charging coaster.",
        "category_id": 5,
        "price": Decimal("12499.00"),
        "stock_qty": 16,
        "attributes": {"brand": "Ember", "color": "Matte White", "capacity": "14 oz", "app_controlled": True},
        "image_url": "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?w=600",
        "rating": Decimal("4.6")
    },
    {
        "id": 16,
        "sku": "HOME-BTL-002",
        "name": "Hydro Flask 32 oz Wide Mouth Bottle",
        "description": "TempShield double-wall vacuum insulation keeps drinks cold up to 24 hours and hot up to 12 hours.",
        "category_id": 5,
        "price": Decimal("3499.00"),
        "stock_qty": 60,
        "attributes": {"brand": "Hydro Flask", "color": "Pacific Blue", "capacity": "32 oz", "bpa_free": True},
        "image_url": "https://images.unsplash.com/photo-1602143407151-7111542de6e8?w=600",
        "rating": Decimal("4.9")
    }
]

DEMO_COUPONS = [
    {
        "code": "WELCOME10",
        "discount_type": "percent",
        "value": Decimal("10.00"),
        "min_cart_value": Decimal("999.00"),
        "usage_limit": 500
    },
    {
        "code": "SAVE500",
        "discount_type": "flat",
        "value": Decimal("500.00"),
        "min_cart_value": Decimal("2999.00"),
        "usage_limit": 200
    },
    {
        "code": "FREESHIP",
        "discount_type": "flat",
        "value": Decimal("199.00"),
        "min_cart_value": Decimal("799.00"),
        "usage_limit": 1000
    }
]


async def seed_database():
    print("Reseeding database with fixed IDs and studio product images...")
    async with AsyncSessionLocal() as session:
        # Clear existing tables in dependency order
        await session.execute(delete(OrderItem))
        await session.execute(delete(Order))
        await session.execute(delete(CartItem))
        await session.execute(delete(Cart))
        await session.execute(delete(Product))
        await session.execute(delete(Coupon))
        await session.execute(delete(Category))
        await session.commit()

        # Seed categories with explicit IDs
        for cat_data in DEMO_CATEGORIES:
            cat = Category(id=cat_data["id"], name=cat_data["name"], parent_id=cat_data["parent_id"])
            session.add(cat)
        await session.commit()

        # Seed products with explicit fixed IDs
        for prod_data in DEMO_PRODUCTS:
            prod = Product(**prod_data)
            session.add(prod)
        await session.commit()

        # Reset Postgres sequences so future auto-inserts start safely after seeded IDs
        await session.execute(text("SELECT setval('products_id_seq', 16, true)"))
        await session.execute(text("SELECT setval('categories_id_seq', 5, true)"))
        await session.commit()

        # Seed coupons
        for cpn_data in DEMO_COUPONS:
            cpn = Coupon(**cpn_data)
            session.add(cpn)
        await session.commit()

        # Ensure demo user exists
        demo_user = await session.get(User, "demo-user-12345")
        if not demo_user:
            demo_user = User(
                id="demo-user-12345",
                name="Alex Customer",
                email="demo@example.com",
                password_hash=hash_pw("password123")
            )
            session.add(demo_user)
            await session.flush()

            demo_address = Address(
                user_id=demo_user.id,
                line1="100 Feet Road, Indiranagar",
                city="Bengaluru",
                state="Karnataka",
                pincode="560038",
                is_default=True
            )
            session.add(demo_address)
            await session.commit()

        print("Successfully reseeded database with matching product photos and fixed IDs 1-16!")


if __name__ == "__main__":
    asyncio.run(seed_database())
