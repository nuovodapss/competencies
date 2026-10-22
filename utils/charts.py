from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

GREEN = "#0F7A4B"
GREEN_LIGHT = "#75C99A"
GREEN_PALE = "#E7F6EE"
TEXT = "#173126"
MUTED = "#5E7368"
BORDER = "#DCE9E2"
CLUSTER_COLORS = ["#0F7A4B", "#19A463", "#75C99A", "#5C8FA8", "#D9A441", "#8D6E63", "#6F7E75", "#9B8BC4"]


def apply_layout(fig: go.Figure, height: int = 380) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=20, r=20, t=35, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(family="Inter, sans-serif", color=TEXT, size=12),
        hoverlabel=dict(bgcolor="#FFFFFF", font=dict(color=TEXT)),
    )
    fig.update_xaxes(gridcolor="#EDF3EF", zerolinecolor=BORDER)
    fig.update_yaxes(gridcolor="#EDF3EF", zerolinecolor=BORDER)
    return fig


def score_distribution(scores: pd.Series) -> go.Figure:
    clean = pd.to_numeric(scores, errors="coerce").dropna()
    fig = px.histogram(
        x=clean,
        nbins=20,
        labels={"x": "Punteggio totale /100", "y": "Professionisti"},
    )
    fig.update_traces(marker_color=GREEN, marker_line_color="#FFFFFF", marker_line_width=1)
    fig.update_xaxes(range=[0, 100])
    return apply_layout(fig, 330)


def horizontal_bars(data: pd.DataFrame, label_col: str, value_col: str, height: int | None = None) -> go.Figure:
    frame = data[[label_col, value_col]].dropna().copy()
    frame = frame.sort_values(value_col, ascending=True)
    fig = px.bar(frame, x=value_col, y=label_col, orientation="h")
    fig.update_traces(marker_color=GREEN, texttemplate="%{x:.0f}", textposition="outside")
    fig.update_xaxes(range=[0, 100], title="Punteggio /100")
    fig.update_yaxes(title="")
    return apply_layout(fig, height or max(300, 34 * len(frame)))


def radar_chart(target: pd.Series, comparison: pd.Series | None, dimensions: list[str], target_name: str, comparison_name: str = "Confronto") -> go.Figure:
    theta = dimensions + ([dimensions[0]] if dimensions else [])
    target_values = [float(target.get(dim, 0) or 0) for dim in dimensions]
    target_values += [target_values[0]] if target_values else []
    fig = go.Figure()
    fig.add_trace(go.Scatterpolar(
        r=target_values,
        theta=theta,
        fill="toself",
        name=target_name,
        line=dict(color=GREEN, width=3),
        fillcolor="rgba(15,122,75,.18)",
    ))
    if comparison is not None:
        comp_values = [float(comparison.get(dim, 0) or 0) for dim in dimensions]
        comp_values += [comp_values[0]] if comp_values else []
        fig.add_trace(go.Scatterpolar(
            r=comp_values,
            theta=theta,
            fill="toself",
            name=comparison_name,
            line=dict(color="#5C8FA8", width=2),
            fillcolor="rgba(92,143,168,.12)",
        ))
    fig.update_layout(
        polar=dict(
            bgcolor="#FFFFFF",
            radialaxis=dict(range=[0, 100], gridcolor="#DCE9E2", tickfont=dict(size=9)),
            angularaxis=dict(gridcolor="#DCE9E2", tickfont=dict(size=10)),
        ),
        legend=dict(orientation="h", y=-.12),
    )
    return apply_layout(fig, 440)


def cluster_scatter(assignments: pd.DataFrame, professionals: pd.DataFrame) -> go.Figure:
    frame = assignments.merge(
        professionals[["person_key", "person_id", "full_name", "structure", "completeness"]],
        on="person_key",
        how="left",
    )
    fig = px.scatter(
        frame,
        x="embedding_x",
        y="embedding_y",
        color="cluster_id",
        hover_name="full_name",
        hover_data={
            "person_id": True,
            "structure": True,
            "completeness": ":.0f",
            "cluster_probability": ":.1f",
            "embedding_x": False,
            "embedding_y": False,
            "person_key": False,
        },
        color_discrete_sequence=CLUSTER_COLORS,
        custom_data=["person_key"],
    )
    fig.update_traces(marker=dict(size=9, line=dict(width=.5, color="#FFFFFF"), opacity=.82))
    fig.update_xaxes(title="Componente 1", showticklabels=False)
    fig.update_yaxes(title="Componente 2", showticklabels=False)
    return apply_layout(fig, 520)


def cluster_composition(professionals: pd.DataFrame) -> go.Figure:
    counts = professionals["cluster_id"].dropna().astype(str).value_counts().sort_index().reset_index()
    counts.columns = ["Cluster", "Professionisti"]
    fig = px.bar(counts, x="Cluster", y="Professionisti", color="Cluster", color_discrete_sequence=CLUSTER_COLORS)
    fig.update_layout(showlegend=False)
    return apply_layout(fig, 300)


def department_cluster_mix(professionals: pd.DataFrame) -> go.Figure:
    frame = professionals.dropna(subset=["cluster_id"]).copy()
    counts = frame.groupby(["structure", "cluster_id"]).size().rename("n").reset_index()
    totals = counts.groupby("structure")["n"].transform("sum")
    counts["percentage"] = counts["n"] / totals * 100
    fig = px.bar(
        counts,
        x="percentage",
        y="structure",
        color="cluster_id",
        orientation="h",
        color_discrete_sequence=CLUSTER_COLORS,
        labels={"percentage": "%", "structure": "", "cluster_id": "Cluster"},
    )
    fig.update_layout(barmode="stack")
    return apply_layout(fig, max(350, 24 * counts["structure"].nunique()))
