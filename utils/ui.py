from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Iterable, Mapping, Sequence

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

SHORT_DIMENSION_LABELS = {
    "Collaborazione e comunicazione": "Collaborazione",
    "Evidence based practice": "EBP",
    "Educazione terapeutica": "Educazione",
    "Etica e responsabilità professionale": "Etica",
    "Leadership e sviluppo dell’équipe": "Leadership",
    "Pianificazione e presa in carico": "Pianificazione",
    "Sicurezza e gestione del rischio": "Sicurezza",
    "Sviluppo professionale e benessere": "Sviluppo",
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


def level_from_score(value: object) -> str:
    """Restituisce il livello Benner più vicino per uno score 0–100."""
    try:
        score = float(value)
    except (TypeError, ValueError):
        return ""
    if not np.isfinite(score):
        return ""
    index = int(np.clip(math.floor((score + 12.5) / 25.0), 0, 4))
    return ["N", "PAV", "C", "A", "E"][index]


def cluster_stars(probability: object) -> tuple[str, int]:
    """Cinque stelle che esprimono aderenza al cluster, non performance."""
    try:
        value = float(probability)
    except (TypeError, ValueError):
        value = np.nan
    if not np.isfinite(value):
        return "☆☆☆☆☆", 0
    filled = int(np.clip(math.floor((value + 10.0) / 20.0), 0, 5))
    return "★" * filled + "☆" * (5 - filled), filled


def short_dimension_label(dimension: str) -> str:
    return SHORT_DIMENSION_LABELS.get(str(dimension), str(dimension))


def extract_badges(person: Mapping | pd.Series) -> list[str]:
    """Legge badge futuri senza imporre oggi uno schema allo snapshot."""
    candidates = []
    for key in ("badge_labels", "badges", "badge"):
        raw = person.get(key) if hasattr(person, "get") else None
        if raw is None:
            continue
        if isinstance(raw, (list, tuple, set)):
            candidates.extend(str(item).strip() for item in raw if str(item).strip())
        else:
            text = str(raw).strip()
            if text and text.casefold() not in {"nan", "none", "0"}:
                separator = ";" if ";" in text else ","
                candidates.extend(item.strip() for item in text.split(separator) if item.strip())
    result: list[str] = []
    for item in candidates:
        if item not in result:
            result.append(item)
    return result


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
    """Compatibilità con vecchie viste: non usata nelle nuove pagine principali."""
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


def profile_identity_card(person: pd.Series) -> None:
    st.markdown(
        f"""
        <div class="dapss-profile-identity">
          <div class="dapss-profile-kicker">PROFILO PROFESSIONALE</div>
          <div class="dapss-profile-name">{html.escape(str(person.get('full_name', '')))}</div>
          <div class="dapss-profile-id">MATRICOLA {html.escape(str(person.get('person_id', '—')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('profession_label', '')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('structure', '')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('area_label', '')))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def cluster_role_card(cluster_id: object, probability: object) -> None:
    cluster = str(cluster_id or "—")
    stars, filled = cluster_stars(probability)
    probability_text = fmt_percent(probability, 0)
    st.markdown(
        f"""
        <div class="dapss-role-card">
          <div class="dapss-kpi-label">CLUSTER DI APPARTENENZA</div>
          <div class="dapss-role-name">{html.escape(cluster)}</div>
          <div class="dapss-role-stars" aria-label="Aderenza al cluster {filled} su 5">{stars}</div>
          <div class="dapss-role-note">Aderenza al cluster {html.escape(probability_text)}</div>
          <div class="dapss-role-disclaimer">Le stelle indicano coerenza con il profilo del cluster.</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge_shelf(badges: Sequence[str] | None = None, compact: bool = False) -> None:
    badges = list(badges or [])
    if badges:
        chips = "".join(
            f'<span class="dapss-badge-chip">◆ {html.escape(str(badge))}</span>'
            for badge in badges
        )
        content = chips
        note = f"{len(badges)} badge attivi"
    else:
        content = '<span class="dapss-badge-empty">Nessun badge attivo</span>'
        note = "Spazio predisposto per badge e credential"
    css_class = " dapss-badge-shelf-compact" if compact else ""
    st.markdown(
        f"""
        <div class="dapss-badge-shelf{css_class}">
          <div class="dapss-kpi-label">BADGE</div>
          <div class="dapss-badge-list">{content}</div>
          <div class="dapss-kpi-note">{html.escape(note)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def dimension_score_grid(summary: pd.DataFrame, columns: int = 4) -> None:
    """Card mediana /100 per ciascuna famiglia/dimensione di competenza."""
    if summary.empty:
        st.info("Nessun punteggio dimensionale valido nel perimetro selezionato.")
        return
    items: list[str] = []
    for row in summary.itertuples(index=False):
        dimension = str(getattr(row, "dimension"))
        score = getattr(row, "score")
        valid = getattr(row, "valid", np.nan)
        level = level_from_score(score)
        level_label = LEVEL_LABELS.get(level, "Non rilevato")
        css_level = level or "MISSING"
        items.append(
            f"""
            <div class="dapss-dimension-card">
              <div class="dapss-dimension-card-title">{html.escape(dimension)}</div>
              <div class="dapss-dimension-card-main">
                <span class="dapss-dimension-card-score">{fmt_score(score, 0)}<small>/100</small></span>
                <span class="dapss-level level-{css_level}" title="{html.escape(level_label)}">{html.escape(level or '—')}</span>
              </div>
              <div class="dapss-dimension-card-note">mediana · {fmt_score(valid, 0)} profili validi</div>
            </div>
            """
        )
    st.markdown(
        f'<div class="dapss-dimension-overview-grid" style="--dapss-grid-cols:{int(columns)}">'
        + "".join(items)
        + "</div>",
        unsafe_allow_html=True,
    )


def professional_card(
    person: pd.Series,
    transversal_scores: Mapping[str, object] | pd.Series,
    badges: Sequence[str] | None = None,
) -> None:
    cluster = str(person.get("cluster_id", "") or "—")
    badges = list(badges or extract_badges(person))
    badge_html = ""
    if badges:
        badge_html = (
            '<div class="dapss-roster-badges">'
            + "".join(f'<span class="dapss-mini-badge">◆ {html.escape(b)}</span>' for b in badges[:3])
            + "</div>"
        )

    score_items: list[str] = []
    for dimension, value in transversal_scores.items():
        score_items.append(
            f"""
            <div class="dapss-roster-attribute" title="{html.escape(str(dimension))}">
              <span>{html.escape(short_dimension_label(str(dimension)))}</span>
              <strong>{fmt_score(value, 0)}<small>/100</small></strong>
            </div>
            """
        )

    st.markdown(
        f"""
        <div class="dapss-roster-card">
          <div class="dapss-roster-top">
            <div>
              <div class="dapss-roster-id">MATRICOLA {html.escape(str(person.get('person_id', '—')))}</div>
              <div class="dapss-roster-name">{html.escape(str(person.get('name', '')))}<br>{html.escape(str(person.get('surname', '')))}</div>
            </div>
            <div class="dapss-cluster-chip">{html.escape(cluster)}</div>
          </div>
          {badge_html}
          <div class="dapss-roster-section-title">COMPETENZE TRASVERSALI</div>
          <div class="dapss-roster-attributes">{''.join(score_items)}</div>
          <div class="dapss-roster-footer">
            <span>{html.escape(str(person.get('profession_label', '')))} · {html.escape(str(person.get('structure', '')))}</span>
            <strong>{fmt_percent(person.get('completeness'), 0)} completo</strong>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def department_card(row: pd.Series, active_dimension_count: int | None = None) -> None:
    cluster = str(row.get("prevalent_cluster", "") or "—")
    dimension_note = (
        f"{fmt_score(active_dimension_count, 0)} dimensioni attive"
        if active_dimension_count is not None
        else f"{fmt_score(row.get('n_valid'), 0)} profili validi"
    )
    st.markdown(
        f"""
        <div class="dapss-card">
          <div class="dapss-card-title">{html.escape(str(row.get('structure', '')))}</div>
          <div class="dapss-card-subtitle">{html.escape(str(row.get('area_label', '')))} · {fmt_score(row.get('n_total'), 0)} professionisti</div>
          <div style="height:10px"></div>
          <div class="dapss-card-row"><span>Profili validi</span><span>{fmt_score(row.get('n_valid'), 0)}</span></div>
          <div class="dapss-card-row"><span>Completezza</span><span>{fmt_percent(row.get('completeness'), 0)}</span></div>
          <div class="dapss-card-row"><span>Cluster prevalente</span><span>{html.escape(cluster)}</span></div>
          <div class="dapss-card-row"><span>Perimetro</span><span>{html.escape(dimension_note)}</span></div>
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
          <div class="dapss-card-row"><span>Matricola</span><span>{html.escape(str(person.get('person_id', '—')))}</span></div>
          <div class="dapss-card-row"><span>Cluster</span><span>{html.escape(str(person.get('cluster_id', '') or '—'))}</span></div>
          <div class="dapss-card-row"><span>Dimensioni condivise</span><span>{fmt_score(shared, 0)}</span></div>
          <div class="dapss-card-row"><span>Completezza</span><span>{fmt_percent(person.get('completeness'), 0)}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _dimension_panel_html(
    dimension: str,
    subset: pd.DataFrame,
    levels: pd.Series,
    applicability: pd.Series,
    score: object,
) -> str:
    rows: list[str] = []
    for _, competency in subset.iterrows():
        code = str(competency["code"])
        if not bool(applicability.get(code, False)):
            continue
        raw_level = str(levels.get(code, "") or "")
        level = raw_level if raw_level in LEVEL_LABELS else ""
        css_level = level or "MISSING"
        displayed = level or "—"
        title = LEVEL_LABELS.get(level, "Non rilevato")
        rows.append(
            f"""
            <div class="dapss-fm-attribute" title="{html.escape(title)}">
              <span class="dapss-fm-code">{html.escape(code)}</span>
              <span class="dapss-fm-competency">{html.escape(str(competency['competency']))}</span>
              <span class="dapss-level dapss-level-mini level-{css_level}">{html.escape(displayed)}</span>
            </div>
            """
        )
    if not rows:
        return ""
    return f"""
      <section class="dapss-fm-family">
        <div class="dapss-fm-family-header">
          <h4>{html.escape(dimension)}</h4>
          <span>{fmt_score(score, 0)}<small>/100</small></span>
        </div>
        <div class="dapss-fm-family-body">{''.join(rows)}</div>
      </section>
    """


def fm_attribute_profile(
    catalog: pd.DataFrame,
    levels: pd.Series,
    applicability: pd.Series,
    dimension_scores: pd.Series,
    active_dimensions: Iterable[str],
    title: str,
    empty_message: str = "Nessuna famiglia di competenze attiva.",
) -> None:
    panels: list[str] = []
    active_set = list(active_dimensions)
    for dimension in active_set:
        subset = catalog[catalog["dimension"].eq(dimension)].sort_values("catalog_order")
        panel = _dimension_panel_html(
            dimension,
            subset,
            levels,
            applicability,
            dimension_scores.get(dimension, np.nan),
        )
        if panel:
            panels.append(panel)
    st.markdown(f'<div class="dapss-fm-section-title">{html.escape(title)}</div>', unsafe_allow_html=True)
    if not panels:
        st.markdown(f'<div class="dapss-fm-empty">{html.escape(empty_message)}</div>', unsafe_allow_html=True)
        return
    st.markdown('<div class="dapss-fm-grid">' + "".join(panels) + "</div>", unsafe_allow_html=True)


def attribute_grid(
    catalog: pd.DataFrame,
    levels: pd.Series,
    applicability: pd.Series,
    dimension_scores: pd.Series,
    active_dimensions: Iterable[str],
) -> None:
    """Alias compatibile: usa la nuova griglia in stile Football Manager."""
    fm_attribute_profile(
        catalog,
        levels,
        applicability,
        dimension_scores,
        active_dimensions,
        title="Competenze",
    )


def dimension_pills(dimensions: Iterable[str]) -> None:
    pills = "".join(f'<span class="dapss-pill">{html.escape(str(d))}</span>' for d in dimensions)
    st.markdown(pills, unsafe_allow_html=True)
