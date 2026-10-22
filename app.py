from __future__ import annotations

from pathlib import Path

import base64

import numpy as np
import pandas as pd
import streamlit as st

from utils.charts import (
    cluster_composition,
    cluster_scatter,
    horizontal_bars,
    radar_chart,
)
from utils.reports import (
    certification_pdf,
    certifications_zip,
    cluster_pdf,
    department_pdf,
    overview_pdf,
    professional_pdf,
    similarity_pdf,
)
from utils.snapshot import (
    SnapshotData,
    load_snapshot_path,
    load_snapshot_zip_bytes,
    resolve_default_snapshot_path,
)
from utils.ui import (
    badge_shelf,
    certification_card,
    certified_level_text,
    clinical_profile_badge_card,
    clinical_profile_history_card,
    cluster_role_card,
    department_card,
    dimension_score_grid,
    extract_badge_records,
    extract_badges,
    fm_attribute_profile,
    fmt_percent,
    fmt_score,
    inject_css,
    insight,
    kpi_card,
    professional_card,
    profile_identity_card,
    short_dimension_label,
    similarity_card,
    topbar,
)

APP_ROOT = Path(__file__).resolve().parent
VIEWS = ["Panoramica", "Rosa reparto", "Professionista", "Similarità", "Certificazioni", "Cluster"]

st.set_page_config(
    page_title="Competenze DAPSS",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)
inject_css(APP_ROOT)


@st.cache_data(scope="session", show_spinner="Caricamento snapshot…")
def _load_local_snapshot(path: str) -> SnapshotData:
    return load_snapshot_path(path)


SNAPSHOT_LOADER_CACHE_VERSION = "1.7.0.2-profile-badges-v3"

@st.cache_data(scope="session", show_spinner="Validazione snapshot…")
def _load_uploaded_snapshot(
    data: bytes,
    filename: str,
    cache_version: str = SNAPSHOT_LOADER_CACHE_VERSION,
) -> SnapshotData:
    # cache_version is deliberately part of the cache key so deployments that
    # extend SnapshotData cannot reuse a serialized object from an older schema.
    _ = cache_version
    return load_snapshot_zip_bytes(data, source_label=filename)


def _request_view(view: str, person_key: str | None = None, structure: str | None = None) -> None:
    st.session_state["requested_view"] = view
    if person_key:
        st.session_state["requested_person_key"] = person_key
    if structure:
        st.session_state["requested_structure"] = structure


def _apply_requested_state() -> None:
    if "requested_view" in st.session_state:
        st.session_state["view_widget"] = st.session_state.pop("requested_view")
    if "requested_person_key" in st.session_state:
        st.session_state["person_key"] = st.session_state.pop("requested_person_key")
    if "requested_structure" in st.session_state:
        st.session_state["structure_filter"] = st.session_state.pop("requested_structure")


def _load_snapshot() -> SnapshotData:
    """Load only the snapshot explicitly uploaded in the current session.

    The Streamlit/GitHub application contains code only. The official dataset is
    deliberately supplied at runtime as a ZIP by the Direction.
    """
    uploaded_bytes = st.session_state.get("snapshot_bytes")
    uploaded_name = st.session_state.get("snapshot_name", "snapshot.zip")
    if not uploaded_bytes:
        raise FileNotFoundError("Nessuno snapshot caricato nella sessione corrente.")
    return _load_uploaded_snapshot(uploaded_bytes, uploaded_name)


def _store_uploaded_snapshot(uploaded) -> None:
    if uploaded is None:
        return
    payload = uploaded.getvalue()
    if payload and payload != st.session_state.get("snapshot_bytes"):
        st.session_state["snapshot_bytes"] = payload
        st.session_state["snapshot_name"] = uploaded.name
        st.cache_data.clear()
        st.rerun()


def _snapshot_gate() -> None:
    st.markdown("## Competenze DAPSS")
    st.caption(
        "Carica lo snapshot ufficiale della Direzione. Il file viene utilizzato "
        "solo nella sessione corrente e non viene salvato nel repository GitHub."
    )
    uploaded = st.file_uploader(
        "Carica snapshot DAPSS (.zip)",
        type=["zip"],
        key="initial_snapshot_uploader",
        help="Selezionare il pacchetto SNAP-DAPSS-YYYY-MM-DD-RNN.zip.",
    )
    _store_uploaded_snapshot(uploaded)
    st.info("Nessuno snapshot è attualmente caricato.")
    st.stop()


def _snapshot_controls() -> None:
    with st.popover("Snapshot", icon="📦", width="content"):
        current = st.session_state.get("snapshot_name", "")
        if current:
            st.caption(f"Caricato nella sessione: {current}")
        uploaded = st.file_uploader(
            "Carica / sostituisci snapshot",
            type=["zip"],
            key="snapshot_uploader",
            help="Caricare il pacchetto ZIP ufficiale della Direzione.",
        )
        _store_uploaded_snapshot(uploaded)
        if st.session_state.get("snapshot_bytes") and st.button("Rimuovi snapshot dalla sessione"):
            st.session_state.pop("snapshot_bytes", None)
            st.session_state.pop("snapshot_name", None)
            st.cache_data.clear()
            st.rerun()


