# --------------------------------------------------------------
# 1_🏥_Dashboard_Generale.py
# DASHBOARD GENERALE — Dimensioni Teoriche DPS
#
# Contenuti:
#  A) Overview reparto: medie (0–100) delle 8 dimensioni in ordine standard
#  B) Ranking infermieri per dimensione selezionata (Nome Cognome (Struttura))
#
# Note:
#  - Usa data_loader.prepare_dataframe → df_recoded, df_std, df_dims
#  - df_dims contiene prime 4 colonne identità + 8 colonne dimensioni 0–100
#  - Palette richiesta: rosso (1) → verde (100), barre con bordo nero
#  - Facoltativo: filtro per Struttura dalla sidebar
# --------------------------------------------------------------

import os
import pandas as pd
import streamlit as st
import altair as alt

from utils.data_loader import prepare_dataframe

st.set_page_config(page_title="🏥 Dashboard generale", page_icon="🏥", layout="wide")
st.title("🏥 Dashboard generale — Dimensioni DPS")

# ---------------------------
# Sezione: Sorgente dati
# ---------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati (solo locale)"):
    st.write(
        "- Preferito: imposta la variabile d’ambiente `EXCEL_PATH` col percorso dell’Excel."
        "\n- In alternativa, carica il file da qui sotto."
    )
    uploaded = st.file_uploader("Carica Excel locale", type=["xlsx"])

if excel_env:
    try:
        raw_df = pd.read_excel(excel_env)
        src_msg = f"EXCEL_PATH: `{excel_env}`"
    except Exception as e:
        st.error(f"Errore lettura EXCEL_PATH: {e}")
        raw_df, src_msg = None, "Sorgente non disponibile"
elif uploaded is not None:
    try:
        raw_df = pd.read_excel(uploaded)
        src_msg = "Upload locale"
    except Exception as e:
        st.error(f"Errore lettura file: {e}")
        raw_df, src_msg = None, "Sorgente non disponibile"
else:
    raw_df, src_msg = None, "Nessuna sorgente selezionata"

st.caption(f"**Sorgente dati**: {src_msg}")
if raw_df is None:
    st.stop()

# ---------------------------
# Pre-processing & Dimensions
# ---------------------------
# prepare_dataframe restituisce: df_recoded (1..5), df_standardized (0..100), df_dimensions (0..100)
df_rec, df_std, df_dims = prepare_dataframe(raw_df)

st.write("DEBUG shape competenze:", df_std.columns[4:].shape)
st.write(df_std.columns[4:].tolist())


# Ordine dimensioni ufficiale DPS (stesso ovunque)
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

# Colori: gradiente rosso→verde (0..100)
COLOR_SCALE = alt.Scale(domain=[0, 100], range=["#d7191c", "#1a9641"])  # rosso→verde
BAR_BORDER = {"stroke": "black", "strokeWidth": 1}

# ---------------------------
# Sidebar: Filtri
# ---------------------------
with st.sidebar:
    st.markdown("### Filtri")
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.multiselect("Struttura (opzionale)", strutture)

# Applica filtro struttura
if struttura_sel:
    view = df_dims[df_dims["Struttura"].isin(struttura_sel)].copy()
else:
    view = df_dims.copy()

# ---------------------------
# A) Overview: medie per dimensione (0–100)
# ---------------------------
st.subheader("A) Medie di reparto per Dimensione (0–100)")

# calcola media dimensione su sample filtrato
overview = []
for dim in DIMENSIONS_ORDER:
    if dim in view.columns:
        overview.append({"Dimensione": dim, "Media": float(view[dim].mean())})
ov_df = pd.DataFrame(overview)

# grafico barre orizzontali con bordo nero + colore rosso→verde in base al valore
if not ov_df.empty:
    chart = (
        alt.Chart(ov_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Media:Q", title="Media 0–100"),
            y=alt.Y("Dimensione:N", sort=DIMENSIONS_ORDER, title=None),
            color=alt.Color("Media:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[
                alt.Tooltip("Dimensione:N"),
                alt.Tooltip("Media:Q", format=".1f")
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(chart, use_container_width=True)

# tabella compatta
st.dataframe(
    ov_df.assign(**{"Media": ov_df["Media"].round(1)}),
    hide_index=True,
    use_container_width=True
)

# ---------------------------
# B) Ranking infermieri per dimensione selezionata
# ---------------------------
st.subheader("B) Ranking infermieri per Dimensione")

# Selettore dimensione
dims_disponibili = [d for d in DIMENSIONS_ORDER if d in view.columns]
dim_choice = st.selectbox("Scegli una dimensione", dims_disponibili)

# Costruisco etichetta "Nome Cognome (Struttura)"
rank_df = view.copy()
rank_df["Etichetta"] = (
    rank_df["Nome"].astype(str)
    + " "
    + rank_df["Cognome"].astype(str)
    + " ("
    + rank_df["Struttura"].astype(str)
    + ")"
)

# Ranking decrescente
rank_dim = (
    rank_df[["Etichetta", dim_choice]]
    .rename(columns={dim_choice: "Score"})
    .sort_values("Score", ascending=False)
    .reset_index(drop=True)
)

# Top N visualizzabili (evita grafici troppo lunghi)
TOP_N = st.slider("Mostra TOP N", min_value=5, max_value=50, value=20, step=1)

c1, c2 = st.columns([1.2, 1])
with c1:
    # Bar plot verticale TOP N con bordo nero + scala rosso→verde
    top_df = rank_dim.head(TOP_N)
    chart_rank = (
        alt.Chart(top_df)
        .mark_bar(**BAR_BORDER)
        .encode(
            x=alt.X("Etichetta:N", sort=None, title=None),
            y=alt.Y("Score:Q", title=f"{dim_choice} (0–100)"),
            color=alt.Color("Score:Q", scale=COLOR_SCALE, legend=None),
            tooltip=[alt.Tooltip("Etichetta:N"), alt.Tooltip("Score:Q", format=".1f")],
        )
        .properties(height=400)
    )
    st.altair_chart(chart_rank, use_container_width=True)

with c2:
    st.metric("Media (sample filtrato)", f"{view[dim_choice].mean():.1f}")
    st.metric("Deviazione standard", f"{view[dim_choice].std():.1f}")
    st.metric("N infermieri", f"{len(view)}")

# Tabella completa (ordinata)
st.markdown("**Tabella completa (ordinata)**")
st.dataframe(
    rank_dim.assign(**{"Score": rank_dim["Score"].round(1)}),
    hide_index=True,
    use_container_width=True
)

st.caption(
    "Le medie/score sono 0–100 (da recoding 1..5 standardizzato). "
    "Colori: rosso = valori più bassi, verde = valori più alti. Bordi neri come standard DPS."
)

