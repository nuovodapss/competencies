# 6_📄_Export_PDF.py
# Export PDF A3 orizzontale: medie DPS, matrice DPS, matrice Competenze Singole

import os
import io
import math
import pandas as pd
import streamlit as st

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak

from utils.data_loader import prepare_dataframe
from utils.dimension_mapping import DIM_MAP

st.set_page_config(page_title="📄 Export PDF (A3 landscape)", page_icon="🖨️", layout="wide")
st.title("📄 Esporta Report Reparto in PDF — A3 Orizzontale")

DIMENSIONS_ORDER = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]

# --- Sorgente dati ---
excel_env = os.getenv("EXCEL_PATH", "").strip()
with st.expander("Sorgente dati"):
    st.write("- Usa variabile d’ambiente `EXCEL_PATH` oppure carica un file Excel.")
    uploaded = st.file_uploader("Oppure carica Excel locale", type=["xlsx"])

if excel_env:
    raw_df = pd.read_excel(excel_env)
elif uploaded is not None:
    raw_df = pd.read_excel(uploaded)
else:
    st.info("Carica un file o imposta `EXCEL_PATH` per continuare.")
    st.stop()

df_rec, df_std, df_dims = prepare_dataframe(raw_df.copy())

# --- Filtro Struttura (obbligatorio) ---
with st.sidebar:
    strutture = sorted(df_dims["Struttura"].dropna().astype(str).unique().tolist())
    struttura_sel = st.selectbox("Struttura per il PDF", strutture)

if not struttura_sel:
    st.warning("Seleziona una Struttura per procedere.")
    st.stop()

df_dims_v = df_dims[df_dims["Struttura"].astype(str) == struttura_sel].copy()
df_rec_v  = df_rec [df_rec ["Struttura"].astype(str) == struttura_sel].copy()
df_std_v  = df_std [df_std ["Struttura"].astype(str) == struttura_sel].copy()

if df_dims_v.empty:
    st.error("Nessun dato per la struttura selezionata.")
    st.stop()

# --- Medie DPS reparto ---
dims_mean = (
    df_dims_v[DIMENSIONS_ORDER]
    .apply(pd.to_numeric, errors="coerce")
    .mean()
    .round(0)
    .astype("Int64")
    .reset_index()
    .rename(columns={"index": "Dimensione", 0: "Media"})
)

# --- Matrice DPS (0–100 int) ordinata per Cognome ---
mat_dps = df_dims_v[["Cognome", "Nome"] + DIMENSIONS_ORDER].copy()
mat_dps[DIMENSIONS_ORDER] = mat_dps[DIMENSIONS_ORDER].apply(pd.to_numeric, errors="coerce").round(0).astype("Int64")
mat_dps = mat_dps.sort_values("Cognome").reset_index(drop=True)

# --- Matrice Competenze Singole (livelli N/Pav/C/A/E) ---
REV_LEVEL_MAP = {1: "N", 2: "Pav", 3: "C", 4: "A", 5: "E"}
comp_cols = df_rec_v.columns[4:]

mat_lv = df_rec_v[["Cognome", "Nome"]].copy()
for c in comp_cols:
    mat_lv[c] = df_rec_v[c].astype("Int64").map(REV_LEVEL_MAP)
mat_lv = mat_lv.sort_values("Cognome").reset_index(drop=True)

# opzionale: ordina colonne delle competenze per “famiglia” usando DIM_MAP
# (DIM_MAP: idx-col-competenza -> nome-dimensione)
def reorder_comp_cols_by_dimension(comp_list, dim_map):
    # comp_cols reali (nomi) in ordine 5..N; colleghiamo index→nome
    # costruiamo inverse: dimensione -> lista colonne (mantenendo ordine indice)
    out = []
    by_dim = {}
    for idx, dim in dim_map.items():
        if dim is None: 
            continue
        by_dim.setdefault(dim, []).append(idx)
    # ordina per ordine dimensioni ufficiali
    base = df_rec_v.columns[4:]
    for dim in DIMENSIONS_ORDER:
        for idx in sorted(by_dim.get(dim, [])):
            if 0 <= idx < len(base):
                colname = base[idx]
                if colname in comp_list:
                    out.append(colname)
    # aggiungi eventuali leftover
    for c in comp_list:
        if c not in out:
            out.append(c)
    return out

ordered_comp_cols = reorder_comp_cols_by_dimension(list(comp_cols), DIM_MAP)
mat_lv = mat_lv[["Cognome", "Nome"] + ordered_comp_cols]

