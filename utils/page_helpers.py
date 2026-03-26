
from __future__ import annotations

import os
from typing import Iterable

import altair as alt
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

GREEN_SCALE = alt.Scale(domain=[0, 100], range=["#edf8f2", "#1B7F5A"])
BORDER = {"stroke": "black", "strokeWidth": 1}


def load_sources(page_key: str, *, need_mapping: bool = False):
    excel_env = os.getenv("EXCEL_PATH", "").strip()
    guide_env = os.getenv("GUIDE_PATH", "").strip()
    mapping_env = os.getenv("MAPPING_PATH", "").strip()

    with st.expander("Sorgente dati"):
        st.write(
            """- **Dataset Definitivo**: `EXCEL_PATH` oppure upload.
- **Guida Competenze**: `GUIDE_PATH` oppure catalogo in repo / upload.
- **Mappatura Reparto-Area**: `MAPPING_PATH` oppure file in repo / upload."""
        )
        uploaded_def = st.file_uploader("Carica Dataset Definitivo (.xlsx)", type=["xlsx"], key=f"def_{page_key}")
        uploaded_guide = st.file_uploader("Carica Guida Competenze (.xlsx)", type=["xlsx"], key=f"guide_{page_key}")
        uploaded_mapping = st.file_uploader("Carica Mappatura Reparto-Area (.xlsx)", type=["xlsx"], key=f"mapping_{page_key}")

    raw_df = guide_df = mapping_df = None

    if excel_env:
        try:
            raw_df = pd.read_excel(excel_env)
        except Exception as e:
            st.error(f"Errore lettura EXCEL_PATH: {e}")
    elif uploaded_def is not None:
        raw_df = pd.read_excel(uploaded_def)

    if guide_env:
        try:
            guide_df = pd.read_excel(guide_env)
        except Exception as e:
            st.error(f"Errore lettura GUIDE_PATH: {e}")
    elif uploaded_guide is not None:
        guide_df = pd.read_excel(uploaded_guide)

    if mapping_env:
        try:
            mapping_df = pd.read_excel(mapping_env)
        except Exception as e:
            st.error(f"Errore lettura MAPPING_PATH: {e}")
    elif uploaded_mapping is not None:
        mapping_df = pd.read_excel(uploaded_mapping)

    if raw_df is None:
        st.info("Carica il Dataset Definitivo oppure imposta `EXCEL_PATH`.")
        st.stop()

    if need_mapping and mapping_df is None and not mapping_env and uploaded_mapping is None:
        st.caption("Uso la mappatura di default inclusa nel progetto, se presente.")

    return raw_df, guide_df, mapping_df


def validation_box(validation: dict):
    if not validation:
        return
    status = validation.get("status", "ok")
    if status == "ok":
        st.success("Catalogo, dataset e mappatura caricati.")
        return

    msgs = []
    if validation.get("guide_codes_missing_in_dataset"):
        msgs.append(f"Codici guida non trovati nel dataset: {len(validation['guide_codes_missing_in_dataset'])}")
    if validation.get("dataset_codes_missing_in_guide"):
        msgs.append(f"Colonne dataset fuori catalogo: {len(validation['dataset_codes_missing_in_guide'])}")
    if validation.get("mapping_dimensions_missing_in_guide"):
        msgs.append(f"Dimensioni in mappatura non trovate in guida: {len(validation['mapping_dimensions_missing_in_guide'])}")
    if validation.get("guide_specific_dimensions_unused_in_mapping"):
        msgs.append(f"Dimensioni specifiche in guida non assegnate a strutture: {len(validation['guide_specific_dimensions_unused_in_mapping'])}")
    st.warning(" · ".join(msgs))