def _profession_context(snapshot: SnapshotData):
    profession_codes = snapshot.professions
    if not profession_codes:
        st.error("Nessuna professione presente nello snapshot.")
        st.stop()
    labels = {snapshot.profession_label(code): code for code in profession_codes}
    cols = st.columns([1.05, 1.2, 1.45, 2.35, .65])
    with cols[0]:
        selected_label = st.selectbox(
            "Professione",
            list(labels),
            key="profession_label",
            disabled=len(labels) == 1,
        )
    profession_code = labels[selected_label]
    professionals = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
    ].copy()

    areas = sorted(professionals["area_label"].dropna().astype(str).unique().tolist())
    with cols[1]:
        area = st.selectbox("Area", ["Tutte le aree"] + areas, key="area_filter")
    area_people = professionals if area == "Tutte le aree" else professionals[professionals["area_label"].eq(area)]

    structures = sorted(area_people["structure"].dropna().astype(str).unique().tolist())
    structure_options = ["Tutte le strutture"] + structures
    current_structure = st.session_state.get("structure_filter")
    if current_structure not in structure_options:
        st.session_state["structure_filter"] = "Tutte le strutture"
    with cols[2]:
        structure = st.selectbox("Struttura", structure_options, key="structure_filter")

    person_pool = area_people if structure == "Tutte le strutture" else area_people[area_people["structure"].eq(structure)]
    person_pool = person_pool.sort_values(["surname", "name"])
    person_labels = {
        f"{row.full_name} · {row.structure}": row.person_key
        for row in person_pool.itertuples()
    }
    if not person_labels:
        st.error("Nessun professionista disponibile per i filtri selezionati.")
        st.stop()
    current_person = st.session_state.get("person_key")
    if current_person not in person_labels.values():
        st.session_state["person_key"] = next(iter(person_labels.values()))
    reverse = {key: label for label, key in person_labels.items()}
    with cols[3]:
        selected_person_label = st.selectbox(
            "Professionista",
            list(person_labels),
            index=list(person_labels).index(reverse[st.session_state["person_key"]]),
            key="person_label_widget",
        )
    st.session_state["person_key"] = person_labels[selected_person_label]
    with cols[4]:
        _snapshot_controls()
    return profession_code, selected_label, area, structure, professionals


def _active_dimensions(snapshot: SnapshotData, profession_code: str, structure: str) -> list[str]:
    mapping = snapshot.structure_mapping[
        snapshot.structure_mapping["profession_code"].eq(profession_code)
        & snapshot.structure_mapping["structure"].eq(structure)
    ]
    if mapping.empty:
        return []
    raw = str(mapping.iloc[0]["active_dimensions"] or "")
    return [item.strip() for item in raw.split(";") if item.strip()]


def _transversal_dimensions(snapshot: SnapshotData, profession_code: str) -> list[str]:
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(profession_code)]
    return catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()


def _person_row(snapshot: SnapshotData, person_key: str) -> pd.Series:
    matches = snapshot.professionals[snapshot.professionals["person_key"].eq(person_key)]
    if matches.empty:
        raise KeyError(f"Professionista non trovato nello snapshot: {person_key}")
    return matches.iloc[0]


def _certified_competencies_for_person(snapshot: SnapshotData, person_key: str) -> pd.DataFrame:
    if snapshot.certified_competencies.empty:
        return snapshot.certified_competencies.copy()
    return snapshot.certified_competencies[
        snapshot.certified_competencies["person_key"].astype(str).eq(str(person_key))
    ].sort_values(["badge_name", "dimension", "code"])


def _personal_active_dimensions(
    snapshot: SnapshotData,
    profession_code: str,
    structure: str,
    person_key: str,
) -> list[str]:
    active = _active_dimensions(snapshot, profession_code, structure)
    certified = _certified_competencies_for_person(snapshot, person_key)
    if not certified.empty and "dimension" in certified.columns:
        for dimension in certified["dimension"].dropna().astype(str):
            if dimension and dimension not in active:
                active.append(dimension)
    return active


def _certification_records(snapshot: SnapshotData, profession_code: str) -> list[dict]:
    """Restituisce le sole assegnazioni attive senza scandire l'intera anagrafica.

    Le immagini vengono convertite in data URI soltanto per le poche certificazioni
    effettivamente assegnate. Questo rende la pagina molto più leggera rispetto al
    parsing del JSON badge di tutti i professionisti.
    """
    assignments = snapshot.badge_assignments
    if assignments.empty:
        return []

    selected = assignments[
        assignments["profession_code"].astype(str).eq(str(profession_code))
        & assignments.get("status", pd.Series("ATTIVO", index=assignments.index))
        .astype(str).str.strip().str.upper().eq("ATTIVO")
    ].copy()
    if selected.empty:
        return []

    catalog = {
        str(row.get("badge_id") or ""): row
        for _, row in snapshot.badge_catalog.iterrows()
    }
    records: list[dict] = []
    for _, assignment in selected.iterrows():
        badge_id = str(assignment.get("badge_id") or "")
        meta = catalog.get(badge_id, pd.Series(dtype=object))
        image_file = str(assignment.get("image_file") or "")
        image_uri = ""
        records.append({
            "id": badge_id,
            "badge_key": str(assignment.get("badge_key") or ""),
            "person_key": str(assignment.get("person_key") or ""),
            "person_id": str(assignment.get("person_id") or ""),
            "full_name": str(assignment.get("full_name") or ""),
            "name": str(assignment.get("name") or ""),
            "surname": str(assignment.get("surname") or ""),
            "profession_code": str(assignment.get("profession_code") or ""),
            "profession_label": str(assignment.get("profession_label") or ""),
            "structure": str(assignment.get("structure") or ""),
            "area_label": str(assignment.get("area_label") or ""),
            "label": str(meta.get("name") or badge_id),
            "description": str(meta.get("description") or meta.get("name") or badge_id),
            "level": str(assignment.get("level") or ""),
            "assigned_date": str(assignment.get("assigned_date") or ""),
            "image_file": image_file,
            "image_uri": image_uri,
            "certified_level_number": str(assignment.get("certified_level_number") or ""),
            "certified_level_code": str(assignment.get("certified_level_code") or ""),
            "certified_level_label": str(assignment.get("certified_level_label") or ""),
            "certified_competency_count": str(assignment.get("certified_competency_count") or ""),
            "mapping_status": str(assignment.get("mapping_status") or ""),
        })
    return records