# ----------------------------------------------------------------
# PDF GENERATION
# ----------------------------------------------------------------
def color_for_score(score):
    """0..100 -> RGB rosso->giallo->verde (per DPS)"""
    # rosso (#d7191c) -> giallo (#ffffbf) -> verde (#1a9641)
    # semplice lerp a 2 segmenti
    import matplotlib.colors as mcolors
    cmap = mcolors.LinearSegmentedColormap.from_list("", ["#d7191c", "#ffffbf", "#1a9641"])
    if score is None or pd.isna(score):
        return colors.white
    c = cmap(float(score)/100.0)
    return colors.Color(c[0], c[1], c[2])

def color_for_level(level):
    """N/Pav/C/A/E -> colore di sfondo coerente con heatmap livelli"""
    m = {"N": 0, "Pav": 25, "C": 50, "A": 75, "E": 100}
    return color_for_score(m.get(str(level), 0))

def build_table_with_heatmap(dataframe, color_fn, header_bg=colors.lightgrey):
    """Crea una tabella reportlab con header con bordo nero e celle colorate."""
    headers = list(dataframe.columns)
    data = [headers] + dataframe.values.tolist()
    tbl = Table(data, repeatRows=1)
    style = TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), header_bg),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (0,0), (-1,0), 'CENTER'),
        ('ALIGN', (0,1), (-1,-1), 'CENTER'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
    ])
    # colora celle (esclusa header row)
    for r in range(1, len(data)):
        for c in range(len(headers)):
            if c < 2:  # colonne Cognome/Nome: sfondo bianco
                continue
            val = data[r][c]
            style.add('BACKGROUND', (c, r), (c, r), color_fn(val))
    tbl.setStyle(style)
    return tbl

def export_pdf(buffer, struttura, dims_mean_df, dps_matrix_df, level_matrix_df):
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A3),
        leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18
    )
    styles = getSampleStyleSheet()
    story = []

    # Titolo
    story.append(Paragraph(f"<b>Report Competenze Reparto</b> — {struttura}", styles['Title']))
    story.append(Spacer(1, 6))
    story.append(Paragraph("Medie per Dimensione DPS (0–100)", styles['Heading3']))

    # Tabella Medie DPS (2 colonne: Dimensione, Media)
    tbl_mean = Table([["Dimensione", "Media"]] + dims_mean_df.values.tolist(), colWidths=[380, 60])
    tbl_mean.setStyle(TableStyle([
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (1,1), (1,-1), 'CENTER'),
        ('FONTSIZE', (0,0), (-1,-1), 9),
    ]))
    story.append(tbl_mean)
    story.append(PageBreak())

    # Pagina matrice DPS
    story.append(Paragraph("Matrice Competenze Dimensioni DPS (0–100)", styles['Heading3']))
    tbl_dps = build_table_with_heatmap(dps_matrix_df, color_for_score)
    story.append(tbl_dps)
    story.append(PageBreak())

    # Pagine competenze singole (spezzare in blocchi se molto larga)
    # limitiamo larghezza: suddividi colonne competenze in chunk
    comp_cols_only = [c for c in level_matrix_df.columns if c not in ["Cognome","Nome"]]
    chunk_size = 18  # ~si adatta A3 landscape
    chunks = [comp_cols_only[i:i+chunk_size] for i in range(0, len(comp_cols_only), chunk_size)]

    for i, chunk in enumerate(chunks, start=1):
        story.append(Paragraph(f"Competenze Singole — blocco {i}/{len(chunks)} (livelli N/Pav/C/A/E)", styles['Heading3']))
        df_chunk = level_matrix_df[["Cognome","Nome"] + chunk]
        tbl_lv = build_table_with_heatmap(df_chunk, color_for_level)
        story.append(tbl_lv)
        if i < len(chunks):
            story.append(PageBreak())

    doc.build(story)

# --- UI: genera pdf ---
if st.button("📄 Genera PDF (A3 orizzontale)"):
    buf = io.BytesIO()
    export_pdf(
        buffer=buf,
        struttura=struttura_sel,
        dims_mean_df=dims_mean,
        dps_matrix_df=mat_dps,
        level_matrix_df=mat_lv
    )
    buf.seek(0)
    st.download_button(
        label="⬇️ Scarica PDF",
        data=buf,
        file_name=f"Report_{struttura_sel.replace(' ','_')}.pdf",
        mime="application/pdf"
    )
else:
    st.info("Premi il pulsante per generare il PDF A3 orizzontale.")
