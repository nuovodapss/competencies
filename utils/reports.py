from __future__ import annotations

import io
from datetime import datetime
from typing import Iterable

import numpy as np
import pandas as pd
from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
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
    matches = snapshot.competency_values[snapshot.competency_values["person_key"].eq(person_key)]
    return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


def _applicability_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    matches = snapshot.applicability[snapshot.applicability["person_key"].eq(person_key)]
    return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


def professional_pdf(snapshot: SnapshotData, person_key: str) -> bytes:
    styles = _styles()
    person = _person_row(snapshot, person_key)
    dims = _dimension_row(snapshot, person_key)
    levels = _level_row(snapshot, person_key)
    applicability = _applicability_row(snapshot, person_key)
    profession = str(person["profession_code"])
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(profession)].sort_values("catalog_order")
    dimension_order = catalog["dimension"].drop_duplicates().tolist()
    active_dimensions = [
        dimension for dimension in dimension_order
        if any(bool(applicability.get(code, False)) for code in catalog.loc[catalog["dimension"].eq(dimension), "code"])
    ]
    cohort_size = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession) & snapshot.professionals["total_score"].notna()
    ].shape[0]

    buffer = io.BytesIO()
    doc = _doc(buffer, A4)
    story = _header(
        str(person["full_name"]),
        f"{person['profession_label']} · {person['structure']} · {person['area_label']}",
        styles,
    )
    story.append(_kpi_table([
        ("Totale", f"{_fmt(person['total_score'])}/100", "metrica professionale"),
        ("Percentile", f"P{_fmt(person['profession_percentile'])}", f"su {cohort_size} profili validi"),
        ("Completezza", _fmt(person["completeness"], 0, "%"), f"{_fmt(person['valid_applicable'])}/{_fmt(person['applicable_count'])}"),
        ("Cluster", str(person.get("cluster_id") or "—"), _fmt(person.get("cluster_probability"), 0, "%")),
    ], styles, 182 * mm))
    story += [Spacer(1, 5 * mm), Paragraph("Profilo dimensionale", styles["h1"])]
    dim_values = [float(dims.get(d, np.nan)) for d in active_dimensions]
    story.append(_bar_chart(active_dimensions, dim_values, width=178 * mm))

    similarity = snapshot.similarity[snapshot.similarity["person_key"].eq(person_key)].sort_values("rank").head(3)
    if not similarity.empty:
        story.append(Paragraph("Professionisti più simili", styles["h1"]))
        ranking = similarity.merge(
            snapshot.professionals[["person_key", "full_name", "structure", "total_score"]].rename(columns={"person_key": "neighbor_key"}),
            on="neighbor_key",
            how="left",
        )
        sim_data = [["Profilo", "Struttura", "Similarità", "Dimensioni condivise"]]
        for _, row in ranking.iterrows():
            sim_data.append([
                Paragraph(str(row["full_name"]), styles["small"]),
                Paragraph(str(row["structure"]), styles["small"]),
                _fmt(row["similarity"], 1, "%"),
                _fmt(row.get("shared_dimensions"), 0),
            ])
        story.append(_table(sim_data, [55 * mm, 55 * mm, 28 * mm, 36 * mm]))

    story.append(PageBreak())
    story.append(Paragraph("Attribute grid", styles["h1"]))
    story.append(Paragraph(
        "Sono riportate esclusivamente le competenze applicabili alla struttura e al profilo.",
        styles["subtitle"],
    ))

    for dimension in active_dimensions:
        sub = catalog[catalog["dimension"].eq(dimension)]
        active = sub[sub["code"].map(lambda code: bool(applicability.get(code, False)))]
        if active.empty:
            continue
        story.append(Paragraph(
            f"{dimension} · {_fmt(dims.get(dimension), 0)}/100",
            styles["h2"],
        ))
        grid = [["Codice", "Competenza", "Livello"]]
        for _, row in active.iterrows():
            level = str(levels.get(row["code"], "") or "—")
            grid.append([
                Paragraph(str(row["code"]), styles["mono"]),
                Paragraph(str(row["competency"]), styles["small"]),
                Paragraph(level, styles["center"]),
            ])
        story.append(_table(grid, [22 * mm, 135 * mm, 20 * mm], font_size=6.5))
        story.append(Spacer(1, 3 * mm))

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
        ("Totale mediano", f"{_fmt(stats['median_score'])}/100", "reparto"),
        ("Percentile reparto", f"P{_fmt(stats['department_percentile'])}", "entro professione"),
        ("Completezza", _fmt(stats["completeness"], 0, "%"), "media reparto"),
        ("Cluster prevalente", str(stats.get("prevalent_cluster") or "—"), "profilo descrittivo"),
    ], styles, 380 * mm))
    story += [Spacer(1, 5 * mm), Paragraph("Profilo medio trasversale", styles["h1"])]
    means = [float(pd.to_numeric(dim_frame[d], errors="coerce").mean()) for d in trans_dims]
    story.append(_bar_chart(trans_dims, means, width=360 * mm, height=75 * mm))

    story.append(Paragraph("Rosa", styles["h1"]))
    roster_data = [["Professionista", "Totale", "Percentile", "Completezza", "Cluster", "Prob. cluster"]]
    roster = roster.sort_values(["surname", "name"], na_position="last")
    for _, row in roster.iterrows():
        roster_data.append([
            Paragraph(str(row["full_name"]), styles["small"]),
            _fmt(row["total_score"], 0),
            f"P{_fmt(row['profession_percentile'], 0)}",
            _fmt(row["completeness"], 0, "%"),
            str(row.get("cluster_id") or "—"),
            _fmt(row.get("cluster_probability"), 0, "%"),
        ])
    story.append(_table(roster_data, [85 * mm, 30 * mm, 35 * mm, 35 * mm, 28 * mm, 35 * mm], font_size=7))

    story.append(PageBreak())
    story.append(Paragraph("Matrice professionisti × dimensioni", styles["h1"]))
    dim_matrix = roster[["person_key", "full_name"]].merge(dim_frame, on="person_key", how="left")
    header = ["Professionista"] + trans_dims
    data = [header]
    for _, row in dim_matrix.iterrows():
        data.append([
            Paragraph(str(row["full_name"]), styles["small"]),
            *[_fmt(row.get(dim), 0) for dim in trans_dims],
        ])
    widths = [72 * mm] + [35 * mm] * len(trans_dims)
    story.append(_table(data, widths, font_size=6.5))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()


