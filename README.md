# E-commerce AI Shopping Assistant 🛍️🤖

An agentic conversational shopping assistant built with **CrewAI**, **FastMCP**, **Groq**, **FastAPI**, **PostgreSQL**, and **Streamlit**, strictly following the end-to-end implementation architecture plan.

![AI Shopping Concierge Interface](assets/ui_screenshot.png)

---

## 🏗️ Architecture Overview

The system strictly adheres to the layered architecture:
```
[ Streamlit UI ] (Port 8501: Chat, Product Cards, Cart Drawer, Order Timeline)
      │
      ▼  HTTP / JWT
[ FastAPI Backend ] (Port 8000: Gateway, Sessions, Direct Cart/Catalog APIs)
      │
      ▼  Worker Thread / In-Process FastMCP Tools
[ CrewAI Multi-Agent Team ] (Groq openai/gpt-oss-120b & 20b models)
   ├── Shopping Manager (Intent Router & Concierge)
   ├── Product Search Specialist
   ├── Recommendation Specialist
   ├── Cart Specialist
   ├── Checkout & Orders Specialist
   └── Customer Support Specialist
      │
      ▼  Deterministic Tool Protocol
[ FastMCP Server / Tools ] (Port 8100: Input validation, stock checks, pricing)
      │
      ▼  Atomic SQL Transactions (FOR UPDATE locking, Row Isolation)
[ PostgreSQL Database ] (Port 5432: 11 Persistent Tables)
```

### Key Design Principles Enforced:
1. **Agents Never Touch the Database Directly**: All data reads/writes go exclusively through **FastMCP** tools so business rules (stock deductions, coupon calculations, pricing snapshots) are strictly deterministic and cannot be hallucinated.
2. **User Scoping & Isolation**: User IDs are injected server-side by FastAPI via token authentication and context variables (`current_user_id_ctx`), eliminating cross-user data leakage and prompt injection vectors.
3. **Money Integrity**: Always stored and calculated using SQL `NUMERIC(10,2)` and Python `Decimal`, never float.
4. **Idempotency & Concurrency**: Checkout operations lock inventory rows (`SELECT ... FOR UPDATE`), check stock, snapshot prices, record order items, deduct stock, and convert the cart atomically.
5. **Direct API Acceleration**: UI actions (e.g., clicking "Add to Cart", browsing catalog categories) take direct FastAPI endpoints sharing the same service layer without consuming LLM tokens.

---

## 🗄️ Database Schema (11 Tables)

- `users`: Customer accounts and password hashes (bcrypt).
- `addresses`: Shipping destinations with default flags.
- `categories`: Self-referencing hierarchical category tree.
- `products`: SKU, attributes (JSON), price (NUMERIC), stock, rating, and image URLs.
- `carts`: Persistent user carts surviving logout and restarts.
- `cart_items`: Unique `(cart_id, product_id)` with unit price snapshots.
- `coupons`: Promotional codes (`WELCOME10`, `SAVE20`, `FREESHIP`).
- `orders`: Order totals, status, idempotency keys.
- `order_items`: Permanent snapshot of cart lines at purchase time.
- `chat_sessions`: Persistent multi-turn conversations.
- `chat_messages`: Memory and audit trail with token and agent metadata.

---

## 🚀 Quickstart Guide

### 1. Prerequisites
- **Python 3.12+**
- **PostgreSQL 18** running locally on port 5432 with database `ecommerce`
- **Groq API Key** (configured in `.env`)

### 2. Environment Setup
The virtual environment and dependencies are pre-configured:
```powershell
# Activate virtual environment
.\.venv\Scripts\Activate.ps1
```

### 3. Initialize & Seed Database
```powershell
python database/init_db.py
python database/seed_data.py
```
*Seeded with 5 categories, 16 catalog items, 3 promo coupons, and a demo customer account:*
- **Email:** `demo@example.com`
- **Password:** `password123`

### 4. Run Both Backend and Frontend
Launch both services with a single command:
```powershell
python run_all.py
```
- **Streamlit Frontend:** [http://localhost:8501](http://localhost:8501)
- **FastAPI Backend & Docs:** [http://localhost:8000/docs](http://localhost:8000/docs)

### 5. Running Tests
```powershell
python tests/test_pipeline.py
```

---

## 💡 Example Prompt Flows to Try in the UI

1. **Search & Browse:**
   - *"Show me responsive running shoes"*
   - *"Do you have any wireless headphones?"*
2. **Cart Management:**
   - *"Add 1 pair of Nike Air Zoom Pegasus to my cart"*
   - *"What's in my cart right now?"*
3. **Discounts & Checkout:**
   - *"Apply coupon WELCOME10"*
   - *"I want to checkout and confirm my order"*
4. **Order Tracking:**
   - *"Where is my order?"*
5. **Support & Policy:**
   - *"What is your return policy?"*
   - *"How much is shipping?"*
