from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from datetime import date, datetime
from typing import Iterable, Sequence

import numpy as np
import pandas as pd
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from utils.snapshot import SnapshotData

GREEN = colors.HexColor("#0F7A4B")
GREEN_LIGHT = colors.HexColor("#E7F6EE")
TEXT = colors.HexColor("#173126")
MUTED = colors.HexColor("#5E7368")
BORDER = colors.HexColor("#DCE9E2")
PALE = colors.HexColor("#F7FAF8")
WARNING = colors.HexColor("#D9A441")
GOLD = colors.HexColor("#B78900")
SILVER = colors.HexColor("#7D8790")
BRONZE = colors.HexColor("#A56635")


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


def _short_dimension(dimension: str) -> str:
    return SHORT_DIMENSION_LABELS.get(str(dimension), str(dimension))


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "DapssTitle", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=23, leading=25, textColor=TEXT, spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "DapssSubtitle", parent=base["Normal"], fontName="Helvetica",
            fontSize=9, leading=12, textColor=MUTED, spaceAfter=8,
        ),
        "h1": ParagraphStyle(
            "DapssH1", parent=base["Heading1"], fontName="Helvetica-Bold",
            fontSize=15, leading=18, textColor=TEXT, spaceBefore=8, spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "DapssH2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=11, leading=13, textColor=TEXT, spaceBefore=6, spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "DapssBody", parent=base["BodyText"], fontName="Helvetica",
            fontSize=8, leading=10, textColor=TEXT,
        ),
        "small": ParagraphStyle(
            "DapssSmall", parent=base["BodyText"], fontName="Helvetica",
            fontSize=6.8, leading=8.2, textColor=TEXT,
        ),
        "mono": ParagraphStyle(
            "DapssMono", parent=base["BodyText"], fontName="Courier-Bold",
            fontSize=7.2, leading=8.5, textColor=GREEN,
        ),
        "center": ParagraphStyle(
            "DapssCenter", parent=base["BodyText"], alignment=TA_CENTER,
            fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=TEXT,
        ),
        "right": ParagraphStyle(
            "DapssRight", parent=base["BodyText"], alignment=TA_RIGHT,
            fontName="Helvetica", fontSize=7, leading=9, textColor=MUTED,
        ),
    }


def _fmt(value: object, digits: int = 0, suffix: str = "", missing: str = "—") -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return missing
    if not np.isfinite(number):
        return missing
    return f"{number:.{digits}f}{suffix}"


def _footer(canvas, doc, snapshot: SnapshotData):
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.line(doc.leftMargin, 12 * mm, doc.pagesize[0] - doc.rightMargin, 12 * mm)
    canvas.setFont("Helvetica", 6.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 8 * mm, f"Uso interno · {snapshot.snapshot_id}")
    canvas.drawRightString(
        doc.pagesize[0] - doc.rightMargin,
        8 * mm,
        f"Pagina {doc.page} · generato {datetime.now().strftime('%d/%m/%Y %H:%M')}",
    )
    canvas.restoreState()


def _doc(buffer: io.BytesIO, pagesize=A4):
    return SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=13 * mm,
        bottomMargin=17 * mm,
        title="Competenze DAPSS",
        author="DAPSS",
    )


def _header(title: str, subtitle: str, styles: dict) -> list:
    return [
        Paragraph("COMPETENZE DAPSS", styles["mono"]),
        Paragraph(title, styles["title"]),
        Paragraph(subtitle, styles["subtitle"]),
        Table([[""]], colWidths=[100 * mm], rowHeights=[1.2 * mm], style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), GREEN),
        ])),
        Spacer(1, 5 * mm),
    ]


def _kpi_table(kpis: list[tuple[str, str, str]], styles: dict, total_width: float) -> Table:
    cells = []
    for label, value, note in kpis:
        cells.append([
            Paragraph(label.upper(), styles["small"]),
            Paragraph(value, ParagraphStyle(
                f"KPI{label}", parent=styles["center"], fontSize=19, leading=20,
                textColor=GREEN,
            )),
            Paragraph(note, styles["small"]),
        ])
    row = [Table([[item] for item in cell], colWidths=[total_width / len(kpis) - 6 * mm], style=TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), .6, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ])) for cell in cells]
    return Table([row], colWidths=[total_width / len(kpis)] * len(kpis), style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))


def _bar_chart(labels: list[str], values: list[float], width: float = 160 * mm, height: float | None = None) -> Drawing:
    height = height or max(55 * mm, len(labels) * 7 * mm)
    drawing = Drawing(width, height)
    chart = HorizontalBarChart()
    chart.x = 48 * mm
    chart.y = 10 * mm
    chart.width = width - 55 * mm
    chart.height = height - 17 * mm
    chart.data = [[float(v) if np.isfinite(v) else 0.0 for v in values]]
    chart.categoryAxis.categoryNames = labels
    chart.categoryAxis.labels.fontName = "Helvetica"
    chart.categoryAxis.labels.fontSize = 6.5
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = 100
    chart.valueAxis.valueStep = 20
    chart.valueAxis.labels.fontName = "Helvetica"
    chart.valueAxis.labels.fontSize = 6
    chart.bars[0].fillColor = GREEN
    chart.bars[0].strokeColor = colors.white
    drawing.add(chart)
    return drawing


