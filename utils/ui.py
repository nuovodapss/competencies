from __future__ import annotations

import html
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import streamlit as st

LEVEL_LABELS = {
    "N": "Novizio",
    "PAV": "Principiante avanzato",
    "C": "Competente",
    "A": "Abile",
    "E": "Esperto",
    "NA": "Non applicabile",
    "": "Non rilevato",
}


def inject_css(app_root: Path) -> None:
    css = (app_root / "assets" / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def fmt_score(value: object, digits: int = 0, missing: str = "—") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return missing
    if not np.isfinite(number):
        return missing
    return f"{number:.{digits}f}"


def fmt_percent(value: object, digits: int = 0, missing: str = "—") -> str:
    text = fmt_score(value, digits=digits, missing=missing)
    return text if text == missing else f"{text}%"


def topbar(snapshot_id: str, status: str, profession_label: str, count: int, created_at: str) -> None:
    created = created_at[:10] if created_at else "n.d."
    st.markdown(
        f"""
        <div class="dapss-topbar">
          <div>
            <div class="dapss-eyebrow">Direzione delle Professioni Sanitarie</div>
            <div class="dapss-title">COMPETENZE DAPSS</div>
            <div class="dapss-subtitle">Cockpit direzionale · {html.escape(profession_label)} · {count} professionisti</div>
          </div>
          <div class="dapss-status">
            <strong>{html.escape(snapshot_id)}</strong><br>
            <span class="dapss-subtitle">{html.escape(status)} · pubblicato {html.escape(created)}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, note: str = "") -> None:
    st.markdown(
        f"""
        <div class="dapss-kpi">
          <div class="dapss-kpi-label">{html.escape(label)}</div>
          <div class="dapss-kpi-value">{html.escape(value)}</div>
          <div class="dapss-kpi-note">{html.escape(note)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def score_card(score: object, percentile: object, cohort_label: str, cohort_size: object) -> None:
    st.markdown(
        f"""
        <div class="dapss-score-card">
          <div class="dapss-score-number">{fmt_score(score, 0)}</div>
          <div class="dapss-score-unit">PUNTI / 100</div>
          <div class="dapss-percentile">P{fmt_score(percentile, 0)} · {html.escape(cohort_label)}</div>
          <div class="dapss-card-subtitle">coorte valida: {fmt_score(cohort_size, 0)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def insight(text: str) -> None:
    st.markdown(f'<div class="dapss-insight">{html.escape(text)}</div>', unsafe_allow_html=True)


def professional_card(person: pd.Series, specific_score: object = np.nan) -> None:
    cluster = str(person.get("cluster_id", "") or "—")
    st.markdown(
        f"""
        <div class="dapss-card">
          <div class="dapss-card-title">{html.escape(str(person.get('full_name', '')))}</div>
          <div class="dapss-card-subtitle">{html.escape(str(person.get('profession_label', '')))} · {html.escape(str(person.get('structure', '')))}</div>
          <div style="height:10px"></div>
          <div class="dapss-card-row"><span>Totale</span><span>{fmt_score(person.get('total_score'), 0)} /100</span></div>
          <div class="dapss-card-row"><span>Percentile professione</span><span>P{fmt_score(person.get('profession_percentile'), 0)}</span></div>
          <div class="dapss-card-row"><span>Specifiche attive</span><span>{fmt_score(specific_score, 0)}</span></div>
          <div class="dapss-card-row"><span>Completezza</span><span>{fmt_percent(person.get('completeness'), 0)}</span></div>
          <div class="dapss-card-row"><span>Cluster</span><span>{html.escape(cluster)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def department_card(row: pd.Series) -> None:
    cluster = str(row.get("prevalent_cluster", "") or "—")
    st.markdown(
        f"""
        <div class="dapss-card">
          <div class="dapss-card-title">{html.escape(str(row.get('structure', '')))}</div>
          <div class="dapss-card-subtitle">{html.escape(str(row.get('area_label', '')))} · {fmt_score(row.get('n_total'), 0)} professionisti</div>
          <div style="height:10px"></div>
          <div class="dapss-card-row"><span>Totale mediano</span><span>{fmt_score(row.get('median_score'), 0)} /100</span></div>
          <div class="dapss-card-row"><span>Percentile reparto</span><span>P{fmt_score(row.get('department_percentile'), 0)}</span></div>
          <div class="dapss-card-row"><span>Completezza</span><span>{fmt_percent(row.get('completeness'), 0)}</span></div>
          <div class="dapss-card-row"><span>Cluster prevalente</span><span>{html.escape(cluster)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def similarity_card(person: pd.Series, similarity: object, shared: object) -> None:
    st.markdown(
        f"""
        <div class="dapss-card">
          <div class="dapss-card-title">{html.escape(str(person.get('full_name', '')))}</div>
          <div class="dapss-card-value">{fmt_percent(similarity, 1)}</div>
          <div class="dapss-card-subtitle">{html.escape(str(person.get('structure', '')))}</div>
          <div style="height:10px"></div>
          <div class="dapss-card-row"><span>Totale</span><span>{fmt_score(person.get('total_score'), 0)} /100</span></div>
          <div class="dapss-card-row"><span>Percentile</span><span>P{fmt_score(person.get('profession_percentile'), 0)}</span></div>
          <div class="dapss-card-row"><span>Dimensioni condivise</span><span>{fmt_score(shared, 0)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def attribute_grid(
    catalog: pd.DataFrame,
    levels: pd.Series,
    applicability: pd.Series,
    dimension_scores: pd.Series,
    active_dimensions: Iterable[str],
) -> None:
    for dimension in active_dimensions:
        subset = catalog[catalog["dimension"].eq(dimension)].sort_values("catalog_order")
        active_codes = [
            code for code in subset["code"].tolist()
            if bool(applicability.get(code, False))
        ]
        if not active_codes:
            continue
        score = dimension_scores.get(dimension, np.nan)
        st.markdown(
            f"""
            <div class="dapss-grid-title">
              <div class="dapss-dimension-title">{html.escape(dimension)}</div>
              <div class="dapss-dimension-score">{fmt_score(score, 0)} /100</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        items: list[str] = []
        for _, row in subset.iterrows():
            code = str(row["code"])
            if code not in active_codes:
                continue
            raw_level = str(levels.get(code, "") or "")
            level = raw_level if raw_level in LEVEL_LABELS else ""
            css_level = level if level else "MISSING"
            displayed = level if level else "—"
            title = LEVEL_LABELS.get(level, "Non rilevato")
            items.append(
                f"""
                <div class="dapss-attribute" title="{html.escape(title)}">
                  <div class="dapss-code">{html.escape(code)}</div>
                  <div class="dapss-competency">{html.escape(str(row['competency']))}</div>
                  <div class="dapss-level level-{css_level}">{html.escape(displayed)}</div>
                </div>
                """
            )
        st.markdown('<div class="dapss-attribute-grid">' + "".join(items) + "</div>", unsafe_allow_html=True)


def dimension_pills(dimensions: Iterable[str]) -> None:
    pills = "".join(f'<span class="dapss-pill">{html.escape(str(d))}</span>' for d in dimensions)
    st.markdown(pills, unsafe_allow_html=True)
