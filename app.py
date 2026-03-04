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

# Card di navigazione (le pagine sono nella sidebar)
st.subheader("Funzioni")
c1, c2 = st.columns(2)
with c1:
    st.markdown("###Dashboard Generale (Struttura)\nLa pagina: `Dashboard_Generale` restituisce una visione d'insieme del personale comparto.")
with c2:
    st.markdown("###Scout Report\nLa pagina `Scout Report Profile` restituisce la pagina personale di ogni singolo infermiere.")
c3, c4 = st.columns(2)
with c3:
    st.markdown("###Nurse Clone\nLa pagina `Nurse Clone` restituisce il profilo più simile a partire da un soggetto target.")
with c4:
    st.markdown("###Clustering\nLa pagina `Clustering` restituisce la classificazione in base alle caratteristiche simili del personale.")
with c5:
    st.markdown("###Riepilogo Reparto\nLa pagina `Riepilogo Reparto` restituisce una visualizzazione del singolo reparto.")
with c6:
    st.markdown("###Simulatore\nLa pagina `Simulatore` assiste l'IFO DAPSS nella strutturazione di nuovi reparti allocando le risorse massimizzando l'acquisizione e minimizzando la perdita delle competenze.")

st.markdown("---")
st.caption("Direzione Aziendale delle Professioni Sanitarie e Sociosanitarie • ASST Cremona ")
