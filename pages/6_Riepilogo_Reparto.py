
import pandas as pd
import streamlit as st

from utils.style import inject_css
from utils.data_loader import prepare_app_data
from utils.page_helpers import load_sources, validation_box, bar_chart, heatmap_from_matrix

st.set_page_config(page_title="Riepilogo Reparto", page_icon="", layout="wide")
inject_css()
st.title("Riepilogo Reparto")

raw_df, guide_df, mapping_df = load_sources("riepilogo", need_mapping=True)
app_data = prepare_app_data(raw_df, guide_df, mapping_df)
validation_box(app_data["validation"])

df_trans = app_data["df_trans_dims"].copy()
df_spec = app_data["df_spec_dims"].copy()
trans_dims = app_data["transversal_dimensions"]
spec_dims = app_data["specific_dimensions"]

with st.sidebar:
    strutture = sorted(df_trans["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Struttura", strutture)

view_t = df_trans[df_trans["Struttura"].astype(str) == str(struttura_sel)].copy()
view_s = df_spec[df_spec["Struttura"].astype(str) == str(struttura_sel)].copy()

if view_t.empty:
    st.error("Nessun dato disponibile per la struttura selezionata.")
    st.stop()

st.markdown(f"## Struttura: {struttura_sel}")

trans_mean = view_t[trans_dims].apply(pd.to_numeric, errors="coerce").mean().dropna().reset_index()
trans_mean.columns = ["Dimensione", "Score"]
bar_chart(trans_mean, "Dimensione", "Score", title="Media Trasversali")

spec_mean = view_s[spec_dims].apply(pd.to_numeric, errors="coerce").mean().dropna().reset_index()
spec_mean.columns = ["Dimensione", "Score"]
if not spec_mean.empty:
    bar_chart(spec_mean, "Dimensione", "Score", title="Media Specifiche")
else:
    st.info("Nessuna dimensione specifica attiva per la struttura selezionata.")

st.markdown("### Heatmap infermieri × Trasversali")
heat_t = view_t[["Cognome", "Nome"] + trans_dims].copy().sort_values(["Cognome", "Nome"])
heat_t["Infermiere"] = heat_t["Cognome"].astype(str) + " " + heat_t["Nome"].astype(str)
heat_long = heat_t.drop(columns=["Cognome", "Nome"]).melt(id_vars="Infermiere", var_name="Dimensione", value_name="Valore")
heatmap_from_matrix(heat_long, "Infermiere", "Dimensione", "Valore", title="Trasversali", domain=[0, 100])

if not spec_mean.empty:
    st.markdown("### Heatmap infermieri × Specifiche")
    active_spec = spec_mean["Dimensione"].tolist()
    heat_s = view_s[["Cognome", "Nome"] + active_spec].copy().sort_values(["Cognome", "Nome"])
    heat_s["Infermiere"] = heat_s["Cognome"].astype(str) + " " + heat_s["Nome"].astype(str)
    heat_long_s = heat_s.drop(columns=["Cognome", "Nome"]).melt(id_vars="Infermiere", var_name="Dimensione", value_name="Valore")
    heatmap_from_matrix(heat_long_s, "Infermiere", "Dimensione", "Valore", title="Specifiche", domain=[0, 100])
