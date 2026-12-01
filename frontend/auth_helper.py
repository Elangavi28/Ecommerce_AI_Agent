import json
from urllib.parse import unquote
import streamlit as st
from api_client import api

AUTH_COOKIE_NAME = "ecom_token"
SESSION_COOKIE_NAME = "ecom_session_id"


def _init_defaults():
    defaults = {
        "token": None,
        "user": None,
        "session_id": None,
        "messages": [],
        "cart_refresh": 0,
        "_logged_out": False,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def restore_session() -> bool:
    """Restore authenticated user across browser refreshes using browser cookie + /auth/me."""
    _init_defaults()

    if st.session_state.get("token") and st.session_state.get("user"):
        return True

    if st.session_state.get("_logged_out"):
        return False

    try:
        cookies = st.context.cookies
        cookie_token = cookies.get(AUTH_COOKIE_NAME)
        cookie_sess = cookies.get(SESSION_COOKIE_NAME)
    except Exception:
        cookie_token = None
        cookie_sess = None

    if cookie_token:
        cookie_token = unquote(cookie_token)
        user_data = api.get_me(cookie_token)
        if user_data:
            st.session_state.token = cookie_token
            st.session_state.user = user_data
            st.session_state._logged_out = False
            if cookie_sess and not st.session_state.get("session_id"):
                cookie_sess = unquote(cookie_sess)
                st.session_state.session_id = cookie_sess
                try:
                    hist = api.get_session_messages(cookie_sess, token=cookie_token)
                    if hist and not st.session_state.get("messages"):
                        st.session_state.messages = [
                            {"role": m["role"], "content": m["content"], "data_type": "none", "data": None}
                            for m in hist
                        ]
                except Exception:
                    pass
            return True

    return False


def hide_sidebar_css():
    """Immediately hide sidebar and collapsed toggle button on unauthenticated screens."""
    st.markdown("""
    <style>
        [data-testid="stSidebar"],
        [data-testid="stSidebarCollapsedControl"],
        [data-testid="collapsedControl"],
        section[data-testid="stSidebar"],
        aside[data-testid="stSidebar"] {
            display: none !important;
            visibility: hidden !important;
            width: 0 !important;
            min-width: 0 !important;
        }
        iframe[height="0"],
        iframe[title="session_sync"],
        div:has(> iframe[title="session_sync"]) {
            display: none !important;
        }
    </style>
    """, unsafe_allow_html=True)


def sync_auth_cookie():
    """Persist or clear the JWT auth cookie in the browser so F5 refresh preserves login."""
    token = st.session_state.get("token")
    sess_id = st.session_state.get("session_id") or ""
    if token and not st.session_state.get("_logged_out"):
        t_js = json.dumps(token)
        s_js = json.dumps(sess_id)
        js = f"""
        <script>
        (function() {{
            try {{
                var doc = window.parent ? window.parent.document : document;
                doc.cookie = "{AUTH_COOKIE_NAME}=" + encodeURIComponent({t_js}) + "; path=/; max-age=86400; SameSite=Lax";
                if ({s_js}) {{
                    doc.cookie = "{SESSION_COOKIE_NAME}=" + encodeURIComponent({s_js}) + "; path=/; max-age=86400; SameSite=Lax";
                }} else {{
                    doc.cookie = "{SESSION_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax";
                }}
            }} catch(e) {{}}
        }})();
        </script>
        """
    else:
        js = f"""
        <script>
        (function() {{
            try {{
                var doc = window.parent ? window.parent.document : document;
                doc.cookie = "{AUTH_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax";
                doc.cookie = "{SESSION_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax";
            }} catch(e) {{}}
        }})();
        </script>
        """
    st.iframe(js, width=1, height=1, alt="session_sync")
    st.markdown(
        "<style>iframe[title='session_sync'], div:has(> iframe[title='session_sync']) { display: none !important; }</style>",
        unsafe_allow_html=True,
    )


def set_authenticated_user(auth_response: dict):
    """Store token & user on login/registration."""
    st.session_state.token = auth_response["access_token"]
    st.session_state.user = auth_response["user"]
    st.session_state._logged_out = False


def logout_user():
    """Clear session state and expire auth cookie."""
    st.session_state.token = None
    st.session_state.user = None
    st.session_state.messages = []
    st.session_state.session_id = None
    st.session_state._logged_out = True
