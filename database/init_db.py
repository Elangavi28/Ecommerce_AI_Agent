import asyncio
import os
import sys

# Ensure workspace root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import async_engine, Base
from database.models import (
    User, Address, Category, Product, Cart, CartItem,
    Coupon, Order, OrderItem, ChatSession, ChatMessage
)


async def init_models():
    print("Connecting to PostgreSQL and creating tables...")
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("All 11 tables successfully created!")


if __name__ == "__main__":
    asyncio.run(init_models())
