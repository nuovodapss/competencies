from __future__ import annotations

import base64
import html
import json
import math
import re
import textwrap
from functools import lru_cache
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



def _render_html(fragment: str) -> None:
    """Renderizza HTML compatto evitando che Markdown interpreti righe indentate come codice."""
    compact = textwrap.dedent(str(fragment)).strip()
    compact = re.sub(r">\s+<", "><", compact)
    st.html(compact)

def inject_css(app_root: Path) -> None:
    css = (app_root / "assets" / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>{css}</style>")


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


@lru_cache(maxsize=1)
def _badge_catalog() -> dict[str, dict]:
    catalog_path = Path(__file__).resolve().parents[1] / "assets" / "badges" / "catalog.json"
    if not catalog_path.exists():
        return {}
    try:
        return json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@lru_cache(maxsize=32)
def _badge_image_uri(filename: str) -> str:
    if not filename:
        return ""
    image_path = Path(__file__).resolve().parents[1] / "assets" / "badges" / filename
    if not image_path.exists():
        return ""
    mime = "image/png" if image_path.suffix.casefold() == ".png" else "image/jpeg"
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _split_badge_values(raw: object) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        return [str(item).strip() for item in raw if str(item).strip()]
    text = str(raw).strip()
    if not text or text.casefold() in {"nan", "none", "0"}:
        return []
    separator = ";" if ";" in text else ","
    return [item.strip() for item in text.split(separator) if item.strip()]


def extract_badge_records(person: Mapping | pd.Series) -> list[dict[str, str]]:
    """Restituisce badge risolti con etichetta, livello, data e immagine."""
    raw_records = person.get("badge_records_json") if hasattr(person, "get") else None
    if raw_records is not None:
        text = str(raw_records).strip()
        if text and text.casefold() not in {"nan", "none", "[]"}:
            try:
                parsed = json.loads(text)
                if isinstance(parsed, list):
                    return _normalise_badge_records(parsed)
            except (json.JSONDecodeError, TypeError):
                pass

    catalog = _badge_catalog()
    ids = _split_badge_values(person.get("badge_ids") if hasattr(person, "get") else None)
    labels = extract_badges(person)
    records: list[dict[str, str]] = []

    for index, badge_id in enumerate(ids):
        meta = catalog.get(badge_id, {})
        label = str(meta.get("label") or (labels[index] if index < len(labels) else badge_id))
        records.append({
            "id": badge_id,
            "label": label,
            "description": str(meta.get("description") or label),
            "image_uri": _badge_image_uri(str(meta.get("image") or "")),
        })

    assigned_labels = {record["label"].casefold() for record in records}
    for label in labels:
        if label.casefold() in assigned_labels:
            continue
        matched_id = next((
            badge_id for badge_id, meta in catalog.items()
            if str(meta.get("label", "")).casefold() == label.casefold()
        ), "")
        meta = catalog.get(matched_id, {})
        records.append({
            "id": matched_id or re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_"),
            "label": label,
            "description": str(meta.get("description") or label),
            "image_uri": _badge_image_uri(str(meta.get("image") or "")),
        })
    return records


def _normalise_badge_records(badges: Sequence[object] | None) -> list[dict[str, str]]:
    catalog = _badge_catalog()
    records: list[dict[str, str]] = []
    for item in list(badges or []):
        if isinstance(item, Mapping):
            record = dict(item)
            badge_id = str(record.get("id") or "")
            meta = catalog.get(badge_id, {})
            label = str(record.get("label") or meta.get("label") or badge_id)
            records.append({
                "id": badge_id,
                "badge_key": str(record.get("badge_key") or ""),
                "person_key": str(record.get("person_key") or ""),
                "label": label,
                "description": str(record.get("description") or meta.get("description") or label),
                "level": str(record.get("level") or ""),
                "assigned_date": str(record.get("assigned_date") or ""),
                "image_file": str(record.get("image_file") or ""),
                "image_uri": str(record.get("image_uri") or _badge_image_uri(str(meta.get("image") or ""))),
                "certified_level_number": str(record.get("certified_level_number") or ""),
                "certified_level_code": str(record.get("certified_level_code") or ""),
                "certified_level_label": str(record.get("certified_level_label") or ""),
                "certified_competency_count": str(record.get("certified_competency_count") or ""),
                "mapping_status": str(record.get("mapping_status") or ""),
                "structure": str(record.get("structure") or ""),
                "profession_label": str(record.get("profession_label") or ""),
            })
            continue
        label = str(item).strip()
        if not label:
            continue
        badge_id = next((
            key for key, meta in catalog.items()
            if key == label or str(meta.get("label", "")).casefold() == label.casefold()
        ), "")
        meta = catalog.get(badge_id, {})
        records.append({
            "id": badge_id or re.sub(r"[^a-z0-9]+", "_", label.casefold()).strip("_"),
            "label": str(meta.get("label") or label),
            "description": str(meta.get("description") or label),
            "level": "",
            "assigned_date": "",
            "image_file": "",
            "image_uri": _badge_image_uri(str(meta.get("image") or "")),
        })
    return records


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
    _render_html(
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
        """
    )


def kpi_card(label: str, value: str, note: str = "") -> None:
    _render_html(
        f"""
        <div class="dapss-kpi">
          <div class="dapss-kpi-label">{html.escape(label)}</div>
          <div class="dapss-kpi-value">{html.escape(value)}</div>
          <div class="dapss-kpi-note">{html.escape(note)}</div>
        </div>
        """
    )


def score_card(score: object, percentile: object, cohort_label: str, cohort_size: object) -> None:
    """Compatibilità con vecchie viste: non usata nelle nuove pagine principali."""
    _render_html(
        f"""
        <div class="dapss-score-card">
          <div class="dapss-score-number">{fmt_score(score, 0)}</div>
          <div class="dapss-score-unit">PUNTI / 100</div>
          <div class="dapss-percentile">P{fmt_score(percentile, 0)} · {html.escape(cohort_label)}</div>
          <div class="dapss-card-subtitle">coorte valida: {fmt_score(cohort_size, 0)}</div>
        </div>
        """
    )


def insight(text: str) -> None:
    _render_html(f'<div class="dapss-insight">{html.escape(text)}</div>')


def profile_identity_card(person: pd.Series) -> None:
    _render_html(
        f"""
        <div class="dapss-profile-identity">
          <div class="dapss-profile-kicker">PROFILO PROFESSIONALE</div>
          <div class="dapss-profile-name">{html.escape(str(person.get('full_name', '')))}</div>
          <div class="dapss-profile-id">MATRICOLA {html.escape(str(person.get('person_id', '—')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('profession_label', '')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('structure', '')))}</div>
          <div class="dapss-profile-meta">{html.escape(str(person.get('area_label', '')))}</div>
        </div>
        """
    )


def cluster_role_card(cluster_id: object, probability: object) -> None:
    cluster = str(cluster_id or "—")
    stars, filled = cluster_stars(probability)
    probability_text = fmt_percent(probability, 0)
    _render_html(
        f"""
        <div class="dapss-role-card">
          <div class="dapss-kpi-label">CLUSTER DI APPARTENENZA</div>
          <div class="dapss-role-name">{html.escape(cluster)}</div>
          <div class="dapss-role-stars" aria-label="Aderenza al cluster {filled} su 5">{stars}</div>
          <div class="dapss-role-note">Aderenza al cluster {html.escape(probability_text)}</div>
          <div class="dapss-role-disclaimer">Le stelle indicano coerenza con il profilo del cluster.</div>
        </div>
        """
    )


def certification_level_class(level: object, certified_code: object = "") -> str:
    level_text = str(level or "").strip().upper()
    code = str(certified_code or "").strip().upper()
    if level_text == "ARGENTO":
        return "cert-level-silver"
    if level_text == "BRONZO":
        return "cert-level-bronze"
    if level_text in {"ORO", "NESSUNO", ""} or code == "E":
        return "cert-level-gold"
    return "cert-level-neutral"


def certified_level_text(record: Mapping | dict) -> str:
    """Etichetta pubblica della certificazione: Gold, Silver o Bronze."""
    level = str(record.get("level") or record.get("badge_level") or "").strip().upper()
    if level == "ARGENTO":
        return "Silver"
    if level == "BRONZO":
        return "Bronze"
    return "Gold"


def _format_badge_date(value: object) -> str:
    text = str(value or "").strip()
    months = {
        "01": "Gennaio", "02": "Febbraio", "03": "Marzo", "04": "Aprile",
        "05": "Maggio", "06": "Giugno", "07": "Luglio", "08": "Agosto",
        "09": "Settembre", "10": "Ottobre", "11": "Novembre", "12": "Dicembre",
    }
    if re.fullmatch(r"\d{4}-\d{2}", text):
        year, month = text.split("-")
        return f"{months.get(month, month)} {year}"
    return text


def badge_shelf(badges: Sequence[object] | None = None, compact: bool = False) -> None:
    records = _normalise_badge_records(badges)
    if records:
        cards: list[str] = []
        for record in records:
            image = (
                f'<img src="{record["image_uri"]}" alt="{html.escape(record["label"])}">'
                if record.get("image_uri") else '<span class="dapss-badge-fallback">◆</span>'
            )
            level_class = certification_level_class(record.get("level"), record.get("certified_level_code"))
            details = " · ".join(
                item for item in (
                    certified_level_text(record),
                    _format_badge_date(record.get("assigned_date")),
                ) if item
            )
            detail_html = f'<small>{html.escape(details)}</small>' if details else ""
            cards.append(
                f'<div class="dapss-badge-medallion {level_class}" title="{html.escape(record["description"])}">'
                f'{image}<span>{html.escape(record["label"])}</span>{detail_html}</div>'
            )
        content = "".join(cards)
        note = f"{len(records)} badge attivi"
    else:
        content = '<span class="dapss-badge-empty">Nessun badge attivo</span>'
        note = "Spazio predisposto per badge e credential"
    css_class = " dapss-badge-shelf-compact" if compact else ""
    _render_html(
        f"""
        <div class="dapss-badge-shelf{css_class}">
          <div class="dapss-kpi-label">BADGE</div>
          <div class="dapss-badge-list">{content}</div>
          <div class="dapss-kpi-note">{html.escape(note)}</div>
        </div>
        """
    )


def certification_card(record: Mapping | pd.Series) -> None:
    label = str(record.get("label") or record.get("badge_name") or record.get("badge_id") or "Certificazione")
    description = str(record.get("description") or label)
    full_name = str(record.get("full_name") or "")
    structure = str(record.get("structure") or "")
    profession = str(record.get("profession_label") or record.get("profession_code") or "")
    level_class = certification_level_class(record.get("level") or record.get("badge_level"), record.get("certified_level_code"))
    level_text = certified_level_text(record)
    date_text = _format_badge_date(record.get("assigned_date"))
    count = str(record.get("certified_competency_count") or "").strip()
    image_uri = str(record.get("image_uri") or "")
    image = (
        f'<img src="{image_uri}" alt="{html.escape(label)}">'
        if image_uri else '<span class="dapss-badge-fallback">◆</span>'
    )
    count_text = f"{count} competenze certificate" if count else "Competenze collegate alla certificazione"
    _render_html(
        f"""
        <div class="dapss-certification-card {level_class}" title="{html.escape(description)}">
          <div class="dapss-certification-image">{image}</div>
          <div class="dapss-certification-body">
            <div class="dapss-certification-kicker">CERTIFICAZIONE</div>
            <div class="dapss-certification-title">{html.escape(label)}</div>
            <div class="dapss-certification-level">{html.escape(level_text)}</div>
            <div class="dapss-certification-person">{html.escape(full_name)}</div>
            <div class="dapss-certification-meta">{html.escape(profession)} · {html.escape(structure)}</div>
            <div class="dapss-certification-meta">Conseguita: {html.escape(date_text or '—')}</div>
            <div class="dapss-certification-count">{html.escape(count_text)}</div>
          </div>
        </div>
        """
    )



def clinical_profile_badge_card(
    record: Mapping | pd.Series | None,
    *,
    empty_note: str = "Nessun badge di profilo attribuito",
) -> None:
    if record is None or len(record) == 0:
        _render_html(
            f"""
            <div class="dapss-clinical-profile-card is-empty">
              <div class="dapss-kpi-label">PROFILO CLINICO</div>
              <div class="dapss-clinical-profile-empty">{html.escape(empty_note)}</div>
              <div class="dapss-kpi-note">Calcolo automatico sulle competenze specifiche valutate</div>
            </div>
            """
        )
        return

    badge_name = str(record.get("badge_name") or record.get("clinical_profile_badge_name") or "").strip()
    badge_level = str(record.get("badge_level_code") or record.get("clinical_profile_badge_level") or "").strip().upper()
    status = str(record.get("status") or record.get("clinical_profile_badge_status") or "").strip().upper()
    structure = str(record.get("structure") or record.get("clinical_profile_badge_structure") or "").strip()
    assigned = str(record.get("assigned_date") or record.get("clinical_profile_badge_assigned_date") or "").strip()
    image_uri = str(record.get("image_uri") or record.get("clinical_profile_badge_image_uri") or "").strip()

    evaluated = record.get("evaluated_specific_count")
    if evaluated in (None, ""):
        evaluated = record.get("clinical_profile_badge_evaluated_count")
    total = record.get("specific_competency_count")
    if total in (None, ""):
        total = record.get("clinical_profile_badge_specific_count")
    evaluated_pct = record.get("evaluated_specific_pct")
    if evaluated_pct in (None, ""):
        evaluated_pct = record.get("clinical_profile_badge_evaluated_pct")

    if not badge_name or status == "NESSUN_BADGE":
        _render_html(
            f"""
            <div class="dapss-clinical-profile-card is-empty">
              <div class="dapss-kpi-label">PROFILO CLINICO</div>
              <div class="dapss-clinical-profile-empty">Nessun badge attribuito</div>
              <div class="dapss-kpi-note">{html.escape(structure or 'Profilo corrente')}</div>
            </div>
            """
        )
        return

    image = (
        f'<img src="{image_uri}" alt="{html.escape(badge_name)}">'
        if image_uri else '<span class="dapss-badge-fallback">◆</span>'
    )
    coverage = ""
    if evaluated not in (None, "") and total not in (None, ""):
        coverage = f"{fmt_score(evaluated, 0)}/{fmt_score(total, 0)} specifiche valutate"
        if evaluated_pct not in (None, ""):
            coverage += f" · {fmt_percent(evaluated_pct, 0)}"

    _render_html(
        f"""
        <div class="dapss-clinical-profile-card level-{html.escape(badge_level or 'NA')}">
          <div class="dapss-kpi-label">BADGE DI PROFILO CLINICO</div>
          <div class="dapss-clinical-profile-main">
            <div class="dapss-clinical-profile-image">{image}</div>
            <div class="dapss-clinical-profile-body">
              <div class="dapss-clinical-profile-name">{html.escape(badge_name)}</div>
              <div class="dapss-clinical-profile-status">Profilo corrente</div>
              <div class="dapss-clinical-profile-meta">{html.escape(structure)}</div>
              <div class="dapss-clinical-profile-meta">{html.escape(coverage)}</div>
              <div class="dapss-clinical-profile-meta">Attribuito: {html.escape(assigned or '—')}</div>
            </div>
          </div>
        </div>
        """
    )


def clinical_profile_history_card(record: Mapping | pd.Series) -> None:
    badge_name = str(record.get("badge_name") or "Profilo clinico")
    status = str(record.get("status") or "").strip().upper()
    structure = str(record.get("structure") or "")
    assigned = str(record.get("assigned_date") or "")
    exit_date = str(record.get("exit_date") or "")
    valid_until = str(record.get("valid_until") or "")
    image_uri = str(record.get("image_uri") or "")
    image = (
        f'<img src="{image_uri}" alt="{html.escape(badge_name)}">'
        if image_uri else '<span class="dapss-badge-fallback">◆</span>'
    )
    status_label = "Pregresso valido" if status == "PREGRESSO_VALIDO" else "Storico"
    validity = (
        f"Valido fino al {valid_until}"
        if status == "PREGRESSO_VALIDO" and valid_until
        else "Valore storico"
    )
    _render_html(
        f"""
        <div class="dapss-clinical-history-card">
          <div class="dapss-clinical-history-image">{image}</div>
          <div>
            <div class="dapss-clinical-history-title">{html.escape(badge_name)} · {html.escape(status_label)}</div>
            <div class="dapss-clinical-history-meta">{html.escape(structure)}</div>
            <div class="dapss-clinical-history-meta">Attribuito {html.escape(assigned or '—')} · uscita {html.escape(exit_date or '—')}</div>
            <div class="dapss-clinical-history-validity">{html.escape(validity)}</div>
          </div>
        </div>
        """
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
    _render_html(
        f'<div class="dapss-dimension-overview-grid" style="--dapss-grid-cols:{int(columns)}">'
        + "".join(items)
        + "</div>"
    )


def professional_card(
    person: pd.Series,
    transversal_scores: Mapping[str, object] | pd.Series,
    badges: Sequence[str] | None = None,
) -> None:
    cluster = str(person.get("cluster_id", "") or "—")
    badge_records = (
        _normalise_badge_records(badges)
        if badges is not None
        else extract_badge_records(person)
    )
    badge_html = ""
    if badge_records:
        badge_items: list[str] = []
        for record in badge_records[:3]:
            image = (
                f'<img src="{record["image_uri"]}" alt="{html.escape(record["label"])}">'
                if record.get("image_uri") else '<span class="dapss-badge-fallback">◆</span>'
            )
            level = str(record.get("level") or "").strip()
            level_class = certification_level_class(level, record.get("certified_level_code"))
            compact_label = f'{record["label"]} · {certified_level_text(record)}'
            badge_items.append(
                f'<span class="dapss-roster-badge {level_class}" title="{html.escape(record["description"])}">'
                f'{image}<span>{html.escape(compact_label)}</span></span>'
            )
        badge_html = '<div class="dapss-roster-badges">' + "".join(badge_items) + "</div>"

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

    _render_html(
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
        """
    )


def department_card(row: pd.Series, active_dimension_count: int | None = None) -> None:
    cluster = str(row.get("prevalent_cluster", "") or "—")
    dimension_note = (
        f"{fmt_score(active_dimension_count, 0)} dimensioni attive"
        if active_dimension_count is not None
        else f"{fmt_score(row.get('n_valid'), 0)} profili validi"
    )
    _render_html(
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
        """
    )


def similarity_card(person: pd.Series, similarity: object, shared: object) -> None:
    _render_html(
        f"""
        <div class="dapss-card">
          <div class="dapss-card-title">{html.escape(str(person.get('full_name', '')))}</div>
          <div class="dapss-card-value">{fmt_score(similarity, 1)}<small>/100</small></div>
          <div class="dapss-card-subtitle">{html.escape(str(person.get('structure', '')))}</div>
          <div style="height:10px"></div>
          <div class="dapss-card-row"><span>Matricola</span><span>{html.escape(str(person.get('person_id', '—')))}</span></div>
          <div class="dapss-card-row"><span>Cluster</span><span>{html.escape(str(person.get('cluster_id', '') or '—'))}</span></div>
          <div class="dapss-card-row"><span>Dimensioni condivise</span><span>{fmt_score(shared, 0)}</span></div>
          <div class="dapss-card-row"><span>Completezza</span><span>{fmt_percent(person.get('completeness'), 0)}</span></div>
        </div>
        """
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
    _render_html(f'<div class="dapss-fm-section-title">{html.escape(title)}</div>')
    if not panels:
        _render_html(f'<div class="dapss-fm-empty">{html.escape(empty_message)}</div>')
        return
    _render_html('<div class="dapss-fm-grid">' + "".join(panels) + "</div>")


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
    _render_html(pills)
