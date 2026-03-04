"""
HOMEPAGE — non carica dati. Solo navigazione.
"""
import streamlit as st
from utils.style import inject_css

# Config pagina (mostra sidebar multipage, layout ampio)
st.set_page_config(page_title="APPGrade", page_icon="", layout="wide")
inject_css()

# Header
st.title("Applicativo Competenze — DAPSS")
st.markdown("""
Questa app supporta la Direzione Aziendale delle Professioni Sanitarie e Sociosanitarie nel:
- Analizzare le competenze per i singoli **Reparti**,
- Consultare la **matrice personale** per singolo infermiere,
- Esplorare per **competenza** i livelli secondo P.Benner,
- Consultare un **cruscotto KPI**.
""")

st.subheader("Funzioni")

c1, c2 = st.columns(2)

with c1:
    st.markdown("""
    <div class="card">
    <h2>Dashboard Generale</h2>
    <p>Restituisce una visione d'insieme del personale del comparto e delle dimensioni DPS.</p>
    </div>
    """, unsafe_allow_html=True)

with c2:
    st.markdown("""
    <div class="card">
    <h2>Scout Report</h2>
    <p>Mostra il profilo individuale di ogni infermiere con il dettaglio delle competenze.</p>
    </div>
    """, unsafe_allow_html=True)

c3, c4 = st.columns(2)

with c3:
    st.markdown("""
    <div class="card">
    <h2>Nurse Clone</h2>
    <p>Individua il profilo professionale più simile partendo da un infermiere target.</p>
    </div>
    """, unsafe_allow_html=True)

with c4:
    st.markdown("""
    <div class="card">
    <h2>Clustering</h2>
    <p>Classifica il personale in gruppi omogenei utilizzando modelli GMM.</p>
    </div>
    """, unsafe_allow_html=True)

c5, c6 = st.columns(2)

with c5:
    st.markdown("""
    <div class="card">
    <h2>Riepilogo Reparto</h2>
    <p>Visualizza la distribuzione delle competenze all'interno di uno specifico reparto.</p>
    </div>
    """, unsafe_allow_html=True)

with c6:
    st.markdown("""
    <div class="card">
    <h2>Simulatore</h2>
    <p>Supporta la DAPSS nella progettazione di nuovi reparti ottimizzando la distribuzione delle competenze.</p>
    </div>
    """, unsafe_allow_html=True)

st.markdown("---")
st.caption("Direzione Aziendale delle Professioni Sanitarie e Sociosanitarie • ASST Cremona")
