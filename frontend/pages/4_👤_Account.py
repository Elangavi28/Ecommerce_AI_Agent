import streamlit as st
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from api_client import api

st.set_page_config(page_title="Account", page_icon="👤", layout="wide")

st.title("👤 Customer Account")

# If already logged in
if st.session_state.get("token") and st.session_state.get("user"):
    user = st.session_state.user
    with st.container(border=True):
        st.subheader("Your Profile")
        st.write(f"**Name:** {user.get('name', 'Customer')}")
        st.write(f"**Email:** {user.get('email', '')}")
        st.write(f"**User ID:** `{user.get('id', '')}`")
        st.write(f"**Status:** :green[Authenticated Active Session]")
        
        st.divider()
        if st.button("🚪 Sign Out", type="secondary"):
            st.session_state.token = None
            st.session_state.user = None
            st.session_state.messages = []
            st.session_state.session_id = None
            st.toast("Signed out successfully.")
            st.rerun()

else:
    # Not logged in - hide sidebar until signed in
    st.markdown("""
    <style>
        [data-testid="stSidebar"], 
        [data-testid="stSidebarCollapsedControl"], 
        section[data-testid="stSidebar"] {
            display: none !important;
        }
    </style>
    """, unsafe_allow_html=True)

    _, col_auth, _ = st.columns([1, 2, 1])
    with col_auth:
        with st.container(border=True):
            st.subheader("Sign In or Register")
            tab_login, tab_register = st.tabs(["🔐 Sign In", "📝 Create Account"])

            with tab_login:
                st.write("")
                login_email = st.text_input("Email", value="demo@example.com", key="page_login_email")
                login_pw = st.text_input("Password", type="password", value="password123", key="page_login_pw")

                if st.button("Sign In", type="primary", use_container_width=True, key="page_btn_signin"):
                    try:
                        res = api.login(login_email.strip(), login_pw)
                        st.session_state.token = res["access_token"]
                        st.session_state.user = res["user"]
                        st.success(f"Welcome back, {res['user']['name']}!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Login failed: {e}")

            with tab_register:
                st.write("")
                reg_name = st.text_input("Full Name", value="", key="page_reg_name")
                reg_email = st.text_input("Email Address", value="", key="page_reg_email")
                reg_pw = st.text_input("Password", type="password", value="", key="page_reg_pw", help="Must be at least 4 characters")

                if st.button("Register", type="primary", use_container_width=True, key="page_btn_reg"):
                    if not reg_name.strip() or not reg_email.strip() or not reg_pw:
                        st.warning("Please fill in all fields")
                    elif len(reg_pw) < 4:
                        st.warning("Password must be at least 4 characters long.")
                    else:
                        try:
                            res = api.register(reg_name.strip(), reg_email.strip().lower(), reg_pw)
                            st.session_state.token = res["access_token"]
                            st.session_state.user = res["user"]
                            st.success(f"Account created successfully for {res['user']['name']}!")
                            st.rerun()
                        except Exception as e:
                            st.error(f"Registration failed: {e}")
