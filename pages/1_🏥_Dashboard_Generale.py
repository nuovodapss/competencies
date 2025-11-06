# --------------------------------------------------------------
# 1) DESCRIZIONE (per sviluppatori)
# --------------------------------------------------------------
# Pagina: Dashboard Generale per Reparto (Struttura)
# Obiettivo: mostrare la distribuzione "percentile per competenza"
#            aggregata a livello di Struttura.
# Scelta metodologica (concordata):
#   (2) Percentile calcolato per ogni competenza (colonna),
#       poi media per Struttura (reparto).
#
# NOTE PRIVACY:
# - In questa pagina NON mostriamo nominativi/ID.
# - L'Excel viene caricato da EXCEL_PATH (env) oppure via file_uploader (solo locale).
# - Il recoding/standardizzazione è centralizzato in utils.data_loader.
#
# Dipendenze grafiche: Altair (già incluso in Streamlit)
# --------------------------------------------------------------

import os
import pandas as pd
import streamlit as st
import altair as alt

# Modulo dati centralizzato (recode 1..5, standard 0..100)
from utils.data_loader import prepare_dataframe

# --------------------------------------------------------------
# 2) HEADER / LAYOUT
# --------------------------------------------------------------
st.set_page_config(page_title="🏥 Dashboard generale", page_icon="🏥", layout="wide")
st.title("🏥 Dashboard generale — Distribuzione per Struttura")

st.caption("Percentile per singola competenza → media per Struttura. "
           "Questa pagina è aggregata: **nessun nominativo** viene mostrato.")

# --------------------------------------------------------------
# 3) INPUT DATI
#    a) Proviamo a leggere da variabile d'ambiente EXCEL_PATH (sicuro, non commit)
#    b) Se non impostata, consentiamo upload locale (sviluppo)
# --------------------------------------------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()

with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- Preferito: imposta la variabile d'ambiente `EXCEL_PATH` con il path dell'Excel sul tuo Mac.\n"
        "- In alternativa, usa il **file uploader** qui sotto (solo sviluppo locale)."
    )
    uploaded = st.file_uploader("Carica Excel locale", type=["xlsx"])

# logica scelta sorgente
if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        source_msg = f"Caricato da EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore nel leggere EXCEL_PATH: {e}")
        raw_df = None
        source_msg = "Sorgente non disponibile"
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        source_msg = "Caricato da file uploader (sviluppo locale)"
    except Exception as e:
        st.error(f"Errore nel leggere il file uploadato: {e}")
        raw_df = None
        source_msg = "Sorgente non disponibile"
else:
    raw_df = None
    source_msg = "Nessuna sorgente selezionata"

st.caption(f"**Sorgente dati**: {source_msg}")

if raw_df is None:
    st.info("Carica il file Excel o imposta EXCEL_PATH per proseguire.")
    st.stop()

# --------------------------------------------------------------
# 4) PRE-PROCESSING
#    - Recode (N,Pav,C,A,E → 1..5)
#    - Standardizzazione 0–100
# --------------------------------------------------------------
df_recoded, df_std = prepare_dataframe(raw_df)

# --------------------------------------------------------------
# 5) CALCOLO PERCENTILE PER COMPETENZA
#    Definizione: per OGNI colonna di competenza (dalla 5a in poi),
#    calcoliamo il rank percentile (0..100) rispetto a TUTTI gli infermieri.
#    Poi, per Struttura, facciamo la media su:
#        - tutte le competenze
#        - tutti gli infermieri della Struttura
#    Output: un DataFrame con indice Struttura e colonna 'Percentile_Medio'.
# --------------------------------------------------------------
ID_COLS = ["ID", "Nome", "Cognome", "Struttura"]
comp_cols = df_recoded.columns[4:]  # dalla quinta colonna in poi: competenze

# 5.a) Costruisco una copia solo con colonne necessarie
df_num = df_recoded[ID_COLS + list(comp_cols)].copy()

# 5.b) Percentile per colonna competenza (metodo 'average' per legami)
df_pct = df_num.copy()
for col in comp_cols:
    # rank pct True → 0..1; *100 per 0..100
    df_pct[col] = df_num[col].rank(pct=True, method="average") * 100.0

# 5.c) Media per Struttura:
#     - media su tutte le competenze (colonne)
#     - poi media tra gli infermieri della stessa Struttura
df_pct["PercentileMedioPersonale"] = df_pct[comp_cols].mean(axis=1)  # media colonne per infermiere
agg = (
    df_pct.groupby("Struttura", as_index=False)["PercentileMedioPersonale"]
    .mean()
    .rename(columns={"PercentileMedioPersonale": "Percentile_Medio_Struttura"})
)

# Ordino per ranking (discendente)
agg = agg.sort_values("Percentile_Medio_Struttura", ascending=False).reset_index(drop=True)

# --------------------------------------------------------------
# 6) KPI DI TESTA + FILTRI
# --------------------------------------------------------------
n_strutture = agg["Struttura"].nunique()
st.metric("Strutture (reparti) analizzate", n_strutture)

with st.sidebar:
    st.markdown("### Filtri")
    # filtro opzionale: cerca una o più Strutture
    scelte = st.multiselect("Seleziona Strutture (opzionale)", agg["Struttura"].tolist())
    if scelte:
        agg_view = agg[agg["Struttura"].isin(scelte)].copy()
    else:
        agg_view = agg.copy()

# --------------------------------------------------------------
# 7) VISUALIZZAZIONI
#    7.a) Bar chart (fino a ~25 strutture va bene)
#    7.b) Tabella ordinata (ranking)
# --------------------------------------------------------------

st.subheader("Ranking percentili medi per Struttura")

# palette Lombardia (verde) – usiamo un colore unico coerente
palette_green = "#348d45"  # tra quelli che hai indicato

chart = (
    alt.Chart(agg_view)
    .mark_bar()
    .encode(
        x=alt.X("Percentile_Medio_Struttura:Q", title="Percentile medio (0–100)"),
        y=alt.Y("Struttura:N", sort="-x", title="Struttura"),
        tooltip=[
            alt.Tooltip("Struttura:N", title="Struttura"),
            alt.Tooltip("Percentile_Medio_Struttura:Q", title="Percentile medio", format=".1f")
        ],
        color=alt.value(palette_green)
    )
    .properties(height=500)
)

st.altair_chart(chart, use_container_width=True)

st.caption("Il percentile è calcolato per ogni competenza e poi mediato per Struttura e per persona.")

# Tabella ordinata
st.subheader("Tabella dettagli (ordinata)")
st.dataframe(
    agg_view.assign(**{"Percentile_Medio_Struttura": agg_view["Percentile_Medio_Struttura"].round(1)}),
    hide_index=True,
    use_container_width=True
)

# --------------------------------------------------------------
# 8) (OPZIONALE) ESPORTO LA VISTA RANKING (SOLO LOCALE)
# --------------------------------------------------------------
with st.expander("Esporta vista (CSV, solo locale)"):
    csv = agg_view.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Scarica ranking per Struttura (.csv)",
        data=csv,
        file_name="ranking_strutture_percentile.csv",
        mime="text/csv",
    )
