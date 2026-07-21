import streamlit as st

def require_password(app_title: str = "Accesso protetto"):
    # se già autenticato, non richiedere di nuovo
    if st.session_state.get("auth_ok", False):
        return

    st.title(app_title)

    if "APP_PASSWORD" not in st.secrets:
        st.error("APP_PASSWORD non configurata nei Secrets dell'app (Streamlit Cloud → App settings → Secrets).")
        st.stop()

    pwd = st.text_input("Password", type="password")
    if st.button("Entra"):
        if pwd == st.secrets["APP_PASSWORD"]:
            st.session_state["auth_ok"] = True
            st.rerun()
        else:
            st.error("Password errata")

    st.stop()