def _department_stats_row(
    snapshot: SnapshotData,
    profession_code: str,
    structure: str,
    roster: pd.DataFrame,
) -> pd.Series:
    """Restituisce le statistiche del reparto senza assumere che la riga esista.

    La tabella ``department_stats`` è un derivato dello snapshot. Se manca una
    riga o una chiave è stata normalizzata diversamente, la vista non deve
    interrompersi: le metriche essenziali vengono ricostruite dal roster.
    """
    matches = snapshot.department_stats[
        snapshot.department_stats["profession_code"].eq(profession_code)
        & snapshot.department_stats["structure"].eq(structure)
    ]
    if not matches.empty:
        return matches.iloc[0]

    valid_mask = roster.get("valid_dimensions", pd.Series(0, index=roster.index)).fillna(0).gt(0)
    clusters = roster.get("cluster_id", pd.Series(dtype=object)).dropna().astype(str)
    prevalent_cluster = clusters.mode().iloc[0] if not clusters.empty else "—"
    area_values = roster.get("area_label", pd.Series(dtype=object)).dropna().astype(str)
    area_label = area_values.iloc[0] if not area_values.empty else ""
    completeness = pd.to_numeric(
        roster.get("completeness", pd.Series(dtype=float)), errors="coerce"
    ).mean()
    return pd.Series({
        "profession_code": profession_code,
        "area_label": area_label,
        "structure": structure,
        "n_total": len(roster),
        "n_valid": int(valid_mask.sum()),
        "completeness": completeness,
        "prevalent_cluster": prevalent_cluster,
    })


def _catalog_dimension_order(snapshot: SnapshotData, profession_code: str) -> list[str]:
    catalog = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession_code)
    ].sort_values("catalog_order")
    return catalog["dimension"].drop_duplicates().tolist()


def _active_dimensions_for_structures(
    snapshot: SnapshotData,
    profession_code: str,
    structures: list[str] | pd.Series,
) -> list[str]:
    structure_set = {str(item) for item in structures if str(item)}
    mapping = snapshot.structure_mapping[
        snapshot.structure_mapping["profession_code"].eq(profession_code)
        & snapshot.structure_mapping["structure"].astype(str).isin(structure_set)
    ]
    active: set[str] = set()
    for raw in mapping["active_dimensions"].fillna("").astype(str):
        active.update(item.strip() for item in raw.split(";") if item.strip())
    return [
        dimension
        for dimension in _catalog_dimension_order(snapshot, profession_code)
        if dimension in active
    ]


def _dimension_summary(
    snapshot: SnapshotData,
    profession_code: str,
    people: pd.DataFrame,
) -> pd.DataFrame:
    catalog = snapshot.catalog[
        snapshot.catalog["profession_code"].eq(profession_code)
    ].sort_values("catalog_order")
    dimension_types = (
        catalog.drop_duplicates("dimension")
        .set_index("dimension")["type"]
        .to_dict()
    )
    dimension_order = catalog["dimension"].drop_duplicates().tolist()
    scores = snapshot.dimension_scores[
        snapshot.dimension_scores["person_key"].isin(people["person_key"])
    ]
    rows: list[dict] = []
    for order, dimension in enumerate(dimension_order):
        if dimension not in scores.columns:
            continue
        values = pd.to_numeric(scores[dimension], errors="coerce").dropna()
        if values.empty:
            continue
        rows.append({
            "dimension": dimension,
            "score": float(values.median()),
            "valid": int(values.size),
            "type": dimension_types.get(dimension, "Specifica"),
            "order": order,
        })
    return pd.DataFrame(rows, columns=["dimension", "score", "valid", "type", "order"])


def _department_dimension_counts(
    snapshot: SnapshotData,
    profession_code: str,
    structures: list[str],
) -> dict[str, int]:
    return {
        structure: len(_active_dimensions(snapshot, profession_code, structure))
        for structure in structures
    }



def _clinical_profile_badge_for_person(snapshot: SnapshotData, person_key: str) -> pd.Series:
    row = snapshot.clinical_profile_badge_row(person_key)
    if row.empty:
        return row
    row = row.copy()
    filename = str(row.get("image_file") or "")
    payload = (getattr(snapshot, "clinical_profile_badge_assets", {}) or {}).get(filename, b"")
    if payload:
        suffix = Path(filename).suffix.casefold()
        mime = "image/png" if suffix == ".png" else "image/jpeg"
        row["image_uri"] = f"data:{mime};base64," + base64.b64encode(payload).decode("ascii")
    else:
        row["image_uri"] = ""
    return row


def _clinical_profile_history_for_person(snapshot: SnapshotData, person_key: str) -> pd.DataFrame:
    history = snapshot.clinical_profile_history_rows(person_key)
    if history.empty:
        return history
    history = history.copy()
    uris = []
    for _, row in history.iterrows():
        filename = str(row.get("image_file") or "")
        payload = (getattr(snapshot, "clinical_profile_badge_assets", {}) or {}).get(filename, b"")
        if payload:
            suffix = Path(filename).suffix.casefold()
            mime = "image/png" if suffix == ".png" else "image/jpeg"
            uris.append(f"data:{mime};base64," + base64.b64encode(payload).decode("ascii"))
        else:
            uris.append("")
    history["image_uri"] = uris
    return history


