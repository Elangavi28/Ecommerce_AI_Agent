import streamlit as st
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from api_client import api

st.set_page_config(page_title="Cart & Checkout", page_icon="🛒", layout="wide")

if not st.session_state.get("token") or not st.session_state.get("user"):
    st.markdown("""
    <style>
        [data-testid="stSidebar"], 
        [data-testid="stSidebarCollapsedControl"], 
        section[data-testid="stSidebar"] {
            display: none !important;
        }
    </style>
    """, unsafe_allow_html=True)
    st.warning("🔒 Please sign in to view your cart and checkout.")
    if st.button("Go to Sign In", type="primary"):
        st.switch_page("💬_Chat.py")
    st.stop()

st.markdown("""
<style>
    .cart-img-box {
        width: 76px;
        height: 76px;
        border-radius: 8px;
        background-color: #ffffff;
        display: flex;
        align-items: center;
        justify-content: center;
        overflow: hidden;
        padding: 4px;
        box-shadow: inset 0 0 0 1px rgba(0,0,0,0.06);
    }
    .cart-img-box img {
        max-width: 100%;
        max-height: 100%;
        width: auto;
        height: auto;
        object-fit: contain;
        display: block;
        margin: auto;
    }
</style>
""", unsafe_allow_html=True)

st.title("🛒 Your Shopping Cart & Checkout")

token = st.session_state.get("token")

# Coupon state
if "applied_coupon" not in st.session_state:
    st.session_state.applied_coupon = None

cart = api.get_cart(coupon_code=st.session_state.applied_coupon, token=token)

if not cart.get("items"):
    st.info("Your shopping cart is empty.")
    st.markdown("[Browse Catalog](./Catalog) to add products!")
else:
    col_items, col_summary = st.columns([2, 1])

    with col_items:
        st.subheader("Cart Items")
        for item in cart["items"]:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([1, 2, 1, 1])
                with c1:
                    if item.get("image_url"):
                        st.markdown(
                            f'<div class="cart-img-box"><img src="{item["image_url"]}" alt="{item["name"]}"/></div>',
                            unsafe_allow_html=True
                        )
                with c2:
                    st.write(f"**{item['name']}**")
                    st.caption(f"SKU: {item.get('sku', '')}")
                    st.write(f"Unit Price: ₹{item['unit_price']:,.2f}")
                with c3:
                    new_qty = st.number_input(
                        "Qty",
                        min_value=1,
                        max_value=10,
                        value=item["quantity"],
                        key=f"qty_{item['product_id']}"
                    )
                    if new_qty != item["quantity"]:
                        api.update_cart_item(item["product_id"], new_qty, token=token)
                        st.rerun()
                with c4:
                    st.write(f"**₹{item['subtotal']:,.2f}**")
                    if st.button("Remove", key=f"rm_{item['product_id']}"):
                        api.remove_from_cart(item["product_id"], token=token)
                        st.rerun()

    with col_summary:
        with st.container(border=True):
            st.subheader("Order Summary")
            st.write(f"Subtotal: **₹{cart.get('subtotal', 0.0):,.2f}**")

            # Coupon input
            coupon_in = st.text_input("Promo / Coupon Code", value=st.session_state.applied_coupon or "", placeholder="e.g. WELCOME10, SAVE500")
            if st.button("Apply Promo", use_container_width=True):
                st.session_state.applied_coupon = coupon_in.strip().upper()
                st.rerun()

            discount_amt = cart.get("discount", 0.0)
            if discount_amt > 0:
                st.write(f"Coupon Discount: :green[-₹{discount_amt:,.2f}]")

            st.divider()
            total_amt = cart.get("total", 0.0)
            st.markdown(f"### Total: :green[₹{total_amt:,.2f}]")

            confirmed = st.checkbox("I confirm this order and authorize payment simulation", value=True)

            if st.button("Place Order Now", type="primary", use_container_width=True):
                if not confirmed:
                    st.warning("Please check the confirmation box.")
                else:
                    res = api.checkout(
                        coupon_code=st.session_state.applied_coupon,
                        confirmed=True,
                        token=token
                    )
                    if res.get("success"):
                        st.balloons()
                        st.success(f"🎉 Order #{res['order_id'][:8]} Placed Successfully!")
                        st.session_state.applied_coupon = None
                        st.info("You can view the order in the My Orders tab.")
                    else:
                        st.error(res.get("error", "Checkout failed"))
