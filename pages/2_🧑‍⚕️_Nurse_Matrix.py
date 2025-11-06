# --------------------------------------------------------------
# 2_🧑‍⚕️_Nurse_Matrix.py
# Obiettivo: profilo per singolo infermiere, selezione per COGNOME.
# - Recoding N/Pav/C/A/E -> 1..5 via utils.data_loader
# - Percentile per competenza (rispetto a tutti)
# - Vista tabellare + heatmap (verticale) del profilo
# Privacy: mostra un solo nominativo selezionato; niente esport dei nominativi.
# --------------------------------------------------------------

import os
import pandas as pd
import streamlit as st
import altair as alt
from utils.data_loader import prepare_dataframe

st.set_page_config(page_title="🧑‍⚕️ Nurse Matrix", page_icon="🧑‍⚕️", layout="wide")
st.title("🧑‍⚕️ Nurse Matrix — profilo competenze personale")

st.caption("Seleziona un cognome e visualizza la matrice delle competenze (livello 1–5) e il percentile per competenza.")

# -----------------------
# 1) Input dati (EXCEL)
# -----------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: variabile d'ambiente **EXCEL_PATH**.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src = f"EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore EXCEL_PATH: {e}")
        raw_df = None
        src = "Sorgente non disponibile"
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        src = "Upload locale"
    except Exception as e:
        st.error(f"Errore file upload: {e}")
        raw_df = None
        src = "Sorgente non disponibile"
else:
    raw_df = None
    src = "Nessuna sorgente selezionata"

st.caption(f"**Sorgente dati**: {src}")
if raw_df is None:
    st.stop()

# -----------------------
# 2) Pre-processing
# -----------------------
df_recoded, df_std = prepare_dataframe(raw_df)   # 1..5 e 0..100
ID_COLS = ["ID", "Nome", "Cognome", "Struttura"]
COMP_COLS = df_recoded.columns[4:]               # dalla 5ª colonna in poi

# -----------------------
# 3) Selettore per Cognome
# -----------------------
st.sidebar.markdown("### Filtro")
cognomi = sorted(df_recoded["Cognome"].dropna().astype(str).unique().tolist())
cognome_sel = st.sidebar.selectbox("Cognome", ["— scegli —"] + cognomi)

if cognome_sel == "— scegli —":
    st.info("Seleziona un cognome dalla sidebar per continuare.")
    st.stop()

# Lista candidati con quel cognome (possono esserci omonimi)
cand_df = df_recoded[df_recoded["Cognome"].astype(str) == cognome_sel].copy()
if cand_df.empty:
    st.warning("Nessun infermiere trovato per quel cognome.")
    st.stop()

# Se più persone con stesso cognome: scegli Nome + Struttura
if len(cand_df) > 1:
    opzioni = (
        cand_df
        .assign(Etichetta=lambda d: d["Cognome"] + ", " + d["Nome"] + " — " + d["Struttura"])
        [["ID", "Etichetta"]]
        .values.tolist()
    )
    label2id = {lab: _id for _id, lab in opzioni}
    scelta = st.sidebar.selectbox("Seleziona la persona", ["— scegli —"] + [o[1] for o in opzioni])
    if scelta == "— scegli —":
        st.stop()
    id_sel = label2id[scelta]
    row = df_recoded[df_recoded["ID"] == id_sel].iloc[0]
else:
    row = cand_df.iloc[0]

# -----------------------
# 4) Profilo selezionato
# -----------------------
nome_completo = f"{row['Cognome']}, {row['Nome']}"
struttura = row["Struttura"]
st.subheader(f"Profilo: {nome_completo}  ·  {struttura}")

# Valori 1..5 del selezionato
vals_15 = row[COMP_COLS].astype(float)

# Percentili globali (per ogni competenza)
# rank pct su TUTTI gli operatori, colonna per colonna
df_pct = df_recoded.copy()
for c in COMP_COLS:
    df_pct[c] = df_recoded[c].rank(pct=True, method="average") * 100.0

# percentili del selezionato
row_pct = df_pct[df_pct["ID"] == row["ID"]].iloc[0][COMP_COLS].astype(float)

# Tabella profilo (competenza, livello 1..5, percentile 0..100)
prof = pd.DataFrame({
    "Competenza": COMP_COLS,
    "Livello (1–5)": vals_15.values,
    "Percentile (0–100)": row_pct.values
}).sort_values("Percentile (0–100)", ascending=False).reset_index(drop=True)

c1, c2 = st.columns([1.2, 1])
with c1:
    st.markdown("#### Distribuzione per competenza (ordinata per percentile)")
    st.dataframe(
        prof.assign(**{"Percentile (0–100)": prof["Percentile (0–100)"].round(1)}),
        hide_index=True,
        use_container_width=True
    )
with c2:
    st.metric("Media livello (1–5)", f"{vals_15.mean():.2f}")
    st.metric("Media percentile", f"{row_pct.mean():.1f}")

# -----------------------
# 5) Heatmap profilo (verticale)
# -----------------------
st.markdown("#### Heatmap profilo (percentile per competenza)")
heat_df = prof.rename(columns={"Percentile (0–100)": "Percentile"})
heat_df["Competenza"] = heat_df["Competenza"].astype(str)

chart = (
    alt.Chart(heat_df)
    .mark_rect()
    .encode(
        y=alt.Y("Competenza:N", sort="-x", title=None),
        x=alt.X("Percentile:Q", bin=alt.Bin(maxbins=50), title="Percentile"),
        color=alt.Color("count():Q", title="Frequenza"),
        tooltip=[
            alt.Tooltip("Competenza:N"),
            alt.Tooltip("Percentile:Q", format=".1f")
        ]
    )
    .properties(height=500)
)
st.altair_chart(chart, use_container_width=True)

# Variante: barra orizzontale singola per ogni competenza (più “profilo”)
st.markdown("#### Profilo per competenza (barra orizzontale)")
bars = (
    alt.Chart(heat_df)
    .mark_bar()
    .encode(
        x=alt.X("Percentile:Q", title="Percentile (0–100)"),
        y=alt.Y("Competenza:N", sort="-x", title=None),
        color=alt.value("#348d45")
    )
    .properties(height=700)
)
st.altair_chart(bars, use_container_width=True)

st.caption("Il percentile è calcolato rispetto a tutti gli operatori per ciascuna competenza.")