def render_overview(snapshot: SnapshotData, profession_code: str, profession_label: str, area: str) -> None:
    people = snapshot.professionals[snapshot.professionals["profession_code"].eq(profession_code)].copy()
    departments = snapshot.department_stats[snapshot.department_stats["profession_code"].eq(profession_code)].copy()
    if area != "Tutte le aree":
        people = people[people["area_label"].eq(area)]
        departments = departments[departments["area_label"].eq(area)]

    dimension_summary = _dimension_summary(snapshot, profession_code, people)
    active_dimensions = _active_dimensions_for_structures(
        snapshot,
        profession_code,
        people["structure"].dropna().astype(str).unique().tolist(),
    )
    trans_summary = dimension_summary[dimension_summary["type"].eq("Trasversale")]
    specific_summary = dimension_summary[dimension_summary["type"].eq("Specifica")]

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown("## Panoramica Direzione")
        insight(
            "Ogni valore /100 rappresenta la mediana della singola famiglia di competenze. "
            "Non viene utilizzato un punteggio generale del professionista."
        )
    with export_col:
        pdf = overview_pdf(snapshot, profession_code, area)
        st.download_button(
            "Esporta PDF",
            data=pdf,
            file_name=f"Panoramica_{profession_code}_{area.replace(' ', '_')}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Professionisti", fmt_score(len(people), 0), profession_label)
    with k2:
        kpi_card("Completezza", fmt_percent(people["completeness"].mean(), 0), "media del perimetro")
    with k3:
        kpi_card("Strutture", fmt_score(departments["structure"].nunique(), 0), area)
    with k4:
        kpi_card("Dimensioni attive", fmt_score(len(active_dimensions), 0), "famiglie di competenza")
    with k5:
        kpi_card(
            "Competenze",
            fmt_score(snapshot.catalog[snapshot.catalog["profession_code"].eq(profession_code)].shape[0], 0),
            "catalogo attivo",
        )

    st.markdown("### Competenze trasversali · mediana /100")
    dimension_score_grid(trans_summary[["dimension", "score", "valid"]], columns=4)

    if not specific_summary.empty:
        st.markdown("### Competenze specifiche attive nel perimetro · mediana /100")
        dimension_score_grid(specific_summary[["dimension", "score", "valid"]], columns=4)

    st.markdown("### Composizione cluster")
    if people["cluster_id"].notna().any():
        cluster_col, note_col = st.columns([1.55, 1])
        with cluster_col:
            st.plotly_chart(cluster_composition(people), width="stretch", config={"displayModeBar": False})
        with note_col:
            insight(
                "I cluster descrivono configurazioni ricorrenti dei punteggi dimensionali. "
                "Non rappresentano una classifica di valore."
            )
    else:
        st.info("Clustering non presente nello snapshot.")

    st.markdown("### Reparti a colpo d’occhio")
    structures = departments["structure"].dropna().astype(str).tolist()
    dimension_counts = _department_dimension_counts(snapshot, profession_code, structures)
    preview = departments.sort_values(["n_total", "structure"], ascending=[False, True]).head(9)
    columns = st.columns(3)
    for index, (_, row) in enumerate(preview.iterrows()):
        with columns[index % 3]:
            department_card(row, dimension_counts.get(str(row["structure"])))
            if st.button("Apri rosa", key=f"overview_department_{row['structure']}", width="stretch"):
                _request_view("Rosa reparto", structure=str(row["structure"]))
                st.rerun()

    table = departments[[
        "structure", "area_label", "n_total", "n_valid", "completeness", "prevalent_cluster",
    ]].copy()
    table["active_dimensions"] = table["structure"].astype(str).map(dimension_counts)
    table.columns = ["Struttura", "Area", "N", "Profili validi", "Completezza", "Cluster", "Dimensioni attive"]
    sorted_table = table.sort_values(["Area", "Struttura"])
    event = st.dataframe(
        sorted_table,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="overview_department_table",
        column_config={
            "Completezza": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
        },
    )
    rows = event.selection.rows if event and hasattr(event, "selection") else []
    if rows:
        selected = sorted_table.iloc[rows[0]]
        _request_view("Rosa reparto", structure=str(selected["Struttura"]))
        st.rerun()