def _table(data: list[list], col_widths: list[float], header: bool = True, font_size: float = 7) -> Table:
    style = [
        ("GRID", (0, 0), (-1, -1), .35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), font_size),
        ("TEXTCOLOR", (0, 0), (-1, -1), TEXT),
        ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, PALE]),
    ]
    if header:
        style.extend([
            ("BACKGROUND", (0, 0), (-1, 0), GREEN),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ])
    return Table(data, colWidths=col_widths, repeatRows=1 if header else 0, style=TableStyle(style))


def _person_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    matches = snapshot.professionals[snapshot.professionals["person_key"].eq(person_key)]
    if matches.empty:
        raise KeyError(person_key)
    return matches.iloc[0]


def _dimension_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    matches = snapshot.dimension_scores[snapshot.dimension_scores["person_key"].eq(person_key)]
    return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


def _level_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    # PDF presentation follows the same person-centric rule as the UI.
    return snapshot.competency_level_row(person_key, portfolio=True)


def _applicability_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    matches = snapshot.applicability[snapshot.applicability["person_key"].eq(person_key)]
    return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


def _active_dimensions(snapshot: SnapshotData, profession_code: str, structure: str) -> list[str]:
    mapping = snapshot.structure_mapping[
        snapshot.structure_mapping["profession_code"].eq(profession_code)
        & snapshot.structure_mapping["structure"].eq(structure)
    ]
    if mapping.empty:
        return []
    raw = str(mapping.iloc[0].get("active_dimensions", "") or "")
    requested = [item.strip() for item in raw.split(";") if item.strip()]
    catalog = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession_code)
    ].sort_values("catalog_order")
    order = catalog["dimension"].drop_duplicates().tolist()
    return [dimension for dimension in order if dimension in requested]


def _dimension_summary(
    snapshot: SnapshotData,
    profession_code: str,
    professionals: pd.DataFrame,
) -> pd.DataFrame:
    catalog = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession_code)
    ].sort_values("catalog_order")
    types = catalog.drop_duplicates("dimension").set_index("dimension")["type"].to_dict()
    scores = snapshot.dimension_scores[
        snapshot.dimension_scores["person_key"].isin(professionals["person_key"])
    ]
    rows = []
    for order, dimension in enumerate(catalog["dimension"].drop_duplicates().tolist()):
        if dimension not in scores.columns:
            continue
        values = pd.to_numeric(scores[dimension], errors="coerce").dropna()
        if values.empty:
            continue
        rows.append({
            "dimension": dimension,
            "score": float(values.median()),
            "valid": int(values.size),
            "type": types.get(dimension, "Specifica"),
            "order": order,
        })
    return pd.DataFrame(rows, columns=["dimension", "score", "valid", "type", "order"])


def _cluster_stars(probability: object) -> str:
    try:
        value = float(probability)
    except (TypeError, ValueError):
        return "-----"
    if not np.isfinite(value):
        return "-----"
    filled = int(np.clip(np.floor((value + 10.0) / 20.0), 0, 5))
    return "*" * filled + "-" * (5 - filled)


def _badge_records(person: pd.Series) -> list[dict]:
    raw = person.get("badge_records_json")
    if raw is not None:
        text = str(raw).strip()
        if text and text.casefold() not in {"nan", "none", "[]"}:
            try:
                records = json.loads(text)
                if isinstance(records, list):
                    return [record for record in records if isinstance(record, dict)]
            except (json.JSONDecodeError, TypeError):
                pass
    labels = []
    for key in ("badge_labels", "badges", "badge"):
        value = person.get(key)
        text = str(value or "").strip()
        if text and text.casefold() not in {"nan", "none", "0"}:
            separator = ";" if ";" in text else ","
            labels = [item.strip() for item in text.split(separator) if item.strip()]
            break
    return [{"label": label, "level": "", "assigned_date": "", "image_uri": ""} for label in labels]


def _badge_count(person: pd.Series) -> int:
    return len(_badge_records(person))


def _badge_labels(person: pd.Series) -> list[str]:
    result = []
    for record in _badge_records(person):
        label = str(record.get("label") or record.get("id") or "Badge")
        level = str(record.get("level") or "").strip()
        date = str(record.get("assigned_date") or "").strip()
        details = [value for value in (_certification_tier_label(level), date) if value]
        result.append(label + (f" ({' · '.join(details)})" if details else ""))
    return result


