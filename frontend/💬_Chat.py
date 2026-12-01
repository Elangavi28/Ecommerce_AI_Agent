import streamlit as st
import os
import sys

# Ensure frontend can import api_client & auth_helper
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
from api_client import api
from auth_helper import (
    restore_session,
    hide_sidebar_css,
    sync_auth_cookie,
    set_authenticated_user,
    logout_user,
)

is_auth = restore_session()

st.set_page_config(
    page_title="AI Shopping Concierge",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded" if is_auth else "collapsed"
)

# Shared CSS styling
st.markdown("""
<style>
    .product-card {
        background-color: #ffffff;
        border: 1px solid #e0e0e0;
        border-radius: 10px;
        padding: 15px;
        margin-bottom: 15px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.05);
        color: #212121;
    }
    .badge-price {
        background-color: #2e7d32;
        color: white;
        padding: 4px 8px;
        border-radius: 4px;
        font-weight: bold;
    }
    .chat-product-img-box {
        width: 100%;
        height: 140px;
        background-color: #ffffff;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        overflow: hidden;
        padding: 6px;
        margin-bottom: 8px;
        box-shadow: inset 0 0 0 1px rgba(0, 0, 0, 0.05);
    }
    .chat-product-img-box img {
        max-width: 100%;
        max-height: 100%;
        width: auto;
        height: auto;
        object-fit: contain;
        display: block;
        margin: auto;
    }
    .chat-product-title {
        font-weight: 600;
        font-size: 0.95rem;
        height: 2.6rem;
        overflow: hidden;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        margin-bottom: 4px;
        color: #f1f5f9;
    }
    .auth-card-header {
        text-align: center;
        margin-bottom: 24px;
    }
    .auth-card-header h2 {
        font-weight: 700;
        margin-bottom: 6px;
    }
    .auth-card-header p {
        color: #94a3b8;
        font-size: 0.95rem;
    }
</style>
""", unsafe_allow_html=True)


def render_login_page():
    """Render Login & Create Account gatekeeper inside one container so chat replaces it immediately."""
    with st.container():
        hide_sidebar_css()
        st.write("")
        st.write("")
        _, col_auth, _ = st.columns([1, 1.8, 1])

        with col_auth:
            with st.container(border=True):
                st.markdown("""
                <div class="auth-card-header">
                    <h2>🛍️ Welcome to E-Commerce AI</h2>
                    <p>Sign in or create an account to access your personal shopping assistant, live cart, and verified inventory.</p>
                </div>
                """, unsafe_allow_html=True)

                tab_login, tab_register = st.tabs(["🔐 Sign In", "📝 Create Account"])

                # ---------------- TAB 1: SIGN IN ----------------
                with tab_login:
                    st.write("")
                    login_email = st.text_input("Email Address", value="demo@example.com", key="auth_login_email")
                    login_password = st.text_input("Password", type="password", value="password123", key="auth_login_pw")
                    st.write("")

                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        if st.button("Sign In", type="primary", use_container_width=True, key="btn_signin"):
                            if not login_email or not login_password:
                                st.warning("Please enter your email and password.")
                            else:
                                try:
                                    res = api.login(login_email.strip(), login_password)
                                    set_authenticated_user(res)
                                    st.toast(f"✅ Welcome back, {res['user']['name']}!", icon="👋")
                                    st.rerun()
                                except Exception as e:
                                    err_msg = str(e)
                                    if "401" in err_msg:
                                        st.error("Invalid email or password. Please check your credentials.")
                                    else:
                                        st.error(f"Sign in failed: {err_msg}")

                    with col_btn2:
                        if st.button("⚡ One-Click Demo", use_container_width=True, help="Instantly signs in with verified demo account"):
                            try:
                                res = api.login("demo@example.com", "password123")
                                set_authenticated_user(res)
                                st.toast(f"✅ Welcome back, {res['user']['name']}!", icon="👋")
                                st.rerun()
                            except Exception as e:
                                st.error(f"Demo sign in error: {e}")

                # ---------------- TAB 2: CREATE ACCOUNT ----------------
                with tab_register:
                    st.write("")
                    reg_name = st.text_input("Full Name", placeholder="e.g. Rahul Sharma", key="auth_reg_name")
                    reg_email = st.text_input("Email Address", placeholder="name@example.com", key="auth_reg_email")
                    reg_password = st.text_input("Password", type="password", placeholder="At least 4 characters", key="auth_reg_pw")
                    st.write("")

                    if st.button("Create Account & Sign In", type="primary", use_container_width=True, key="btn_register"):
                        if not reg_name.strip() or not reg_email.strip() or not reg_password:
                            st.warning("Please fill out all fields.")
                        elif len(reg_password) < 4:
                            st.warning("Password must be at least 4 characters long.")
                        else:
                            try:
                                res = api.register(reg_name.strip(), reg_email.strip().lower(), reg_password)
                                set_authenticated_user(res)
                                st.toast(f"🎉 Account created successfully, {res['user']['name']}!", icon="🚀")
                                st.rerun()
                            except Exception as e:
                                err_msg = str(e)
                                if "already exists" in err_msg.lower() or "400" in err_msg:
                                    st.error("An account with this email already exists. Try signing in.")
                                else:
                                    st.error(f"Registration failed: {err_msg}")


