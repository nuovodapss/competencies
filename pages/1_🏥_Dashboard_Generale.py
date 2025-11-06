import streamlit as st
import pandas as pd

excel_path = st.file_uploader("carica excel locale", type=["xlsx"])
if excel_path is not None:
    df = pd.read_excel(excel_path)
    st.write(df.columns.tolist())
