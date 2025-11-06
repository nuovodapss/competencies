import os
import pandas as pd
import streamlit as st
import altair as alt
from utils.model_pca import run_pca

st.set_page_config(page_title="PCA Modelling", layout="wide")

st.title("🧪 PCA Modelling (DEV)")
st.caption("Analisi componenti latenti sulle competenze — pagina interna modellazione (non DPSS).")


# -------------------------------------------------------------
# Upload excel / o EXCEL_PATH env
# -------------------------------------------------------------
excel_env = os.getenv("EXCEL_PATH", "").strip()

with st.expander("Caricamento dati"):
    st.write("Sorgente preferita → variabile d'ambiente EXCEL_PATH")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    df_raw = pd.read_excel(excel_env)
    src = f"EXCEL_PATH: {excel_env}"
elif uploaded is not None:
    df_raw = pd.read_excel(uploaded)
    src = "Upload locale"
else:
    st.warning("Nessun file. Carica Excel o setta EXCEL_PATH")
    st.stop()

st.success(f"Sorgente dati: {src}")

# -------------------------------------------------------------
# PCA RUN
# -------------------------------------------------------------
with st.spinner("Calcolo PCA..."):
    pca_out = run_pca(df_raw)

n_comp = pca_out["n_components"]
loadings = pca_out["loadings"]
var_tbl = pca_out["explained_variance"]

st.subheader(f"Numero component con Kaiser >1: {n_comp}")


# -------------------------------------------------------------
# Scree Plot
# -------------------------------------------------------------
st.markdown("### Scree Plot (Explained Variance Ratio)")
scree = alt.Chart(var_tbl).mark_bar().encode(
    x=alt.X("Component:N"),
    y=alt.Y("ExplainedVariance:Q")
).properties(height=300)

st.altair_chart(scree, use_container_width=True)


# -------------------------------------------------------------
# Tabs loadings per componente (ordinati abs)
# -------------------------------------------------------------
st.markdown("### Loadings per componente")
tabs = st.tabs([f"Component {i+1}" for i in range(n_comp)])

for i in range(n_comp):
    comp = f"Component_{i+1}"
    with tabs[i]:
        df_comp = loadings[loadings["Component"] == comp].copy()
        df_comp["abs"] = df_comp["Loading"].abs()
        df_comp = df_comp.sort_values("abs", ascending=False)
        df_comp = df_comp[["Competenza","Loading"]]
        st.dataframe(df_comp, use_container_width=True)


# -------------------------------------------------------------
# Export
# -------------------------------------------------------------
st.markdown("### Export artefatti PCA (per versioning)")

exp1 = var_tbl.to_csv(index=False).encode()
exp2 = loadings.to_csv(index=False).encode()

st.download_button("Scarica explained variance .csv", exp1, "PCA_variance.csv")
st.download_button("Scarica loadings .csv", exp2, "PCA_loadings.csv")

st.info("Dopo interpretazione clinica → nominiamo le dimensioni e passiamo alla costruzione KPI / Finder / Profiler.")
