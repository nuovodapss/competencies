from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from utils.charts import (
    cluster_composition,
    cluster_scatter,
    horizontal_bars,
    radar_chart,
    score_distribution,
)
from utils.reports import (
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
    attribute_grid,
    department_card,
    dimension_pills,
    fmt_percent,
    fmt_score,
    inject_css,
    insight,
    kpi_card,
    professional_card,
    score_card,
    similarity_card,
    topbar,
)

APP_ROOT = Path(__file__).resolve().parent
VIEWS = ["Panoramica", "Rosa reparto", "Professionista", "Similarità", "Cluster"]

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


@st.cache_data(scope="session", show_spinner="Validazione snapshot…")
def _load_uploaded_snapshot(data: bytes, filename: str) -> SnapshotData:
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
    uploaded_bytes = st.session_state.get("snapshot_bytes")
    uploaded_name = st.session_state.get("snapshot_name", "snapshot.zip")
    if uploaded_bytes:
        return _load_uploaded_snapshot(uploaded_bytes, uploaded_name)
    default_path = resolve_default_snapshot_path(APP_ROOT)
    return _load_local_snapshot(str(default_path))


def _snapshot_controls() -> None:
    with st.popover("Snapshot", icon="📦", width="content"):
        st.caption("Il dataset rimane un elemento tecnico e non una sezione dell’app.")
        uploaded = st.file_uploader(
            "Sostituisci snapshot ufficiale",
            type=["zip"],
            key="snapshot_uploader",
            help="Caricare il pacchetto generato dal merge della Direzione.",
        )
        if uploaded is not None:
            payload = uploaded.getvalue()
            if payload and payload != st.session_state.get("snapshot_bytes"):
                st.session_state["snapshot_bytes"] = payload
                st.session_state["snapshot_name"] = uploaded.name
                st.cache_data.clear()
                st.rerun()
        if st.session_state.get("snapshot_bytes") and st.button("Ripristina snapshot locale"):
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
    return snapshot.professionals[snapshot.professionals["person_key"].eq(person_key)].iloc[0]


