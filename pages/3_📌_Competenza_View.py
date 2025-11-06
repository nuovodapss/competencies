# --------------------------------------------------------------
# 3_📌_Competenza_Livelli.py
# "Per competenza → chi è a livello N / Pav / C / A / E"
# - Filtro Struttura (opzionale)
# - Scelta competenza (label accorciato nel menu, tooltip completo)
# - Scelta livello nominale (N / Pav / C / A / E)
# - Output: nominativi ordinati per score 0–100 decrescente
# - Grafico barre con bordo nero, scala rosso→verde
# --------------------------------------------------------------

import os
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe

st.set_page_config(page_title="📌 Competenza → Livelli", page_icon="📌", layout="wide")
st.title("📌 Per competenza → livelli N / Pav / C / A / E")

# ---------- Sorgente dati ----------
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: variabile d’ambiente `EXCEL_PATH`.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src_msg = f"EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore EXCEL_PATH: {e}")
        st.stop()
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        src_msg = "Upload locale"
    except Exception as e:
        st.error(f"Errore file upload: {e}")
        st.stop()
else:
    st.info("Carica un file o imposta EXCEL_PATH per continuare.")
    st.stop()

st.caption(f"**Sorgente dati**: {src_msg}")

# ---------- Preprocessing ----------
# prepare_dataframe → (df_recoded 1..5, df_std 0..100, df_dims 0..100)
df_rec, df_std, _ = prepare_dataframe(raw_df)
COMP_COLS = df_rec.columns[4:]  # tutte le competenze

# ---------- Sidebar filtri ----------
with st.sidebar:
    st.markdown("### Filtri")
    # Struttura (opzionale, multiselect)
    strutture = sorted(df_rec["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (opzionale)", strutture)

    # Selettore competenza (label accorciato a 60 char nel menu)
    def short_label(s: str, n: int = 60) -> str:
        s = str(s)
        return s if len(s) <= n else s[:n-1] + "…"

    labels = [short_label(c) for c in COMP_COLS]
    label_map = {short_label(c): c for c in COMP_COLS}  # menu_label → true column
    comp_label = st.selectbox("Competenza", ["— scegli —"] + labels)

    # Livello nominale (N / Pav / C / A / E)
    livello_label = st.selectbox("Livello", ["— scegli —", "N", "Pav", "C", "A", "E"])

if comp_label == "— scegli —" or livello_label == "— scegli —":
    st.info("Seleziona **Competenza** e **Livello** dalla sidebar.")
    st.stop()

comp_col = label_map[comp_label]

# mapping livello → numero recode
LEVEL_MAP = {"N": 1, "Pav": 2, "C": 3, "A": 4, "E": 5}
level_num = LEVEL_MAP[livello_label]

# ---------- Applica filtri ----------
rec = df_rec.copy()
std = df_std.copy()

if struttura_sel:
    rec = rec[rec["Struttura"].isin(struttura_sel)]
    std = std[std["Struttura"].isin(struttura_sel)]

if rec.empty:
    st.warning("Nessun record dopo i filtri selezionati.")
    st.stop()

# Filtra per livello nominale sulla colonna scelta
mask = rec[comp_col] == level_num
rec_filt = rec[mask].copy()
std_filt = std.loc[rec_filt.index].copy()  # allinea gli stessi soggetti

if rec_filt.empty:
    st.warning("Nessun infermiere con quel livello per la competenza selezionata.")
    st.stop()

# ---------- Costruisci tabella output ----------
# Score 0–100 dalla versione standardizzata, ordinamento DESC
out = pd.DataFrame({
    "Nome": rec_filt["Nome"].astype(str),
    "Cognome": rec_filt["Cognome"].astype(str),
    "Struttura": rec_filt["Struttura"].astype(str),
    "Livello": livello_label,
    "Score (0–100)": std_filt[comp_col].astype(float)
})

out = out.sort_values("Score (0–100)", ascending=False).reset_index(drop=True)

st.subheader("Risultati")
st.write(f"**Competenza:** {comp_col}")
st.write(f"**Livello:** {livello_label}")
if struttura_sel:
    st.write(f"**Strutture:** {', '.join(struttura_sel)}")

# Tabella
st.dataframe(
    out.assign(**{"Score (0–100)": out["Score (0–100)"].round(1)}),
    hide_index=True,
    use_container_width=True
)

# ---------- Grafico barre (Top N) ----------
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

TOP_N = st.slider("Mostra TOP N (grafico)", min_value=5, max_value=min(50, len(out)), value=min(20, len(out)), step=1)

top_df = out.head(TOP_N).copy()
top_df["Etichetta"] = top_df["Cognome"] + " " + top_df["Nome"] + " (" + top_df["Struttura"] + ")"

chart = (
    alt.Chart(top_df)
    .mark_bar(**BAR_BORDER)
    .encode(
        x=alt.X("Etichetta:N", sort=None, title=None),
        y=alt.Y("Score (0–100):Q", title="Score 0–100"),
        color=alt.Color("Score (0–100):Q", scale=COLOR_SCALE, legend=None),
        tooltip=[
            alt.Tooltip("Etichetta:N"),
            alt.Tooltip("Score (0–100):Q", format=".1f")
        ],
    )
    .properties(height=420)
)
st.altair_chart(chart, use_container_width=True)

st.caption("Ordine: score 0–100 decrescente. Colori: rosso (basso) → verde (alto); barre con bordo nero.")
