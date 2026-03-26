
import streamlit as st
from utils.style import inject_css

st.set_page_config(page_title="APPGrade", page_icon="", layout="wide")
inject_css()

st.title("Applicativo Competenze — DAPSS")
st.markdown(
    """
Questa versione distingue sempre tra:

- **Competenze Trasversali**: comuni e confrontabili tra strutture.
- **Competenze Specifiche**: attivate dinamicamente dalla mappatura **Struttura → Dimensioni**.

Nelle pagine analitiche trovi:
- Dashboard completa con blocchi separati Trasversali / Specifiche
- Scout Report individuale
- Nurse Clone con similarità su perimetri selezionabili
- Clustering configurabile
- Riepilogo reparto
- Simulatore nuovo reparto
"""
)

st.subheader("Funzioni")
c1, c2 = st.columns(2)
with c1:
    st.markdown("<div class='card'><h2>Dashboard Generale</h2><p>Vista completa di Trasversali e Specifiche per il campione filtrato.</p></div>", unsafe_allow_html=True)
with c2:
    st.markdown("<div class='card'><h2>Scout Report</h2><p>Profilo individuale con radar e dettaglio competenze pertinenti.</p></div>", unsafe_allow_html=True)
c3, c4 = st.columns(2)
with c3:
    st.markdown("<div class='card'><h2>Nurse Clone</h2><p>Trova i profili più simili scegliendo la base della similarità.</p></div>", unsafe_allow_html=True)
with c4:
    st.markdown("<div class='card'><h2>Clustering</h2><p>Segmenta il personale scegliendo dimensioni o competenze specifiche.</p></div>", unsafe_allow_html=True)
c5, c6 = st.columns(2)
with c5:
    st.markdown("<div class='card'><h2>Riepilogo Reparto</h2><p>Sintesi stampabile della struttura selezionata.</p></div>", unsafe_allow_html=True)
with c6:
    st.markdown("<div class='card'><h2>Simulatore</h2><p>Simula la costruzione di un nuovo reparto con heatmap verdi e loss percentuali.</p></div>", unsafe_allow_html=True)

st.markdown("---")
st.caption("Direzione Aziendale delle Professioni Sanitarie e Sociosanitarie • ASST Cremona")