def overview_pdf(snapshot: SnapshotData, profession_code: str, area_label: str | None = None) -> bytes:
    styles = _styles()
    professionals = snapshot.professionals[snapshot.professionals["profession_code"].eq(profession_code)].copy()
    departments = snapshot.department_stats[snapshot.department_stats["profession_code"].eq(profession_code)].copy()
    if area_label and area_label != "Tutte le aree":
        professionals = professionals[professionals["area_label"].eq(area_label)]
        departments = departments[departments["area_label"].eq(area_label)]
    profession_label = snapshot.profession_label(profession_code)
    valid = professionals["total_score"].dropna()

    buffer = io.BytesIO()
    doc = _doc(buffer, landscape(A4))
    story = _header(
        "Panoramica Direzione",
        f"{profession_label} · {area_label or 'Tutte le aree'}",
        styles,
    )
    story.append(_kpi_table([
        ("Professionisti", _fmt(len(professionals)), f"{_fmt(valid.size)} profili validi"),
        ("Totale mediano", f"{_fmt(valid.median())}/100", "professione/area"),
        ("Completezza", _fmt(professionals["completeness"].mean(), 0, "%"), "media"),
        ("Strutture", _fmt(departments["structure"].nunique()), "incluse"),
    ], styles, 265 * mm))
    story += [Spacer(1, 5 * mm), Paragraph("Strutture", styles["h1"])]
    table_data = [["Struttura", "Area", "N", "Profili validi", "Mediana", "Percentile", "Completezza", "Cluster"]]
    for _, row in departments.sort_values(["area_label", "structure"]).iterrows():
        table_data.append([
            Paragraph(str(row["structure"]), styles["small"]),
            Paragraph(str(row["area_label"]), styles["small"]),
            _fmt(row["n_total"]),
            _fmt(row["n_valid"]),
            _fmt(row["median_score"]),
            f"P{_fmt(row['department_percentile'])}",
            _fmt(row["completeness"], 0, "%"),
            str(row.get("prevalent_cluster") or "—"),
        ])
    story.append(_table(table_data, [55 * mm, 44 * mm, 15 * mm, 25 * mm, 23 * mm, 25 * mm, 28 * mm, 22 * mm], font_size=6.5))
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
        snapshot.professionals[["person_key", "full_name", "structure", "total_score", "profession_percentile"]].rename(columns={"person_key": "neighbor_key"}),
        on="neighbor_key",
        how="left",
    )
    target_dims = _dimension_row(snapshot, person_key)
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(target["profession_code"])]
    trans_dims = catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()

    buffer = io.BytesIO()
    doc = _doc(buffer, A4)
    story = _header(
        "Similarità professionale",
        f"Target: {target['full_name']} · {target['structure']}",
        styles,
    )
    story.append(Paragraph(
        "Il confronto è effettuato entro la stessa professione sui profili dimensionali condivisi.",
        styles["subtitle"],
    ))
    data = [["Rank", "Profilo", "Struttura", "Similarità", "Dimensioni", "Totale", "Percentile"]]
    for _, row in ranking.head(12).iterrows():
        data.append([
            _fmt(row["rank"]),
            Paragraph(str(row["full_name"]), styles["small"]),
            Paragraph(str(row["structure"]), styles["small"]),
            _fmt(row["similarity"], 1, "%"),
            _fmt(row.get("shared_dimensions")),
            _fmt(row["total_score"]),
            f"P{_fmt(row['profession_percentile'])}",
        ])
    story.append(_table(data, [14 * mm, 47 * mm, 43 * mm, 25 * mm, 24 * mm, 20 * mm, 23 * mm], font_size=6.5))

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
            ("Probabilità media", _fmt(roster["cluster_probability"].mean(), 0, "%"), "appartenenza"),
            ("Totale mediano", f"{_fmt(roster['total_score'].median())}/100", "descrittivo"),
            ("Strutture", _fmt(roster["structure"].nunique()), "rappresentate"),
        ], styles, 265 * mm))
        if not profile.empty:
            story += [Spacer(1, 4 * mm), Paragraph("Profilo medio", styles["h2"])]
            story.append(_bar_chart(profile["dimension"].tolist(), profile["score"].tolist(), width=255 * mm, height=65 * mm))
        roster_data = [["Professionista", "Struttura", "Totale", "Percentile", "Probabilità"]]
        for _, row in roster.sort_values(["surname", "name"]).iterrows():
            roster_data.append([
                Paragraph(str(row["full_name"]), styles["small"]),
                Paragraph(str(row["structure"]), styles["small"]),
                _fmt(row["total_score"]),
                f"P{_fmt(row['profession_percentile'])}",
                _fmt(row["cluster_probability"], 0, "%"),
            ])
        story.append(_table(roster_data, [75 * mm, 75 * mm, 30 * mm, 32 * mm, 35 * mm], font_size=6.5))

    doc.build(
        story,
        onFirstPage=lambda canvas, document: _footer(canvas, document, snapshot),
        onLaterPages=lambda canvas, document: _footer(canvas, document, snapshot),
    )
    return buffer.getvalue()