def _badge_table(person: pd.Series, styles: dict) -> Table | None:
    records = _badge_records(person)
    if not records:
        return None
    rows = []
    for record in records:
        image_flowable = Paragraph("◆", styles["center"])
        image_uri = str(record.get("image_uri") or "")
        if image_uri.startswith("data:") and ";base64," in image_uri:
            try:
                payload = base64.b64decode(image_uri.split(",", 1)[1])
                image_flowable = Image(io.BytesIO(payload), width=18 * mm, height=18 * mm)
            except (ValueError, TypeError):
                pass
        label = str(record.get("label") or record.get("id") or "Badge")
        level = str(record.get("level") or "").strip()
        date = _format_certification_date(record.get("assigned_date"))
        rows.append([
            image_flowable,
            Paragraph(label, styles["body"]),
            Paragraph(_certification_tier_label(level), styles["center"]),
            Paragraph(date or "—", styles["center"]),
        ])
    table = Table([["", "Badge", "Fascia", "Assegnazione"], *rows], colWidths=[24 * mm, 92 * mm, 28 * mm, 36 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), GREEN),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("ALIGN", (1, 1), (1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), .35, BORDER),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _dimension_competency_table(
    catalog: pd.DataFrame,
    dimension: str,
    levels: pd.Series,
    applicability: pd.Series,
    styles: dict,
) -> Table | None:
    subset = catalog[catalog["dimension"].eq(dimension)].sort_values("catalog_order")
    active = subset[subset["code"].map(lambda code: bool(applicability.get(code, False)))]
    if active.empty:
        return None
    data = [["Codice", "Competenza", "Livello"]]
    for _, row in active.iterrows():
        level = str(levels.get(row["code"], "") or "—")
        data.append([
            Paragraph(str(row["code"]), styles["mono"]),
            Paragraph(str(row["competency"]), styles["small"]),
            Paragraph(level, styles["center"]),
        ])
    return _table(data, [22 * mm, 135 * mm, 20 * mm], font_size=6.5)



def _format_certification_date(value: object) -> str:
    text = str(value or "").strip()
    months = {
        "01": "Gennaio", "02": "Febbraio", "03": "Marzo", "04": "Aprile",
        "05": "Maggio", "06": "Giugno", "07": "Luglio", "08": "Agosto",
        "09": "Settembre", "10": "Ottobre", "11": "Novembre", "12": "Dicembre",
    }
    if len(text) == 7 and text[4] == "-":
        year, month = text.split("-", 1)
        return f"{months.get(month, month)} {year}"
    return text or "—"


def _certification_tier_label(level: object) -> str:
    level_text = str(level or "").strip().upper()
    if level_text == "ARGENTO":
        return "Silver"
    if level_text == "BRONZO":
        return "Bronze"
    return "Gold"


def _certification_color(level: object, certified_code: object = ""):
    level_text = str(level or "").strip().upper()
    code = str(certified_code or "").strip().upper()
    if level_text == "ARGENTO":
        return SILVER
    if level_text == "BRONZO":
        return BRONZE
    if level_text in {"ORO", "NESSUNO", ""} or code == "E":
        return GOLD
    return GREEN


def _certification_assignment(snapshot: SnapshotData, badge_key: str) -> pd.Series:
    matches = snapshot.badge_assignments[
        snapshot.badge_assignments["badge_key"].astype(str).eq(str(badge_key))
    ]
    if matches.empty:
        raise KeyError(f"Certificazione non trovata: {badge_key}")
    return matches.iloc[0]


def _badge_meta(snapshot: SnapshotData, badge_id: str) -> pd.Series:
    matches = snapshot.badge_catalog[
        snapshot.badge_catalog["badge_id"].astype(str).eq(str(badge_id))
    ]
    return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


def _certified_rows(snapshot: SnapshotData, person_key: str, badge_id: str | None = None) -> pd.DataFrame:
    frame = snapshot.certified_competencies
    if frame.empty:
        return frame.copy()
    selected = frame[frame["person_key"].astype(str).eq(str(person_key))].copy()
    if badge_id:
        selected = selected[selected["badge_id"].astype(str).eq(str(badge_id))]
    return selected.sort_values(["dimension", "code"])


def _personal_active_dimensions(
    snapshot: SnapshotData,
    profession_code: str,
    structure: str,
    person_key: str,
) -> list[str]:
    active = _active_dimensions(snapshot, profession_code, structure)
    certified = _certified_rows(snapshot, person_key)
    for dimension in certified.get("dimension", pd.Series(dtype=object)).dropna().astype(str):
        if dimension and dimension not in active:
            active.append(dimension)
    return active


