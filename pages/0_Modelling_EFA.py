import os
import pandas as pd
import streamlit as st
import altair as alt
from utils.model_efa import run_efa_with_assignment

st.set_page_config(page_title="EFA Modelling", layout="wide")

st.title("🧬 EFA Modelling (DEV)")
st.caption("EFA PAF + Varimax (Kaiser > 1) sul dataset competenze")


### sorgente dati
excel_env = os.getenv("EXCEL_PATH", "").strip()
uploaded = st.file_uploader("Carica file Excel competenze", type=["xlsx"])

if excel_env:
    df_raw = pd.read_excel(excel_env)
    st.success(f"Sorgente: EXCEL_PATH ({excel_env})")
elif uploaded is not None:
    df_raw = pd.read_excel(uploaded)
    st.success("Sorgente: Upload Locale")
else:
    st.warning("Carica il file Excel o imposta EXCEL_PATH")
    st.stop()


### RUN EFA
with st.spinner("Running EFA..."):
    efa_out, dominant = run_efa_with_assignment(df_raw)


### OUTPUT BASE
st.subheader(f"Numero fattori: {efa_out['n_factors']}")

st.write("KMO Overall:", round(efa_out["kmo"]["overall"],3))
st.write("Bartlett p-value:", format(efa_out["bartlett"]["p_value"],".4f"))


### Var explained
st.markdown("### Varianza Spiegata")
st.dataframe(efa_out["variance"], use_container_width=True)


### LOADINGS (tabs per fattore)
st.markdown("### Loadings per Fattore")
tabs = st.tabs([f"Factor {i+1}" for i in range(efa_out["n_factors"])])

for i in range(efa_out["n_factors"]):
    f = f"Factor_{i+1}"
    with tabs[i]:
        df_tmp = efa_out["loadings"].loc[efa_out["loadings"]["Component"]==f].copy()
        df_tmp["Abs"] = df_tmp["Loading"].abs()
        df_tmp = df_tmp.sort_values("Abs", ascending=False)
        df_tmp = df_tmp[["Competenza","Loading"]]
        st.dataframe(df_tmp, use_container_width=True)


### DOMINANT ASSIGNMENT
st.markdown("### Dominant Factor Assignment (EFA style)")
st.dataframe(dominant, use_container_width=True)


### EXPORT
st.markdown("### Export")

st.download_button(
    "Scarica dominant table",
    dominant.to_csv(index=False).encode(),
    "dominant_factors.csv"
)
