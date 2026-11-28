# 🛍️ E-Commerce AI Shopping Concierge

An enterprise-grade, conversational shopping assistant built with **CrewAI**, **FastMCP**, **Groq**, **FastAPI**, **PostgreSQL**, and **Streamlit**. 

This system pairs multi-agent autonomous reasoning with strict, deterministic business logic—ensuring pricing, inventory deductions, coupon validations, and checkout transactions are mathematically accurate and safe from LLM hallucinations.

![AI Shopping Concierge Interface](assets/ui_screenshot.png)

---

## 📑 Table of Contents
- [Project Overview](#-project-overview)
- [System Architecture](#-system-architecture)
- [Tech Stack & Technologies Used](#-tech-stack--technologies-used)
- [Multi-Agent Hierarchy (CrewAI)](#-multi-agent-hierarchy-crewai)
- [Deterministic FastMCP Tool Layer](#-deterministic-fastmcp-tool-layer)
- [Database Schema (11 Relational Tables)](#-database-schema-11-relational-tables)
- [Key Features & Core Engineering Highlights](#-key-features--core-engineering-highlights)
- [Project Structure](#-project-structure)
- [Getting Started & Installation](#-getting-started--installation)
- [Running the Application](#-running-the-application)
- [Running Integration Tests](#-running-integration-tests)
- [Example Conversation Flows](#-example-conversation-flows)

---

## 🌟 Project Overview

Traditional e-commerce chatbots often hallucinate prices, fail at multi-turn cart updates, or suffer from laggy inference. This project solves those challenges by implementing a **layered, agentic architecture**:
- **CrewAI Multi-Agent Team**: Breaks complex user intents into specialized roles (Product Discovery, Recommendations, Cart Ops, Checkout, Policy Support).
- **FastMCP Protocol**: Isolates the LLM from the database. Agents query tools that execute validated Python business logic and atomic PostgreSQL transactions.
- **Ultra-Fast LLM Inference**: Powered by **Groq** using `openai/gpt-oss-120b` and `gpt-oss-20b` models for near-instant multi-agent tool execution and conversational responses.
- **Full Dual-Mode Experience**: Customers can either chat with the AI assistant or browse the responsive multi-page catalog, manage their cart, and inspect orders directly via the Streamlit UI.

---

## 🏗️ System Architecture

The project strictly follows a layered architectural boundary:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       STREAMLIT FRONTEND (Port 8501)                        │
│   💬 Chat Assistant  │  🛍️ Catalog Grid  │  🛒 Cart & Checkout  │  📦 Orders  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTP REST + Bearer JWT
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        FASTAPI BACKEND (Port 8000)                          │
│   • Auth (JWT / Bcrypt)    • Session Management   • Direct Catalog/Cart APIs │
│   • Background Worker Isolation                   • Context Scoping          │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Worker Thread
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CREWAI MULTI-AGENT CREW                             │
│                      Powered by Groq OSS LLM Models                         │
│                                                                             │
│   [ Shopping Concierge Manager ]  (Router & Task Delegator)                │
│     ├── 🔍 Product Search Specialist                                        │
│     ├── 💡 Recommendation Specialist                                        │
│     ├── 🛒 Cart Management Specialist                                       │
│     ├── 💳 Checkout & Orders Specialist                                     │
│     └── 💬 Customer Support Specialist                                      │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Deterministic Tool Protocol
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           FASTMCP SERVER (Port 8100)                        │
│   • Input Validation  • Inventory Checks  • Discount Math  • Stock Locking  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ Async SQLAlchemy 2.0 (asyncpg)
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      POSTGRESQL 18 DATABASE (Port 5432)                     │
│         11 Relational Tables with Foreign Keys & Row-Level Locking          │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 💻 Tech Stack & Technologies Used

| Layer | Technology | Purpose |
|---|---|---|
| **Multi-Agent Orchestration** | **CrewAI** | Hierarchical multi-agent crew with dynamic tool selection and intent routing. |
| **Tool Execution Layer** | **FastMCP** | Model Context Protocol implementation providing type-safe, deterministic tools. |
| **LLM Inference Engine** | **Groq** | Blazing-fast inference utilizing `openai/gpt-oss-120b` & `gpt-oss-20b`. |
| **API Backend Gateway** | **FastAPI + Uvicorn** | Asynchronous HTTP endpoints, JWT auth, and context-isolated session routing. |
| **Database & ORM** | **PostgreSQL 18** + **SQLAlchemy 2.0 Async** | Relational data persistence using `asyncpg` with `NullPool` for multi-loop safety. |
| **Frontend UI** | **Streamlit** | Multi-page interactive application with live chat, product cards, and dark theme. |
| **Security & Auth** | **Passlib (Bcrypt)** + **PyJWT** | Secure password hashing, credential validation, and JWT bearer tokens. |
| **Testing** | **Pytest** + **HTTPX** | Comprehensive end-to-end integration and API test suite. |

---

## 🤖 Multi-Agent Hierarchy (CrewAI)

Rather than relying on a single monolithic prompt, tasks are divided among specialized agents:

1. **Shopping Concierge Manager** (Lead Router):
   - Welcomes customers, understands shopping intentions, coordinates sub-tasks, and delivers friendly, cohesive responses.
2. **Product Search Specialist**:
   - Executes semantic catalog queries, filters by category, price ranges, and stock availability.
3. **Product Recommendation Specialist**:
   - Recommends cross-sell items, curated pairings (e.g. socks with running shoes), and top-rated options.
4. **Cart Management Specialist**:
   - Manages live cart state: item additions, quantity modifications, item removal, and full cart clearances.
5. **Checkout & Orders Specialist**:
   - Enforces explicit customer order confirmation, validates promo coupons, executes stock-locking checkout transactions, and tracks order status.
6. **Customer Support Specialist**:
   - Instantly answers store policy questions regarding shipping timelines, 30-day return policies, cancellations, and payment methods.

---

## 🛠️ Deterministic FastMCP Tool Layer

To eliminate hallucinations in numerical and financial operations, **agents never write raw SQL or compute totals directly**. They call exposed FastMCP tools:

| MCP Tool | Purpose | Business Rule Enforced |
|---|---|---|
| `search_products` | Search store catalog with filters | Case-insensitive keyword matching, category filtering, stock status. |
| `get_product_details` | Detailed product specifications | Validates active status and inventory availability. |
| `list_categories` | Retrieve hierarchical categories | Parent-child category exploration. |
| `get_cart` | Inspect current user cart | Recalculates subtotal, discounts, and itemized lines. |
| `add_to_cart` | Add quantity of product to cart | Validates stock before addition; updates line snapshots. |
| `update_cart_quantity` | Adjust quantity of existing item | Enforces stock limits and rejects negative quantities. |
| `remove_from_cart` | Remove single product line | Safe deletion without affecting remaining cart items. |
| `clear_cart` | Empty all items from active cart | Requires `confirmed=True` confirmation gate. |
| `apply_coupon` | Validate & apply promo discount | Checks validity date, minimum spend, and persists code to cart. |
| `create_order` | Atomic checkout & order creation | `SELECT ... FOR UPDATE` row locks, stock deduction, and order snapshot. |
| `get_order_status` | Retrieve order status & timeline | Locates order by full or 8-char short ID; formats localized IST timestamp. |
| `list_orders` | List customer order history | Returns recent orders with totals and item breakdowns. |
| `get_policy` | Retrieve official store policies | Deterministic return, shipping, and payment policy answers. |

---

## 🗄️ Database Schema (11 Relational Tables)

All monetary values are strictly stored as `NUMERIC(10, 2)` (mapped to Python `Decimal`), eliminating floating-point rounding errors.

1. **`users`**: Customer accounts (`id`, `name`, `email`, `hashed_password`, `created_at`).
2. **`addresses`**: Saved delivery locations (`user_id`, `street`, `city`, `state`, `postal_code`, `country`, `is_default`).
3. **`categories`**: Product taxonomy supporting nesting (`id`, `name`, `slug`, `parent_id`).
4. **`products`**: Inventory catalog (`id`, `name`, `sku`, `category_id`, `price`, `stock_qty`, `rating`, `image_url`, `is_active`).
5. **`carts`**: Active/converted shopping carts (`id`, `user_id`, `status`, `coupon_code`, `created_at`).
6. **`cart_items`**: Cart lines with price snapshots (`cart_id`, `product_id`, `quantity`, `unit_price_snapshot`).
7. **`coupons`**: Discount definitions (`code`, `discount_type`, `discount_value`, `min_spend`, `valid_until`).
8. **`orders`**: Completed transactions (`id`, `user_id`, `subtotal`, `discount`, `total`, `status`, `idempotency_key`, `created_at`).
9. **`order_items`**: Permanent historical record of purchased items and prices at purchase time.
10. **`chat_sessions`**: Multi-turn conversation sessions per customer.
11. **`chat_messages`**: Full audit trail of customer prompts, agent replies, and structured data payloads.

---

## ⚡ Key Features & Core Engineering Highlights

### 1. Atomic Concurrency & Stock Locking
When an order is placed, the checkout engine initiates a database transaction with `SELECT ... FOR UPDATE` row-level locks on all items in the cart. This guarantees that concurrent orders cannot oversell limited inventory.

### 2. Coupon Validation & Cart Persistence
Coupons (e.g., `WELCOME10` for 10% off, `SAVE500` for ₹500 flat discount) are validated against minimum spend limits and saved directly to the user's active cart in PostgreSQL. Subsequent calls to checkout or recalculation automatically inherit the coupon.

### 3. Localized Order Timestamps (IST)
All database timestamps are stored uniformly in UTC and automatically localized to **Indian Standard Time (IST, UTC+05:30)** for presentation in the UI, order tracking expanders, and conversational messages (e.g., `28 Nov 2026, 03:06 PM IST`).

### 4. Zero-Flicker Native Streamlit Navigation
The entrypoint utilizes native emoji-prefixed naming (`💬_Chat.py`), providing clean sidebar navigation (`💬 Chat`, `🛍️ Catalog`, `🛒 Cart & Checkout`, `📦 My Orders`, `👤 Account`) without hacky CSS DOM mutations.

### 5. Multi-Layer Authentication Gatekeeper
Unauthenticated users are greeted with a sign-in / registration screen. The navigation sidebar and chat history remain hidden until valid JWT credentials are authenticated.

---

## 📁 Project Structure

```
Agent_Ecommerce/
├── agents/                     # CrewAI Multi-Agent Team
│   ├── __init__.py
│   ├── crew.py                 # Agent definitions, LiteLLM patch & ReAct sanitizer
│   └── tools.py                # CrewAI tool adapters invoking FastMCP
├── backend/                    # FastAPI REST Gateway
│   ├── __init__.py
│   ├── auth.py                 # Bcrypt password hashing & JWT token handling
│   └── main.py                 # REST routes, chat orchestration, sessions
├── database/                   # Database Layer & Services
│   ├── __init__.py
│   ├── connection.py           # Async SQLAlchemy engine with NullPool
│   ├── init_db.py              # DDL schema initialization script
│   ├── models.py               # 11 SQLAlchemy ORM models
│   ├── schemas.py              # Pydantic v2 validation models
│   ├── seed_data.py            # Initial catalog & demo user seeding
│   └── services.py             # Business logic layer (Catalog, Cart, Checkout, Orders)
├── frontend/                   # Streamlit Multi-Page Web App
│   ├── 💬_Chat.py              # Main conversational concierge interface
│   ├── api_client.py           # HTTP client communicating with FastAPI
│   └── pages/
│       ├── 1_🛍️_Catalog.py     # Filterable product grid with instant 'Add to Cart'
│       ├── 2_🛒_Cart_&_Checkout.py # Cart drawer, coupon input, checkout button
│       ├── 3_📦_My_Orders.py   # Historical orders with localized IST timestamps
│       └── 4_👤_Account.py     # User profile and session management
├── mcp_server/                 # FastMCP Tool Protocol Server
│   ├── __init__.py
│   └── server.py               # Deterministic FastMCP tools implementation
├── assets/                     # Documentation Images & Screenshots
│   └── ui_screenshot.png
├── tests/                      # Integration Test Suite
│   └── test_pipeline.py        # End-to-end integration tests (Auth, Cart, AI Chat)
├── .env.example                # Template for environment configuration
├── .gitignore                  # Git ignore rules for venv, secrets, and caches
├── requirements.txt            # Python dependencies
├── run_all.py                  # Single command startup launcher (FastAPI + Streamlit)
└── README.md                   # Full system documentation
```

---

## 🚀 Getting Started & Installation

### 1. Prerequisites
- **Python 3.12+**
- **PostgreSQL 18** installed and running on `localhost:5432` with a database named `ecommerce`.
- **Groq API Key** (obtainable from [Groq Console](https://console.groq.com)).

### 2. Clone the Repository
```bash
git clone https://github.com/Elangavi28/Ecommerce_AI_Agent.git
cd Ecommerce_AI_Agent
```

### 3. Setup Virtual Environment
```bash
# Windows
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 4. Install Dependencies
```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables
Copy the template file to `.env`:
```bash
cp .env.example .env
```
Edit `.env` and fill in your credentials:
```ini
GROQ_API_KEY=gsk_your_groq_api_key_here
API_KEY=gsk_your_groq_api_key_here
DATABASE_URL=postgresql+asyncpg://postgres:your_password@localhost:5432/ecommerce
DATABASE_URL_SYNC=postgresql://postgres:your_password@localhost:5432/ecommerce
JWT_SECRET=your_super_secret_jwt_key
```

### 6. Initialize & Seed Database
Run the initialization scripts to create tables and populate initial inventory, categories, and test coupons:
```bash
python database/init_db.py
python database/seed_data.py
```
*Seeded Demo Account:*
- **Email:** `demo@example.com`
- **Password:** `password123`

---

## 🖥️ Running the Application

Launch both the **FastAPI Backend** and the **Streamlit Frontend** with a single command:

```bash
python run_all.py
```

Once started:
- 🌐 **Streamlit Frontend UI**: [http://localhost:8501](http://localhost:8501)
- 📚 **FastAPI Interactive Docs (Swagger)**: [http://localhost:8000/docs](http://localhost:8000/docs)

*(Press `Ctrl+C` in the terminal to gracefully shut down both servers.)*

---

## 🧪 Running Integration Tests

Run the comprehensive end-to-end integration test suite verifying health, catalog, authentication, cart workflows, and multi-agent AI execution:

```bash
pytest tests/test_pipeline.py -v
```

---

## 💬 Example Conversation Flows

Try these prompts in the chat assistant to test multi-agent collaboration:

### 1. Natural Language Product Search
> *"Show me all branded running shoes"*  
> *"Do you have any wireless noise cancelling headphones under ₹15,000?"*

### 2. Cart Operations
> *"Add 1 pair of Nike Air Zoom Pegasus 40 to my cart"*  
> *"What items do I have in my cart right now?"*  
> *"Increase the quantity of Nike shoes to 2"*

### 3. Promo Discounts & Checkout
> *"Apply promo code WELCOME10"*  
> *(Agent validates minimum spend and confirms 10% discount applied)*  
> *"I want to checkout now. Please confirm my order."*

### 4. Order Tracking
> *"Where is my recent order?"*  
> *(Agent retrieves order status, shipping timeline, and localized IST placement time)*

### 5. Customer Policy Support
> *"What is your return policy?"*  
> *"How long does delivery take across India?"*

---

## 📜 License
This project is open-source and available under the [MIT License](LICENSE).