def certification_pdf(snapshot: SnapshotData, badge_key: str) -> bytes:
    assignment = _certification_assignment(snapshot, badge_key)
    if str(assignment.get("status", "ATTIVO")).strip().upper() != "ATTIVO":
        raise ValueError("La certificazione non è attiva.")
    badge_id = str(assignment.get("badge_id", ""))
    meta = _badge_meta(snapshot, badge_id)
    badge_name = str(meta.get("name") or badge_id)
    person_name = str(
        assignment.get("full_name")
        or f"{assignment.get('name', '')} {assignment.get('surname', '')}"
    ).strip()
    profession = str(assignment.get("profession_label") or assignment.get("profession_code") or "")
    structure = str(assignment.get("structure") or "")
    assigned_date = _format_certification_date(assignment.get("assigned_date"))
    tier = _certification_tier_label(assignment.get("level"))
    tier_color = _certification_color(assignment.get("level"), assignment.get("certified_level_code"))

    buffer = io.BytesIO()
    page_width, page_height = landscape(A4)
    canvas = pdfcanvas.Canvas(buffer, pagesize=(page_width, page_height))
    canvas.setTitle(f"Certificazione {badge_name} - {person_name}")
    canvas.setAuthor("ASST di Cremona - DAPSS")

    canvas.setFillColor(colors.white)
    canvas.rect(0, 0, page_width, page_height, fill=1, stroke=0)

    # Cornice istituzionale, identica per tutte le certificazioni.
    canvas.setStrokeColor(GREEN)
    canvas.setLineWidth(2.4)
    canvas.roundRect(
        12 * mm, 12 * mm, page_width - 24 * mm, page_height - 24 * mm,
        8 * mm, fill=0, stroke=1,
    )
    canvas.setStrokeColor(GREEN_LIGHT)
    canvas.setLineWidth(0.9)
    canvas.roundRect(
        16 * mm, 16 * mm, page_width - 32 * mm, page_height - 32 * mm,
        6 * mm, fill=0, stroke=1,
    )

    # Titolo e anagrafica centrati.
    canvas.setFillColor(GREEN)
    canvas.setFont("Helvetica-Bold", 25)
    canvas.drawCentredString(page_width / 2, 172 * mm, "CERTIFICAZIONE DI COMPETENZA")
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 11)
    canvas.drawCentredString(page_width / 2, 160 * mm, "Si certifica che")

    canvas.setFillColor(TEXT)
    canvas.setFont("Helvetica-Bold", 28)
    canvas.drawCentredString(page_width / 2, 145 * mm, person_name.upper())
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 10.5)
    canvas.drawCentredString(
        page_width / 2,
        134 * mm,
        f"Professione: {profession}   |   Struttura: {structure}",
    )

    # Blocco centrale bilanciato: badge a sinistra, certificazione a destra.
    image_file = str(assignment.get("image_file") or "")
    image_payload = snapshot.badge_assets.get(image_file, b"")
    badge_size = 59 * mm
    badge_x = 55 * mm
    badge_y = 55 * mm
    if image_payload:
        canvas.drawImage(
            ImageReader(io.BytesIO(image_payload)),
            badge_x,
            badge_y,
            width=badge_size,
            height=badge_size,
            preserveAspectRatio=True,
            mask="auto",
            anchor="c",
        )

    info_center = 202 * mm
    canvas.setFillColor(GREEN)
    canvas.setFont("Helvetica-Bold", 22)
    canvas.drawCentredString(info_center, 105 * mm, badge_name.upper())
    canvas.setStrokeColor(GREEN)
    canvas.setLineWidth(1.1)
    canvas.line(145 * mm, 98 * mm, 259 * mm, 98 * mm)

    canvas.setFillColor(tier_color)
    canvas.setFont("Helvetica-Bold", 19)
    canvas.drawCentredString(info_center, 84 * mm, tier.upper())
    canvas.setFillColor(TEXT)
    canvas.setFont("Helvetica", 12)
    canvas.drawCentredString(info_center, 70 * mm, f"Conseguita: {assigned_date}")

    # Logo istituzionale ridotto a un quarto della dimensione precedente.
    logo_name = str(
        snapshot.manifest.get("certificates", {}).get(
            "logo_asset", "ASST_CREMONA_SISTEMA_SOCIO_SANITARIO.png"
        )
    )
    logo_payload = snapshot.brand_assets.get(logo_name, b"")
    if logo_payload:
        canvas.drawImage(
            ImageReader(io.BytesIO(logo_payload)),
            24 * mm,
            23 * mm,
            width=18 * mm,
            height=10 * mm,
            preserveAspectRatio=True,
            mask="auto",
            anchor="sw",
        )

    signature_center = page_width - 60 * mm
    canvas.setFillColor(TEXT)
    canvas.setFont("Helvetica-Bold", 9.5)
    canvas.drawCentredString(signature_center, 43 * mm, "Il Direttore DAPSS")
    canvas.setStrokeColor(TEXT)
    canvas.setLineWidth(0.7)
    canvas.line(signature_center - 28 * mm, 31 * mm, signature_center + 28 * mm, 31 * mm)

    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7)
    canvas.drawCentredString(
        page_width / 2,
        20 * mm,
        f"Data di stampa: {date.today().strftime('%d/%m/%Y')}",
    )
    canvas.save()
    return buffer.getvalue()