def render_overview(snapshot: SnapshotData, profession_code: str, profession_label: str, area: str) -> None:
    people = snapshot.professionals[snapshot.professionals["profession_code"].eq(profession_code)].copy()
    departments = snapshot.department_stats[snapshot.department_stats["profession_code"].eq(profession_code)].copy()
    if area != "Tutte le aree":
        people = people[people["area_label"].eq(area)]
        departments = departments[departments["area_label"].eq(area)]
    valid_scores = people["total_score"].dropna()

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown("## Panoramica Direzione")
        insight("Il totale mostra la mediana dei profili validi. Percentili, similarità e cluster sono sempre calcolati entro la professione.")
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
        kpi_card("Totale mediano", f"{fmt_score(valid_scores.median(), 0)} /100", f"{len(valid_scores)} profili validi")
    with k2:
        kpi_card("Professionisti", fmt_score(len(people), 0), profession_label)
    with k3:
        kpi_card("Completezza", fmt_percent(people["completeness"].mean(), 0), "media del perimetro")
    with k4:
        kpi_card("Strutture", fmt_score(departments["structure"].nunique(), 0), area)
    with k5:
        kpi_card("Competenze", fmt_score(snapshot.catalog[snapshot.catalog["profession_code"].eq(profession_code)].shape[0], 0), "catalogo attivo")

    left, right = st.columns([1.6, 1])
    with left:
        st.markdown("### Distribuzione del totale")
        st.plotly_chart(score_distribution(valid_scores), width="stretch", config={"displayModeBar": False})
    with right:
        st.markdown("### Composizione cluster")
        if people["cluster_id"].notna().any():
            st.plotly_chart(cluster_composition(people), width="stretch", config={"displayModeBar": False})
        else:
            st.info("Clustering non presente nello snapshot.")

    st.markdown("### Reparti a colpo d’occhio")
    preview = departments.sort_values(["n_total", "structure"], ascending=[False, True]).head(9)
    columns = st.columns(3)
    for index, (_, row) in enumerate(preview.iterrows()):
        with columns[index % 3]:
            department_card(row)
            if st.button("Apri rosa", key=f"overview_department_{row['structure']}", width="stretch"):
                _request_view("Rosa reparto", structure=str(row["structure"]))
                st.rerun()

    table = departments[[
        "structure", "area_label", "n_total", "n_valid", "median_score",
        "department_percentile", "completeness", "prevalent_cluster",
    ]].copy()
    table.columns = ["Struttura", "Area", "N", "Profili validi", "Totale mediano", "Percentile", "Completezza", "Cluster"]
    event = st.dataframe(
        table.sort_values(["Area", "Struttura"]),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="overview_department_table",
        column_config={
            "Totale mediano": st.column_config.NumberColumn(format="%.0f /100"),
            "Percentile": st.column_config.NumberColumn(format="P%.0f"),
            "Completezza": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
        },
    )
    rows = event.selection.rows if event and hasattr(event, "selection") else []
    if rows:
        selected = table.sort_values(["Area", "Struttura"]).iloc[rows[0]]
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
    stats = snapshot.department_stats[
        snapshot.department_stats["profession_code"].eq(profession_code)
        & snapshot.department_stats["structure"].eq(selected_structure)
    ].iloc[0]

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

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        kpi_card("Professionisti", fmt_score(stats["n_total"], 0), f"{fmt_score(stats['n_valid'], 0)} profili validi")
    with k2:
        kpi_card("Totale mediano", f"{fmt_score(stats['median_score'], 0)} /100", "reparto")
    with k3:
        kpi_card("Percentile reparto", f"P{fmt_score(stats['department_percentile'], 0)}", "entro professione")
    with k4:
        kpi_card("Completezza", fmt_percent(stats["completeness"], 0), "media reparto")
    with k5:
        kpi_card("Cluster prevalente", str(stats.get("prevalent_cluster") or "—"), "descrittivo")

    active_dims = _active_dimensions(snapshot, profession_code, selected_structure)
    trans_dims = _transversal_dimensions(snapshot, profession_code)
    specific_dims = [dim for dim in active_dims if dim not in trans_dims]
    dimension_scores = snapshot.dimension_scores[
        snapshot.dimension_scores["person_key"].isin(roster["person_key"])
    ].set_index("person_key")
    specific_scores = dimension_scores[specific_dims].mean(axis=1, skipna=True) if specific_dims else pd.Series(np.nan, index=dimension_scores.index)

    mode = st.segmented_control("Visualizzazione rosa", ["CARTE", "MATRICE"], default="CARTE", key="roster_mode", label_visibility="collapsed")
    if mode == "CARTE":
        sorted_roster = roster.sort_values(["surname", "name"])
        columns = st.columns(3)
        for index, (_, person) in enumerate(sorted_roster.iterrows()):
            with columns[index % 3]:
                professional_card(person, specific_scores.get(person["person_key"], np.nan))
                if st.button("Apri profilo", key=f"roster_person_{person['person_key']}", width="stretch"):
                    _request_view("Professionista", person_key=str(person["person_key"]))
                    st.rerun()
    else:
        table = roster[[
            "person_key", "full_name", "total_score", "profession_percentile",
            "completeness", "cluster_id", "cluster_probability",
        ]].copy()
        table["specific_score"] = table["person_key"].map(specific_scores)
        table = table[["full_name", "total_score", "profession_percentile", "specific_score", "completeness", "cluster_id", "cluster_probability", "person_key"]]
        table.columns = ["Professionista", "Totale", "Percentile", "Specifiche", "Completezza", "Cluster", "Probabilità", "person_key"]
        visible = table.drop(columns="person_key")
        event = st.dataframe(
            visible,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="roster_matrix",
            column_config={
                "Totale": st.column_config.NumberColumn(format="%.0f /100"),
                "Percentile": st.column_config.NumberColumn(format="P%.0f"),
                "Specifiche": st.column_config.NumberColumn(format="%.0f"),
                "Completezza": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
                "Probabilità": st.column_config.NumberColumn(format="%.0f%%"),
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
    levels = snapshot.competency_values[snapshot.competency_values["person_key"].eq(person_key)].iloc[0]
    applicability = snapshot.applicability[snapshot.applicability["person_key"].eq(person_key)].iloc[0]
    dim_scores = snapshot.dimension_scores[snapshot.dimension_scores["person_key"].eq(person_key)].iloc[0]
    active_dims = _active_dimensions(snapshot, profession_code, str(person["structure"]))
    cohort_size = snapshot.professionals[
        snapshot.professionals["profession_code"].eq(profession_code)
        & snapshot.professionals["total_score"].notna()
    ].shape[0]

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown(f"## {person['full_name']}")
        st.caption(f"{person['profession_label']} · {person['structure']} · {person['area_label']}")
    with export_col:
        st.download_button(
            "Esporta PDF",
            data=professional_pdf(snapshot, person_key),
            file_name=f"Scheda_{person['surname']}_{person['name']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    c1, c2, c3, c4 = st.columns([1.15, 1, 1, 1])
    with c1:
        score_card(person["total_score"], person["profession_percentile"], str(person["profession_label"]), cohort_size)
    with c2:
        kpi_card("Completezza", fmt_percent(person["completeness"], 0), f"{fmt_score(person['valid_applicable'], 0)}/{fmt_score(person['applicable_count'], 0)} competenze")
    with c3:
        kpi_card("Cluster", str(person.get("cluster_id") or "—"), fmt_percent(person.get("cluster_probability"), 0))
    with c4:
        kpi_card("Badge", "0", "struttura pronta per l’attivazione")

    dimension_frame = pd.DataFrame({
        "Dimensione": active_dims,
        "Score": [pd.to_numeric(dim_scores.get(dim), errors="coerce") for dim in active_dims],
    })
    st.markdown("### Profilo dimensionale")
    dimension_pills(active_dims)
    st.plotly_chart(horizontal_bars(dimension_frame, "Dimensione", "Score"), width="stretch", config={"displayModeBar": False})

    detail_mode = st.segmented_control(
        "Dettaglio profilo",
        ["DIMENSIONI", "TUTTE LE COMPETENZE"],
        default="TUTTE LE COMPETENZE",
        key="profile_detail_mode",
        label_visibility="collapsed",
    )
    if detail_mode == "DIMENSIONI":
        st.dataframe(
            dimension_frame,
            hide_index=True,
            column_config={"Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f /100")},
        )
    else:
        attribute_grid(catalog, levels, applicability, dim_scores, active_dims)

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
        snapshot.professionals[["person_key", "full_name", "structure", "total_score", "profession_percentile", "completeness"]].rename(columns={"person_key": "neighbor_key"}),
        on="neighbor_key",
        how="left",
    )

    title_col, export_col = st.columns([5, 1])
    with title_col:
        st.markdown("## Similarità")
        st.caption(f"Profilo di riferimento: {target['full_name']} · {target['structure']}")
        insight("Il ranking considera soltanto professionisti della stessa professione e dimensioni validamente condivise.")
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

    table = ranking[["full_name", "structure", "similarity", "shared_dimensions", "total_score", "profession_percentile", "neighbor_key"]].copy()
    table.columns = ["Professionista", "Struttura", "Similarità", "Dimensioni condivise", "Totale", "Percentile", "neighbor_key"]
    st.dataframe(
        table.drop(columns="neighbor_key"),
        hide_index=True,
        column_config={
            "Similarità": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
            "Totale": st.column_config.NumberColumn(format="%.0f /100"),
            "Percentile": st.column_config.NumberColumn(format="P%.0f"),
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
                f"mediana {fmt_score(roster['total_score'].median(), 0)} /100",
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
            "full_name", "structure", "total_score", "profession_percentile", "cluster_probability", "person_key"
        ]].sort_values(["structure", "full_name"])
        event = st.dataframe(
            roster.drop(columns="person_key"),
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="cluster_roster",
            column_config={
                "total_score": st.column_config.NumberColumn("Totale", format="%.0f /100"),
                "profession_percentile": st.column_config.NumberColumn("Percentile", format="P%.0f"),
                "cluster_probability": st.column_config.NumberColumn("Probabilità", format="%.0f%%"),
                "full_name": "Professionista",
                "structure": "Struttura",
            },
        )
        rows = event.selection.rows if event and hasattr(event, "selection") else []
        if rows:
            _request_view("Professionista", person_key=str(roster.iloc[rows[0]]["person_key"]))
            st.rerun()


_apply_requested_state()

try:
    snapshot = _load_snapshot()
except Exception as exc:
    st.error(f"Impossibile caricare lo snapshot: {exc}")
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
elif view == "Cluster":
    render_clusters(snapshot, profession_code)

st.caption(
    f"Snapshot {snapshot.snapshot_id} · {snapshot.status} · dati ad uso interno · "
    "punteggi e percentili versionati nel manifest"
)