def render_chat_page():
    """Render authenticated AI Shopping Concierge Chat + Sidebar Cart."""
    # Render Main Chat Header FIRST so main area clears/switches immediately on sign-in
    st.title("🤖 AI Shopping Concierge")
    st.caption(f"Hello, {st.session_state.user.get('name', 'Shopper')}! Powered by CrewAI agents and FastMCP tools on Groq")

    # Suggested prompt chips
    chips = [
        "👟 Show me running shoes",
        "🎧 Trending wireless headphones",
        "🛒 What is in my cart?",
        "🎟️ Apply coupon WELCOME10",
        "📦 Where is my order?",
        "🔄 What is your return policy?"
    ]

    chip_cols = st.columns(len(chips))
    prompt_to_send = None
    for i, chip in enumerate(chips):
        if chip_cols[i].button(chip, key=f"chip_{i}", use_container_width=True):
            prompt_to_send = chip.split(" ", 1)[1]  # Strip emoji

    # Render chat history
    for m_idx, msg in enumerate(st.session_state.messages):
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

            # Structured widgets rendering
            if msg.get("data_type") == "products" and msg.get("data"):
                products = msg["data"]
                cols = st.columns(min(len(products), 3))
                for idx, p in enumerate(products[:6]):
                    with cols[idx % 3]:
                        with st.container(border=True):
                            img_url = p.get("image_url") or "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=600"
                            st.markdown(f'<div class="chat-product-img-box"><img src="{img_url}" alt="{p["name"]}"/></div>', unsafe_allow_html=True)
                            st.markdown(f'<div class="chat-product-title" title="{p["name"]}">{p["name"]}</div>', unsafe_allow_html=True)
                            st.markdown(f'**₹{p["price"]:,.2f}** · ⭐ {p.get("rating", 4.5)}')
                            if st.button("Add to Cart", key=f"btn_m{m_idx}_p{p['id']}_{idx}", use_container_width=True):
                                res = api.add_to_cart(p["id"], quantity=1, token=st.session_state.token)
                                if res.get("success") or res.get("cart_id") or "items" in res:
                                    st.toast(f"✅ Added {p['name']} to cart!", icon="🛒")
                                    st.rerun()
                                else:
                                    err_msg = res.get("error") or res.get("detail") or "Error adding item"
                                    st.error(err_msg)

            elif msg.get("data_type") == "cart" and msg.get("data"):
                c_data = msg["data"]
                if c_data.get("items"):
                    st.table([
                        {"Product": it["name"], "Qty": it["quantity"], "Unit Price": f"₹{it['unit_price']:,.2f}", "Total": f"₹{it['subtotal']:,.2f}"}
                        for it in c_data["items"]
                    ])
                    st.write(f"**Subtotal:** ₹{c_data.get('subtotal', 0.0):,.2f} | **Total:** :green[**₹{c_data.get('total', 0.0):,.2f}**]")

            elif msg.get("data_type") == "order" and msg.get("data"):
                o_data = msg["data"]
                if isinstance(o_data, dict):
                    st.success(f"🎉 **Order Placed:** #{o_data.get('order_id', '')[:8]}")
                    st.write(f"**Total:** ₹{o_data.get('total', 0.0):,.2f} | **Status:** `{o_data.get('status', 'placed')}`")
                    if o_data.get("created_at"):
                        st.write(f"🗓️ **Placed on:** `{o_data.get('created_at')}`")
                elif isinstance(o_data, list):
                    for ord_item in o_data[:3]:
                        st.write(f"• Order **#{ord_item['short_id']}** - Total: ₹{ord_item['total']:,.2f} (`{ord_item['status']}`) on `{ord_item['created_at']}`")

    # Sidebar: Live Cart Overview & Account (rendered after main header so main switches cleanly)
    with st.sidebar:
        st.title("🛒 Shopping Cart")
        cart = api.get_cart(token=st.session_state.token)

        if cart.get("items"):
            st.write(f"**Items in Cart:** {cart.get('item_count', len(cart['items']))}")
            for item in cart["items"]:
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.write(f"**{item['name']}** (x{item['quantity']})")
                with col2:
                    st.write(f"₹{item['subtotal']:,.2f}")
                with col3:
                    if st.button("✕", key=f"del_{item['product_id']}", help="Remove from cart"):
                        api.remove_from_cart(item["product_id"], token=st.session_state.token)
                        st.rerun()

            st.divider()
            st.write(f"Subtotal: **₹{cart.get('subtotal', 0.0):,.2f}**")
            if cart.get("discount", 0) > 0:
                st.write(f"Discount: :green[-₹{cart.get('discount', 0.0):,.2f}]")
            st.write(f"### Total: :green[₹{cart.get('total', 0.0):,.2f}]")

            col_a, col_b = st.columns(2)
            with col_a:
                if st.button("Clear Cart", use_container_width=True):
                    api.clear_cart(confirmed=True, token=st.session_state.token)
                    st.rerun()
            with col_b:
                if st.button("Checkout ➔", type="primary", use_container_width=True):
                    res = api.checkout(confirmed=True, token=st.session_state.token)
                    if res.get("success"):
                        st.success(f"Order #{res['order_id'][:8]} Placed!")
                        st.rerun()
                    else:
                        st.error(res.get("error", "Checkout error"))
        else:
            st.info("Your cart is currently empty.")

        st.divider()
        st.subheader("👤 Account")
        user_name = st.session_state.user.get("name", "User") if st.session_state.user else "User"
        user_email = st.session_state.user.get("email", "") if st.session_state.user else ""
        st.write(f"Logged in as: **{user_name}**")
        st.caption(user_email)

        col_s1, col_s2 = st.columns(2)
        with col_s1:
            if st.button("New Chat", use_container_width=True):
                st.session_state.messages = []
                st.session_state.session_id = None
                st.rerun()
        with col_s2:
            if st.button("Log Out", use_container_width=True):
                logout_user()
                st.rerun()

    # User chat input
    user_input = st.chat_input("Ask about products, orders, cart, or discounts...")
    active_prompt = prompt_to_send or user_input

    if active_prompt:
        st.session_state.messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user"):
            st.markdown(active_prompt)

        with st.chat_message("assistant"):
            with st.spinner("AI Shopping Specialist is thinking..."):
                try:
                    res = api.send_chat(
                        message=active_prompt,
                        session_id=st.session_state.session_id,
                        token=st.session_state.token
                    )
                    st.session_state.session_id = res.get("session_id")

                    assistant_msg = {
                        "role": "assistant",
                        "content": res.get("reply", ""),
                        "data_type": res.get("data_type", "none"),
                        "data": res.get("data")
                    }
                    st.session_state.messages.append(assistant_msg)
                    st.rerun()
                except Exception as e:
                    st.error(f"Agent communication error: {e}")


# =============================================================
# Dynamic Navigation Router (no sidebar rendered when logged out)
# =============================================================
sync_auth_cookie()

if not is_auth:
    pg = st.navigation(
        [st.Page(render_login_page, title="Sign In", icon="🔐", default=True)],
        position="hidden",
    )
    pg.run()
else:
    pg = st.navigation(
        [
            st.Page(render_chat_page, title="Chat", icon="💬", default=True),
            st.Page("views/1_🛍️_Catalog.py", title="Catalog", icon="🛍️"),
            st.Page("views/2_🛒_Cart_&_Checkout.py", title="Cart & Checkout", icon="🛒"),
            st.Page("views/3_📦_My_Orders.py", title="My Orders", icon="📦"),
            st.Page("views/4_👤_Account.py", title="Account", icon="👤"),
        ],
        position="sidebar",
    )
    pg.run()