def certifications_zip(snapshot: SnapshotData, badge_keys: Sequence[str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for badge_key in badge_keys:
            assignment = _certification_assignment(snapshot, badge_key)
            surname = re.sub(r"[^A-Za-z0-9]+", "_", str(assignment.get("surname") or "Professionista")).strip("_")
            name = re.sub(r"[^A-Za-z0-9]+", "_", str(assignment.get("name") or "")).strip("_")
            badge_id = re.sub(r"[^A-Za-z0-9]+", "_", str(assignment.get("badge_id") or "CERTIFICAZIONE")).strip("_")
            archive.writestr(
                f"Certificazione_{badge_id}_{surname}_{name}.pdf",
                certification_pdf(snapshot, str(badge_key)),
            )
    return buffer.getvalue()


def _clinical_profile_badge_table(snapshot: SnapshotData, person_key: str, styles: dict) -> Table | None:
    row = snapshot.clinical_profile_badge_row(person_key)
    if row.empty or str(row.get("status") or "") != "ATTIVO" or not str(row.get("badge_id") or ""):
        return None
    filename = str(row.get("image_file") or "")
    payload = (getattr(snapshot, "clinical_profile_badge_assets", {}) or {}).get(filename, b"")
    image_cell = ""
    if payload:
        image_cell = Image(io.BytesIO(payload), width=22 * mm, height=22 * mm)
    coverage = (
        f"{_fmt(row.get('evaluated_specific_count'), 0)}/"
        f"{_fmt(row.get('specific_competency_count'), 0)} specifiche valutate"
    )
    data = [[
        image_cell,
        Paragraph(
            f"<b>{row.get('badge_name', '')}</b><br/>"
            f"{row.get('structure', '')}<br/>"
            f"{coverage}<br/>"
            f"Attribuito: {row.get('assigned_date', '—')}",
            styles["small"],
        ),
    ]]
    table = Table(data, colWidths=[28 * mm, 154 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#BFD9CC")),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FBF9")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return table


def professional_pdf(snapshot: SnapshotData, person_key: str) -> bytes:
    styles = _styles()
    person = _person_row(snapshot, person_key)
    dims = _dimension_row(snapshot, person_key)
    levels = _level_row(snapshot, person_key)
    applicability = _applicability_row(snapshot, person_key)
    profession = str(person["profession_code"])
    catalog = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession)
    ].sort_values("catalog_order")
    active_dimensions = _personal_active_dimensions(snapshot, profession, str(person["structure"]), person_key)
    transversal_dimensions = catalog.loc[
        catalog["type"].eq("Trasversale"), "dimension"
    ].drop_duplicates().tolist()
    trans_dims = [dimension for dimension in transversal_dimensions if dimension in active_dimensions]
    specific_dims = [dimension for dimension in active_dimensions if dimension not in trans_dims]

    buffer = io.BytesIO()
    doc = _doc(buffer, A4)
    story = _header(
        str(person["full_name"]),
        (
            f"Matricola {person.get('person_id', '—')} · {person['profession_label']} · "
            f"{person['structure']} · {person['area_label']}"
        ),
        styles,
    )
    story.append(_kpi_table([
        (
            "Completezza",
            _fmt(person["completeness"], 0, "%"),
            f"{_fmt(person['valid_applicable'])}/{_fmt(person['applicable_count'])} competenze",
        ),
        ("Cluster", str(person.get("cluster_id") or "—"), "profilo di appartenenza"),
        (
            "Aderenza cluster",
            _cluster_stars(person.get("cluster_probability")),
            _fmt(person.get("cluster_probability"), 0, "%"),
        ),
        ("Certificazioni", _fmt(_badge_count(person)), ", ".join(_badge_labels(person)) or "nessuna certificazione attiva"),
    ], styles, 182 * mm))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph(
        "Le stelle indicano la coerenza con il profilo del cluster e non una valutazione di performance.",
        styles["subtitle"],
    ))

    profile_badge_table = _clinical_profile_badge_table(snapshot, person_key, styles)
    if profile_badge_table is not None:
        story.append(Paragraph("Badge di Profilo Clinico", styles["h1"]))
        story.append(profile_badge_table)
        story.append(Spacer(1, 4 * mm))

    badge_table = _badge_table(person, styles)
    if badge_table is not None:
        story.append(Paragraph("Certificazioni", styles["h1"]))
        story.append(badge_table)
        story.append(Spacer(1, 4 * mm))

    certified = _certified_rows(snapshot, person_key)
    if not certified.empty:
        certified_data = [["Codice", "Competenza certificata", "Livello", "Certificazione"]]
        for _, certified_row in certified.iterrows():
            certified_data.append([
                Paragraph(str(certified_row.get("code", "")), styles["mono"]),
                Paragraph(str(certified_row.get("competency", "")), styles["small"]),
                Paragraph(
                    f"{certified_row.get('certified_level_code', '')} - {certified_row.get('certified_level_label', '')}",
                    styles["center"],
                ),
                Paragraph(str(certified_row.get("badge_name", "")), styles["small"]),
            ])
        story.append(Paragraph("Competenze certificate", styles["h1"]))
        story.append(_table(certified_data, [20 * mm, 92 * mm, 34 * mm, 36 * mm], font_size=6.3))
        story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("Competenze trasversali", styles["h1"]))
    for dimension in trans_dims:
        table = _dimension_competency_table(catalog, dimension, levels, applicability, styles)
        if table is None:
            continue
        story.append(KeepTogether([
            Paragraph(f"{dimension} · {_fmt(dims.get(dimension), 0)}/100", styles["h2"]),
            table,
            Spacer(1, 3 * mm),
        ]))

    if specific_dims:
        story.append(PageBreak())
        story.append(Paragraph("Competenze specifiche attive", styles["h1"]))
        for dimension in specific_dims:
            table = _dimension_competency_table(catalog, dimension, levels, applicability, styles)
            if table is None:
                continue
            story.append(KeepTogether([
                Paragraph(f"{dimension} · {_fmt(dims.get(dimension), 0)}/100", styles["h2"]),
                table,
                Spacer(1, 3 * mm),
            ]))

    evaluated_levels = {"N", "PAV", "C", "A", "E"}
    inactive_specific = catalog[
        catalog["type"].ne("Trasversale")
        & catalog["code"].map(
            lambda code: str(levels.get(code, "") or "") in evaluated_levels
            and not bool(applicability.get(code, False))
        )
    ].copy()
    historical_dims = inactive_specific["dimension"].drop_duplicates().tolist()
    if historical_dims:
        historical_applicability = applicability.copy()
        for code in inactive_specific["code"].astype(str):
            historical_applicability.loc[code] = True
        story.append(PageBreak())
        story.append(Paragraph(
            "Competenze specifiche nel portfolio · fuori dal perimetro attuale",
            styles["h1"],
        ))
        story.append(Paragraph(
            "Livelli già valutati appartenenti al professionista. Non incidono sui "
            "punteggi e sulla completezza della struttura corrente.",
            styles["subtitle"],
        ))
        for dimension in historical_dims:
            table = _dimension_competency_table(
                catalog, dimension, levels, historical_applicability, styles
            )
            if table is None:
                continue
            story.append(KeepTogether([
                Paragraph(dimension, styles["h2"]),
                table,
                Spacer(1, 3 * mm),
            ]))

    similarity = snapshot.similarity[
        snapshot.similarity["person_key"].eq(person_key)
    ].sort_values("rank").head(3)
    if not similarity.empty:
        story.append(PageBreak())
        story.append(Paragraph("Professionisti più simili", styles["h1"]))
        ranking = similarity.merge(
            snapshot.professionals[["person_key", "person_id", "full_name", "structure", "cluster_id"]].rename(
                columns={"person_key": "neighbor_key"}
            ),
            on="neighbor_key",
            how="left",
        )
        sim_data = [["Matricola", "Profilo", "Struttura", "Cluster", "Affinità /100", "Dimensioni"]]
        for _, row in ranking.iterrows():
            sim_data.append([
                str(row.get("person_id") or "—"),
                Paragraph(str(row["full_name"]), styles["small"]),
                Paragraph(str(row["structure"]), styles["small"]),
                str(row.get("cluster_id") or "—"),
                _fmt(row["similarity"], 1),
                _fmt(row.get("shared_dimensions"), 0),
            ])
        story.append(_table(sim_data, [22 * mm, 46 * mm, 46 * mm, 18 * mm, 25 * mm, 25 * mm]))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()


