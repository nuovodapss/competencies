# utils/auth.py
import streamlit as st

def require_password(title: str = "Accesso protetto"):
    st.title(title)

    # Se non c'è password nei secrets, blocchiamo con messaggio chiaro
    if "APP_PASSWORD" not in st.secrets:
        st.error("APP_PASSWORD non configurata nei Secrets dell'app (Community Cloud → App settings → Secrets).")
        st.stop()

    if st.session_state.get("auth_ok", False):
        # opzionale: logout
        if st.sidebar.button("Logout"):
            st.session_state["auth_ok"] = False
            st.rerun()
        return

    pwd = st.text_input("Password", type="password")
    if st.button("Entra"):
        if pwd == st.secrets["APP_PASSWORD"]:
            st.session_state["auth_ok"] = True
            st.rerun()
        else:
            st.error("Password errata")

    st.stop()
