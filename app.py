"""
HOMEPAGE — non carica dati. Solo navigazione.
"""
import streamlit as st
from utils.auth import require_password
require_password("Competencies — Steward")



# Config pagina (mostra sidebar multipage, layout ampio)
st.set_page_config(page_title="APPGrade", page_icon="🩺", layout="wide")

# Header
st.title("🩺 APPGrade — Nursing Competencies")
st.markdown("""
Benvenuto. Questa app supporta la Direzione delle Professioni Sanitarie nel:
- analizzare le competenze per **Struttura**,
- consultare la **matrice personale** per singolo infermiere,
- esplorare per **competenza** i livelli N/Pav/C/A/E,
- consultare un **cruscotto KPI**.
""")
st.info("I dati reali **non** sono nel repository; vengono caricati in locale o da una sorgente sicura.")

# Card di navigazione (le pagine sono nella sidebar)
st.subheader("Aree")
c1, c2 = st.columns(2)
with c1:
    st.markdown("### 🏥 Dashboard generale (Struttura)\nVedi: `1_🏥_Dashboard_Generale` nella sidebar.")
with c2:
    st.markdown("### 🧑‍⚕️ Nurse Matrix\nVedi: `2_🧑‍⚕️_Nurse_Matrix` nella sidebar.")
c3, c4 = st.columns(2)
with c3:
    st.markdown("### 📌 Competenza View\nVedi: `3_📌_Competenza_View` nella sidebar.")
with c4:
    st.markdown("### 📈 KPI Cruscotto\nVedi: `4_📈_KPI_Cruscotto` nella sidebar.")

st.markdown("---")
st.caption("Sviluppo locale • Streamlit multipage • GDPR by design")