def department_pdf(snapshot: SnapshotData, profession_code: str, structure: str) -> bytes:
    styles = _styles()
    roster = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
        & snapshot.professionals["structure"].eq(structure)
    ].copy()
    if roster.empty:
        raise ValueError(f"Nessun professionista in {structure}")
    stats = snapshot.department_stats[
        snapshot.department_stats["profession_code"].eq(profession_code)
        & snapshot.department_stats["structure"].eq(structure)
    ].iloc[0]
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(profession_code)]
    trans_dims = catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()
    active_dims = _active_dimensions(snapshot, profession_code, structure)
    dim_frame = snapshot.dimension_scores[
        snapshot.dimension_scores["person_key"].isin(roster["person_key"])
    ]

    buffer = io.BytesIO()
    doc = _doc(buffer, landscape(A3))
    story = _header(
        f"Rosa reparto · {structure}",
        f"{roster['profession_label'].iloc[0]} · {stats['area_label']}",
        styles,
    )
    story.append(_kpi_table([
        ("Professionisti", _fmt(stats["n_total"]), f"{_fmt(stats['n_valid'])} profili validi"),
        ("Completezza", _fmt(stats["completeness"], 0, "%"), "media reparto"),
        ("Cluster prevalente", str(stats.get("prevalent_cluster") or "—"), "profilo descrittivo"),
        ("Dimensioni attive", _fmt(len(active_dims)), f"{len(trans_dims)} trasversali"),
    ], styles, 380 * mm))

    story += [Spacer(1, 5 * mm), Paragraph("Mediana delle competenze trasversali /100", styles["h1"])]
    medians = [float(pd.to_numeric(dim_frame[dimension], errors="coerce").median()) for dimension in trans_dims]
    story.append(_bar_chart(trans_dims, medians, width=360 * mm, height=75 * mm))

    story.append(Paragraph("Rosa professionale", styles["h1"]))
    matrix = roster[["person_key", "person_id", "full_name", "cluster_id", "completeness"]].merge(
        dim_frame[["person_key"] + trans_dims],
        on="person_key",
        how="left",
    ).sort_values("full_name")
    data = [["Matricola", "Professionista", "Cluster", "Completezza"] + [_short_dimension(d) for d in trans_dims]]
    for _, row in matrix.iterrows():
        data.append([
            str(row.get("person_id") or "—"),
            Paragraph(str(row["full_name"]), styles["small"]),
            str(row.get("cluster_id") or "—"),
            _fmt(row["completeness"], 0, "%"),
            *[_fmt(row.get(dimension), 0) for dimension in trans_dims],
        ])
    widths = [24 * mm, 54 * mm, 18 * mm, 25 * mm] + [32 * mm] * len(trans_dims)
    story.append(_table(data, widths, font_size=5.9))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()