def render_department(snapshot: SnapshotData, profession_code: str, selected_structure: str) -> None:
    structures = sorted(
        snapshot.professionals.loc[
            snapshot.professionals["profession_code"].eq(profession_code), "structure"
        ].dropna().astype(str).unique().tolist()
    )
    if selected_structure == "Tutte le strutture" or selected_structure not in structures:
        selected_structure = st.selectbox("Seleziona il reparto", structures, key="department_view_structure")
    roster = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
        & snapshot.professionals["structure"].eq(selected_structure)
    ].copy()
    stats = _department_stats_row(
        snapshot, profession_code, selected_structure, roster
    )

    active_dims = _active_dimensions(snapshot, profession_code, selected_structure)
    trans_dims = _transversal_dimensions(snapshot, profession_code)
    dimension_scores = snapshot.dimension_scores[
        snapshot.dimension_scores["person_key"].isin(roster["person_key"])
    ].set_index("person_key")

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown(f"## {selected_structure}")
        st.caption(f"{stats['area_label']} · Rosa professionale")
    with export_col:
        st.download_button(
            "Esporta PDF",
            data=department_pdf(snapshot, profession_code, selected_structure),
            file_name=f"Rosa_{selected_structure.replace(' ', '_')}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("Professionisti", fmt_score(stats["n_total"], 0), f"{fmt_score(stats['n_valid'], 0)} profili validi")
    with k2:
        kpi_card("Completezza", fmt_percent(stats["completeness"], 0), "media reparto")
    with k3:
        kpi_card("Cluster prevalente", str(stats.get("prevalent_cluster") or "—"), "profilo descrittivo")
    with k4:
        kpi_card("Dimensioni attive", fmt_score(len(active_dims), 0), f"{len(trans_dims)} trasversali")

    mode = st.segmented_control(
        "Visualizzazione rosa",
        ["CARTE", "MATRICE"],
        default="CARTE",
        key="roster_mode",
        label_visibility="collapsed",
    )
    if mode == "CARTE":
        sorted_roster = roster.sort_values(["surname", "name"])
        columns = st.columns(3)
        for index, (_, person) in enumerate(sorted_roster.iterrows()):
            person_scores = (
                dimension_scores.loc[person["person_key"], trans_dims]
                if person["person_key"] in dimension_scores.index
                else pd.Series(index=trans_dims, dtype=float)
            )
            with columns[index % 3]:
                professional_card(person, person_scores, extract_badge_records(person))
                if st.button("Apri profilo", key=f"roster_person_{person['person_key']}", width="stretch"):
                    _request_view("Professionista", person_key=str(person["person_key"]))
                    st.rerun()
    else:
        table = roster[[
            "person_key", "person_id", "full_name", "completeness", "cluster_id",
        ]].merge(
            dimension_scores.reset_index()[["person_key"] + trans_dims],
            on="person_key",
            how="left",
        )
        table["Badge"] = roster.set_index("person_key").loc[table["person_key"]].apply(
            lambda row: len(extract_badges(row)), axis=1
        ).values
        rename = {
            "person_id": "Matricola",
            "full_name": "Professionista",
            "completeness": "Completezza",
            "cluster_id": "Cluster",
        }
        rename.update({dimension: short_dimension_label(dimension) for dimension in trans_dims})
        table = table.rename(columns=rename)
        visible_columns = ["Matricola", "Professionista", "Cluster", "Badge", "Completezza"] + [
            short_dimension_label(dimension) for dimension in trans_dims
        ]
        event = st.dataframe(
            table[visible_columns],
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="roster_matrix",
            column_config={
                "Completezza": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
                **{
                    short_dimension_label(dimension): st.column_config.NumberColumn(format="%.0f /100")
                    for dimension in trans_dims
                },
            },
        )
        rows = event.selection.rows if event and hasattr(event, "selection") else []
        if rows:
            _request_view("Professionista", person_key=str(table.iloc[rows[0]]["person_key"]))
            st.rerun()


def render_professional(snapshot: SnapshotData, profession_code: str, person_key: str) -> None:
    person = _person_row(snapshot, person_key)
    if str(person["profession_code"]) != profession_code:
        st.warning("Il professionista non appartiene alla professione selezionata.")
        return
    catalog = snapshot.catalog[snapshot.catalog["profession_code"].eq(profession_code)].sort_values("catalog_order")
    # Presentation uses the personal portfolio when available: evaluated levels
    # follow the professional across structure transfers. Applicability and scores
    # continue to describe the current structure only.
    levels = snapshot.competency_level_row(person_key, portfolio=True)
    applicability = snapshot.applicability[snapshot.applicability["person_key"].eq(person_key)].iloc[0]
    dim_scores = snapshot.dimension_scores[snapshot.dimension_scores["person_key"].eq(person_key)].iloc[0]
    active_dims = _personal_active_dimensions(snapshot, profession_code, str(person["structure"]), person_key)
    transversal_catalog_dims = catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()
    trans_dims = [dimension for dimension in transversal_catalog_dims if dimension in active_dims]
    specific_dims = [dimension for dimension in active_dims if dimension not in trans_dims]
    badges = extract_badge_records(person)
    clinical_profile_badge = _clinical_profile_badge_for_person(snapshot, person_key)
    clinical_profile_history = _clinical_profile_history_for_person(snapshot, person_key)

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown("## Profilo professionista")
        st.caption("Attribute profile · livelli Benner e punteggi delle singole famiglie di competenze")
    with export_col:
        st.download_button(
            "Esporta PDF",
            data=professional_pdf(snapshot, person_key),
            file_name=f"Scheda_{person['surname']}_{person['name']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    identity_col, cluster_col, profile_badge_col, badge_col = st.columns([1.20, .72, 1.10, 1.05])
    with identity_col:
        profile_identity_card(person)
    with cluster_col:
        cluster_role_card(person.get("cluster_id"), person.get("cluster_probability"))
    with profile_badge_col:
        clinical_profile_badge_card(clinical_profile_badge)
    with badge_col:
        badge_shelf(badges)

    m1, m2, m3 = st.columns(3)
    with m1:
        kpi_card(
            "Completezza",
            fmt_percent(person["completeness"], 0),
            f"{fmt_score(person['valid_applicable'], 0)}/{fmt_score(person['applicable_count'], 0)} competenze",
        )
    with m2:
        kpi_card("Dimensioni attive", fmt_score(len(active_dims), 0), f"{len(trans_dims)} trasversali")
    with m3:
        kpi_card("Matricola", str(person.get("person_id") or "—"), str(person.get("profession_label") or ""))

    if not clinical_profile_history.empty:
        st.markdown("### Profili clinici pregressi")
        history_columns = st.columns(2)
        for index, (_, record) in enumerate(clinical_profile_history.iterrows()):
            with history_columns[index % 2]:
                clinical_profile_history_card(record)

    if badges:
        st.markdown("### Certificazioni")
        cert_columns = st.columns(2)
        for index, record in enumerate(badges):
            with cert_columns[index % 2]:
                certification_card({**record, **person.to_dict()})
                badge_key = str(record.get("badge_key") or "")
                if badge_key:
                    st.download_button(
                        "Scarica certificato PDF",
                        data=certification_pdf(snapshot, badge_key),
                        file_name=f"Certificazione_{record.get('id', 'BADGE')}_{person['surname']}_{person['name']}.pdf",
                        mime="application/pdf",
                        key=f"profile_cert_pdf_{badge_key}",
                        width="stretch",
                    )

    certified = _certified_competencies_for_person(snapshot, person_key)
    if not certified.empty:
        st.markdown("### Competenze certificate")
        certified_table = certified[[
            "code", "competency", "dimension", "certified_level_number",
            "certified_level_code", "certified_level_label", "badge_name",
            "assigned_date", "ifo_evaluation",
        ]].copy()
        certified_table["Fascia"] = certified.apply(certified_level_text, axis=1)
        certified_table["Livello competenza"] = (
            certified_table["certified_level_code"].astype(str)
            + " - " + certified_table["certified_level_label"].astype(str)
        )
        certified_table = certified_table.rename(columns={
            "code": "Codice",
            "competency": "Competenza",
            "dimension": "Dimensione",
            "badge_name": "Certificazione",
            "assigned_date": "Conseguita",
        })[[
            "Codice", "Competenza", "Dimensione", "Fascia",
            "Livello competenza", "Certificazione", "Conseguita",
        ]]
        st.dataframe(
            certified_table,
            hide_index=True,
            width="stretch",
            column_config={
                "Competenza": st.column_config.TextColumn(width="large"),
                "Dimensione": st.column_config.TextColumn(width="medium"),
            },
        )

    insight(
        "Ogni famiglia mostra il proprio punteggio /100. Ogni competenza è rappresentata "
        "dal mini-badge del livello Benner: N, PAV, C, A o E. Le competenze certificate "
        "sono valorizzate automaticamente dallo snapshot."
    )

    fm_attribute_profile(
        catalog,
        levels,
        applicability,
        dim_scores,
        trans_dims,
        title="Competenze trasversali",
    )
    if specific_dims:
        fm_attribute_profile(
            catalog,
            levels,
            applicability,
            dim_scores,
            specific_dims,
            title="Competenze specifiche attive",
        )

    # Portfolio storico: competenze specifiche già valutate che non sono oggi
    # applicabili nella struttura corrente. Restano patrimonio del professionista
    # ma non entrano nei punteggi/completeness del setting attuale.
    evaluated_levels = {"N", "PAV", "C", "A", "E"}
    inactive_specific_catalog = catalog[
        catalog["type"].ne("Trasversale")
        & catalog["code"].map(
            lambda code: str(levels.get(code, "") or "") in evaluated_levels
            and not bool(applicability.get(code, False))
        )
    ].copy()
    historical_dims = inactive_specific_catalog["dimension"].drop_duplicates().tolist()
    if historical_dims:
        portfolio_visibility = applicability.copy()
        for code in inactive_specific_catalog["code"].astype(str):
            portfolio_visibility.loc[code] = True
        portfolio_scores = pd.Series(dtype=float)
        fm_attribute_profile(
            catalog,
            levels,
            portfolio_visibility,
            portfolio_scores,
            historical_dims,
            title="Competenze specifiche nel portfolio · fuori dal perimetro attuale",
            empty_message="Nessuna competenza specifica storica valutata.",
        )
        st.caption(
            "Questi livelli appartengono al professionista ma non sono richiesti "
            "dalla struttura corrente; non incidono sui punteggi e sulla completezza attuali."
        )

    st.markdown("### Professionisti simili")
    ranking = snapshot.similarity[snapshot.similarity["person_key"].eq(person_key)].sort_values("rank").head(3)
    if ranking.empty:
        st.info("Similarità non disponibile: profilo non sufficientemente compilato.")
    else:
        columns = st.columns(3)
        for index, (_, item) in enumerate(ranking.iterrows()):
            neighbor = _person_row(snapshot, str(item["neighbor_key"]))
            with columns[index]:
                similarity_card(neighbor, item["similarity"], item.get("shared_dimensions"))
                if st.button("Confronta", key=f"profile_similarity_{item['neighbor_key']}", width="stretch"):
                    st.session_state["comparison_person_key"] = str(item["neighbor_key"])
                    _request_view("Similarità", person_key=person_key)
                    st.rerun()


def render_similarity(snapshot: SnapshotData, profession_code: str, person_key: str) -> None:
    target = _person_row(snapshot, person_key)
    ranking = snapshot.similarity[snapshot.similarity["person_key"].eq(person_key)].sort_values("rank").copy()
    ranking = ranking.merge(
        snapshot.professionals[["person_key", "person_id", "full_name", "structure", "cluster_id", "completeness"]].rename(columns={"person_key": "neighbor_key"}),
        on="neighbor_key",
        how="left",
    )

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown("## Similarità")
        st.caption(f"Profilo di riferimento: {target['full_name']} · {target['structure']}")
        insight(
            "L’indice di affinità /100 usa una distanza standardizzata sulle dimensioni "
            "validamente condivise entro la stessa professione. Valori elevati richiedono "
            "profili realmente vicini, non soltanto orientati nella stessa direzione."
        )
    with export_col:
        st.download_button(
            "Esporta PDF",
            data=similarity_pdf(snapshot, person_key),
            file_name=f"Similarita_{target['surname']}_{target['name']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    if ranking.empty:
        st.warning("Nessun profilo confrontabile disponibile.")
        return
    st.markdown("### Shortlist")
    columns = st.columns(3)
    for index, (_, item) in enumerate(ranking.head(3).iterrows()):
        neighbor = _person_row(snapshot, str(item["neighbor_key"]))
        with columns[index]:
            similarity_card(neighbor, item["similarity"], item.get("shared_dimensions"))

    table = ranking[[
        "person_id", "full_name", "structure", "similarity", "shared_dimensions",
        "cluster_id", "completeness", "neighbor_key",
    ]].copy()
    table.columns = [
        "Matricola", "Professionista", "Struttura", "Affinità /100",
        "Dimensioni condivise", "Cluster", "Completezza", "neighbor_key",
    ]
    st.dataframe(
        table.drop(columns="neighbor_key"),
        hide_index=True,
        column_config={
            "Affinità /100": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f"),
            "Completezza": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
        },
    )

    options = {f"{row.Professionista} · {row.Struttura}": row.neighbor_key for row in table.itertuples()}
    preferred = st.session_state.pop("comparison_person_key", None)
    default_index = list(options.values()).index(preferred) if preferred in options.values() else 0
    label = st.selectbox("Confronta con", list(options), index=default_index, key="similarity_compare")
    compare_key = options[label]
    compare = _person_row(snapshot, compare_key)
    target_dims = snapshot.dimension_scores[snapshot.dimension_scores["person_key"].eq(person_key)].iloc[0]
    compare_dims = snapshot.dimension_scores[snapshot.dimension_scores["person_key"].eq(compare_key)].iloc[0]
    trans_dims = _transversal_dimensions(snapshot, profession_code)
    st.plotly_chart(
        radar_chart(target_dims, compare_dims, trans_dims, str(target["full_name"]), str(compare["full_name"])),
        width="stretch",
        config={"displayModeBar": False},
    )


def render_certifications(snapshot: SnapshotData, profession_code: str) -> None:
    records = _certification_records(snapshot, profession_code)
    st.markdown("## Certificazioni")
    st.caption("Certificazioni attive registrate nello snapshot.")
    if not records:
        st.info("Nessuna certificazione attiva per la professione selezionata.")
        return

    frame = pd.DataFrame(records)
    frame["display_level"] = frame.apply(certified_level_text, axis=1)
    frame = frame.sort_values(["full_name", "label", "display_level"]).reset_index(drop=True)

    st.caption(
        f"{len(frame)} certificazioni · "
        f"{frame['person_key'].nunique()} professionisti · "
        f"{frame['id'].nunique()} tipologie"
    )

    with st.expander("Filtri", expanded=False):
        f1, f2, f3, f4 = st.columns(4)
        with f1:
            badge_filter = st.selectbox(
                "Certificazione",
                ["Tutte"] + sorted(frame["label"].dropna().astype(str).unique().tolist()),
                key="cert_badge_filter",
            )
        with f2:
            level_filter = st.selectbox(
                "Fascia",
                ["Tutte"] + sorted(frame["display_level"].dropna().astype(str).unique().tolist()),
                key="cert_level_filter",
            )
        with f3:
            structure_filter = st.selectbox(
                "Struttura",
                ["Tutte"] + sorted(frame["structure"].dropna().astype(str).unique().tolist()),
                key="cert_structure_filter",
            )
        with f4:
            person_filter = st.selectbox(
                "Professionista",
                ["Tutti"] + sorted(frame["full_name"].dropna().astype(str).unique().tolist()),
                key="cert_person_filter",
            )

    filtered = frame.copy()
    if badge_filter != "Tutte":
        filtered = filtered[filtered["label"].eq(badge_filter)]
    if level_filter != "Tutte":
        filtered = filtered[filtered["display_level"].eq(level_filter)]
    if structure_filter != "Tutte":
        filtered = filtered[filtered["structure"].eq(structure_filter)]
    if person_filter != "Tutti":
        filtered = filtered[filtered["full_name"].eq(person_filter)]

    if filtered.empty:
        st.warning("Nessuna certificazione corrisponde ai filtri selezionati.")
        return

    options: dict[str, str] = {}
    for record in filtered.to_dict("records"):
        label = (
            f"{record['full_name']} · {record['label']} · "
            f"{record['display_level']} · {record['structure']}"
        )
        options[label] = str(record["badge_key"])

    selected_label = st.selectbox(
        "Certificazione da visualizzare",
        list(options),
        key="cert_selected_record",
    )
    selected_key = options[selected_label]
    selected_record = filtered[
        filtered["badge_key"].astype(str).eq(selected_key)
    ].iloc[0].to_dict()
    image_file = str(selected_record.get("image_file") or "")
    image_payload = snapshot.badge_assets.get(image_file, b"")
    if image_payload:
        suffix = Path(image_file).suffix.casefold()
        mime = "image/png" if suffix == ".png" else "image/jpeg"
        selected_record["image_uri"] = (
            f"data:{mime};base64,{base64.b64encode(image_payload).decode('ascii')}"
        )

    certification_card(selected_record)
    action_pdf, action_profile = st.columns(2)
    with action_pdf:
        st.download_button(
            "Scarica certificato PDF",
            data=certification_pdf(snapshot, selected_key),
            file_name=(
                f"Certificazione_{selected_record['id']}_"
                f"{selected_record['surname']}_{selected_record['name']}.pdf"
            ),
            mime="application/pdf",
            key=f"cert_pdf_{selected_key}",
            width="stretch",
        )
    with action_profile:
        if st.button("Apri profilo", key=f"cert_profile_{selected_key}", width="stretch"):
            _request_view("Professionista", person_key=str(selected_record["person_key"]))
            st.rerun()

    with st.expander("Esportazione massiva", expanded=False):
        st.caption(f"Prepara un archivio ZIP con le {len(filtered)} certificazioni filtrate.")
        badge_keys = filtered["badge_key"].astype(str).tolist()
        signature = "|".join(sorted(badge_keys))
        if st.button("Prepara ZIP", key="prepare_certifications_zip", width="stretch"):
            with st.spinner("Preparazione certificati…"):
                st.session_state["certifications_zip_signature"] = signature
                st.session_state["certifications_zip_payload"] = certifications_zip(snapshot, badge_keys)
        if (
            st.session_state.get("certifications_zip_signature") == signature
            and st.session_state.get("certifications_zip_payload")
        ):
            st.download_button(
                "Scarica ZIP preparato",
                data=st.session_state["certifications_zip_payload"],
                file_name="Certificazioni_DAPSS_filtrate.zip",
                mime="application/zip",
                key="download_prepared_certifications_zip",
                width="stretch",
            )


def render_clusters(snapshot: SnapshotData, profession_code: str) -> None:
    assignments = snapshot.cluster_assignments[
        snapshot.cluster_assignments["profession_code"].eq(profession_code)
    ].copy()
    people = snapshot.professionals[snapshot.professionals["profession_code"].eq(profession_code)].copy()
    profiles = snapshot.cluster_profiles[
        snapshot.cluster_profiles["profession_code"].eq(profession_code)
    ].copy()
    st.markdown("## Cluster")
    if assignments.empty:
        st.info("Lo snapshot non contiene risultati di clustering. L’interfaccia è pronta a leggerli dal merge quando il modello viene pubblicato.")
        return

    clusters = sorted(assignments["cluster_id"].dropna().astype(str).unique().tolist())
    columns = st.columns(min(4, len(clusters)))
    for index, cluster_id in enumerate(clusters):
        roster = people[people["cluster_id"].eq(cluster_id)]
        with columns[index % len(columns)]:
            kpi_card(
                f"Cluster {cluster_id}",
                fmt_score(len(roster), 0),
                f"aderenza media {fmt_percent(roster['cluster_probability'].mean(), 0)}",
            )

    st.plotly_chart(cluster_scatter(assignments, people), width="stretch", config={"displayModeBar": False})

    selected_cluster = st.selectbox("Cluster", clusters, key="cluster_filter")
    export_col, _ = st.columns([1, 5])
    with export_col:
        st.download_button(
            "Esporta PDF",
            data=cluster_pdf(snapshot, profession_code, selected_cluster),
            file_name=f"Cluster_{profession_code}_{selected_cluster}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    profile = profiles[profiles["cluster_id"].eq(selected_cluster)].copy()
    left, right = st.columns([1.35, 1])
    with left:
        st.markdown("### Profilo medio del cluster")
        st.plotly_chart(horizontal_bars(profile, "dimension", "score"), width="stretch", config={"displayModeBar": False})
    with right:
        st.markdown("### Rosa del cluster")
        roster = people[people["cluster_id"].eq(selected_cluster)][[
            "person_id", "full_name", "structure", "completeness", "cluster_probability", "person_key"
        ]].sort_values(["structure", "full_name"])
        event = st.dataframe(
            roster.drop(columns="person_key"),
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="cluster_roster",
            column_config={
                "person_id": "Matricola",
                "cluster_probability": st.column_config.NumberColumn("Aderenza", format="%.0f%%"),
                "completeness": st.column_config.ProgressColumn("Completezza", min_value=0, max_value=100, format="%.0f%%"),
                "full_name": "Professionista",
                "structure": "Struttura",
            },
        )
        rows = event.selection.rows if event and hasattr(event, "selection") else []
        if rows:
            _request_view("Professionista", person_key=str(roster.iloc[rows[0]]["person_key"]))
            st.rerun()


_apply_requested_state()

if not st.session_state.get("snapshot_bytes"):
    _snapshot_gate()

try:
    snapshot = _load_snapshot()
except Exception as exc:
    st.error(f"Snapshot non valido o non leggibile: {exc}")
    st.caption("Rimuovi il file dalla sessione e carica nuovamente uno snapshot ZIP valido.")
    _snapshot_controls()
    st.stop()

if "view_widget" not in st.session_state:
    st.session_state["view_widget"] = "Panoramica"

profession_count = snapshot.professionals.shape[0]
first_profession = snapshot.professions[0]
topbar(
    snapshot.snapshot_id,
    snapshot.status,
    snapshot.profession_label(first_profession),
    profession_count,
    str(snapshot.manifest.get("created_at", "")),
)

profession_code, profession_label, area, structure, profession_people = _profession_context(snapshot)

view = st.segmented_control(
    "Vista",
    VIEWS,
    key="view_widget",
    label_visibility="collapsed",
    width="stretch",
)
view = view or "Panoramica"
person_key = st.session_state["person_key"]

if view == "Panoramica":
    render_overview(snapshot, profession_code, profession_label, area)
elif view == "Rosa reparto":
    render_department(snapshot, profession_code, structure)
elif view == "Professionista":
    render_professional(snapshot, profession_code, person_key)
elif view == "Similarità":
    render_similarity(snapshot, profession_code, person_key)
elif view == "Certificazioni":
    render_certifications(snapshot, profession_code)
elif view == "Cluster":
    render_clusters(snapshot, profession_code)

st.caption(
    f"Snapshot {snapshot.snapshot_id} · {snapshot.status} · dati ad uso interno · "
    "punteggi e percentili versionati nel manifest"
)
