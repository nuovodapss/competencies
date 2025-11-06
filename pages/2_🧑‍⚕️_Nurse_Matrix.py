# --------------------------------------------------------------
# 2_🧑‍⚕️_Nurse_Matrix.py
# Profilo individuale: 8 dimensioni DPS + dettaglio competenze
# - Selezione: prima Struttura, poi Infermiere
# - Matrice 8 dimensioni (0–100), bordo nero, rosso→verde
# - Tabella singole competenze con Dimensione DPS (ordinata)
# --------------------------------------------------------------

import os
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe
from utils.dimension_mapping import DIM_MAP

st.set_page_config(page_title="🧑‍⚕️ Nurse Matrix", page_icon="🧑‍⚕️", layout="wide")
st.title("🧑‍⚕️ Nurse Matrix — Profilo individuale")

# ---------- Sorgente dati ----------
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Preferito: `EXCEL_PATH` impostato a livello di sistema.")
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

# ---------- Prep dati ----------
# prepare_dataframe → (df_recoded 1..5, df_std 0..100, df_dims 0..100 per dimensioni)
df_rec, df_std, df_dims = prepare_dataframe(raw_df)

# Ordine dimensioni ufficiale
DIMENSIONS_ORDER = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

# Palette & stile (rosso→verde + bordo nero)
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# ---------- Selezione: Struttura → Infermiere ----------
with st.sidebar:
    st.markdown("### Selezione")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Struttura", ["— scegli —"] + strutture)

if struttura_sel == "— scegli —":
    st.info("Seleziona una **Struttura** dalla sidebar per continuare.")
    st.stop()

df_uo = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
if df_uo.empty:
    st.warning("Nessun infermiere trovato per la struttura selezionata.")
    st.stop()

# Opzioni infermiere (usa ID per disambiguare omonimi)
df_uo["label"] = (
    df_uo["Nome"].astype(str) + " " + df_uo["Cognome"].astype(str) + " (" + df_uo["Struttura"].astype(str) + ")"
)
options = df_uo[["ID", "label"]].values.tolist()
label2id = {lab: _id for _id, lab in options}

with st.sidebar:
    nurse_label = st.selectbox("Infermiere", ["— scegli —"] + [o[1] for o in options])

if nurse_label == "— scegli —":
    st.info("Seleziona un **Infermiere** per mostrare il profilo.")
    st.stop()

nurse_id = label2id[nurse_label]

# Recupera riga selezionata su df_std (per competenze 0–100) e df_dims (per dimensioni)
row_std = df_std[df_std["ID"] == nurse_id]
row_dims = df_dims[df_dims["ID"] == nurse_id]

if row_std.empty or row_dims.empty:
    st.error("Impossibile trovare i dati dell'infermiere selezionato.")
    st.stop()

row_std = row_std.iloc[0]
row_dims = row_dims.iloc[0]

nome_full = f"{row_dims['Nome']} {row_dims['Cognome']}"
st.subheader(f"Profilo: {nome_full} — {row_dims['Struttura']}")

# ---------- Matrice 8 dimensioni (0–100) ----------
st.markdown("#### Dimensioni DPS (0–100)")

dim_vals = []
for dim in DIMENSIONS_ORDER:
    if dim in df_dims.columns:
        dim_vals.append({"Dimensione": dim, "Score": float(row_dims[dim])})

dim_df = pd.DataFrame(dim_vals)

if not dim_df.empty:
    chart_dims = (
        alt.Chart(dim_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Score:Q", title="Score 0–100"),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Score:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Dimensione:N"), alt.Tooltip("Score:Q", format=".1f")],
        )
        .properties(height=320)
    )
    st.altair_chart(chart_dims, use_container_width=True)

# ---------- Tabella singole competenze (ordinata per Dimensione DPS) ----------
st.markdown("#### Dettaglio competenze (0–100)")

comp_cols = df_std.columns[4:]  # tutte le competenze 0–100

# mapping competenza → dimensione DPS
col_to_dim = {}
for idx, dim_name in DIM_MAP.items():
    if dim_name is None: continue
    if 0 <= idx < len(comp_cols):
        col_to_dim[comp_cols[idx]] = dim_name

rows = []
for col in comp_cols:
    dim_name = col_to_dim.get(col, "— non mappata —")
    rows.append({
        "Competenza": str(col),
        "Dimensione DPS": dim_name,
        "Score (0–100)": float(row_std[col])
    })

tbl = pd.DataFrame(rows)

# ordine per dimensione DPS ufficiale
cat_order = {name: i for i, name in enumerate(DIMENSIONS_ORDER)}
tbl["dim_order"] = tbl["Dimensione DPS"].map(cat_order).fillna(9999)
tbl = tbl.sort_values(["dim_order", "Score (0–100)"], ascending=[True, False]).drop(columns=["dim_order"])

# ---- heatmap verde rosso + bordo nero ----
import matplotlib.colors as mcolors
cmap = mcolors.LinearSegmentedColormap.from_list("", ["red", "yellow", "green"])

def color_score(val):
    color = mcolors.rgb2hex(cmap(val/100))
    return f"background-color:{color}; border:1px solid black;"

styled_tbl = (
    tbl.assign(**{"Score (0–100)": tbl["Score (0–100)"].round(1)})
       .style
       .applymap(color_score, subset=["Score (0–100)"])
)

st.dataframe(styled_tbl, hide_index=True, use_container_width=True)

st.caption("Palette lombardia: rosso (basso) → verde (alto), tutte le celle con bordo nero")