def overview_pdf(snapshot: SnapshotData, profession_code: str, area_label: str | None = None) -> bytes:
    styles = _styles()
    professionals = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
    ].copy()
    departments = snapshot.department_stats[
        snapshot.department_stats["profession_code"].eq(profession_code)
    ].copy()
    if area_label and area_label != "Tutte le aree":
        professionals = professionals[professionals["area_label"].eq(area_label)]
        departments = departments[departments["area_label"].eq(area_label)]
    profession_label = snapshot.profession_label(profession_code)
    summary = _dimension_summary(snapshot, profession_code, professionals)
    active_dimensions = set()
    for structure in professionals["structure"].dropna().astype(str).unique():
        active_dimensions.update(_active_dimensions(snapshot, profession_code, structure))
    catalog_size = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession_code)
    ].shape[0]

    buffer = io.BytesIO()
    doc = _doc(buffer, landscape(A4))
    story = _header(
        "Panoramica Direzione",
        f"{profession_label} · {area_label or 'Tutte le aree'}",
        styles,
    )
    story.append(_kpi_table([
        ("Professionisti", _fmt(len(professionals)), profession_label),
        ("Completezza", _fmt(professionals["completeness"].mean(), 0, "%"), "media del perimetro"),
        ("Strutture", _fmt(departments["structure"].nunique()), "incluse"),
        ("Dimensioni attive", _fmt(len(active_dimensions)), "famiglie di competenza"),
        ("Competenze", _fmt(catalog_size), "catalogo attivo"),
    ], styles, 265 * mm))

    trans = summary[summary["type"].eq("Trasversale")]
    if not trans.empty:
        story += [Spacer(1, 5 * mm), Paragraph("Competenze trasversali · mediana /100", styles["h1"])]
        story.append(_bar_chart(trans["dimension"].tolist(), trans["score"].tolist(), width=255 * mm, height=72 * mm))

    specific = summary[summary["type"].eq("Specifica")]
    if not specific.empty:
        story.append(PageBreak())
        story.append(Paragraph("Competenze specifiche attive · mediana /100", styles["h1"]))
        specific_data = [["Dimensione", "Mediana /100", "Profili validi"]]
        for _, row in specific.iterrows():
            specific_data.append([
                Paragraph(str(row["dimension"]), styles["small"]),
                _fmt(row["score"], 0),
                _fmt(row["valid"], 0),
            ])
        story.append(_table(specific_data, [170 * mm, 42 * mm, 42 * mm], font_size=6.5))

    story.append(PageBreak())
    story.append(Paragraph("Strutture", styles["h1"]))
    table_data = [["Struttura", "Area", "N", "Profili validi", "Completezza", "Cluster", "Dimensioni attive"]]
    for _, row in departments.sort_values(["area_label", "structure"]).iterrows():
        dimensions = _active_dimensions(snapshot, profession_code, str(row["structure"]))
        table_data.append([
            Paragraph(str(row["structure"]), styles["small"]),
            Paragraph(str(row["area_label"]), styles["small"]),
            _fmt(row["n_total"]),
            _fmt(row["n_valid"]),
            _fmt(row["completeness"], 0, "%"),
            str(row.get("prevalent_cluster") or "—"),
            _fmt(len(dimensions)),
        ])
    story.append(_table(
        table_data,
        [62 * mm, 48 * mm, 16 * mm, 27 * mm, 29 * mm, 25 * mm, 33 * mm],
        font_size=6.5,
    ))
    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()