def radar_chart(values: pd.Series, title: str = ""):
    vals = values.dropna()
    if vals.empty:
        st.info("Nessun dato disponibile per il radar.")
        return
    theta = vals.index.tolist()
    r = vals.astype(float).tolist()
    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=r + [r[0]],
            theta=theta + [theta[0]],
            fill="toself",
            line=dict(color="#1B7F5A", width=2),
            fillcolor="rgba(27,127,90,0.20)",
            name=title or "Profilo",
        )
    )
    fig.update_layout(
        showlegend=False,
        polar=dict(radialaxis=dict(range=[0, 100])),
        height=420,
        margin=dict(l=10, r=10, t=30, b=10),
        title=title,
    )
    st.plotly_chart(fig, use_container_width=True)


def bar_chart(df: pd.DataFrame, category_col: str, value_col: str, title: str = "", domain=(0, 100), height_per_row: int = 34):
    if df.empty:
        st.info("Nessun dato disponibile.")
        return
    chart = (
        alt.Chart(df)
        .mark_bar(**BORDER)
        .encode(
            x=alt.X(f"{value_col}:Q", title=value_col, scale=alt.Scale(domain=list(domain))),
            y=alt.Y(f"{category_col}:N", sort=df[category_col].tolist(), title=None),
            color=alt.Color(f"{value_col}:Q", scale=GREEN_SCALE, legend=None),
            tooltip=[category_col, alt.Tooltip(f"{value_col}:Q", format=".1f")],
        )
        .properties(height=max(120, height_per_row * len(df)), title=title)
    )
    st.altair_chart(chart, use_container_width=True)


def heatmap_from_matrix(
    df: pd.DataFrame,
    row_col: str,
    col_col: str,
    value_col: str,
    *,
    title: str = "",
    percent: bool = False,
    domain=None,
):
    if df.empty:
        st.info("Nessun dato disponibile.")
        return
    if domain is None:
        vmax = float(pd.to_numeric(df[value_col], errors="coerce").max()) if len(df) else 100.0
        domain = [0, max(1.0, vmax)]

    rect = (
        alt.Chart(df)
        .mark_rect(stroke="white", strokeWidth=1)
        .encode(
            x=alt.X(f"{col_col}:N", title=None),
            y=alt.Y(f"{row_col}:N", title=None, sort=df[row_col].drop_duplicates().tolist()),
            color=alt.Color(f"{value_col}:Q", scale=alt.Scale(domain=domain, range=["#edf8f2", "#1B7F5A"]), legend=None),
            tooltip=[row_col, col_col, alt.Tooltip(f"{value_col}:Q", format=".1f")],
        )
        .properties(height=max(120, 34 * df[row_col].nunique()), title=title)
    )

    df_lab = df.copy()
    if percent:
        df_lab["label"] = df_lab[value_col].map(lambda x: f"{x:.1f}%" if pd.notna(x) else "")
    else:
        df_lab["label"] = df_lab[value_col].map(lambda x: f"{x:.1f}" if pd.notna(x) else "")

    text = alt.Chart(df_lab).mark_text(size=12).encode(
        x=f"{col_col}:N",
        y=alt.Y(f"{row_col}:N", sort=df_lab[row_col].drop_duplicates().tolist()),
        text="label:N",
        color=alt.value("#1f1f1f"),
    )
    st.altair_chart(rect + text, use_container_width=True)


def series_to_heatmap(series: pd.Series, row_name: str, *, title: str = "", percent: bool = False):
    vals = series.dropna()
    if vals.empty:
        st.info("Nessun dato disponibile.")
        return
    df = pd.DataFrame({"Riga": row_name, "Dimensione": vals.index.tolist(), "Valore": vals.values})
    heatmap_from_matrix(df, "Riga", "Dimensione", "Valore", title=title, percent=percent, domain=[0, 100])


def prepare_cosine_inputs(feature_df: pd.DataFrame, feature_cols: Iterable[str]):
    cols = [c for c in feature_cols if c in feature_df.columns]
    mat = feature_df[cols].apply(pd.to_numeric, errors="coerce")
    mat = mat.dropna(axis=1, how="all")
    cols = mat.columns.tolist()
    if not cols:
        raise ValueError("Nessuna feature disponibile nel perimetro selezionato.")
    mat = mat.fillna(mat.mean())
    mat = mat.fillna(0.0)
    return mat, cols
