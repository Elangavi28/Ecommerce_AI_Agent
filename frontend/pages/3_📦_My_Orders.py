import streamlit as st
import os
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Kolkata")

def format_display_time(ts_val) -> str:
    if not ts_val:
        return ""
    ts_str = str(ts_val).strip()
    # If already formatted with 'IST' or 'AM'/'PM'
    if "IST" in ts_str or "AM" in ts_str or "PM" in ts_str:
        return ts_str
    try:
        # Parse ISO or standard SQL string
        clean_str = ts_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_dt = dt.astimezone(LOCAL_TZ)
        return local_dt.strftime("%d %b %Y, %I:%M %p IST")
    except Exception:
        return ts_str

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from api_client import api

st.set_page_config(page_title="My Orders", page_icon="📦", layout="wide")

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
    st.warning("🔒 Please sign in to view your orders.")
    if st.button("Go to Sign In", type="primary"):
        st.switch_page("💬_Chat.py")
    st.stop()

st.title("📦 My Orders")
st.caption("Track order history and shipping timeline · All times displayed in Indian Standard Time (IST)")

token = st.session_state.get("token")
orders = api.get_orders(token=token)

if not orders:
    st.info("You have no past orders yet. Make a purchase through the chat or catalog!")
else:
    for o in orders:
        placed_time = format_display_time(o.get('created_at'))
        with st.expander(f"Order #{o['short_id']} — ₹{o['total']:,.2f} ({o['status'].upper()})", expanded=True):
            col1, col2, col3 = st.columns([2, 1, 1])
            with col1:
                st.markdown(f"🗓️ **Placed on:** `{placed_time}`")
                st.write(f"**Status:** `{o['status']}`")
                st.write("**Items:**")
                for it in o.get("items", []):
                    st.write(f"• {it['name']} x{it['quantity']} — ₹{it['price']:,.2f}")
            with col2:
                st.metric("Total Paid", f"₹{o['total']:,.2f}")
            with col3:
                st.success("Delivery: 3-5 Business Days (Across India)")