def similarity_pdf(snapshot: SnapshotData, person_key: str) -> bytes:
    styles = _styles()
    target = _person_row(snapshot, person_key)
    ranking = snapshot.similarity[snapshot.similarity["person_key"].eq(person_key)].sort_values("rank")
    ranking = ranking.merge(
        snapshot.professionals[["person_key", "person_id", "full_name", "structure", "cluster_id", "completeness"]].rename(columns={"person_key": "neighbor_key"}),
        on="neighbor_key",
        how="left",
    )
    target_dims = _dimension_row(snapshot, person_key)
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(target["profession_code"])]
    trans_dims = catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()

    buffer = io.BytesIO()
    doc = _doc(buffer, A4)
    story = _header(
        "Affinità professionale",
        f"Target: {target['full_name']} · {target['structure']}",
        styles,
    )
    story.append(Paragraph(
        "L’indice /100 usa una distanza standardizzata sulle dimensioni validamente condivise entro la stessa professione.",
        styles["subtitle"],
    ))
    data = [["Rank", "Matricola", "Profilo", "Struttura", "Cluster", "Affinità /100", "Dimensioni", "Completezza"]]
    for _, row in ranking.head(12).iterrows():
        data.append([
            _fmt(row["rank"]),
            str(row.get("person_id") or "—"),
            Paragraph(str(row["full_name"]), styles["small"]),
            Paragraph(str(row["structure"]), styles["small"]),
            str(row.get("cluster_id") or "—"),
            _fmt(row["similarity"], 1),
            _fmt(row.get("shared_dimensions")),
            _fmt(row.get("completeness"), 0, "%"),
        ])
    story.append(_table(data, [12 * mm, 21 * mm, 39 * mm, 37 * mm, 18 * mm, 23 * mm, 22 * mm, 25 * mm], font_size=6.2))

    if not ranking.empty:
        compare_key = str(ranking.iloc[0]["neighbor_key"])
        compare_dims = _dimension_row(snapshot, compare_key)
        story += [Spacer(1, 6 * mm), Paragraph("Confronto con il profilo più simile", styles["h1"])]
        compare_data = [["Dimensione", "Target", "Profilo simile", "Differenza"]]
        for dim in trans_dims:
            target_value = float(target_dims.get(dim, np.nan))
            compare_value = float(compare_dims.get(dim, np.nan))
            difference = target_value - compare_value if np.isfinite(target_value) and np.isfinite(compare_value) else np.nan
            compare_data.append([
                Paragraph(dim, styles["small"]),
                _fmt(target_value),
                _fmt(compare_value),
                _fmt(difference, 1),
            ])
        story.append(_table(compare_data, [100 * mm, 25 * mm, 32 * mm, 25 * mm]))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()


def cluster_pdf(snapshot: SnapshotData, profession_code: str, cluster_id: str | None = None) -> bytes:
    styles = _styles()
    professionals = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
    ].copy()
    profiles = snapshot.cluster_profiles[
        snapshot.cluster_profiles["profession_code"].eq(profession_code)
    ].copy()
    clusters = sorted(professionals["cluster_id"].dropna().astype(str).unique().tolist())
    if cluster_id:
        clusters = [cluster_id]

    buffer = io.BytesIO()
    doc = _doc(buffer, landscape(A4))
    story = _header(
        "Cluster professionali",
        f"{snapshot.profession_label(profession_code)} · {snapshot.snapshot_id}",
        styles,
    )
    if not clusters:
        story.append(Paragraph("Nessun risultato di clustering presente nello snapshot.", styles["body"]))
    for index, cid in enumerate(clusters):
        if index:
            story.append(PageBreak())
        roster = professionals[professionals["cluster_id"].eq(cid)].copy()
        profile = profiles[profiles["cluster_id"].eq(cid)].copy()
        story.append(Paragraph(f"Cluster {cid}", styles["h1"]))
        story.append(_kpi_table([
            ("Professionisti", _fmt(len(roster)), "profili assegnati"),
            ("Aderenza media", _fmt(roster["cluster_probability"].mean(), 0, "%"), "appartenenza"),
            ("Completezza media", _fmt(roster["completeness"].mean(), 0, "%"), "profili del cluster"),
            ("Strutture", _fmt(roster["structure"].nunique()), "rappresentate"),
        ], styles, 265 * mm))
        if not profile.empty:
            story += [Spacer(1, 4 * mm), Paragraph("Profilo medio", styles["h2"])]
            story.append(_bar_chart(profile["dimension"].tolist(), profile["score"].tolist(), width=255 * mm, height=65 * mm))
        roster_data = [["Matricola", "Professionista", "Struttura", "Completezza", "Aderenza"]]
        for _, row in roster.sort_values(["surname", "name"]).iterrows():
            roster_data.append([
                str(row.get("person_id") or "—"),
                Paragraph(str(row["full_name"]), styles["small"]),
                Paragraph(str(row["structure"]), styles["small"]),
                _fmt(row["completeness"], 0, "%"),
                _fmt(row["cluster_probability"], 0, "%"),
            ])
        story.append(_table(roster_data, [24 * mm, 65 * mm, 75 * mm, 35 * mm, 35 * mm], font_size=6.5))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()
