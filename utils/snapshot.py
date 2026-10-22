from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

SUPPORTED_SCHEMAS = {"DAPSS_SNAPSHOT_V1", "DAPSS_SNAPSHOT_V2", "DAPSS_SNAPSHOT_V3"}

REQUIRED_TABLES = {
    "professionals",
    "catalog",
    "structure_mapping",
    "competency_values",
    "applicability",
    "dimension_scores",
    "similarity",
    "cluster_assignments",
    "cluster_profiles",
    "department_stats",
}

OPTIONAL_TABLES = {
    "cluster_catalog",
    "badge_catalog",
    "badge_assignments",
    "badge_competency_map",
    "certified_competencies",
    "competency_portfolio_values",
    "clinical_profile_badge_catalog",
    "clinical_profile_badges",
    "clinical_profile_badge_history",
}


@dataclass
class SnapshotData:
    manifest: dict
    professionals: pd.DataFrame
    catalog: pd.DataFrame
    structure_mapping: pd.DataFrame
    competency_values: pd.DataFrame
    applicability: pd.DataFrame
    dimension_scores: pd.DataFrame
    similarity: pd.DataFrame
    cluster_assignments: pd.DataFrame
    cluster_profiles: pd.DataFrame
    department_stats: pd.DataFrame
    source_label: str
    source_hash: str
    cluster_catalog: pd.DataFrame = field(default_factory=pd.DataFrame)
    badge_catalog: pd.DataFrame = field(default_factory=pd.DataFrame)
    badge_assignments: pd.DataFrame = field(default_factory=pd.DataFrame)
    badge_competency_map: pd.DataFrame = field(default_factory=pd.DataFrame)
    certified_competencies: pd.DataFrame = field(default_factory=pd.DataFrame)
    competency_portfolio_values: pd.DataFrame = field(default_factory=pd.DataFrame)
    clinical_profile_badge_catalog: pd.DataFrame = field(default_factory=pd.DataFrame)
    clinical_profile_badges: pd.DataFrame = field(default_factory=pd.DataFrame)
    clinical_profile_badge_history: pd.DataFrame = field(default_factory=pd.DataFrame)
    badge_assets: dict[str, bytes] = field(default_factory=dict)
    clinical_profile_badge_assets: dict[str, bytes] = field(default_factory=dict)
    brand_assets: dict[str, bytes] = field(default_factory=dict)

    @property
    def snapshot_id(self) -> str:
        return str(self.manifest.get("snapshot_id", "SNAPSHOT"))

    @property
    def status(self) -> str:
        return str(self.manifest.get("status", "UNKNOWN"))

    @property
    def professions(self) -> list[str]:
        return sorted(self.professionals["profession_code"].dropna().astype(str).unique().tolist())

    def profession_label(self, code: str) -> str:
        meta = self.manifest.get("professions", {}).get(code, {})
        if meta.get("label"):
            return str(meta["label"])
        matches = self.professionals.loc[
            self.professionals["profession_code"].eq(code), "profession_label"
        ]
        return str(matches.iloc[0]) if not matches.empty else code

    def competency_level_row(self, person_key: str, *, portfolio: bool = True) -> pd.Series:
        """Return the person's competency levels.

        When the snapshot exposes competency_portfolio_values, the portfolio is used
        for presentation because evaluated levels follow the professional even after
        a structure transfer. Calculations remain based on competency_values and
        applicability.
        """
        source = (
            self.competency_portfolio_values
            if portfolio and not self.competency_portfolio_values.empty
            else self.competency_values
        )
        matches = source[source["person_key"].eq(person_key)]
        return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)


    def clinical_profile_badge_row(self, person_key: str) -> pd.Series:
        table = getattr(self, "clinical_profile_badges", pd.DataFrame())
        if table is None or table.empty or "person_key" not in table.columns:
            return pd.Series(dtype=object)
        matches = table[table["person_key"].eq(str(person_key))]
        return matches.iloc[0] if not matches.empty else pd.Series(dtype=object)

    def clinical_profile_history_rows(self, person_key: str) -> pd.DataFrame:
        table = getattr(self, "clinical_profile_badge_history", pd.DataFrame())
        if table is None or table.empty or "person_key" not in table.columns:
            return pd.DataFrame()
        rows = table[table["person_key"].eq(str(person_key))].copy()
        if "exit_date" in rows.columns:
            rows = rows.sort_values("exit_date", ascending=False, kind="stable")
        return rows


def _hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_csv_bytes(data: bytes) -> pd.DataFrame:
    if not data:
        return pd.DataFrame()
    return pd.read_csv(
        io.BytesIO(data),
        compression="gzip",
        dtype=str,
        keep_default_na=False,
    )


def _empty_optional_frames() -> dict[str, pd.DataFrame]:
    return {name: pd.DataFrame() for name in OPTIONAL_TABLES}


def _normalise_shared_keys(frame: pd.DataFrame) -> None:
    if frame.empty:
        return
    if "profession_code" in frame.columns:
        frame["profession_code"] = frame["profession_code"].astype(str).str.strip().str.upper()
    if "structure" in frame.columns:
        frame["structure"] = frame["structure"].astype(str).str.strip()
    if "person_key" in frame.columns:
        frame["person_key"] = frame["person_key"].astype(str).str.strip()
    if "neighbor_key" in frame.columns:
        frame["neighbor_key"] = frame["neighbor_key"].astype(str).str.strip()


def _coerce_snapshot_types(snapshot: SnapshotData) -> SnapshotData:
    for table_name in REQUIRED_TABLES | OPTIONAL_TABLES:
        _normalise_shared_keys(getattr(snapshot, table_name))

    numeric_columns = {
        "professionals": [
            "total_score",
            "profession_percentile",
            "completeness",
            "valid_applicable",
            "applicable_count",
            "valid_transversal",
            "transversal_count",
            "valid_dimensions",
            "cluster_probability",
            "badge_count",
            "certified_competency_count",
            "portfolio_competency_count",
            "historical_nonapplicable_count",
            "clinical_profile_badge_level_value",
            "clinical_profile_specific_count",
            "clinical_profile_evaluated_count",
            "clinical_profile_evaluated_pct",
        ],
        "similarity": ["rank", "similarity", "shared_dimensions"],
        "cluster_assignments": ["cluster_probability", "embedding_x", "embedding_y"],
        "cluster_profiles": ["score", "profession_score", "cluster_size"],
        "badge_assignments": [
            "certified_level_number",
            "certified_competency_count",
            "portfolio_competency_count",
            "historical_nonapplicable_count",
            "clinical_profile_badge_level_value",
            "clinical_profile_specific_count",
            "clinical_profile_evaluated_count",
            "clinical_profile_evaluated_pct",
        ],
        "certified_competencies": ["certified_level_number"],
        "clinical_profile_badges": [
            "specific_competency_count",
            "evaluated_specific_count",
            "evaluated_specific_pct",
            "badge_level_value",
            "qualified_count",
            "qualified_pct",
        ],
        "clinical_profile_badge_catalog": [
            "order",
            "quota_min",
            "level_value",
        ],
        "clinical_profile_badge_history": ["badge_level_value"],
        "department_stats": [
            "n_total",
            "n_valid",
            "median_score",
            "mean_score",
            "completeness",
            "department_percentile",
        ],
    }
    for table_name, columns in numeric_columns.items():
        frame = getattr(snapshot, table_name)
        for column in columns:
            if column in frame.columns:
                frame[column] = pd.to_numeric(frame[column], errors="coerce")

    if not snapshot.dimension_scores.empty:
        for column in snapshot.dimension_scores.columns:
            if column in {"person_key", "profession_code"}:
                continue
            snapshot.dimension_scores[column] = pd.to_numeric(
                snapshot.dimension_scores[column], errors="coerce"
            )

    if not snapshot.applicability.empty:
        for column in snapshot.applicability.columns:
            if column in {"person_key", "profession_code"}:
                continue
            snapshot.applicability[column] = (
                snapshot.applicability[column]
                .astype(str)
                .str.strip()
                .str.casefold()
                .isin({"true", "1", "si", "sì"})
            )
    return snapshot


def _asset_uri(payload: bytes, filename: str) -> str:
    if not payload:
        return ""
    suffix = Path(filename).suffix.casefold()
    mime = "image/png" if suffix == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(payload).decode('ascii')}"


def _enrich_professionals_with_badges(snapshot: SnapshotData) -> SnapshotData:
    professionals = snapshot.professionals
    defaults = {
        "badge_ids": "",
        "badge_labels": "",
        "badge_levels": "",
        "badge_dates": "",
        "badge_image_files": "",
        "badge_records_json": "",
    }
    for column, default in defaults.items():
        if column not in professionals.columns:
            professionals[column] = default

    if snapshot.badge_assignments.empty:
        return snapshot

    catalog_by_id: dict[str, dict[str, str]] = {}
    for _, row in snapshot.badge_catalog.iterrows():
        badge_id = str(row.get("badge_id", "")).strip()
        if badge_id:
            catalog_by_id[badge_id] = {str(k): str(v) for k, v in row.to_dict().items()}

    grouped: dict[str, list[dict[str, str]]] = {}
    for _, assignment in snapshot.badge_assignments.iterrows():
        if str(assignment.get("status", "ATTIVO")).strip().upper() != "ATTIVO":
            continue
        person_key = str(assignment.get("person_key", "")).strip()
        badge_id = str(assignment.get("badge_id", "")).strip()
        if not person_key or not badge_id:
            continue
        meta = catalog_by_id.get(badge_id, {})
        level = str(assignment.get("level", "")).strip().upper()
        assigned_date = str(assignment.get("assigned_date", "")).strip()
        filename = str(assignment.get("image_file", "")).strip()
        asset = snapshot.badge_assets.get(filename, b"")
        record = {
            "id": badge_id,
            "badge_key": str(assignment.get("badge_key", "")).strip(),
            "person_key": person_key,
            "label": str(meta.get("name") or badge_id),
            "description": str(meta.get("description") or meta.get("name") or badge_id),
            "level": level,
            "assigned_date": assigned_date,
            "image_file": filename,
            "image_uri": _asset_uri(asset, filename),
            "certified_level_number": str(assignment.get("certified_level_number", "")).strip(),
            "certified_level_code": str(assignment.get("certified_level_code", "")).strip(),
            "certified_level_label": str(assignment.get("certified_level_label", "")).strip(),
            "certified_competency_count": str(assignment.get("certified_competency_count", "")).strip(),
            "mapping_status": str(assignment.get("mapping_status", "")).strip(),
            "structure": str(assignment.get("structure", "")).strip(),
            "profession_label": str(assignment.get("profession_label", "")).strip(),
        }
        grouped.setdefault(person_key, []).append(record)

    for person_key, records in grouped.items():
        mask = professionals["person_key"].eq(person_key)
        if not mask.any():
            continue
        professionals.loc[mask, "badge_ids"] = "; ".join(r["id"] for r in records)
        professionals.loc[mask, "badge_labels"] = "; ".join(r["label"] for r in records)
        professionals.loc[mask, "badge_levels"] = "; ".join(r["level"] for r in records)
        professionals.loc[mask, "badge_dates"] = "; ".join(r["assigned_date"] for r in records)
        professionals.loc[mask, "badge_image_files"] = "; ".join(r["image_file"] for r in records)
        professionals.loc[mask, "badge_records_json"] = json.dumps(records, ensure_ascii=False)
        professionals.loc[mask, "badge_count"] = len(records)
    return snapshot



def _enrich_professionals_with_clinical_profile_badges(snapshot: SnapshotData) -> SnapshotData:
    professionals = snapshot.professionals
    defaults = {
        "clinical_profile_badge_id": "",
        "clinical_profile_badge_name": "",
        "clinical_profile_badge_level": "",
        "clinical_profile_badge_image": "",
        "clinical_profile_badge_image_uri": "",
        "clinical_profile_badge_status": "",
        "clinical_profile_badge_assigned_date": "",
        "clinical_profile_badge_structure": "",
        "clinical_profile_badge_specific_count": "",
        "clinical_profile_badge_evaluated_count": "",
        "clinical_profile_badge_evaluated_pct": "",
        "clinical_profile_badge_qualified_pct": "",
    }
    for column, default in defaults.items():
        if column not in professionals.columns:
            professionals[column] = default

    profile_badges = getattr(snapshot, "clinical_profile_badges", pd.DataFrame())
    if profile_badges is None or profile_badges.empty:
        return snapshot

    for _, row in profile_badges.iterrows():
        person_key = str(row.get("person_key", "")).strip()
        if not person_key:
            continue
        mask = professionals["person_key"].eq(person_key)
        if not mask.any():
            continue
        filename = str(row.get("image_file", "")).strip()
        profile_assets = getattr(snapshot, "clinical_profile_badge_assets", {}) or {}
        asset = profile_assets.get(filename, b"")
        values = {
            "clinical_profile_badge_id": str(row.get("badge_id", "")).strip(),
            "clinical_profile_badge_name": str(row.get("badge_name", "")).strip(),
            "clinical_profile_badge_level": str(row.get("badge_level_code", "")).strip(),
            "clinical_profile_badge_image": filename,
            "clinical_profile_badge_image_uri": _asset_uri(asset, filename),
            "clinical_profile_badge_status": str(row.get("status", "")).strip(),
            "clinical_profile_badge_assigned_date": str(row.get("assigned_date", "")).strip(),
            "clinical_profile_badge_structure": str(row.get("structure", "")).strip(),
            "clinical_profile_badge_specific_count": row.get("specific_competency_count", ""),
            "clinical_profile_badge_evaluated_count": row.get("evaluated_specific_count", ""),
            "clinical_profile_badge_evaluated_pct": row.get("evaluated_specific_pct", ""),
            "clinical_profile_badge_qualified_pct": row.get("qualified_pct", ""),
        }
        for column, value in values.items():
            professionals.loc[mask, column] = value
    return snapshot


def _validate_snapshot(snapshot: SnapshotData) -> None:
    schema_version = str(snapshot.manifest.get("schema_version", ""))
    if schema_version not in SUPPORTED_SCHEMAS:
        raise ValueError(f"Schema snapshot non supportato: {schema_version}")
    if snapshot.professionals.empty:
        raise ValueError("Lo snapshot non contiene professionisti.")
    required_professional_columns = {
        "person_key",
        "profession_code",
        "full_name",
        "area_label",
        "structure",
        "total_score",
        "profession_percentile",
        "completeness",
    }
    missing = required_professional_columns - set(snapshot.professionals.columns)
    if missing:
        raise ValueError(f"Tabella professionals incompleta: {sorted(missing)}")
    if snapshot.professionals["person_key"].duplicated().any():
        raise ValueError("Lo snapshot contiene person_key duplicate.")

    professional_codes = set(snapshot.professionals["profession_code"].dropna().astype(str))
    for table_name in REQUIRED_TABLES - {"professionals"}:
        frame = getattr(snapshot, table_name)
        if "profession_code" not in frame.columns or frame.empty:
            continue
        table_codes = set(frame["profession_code"].dropna().astype(str))
        unexpected = table_codes - professional_codes
        if unexpected:
            raise ValueError(
                f"Tabella {table_name}: codici professione non presenti nei professionisti: "
                f"{sorted(unexpected)}"
            )

    if schema_version in {"DAPSS_SNAPSHOT_V2", "DAPSS_SNAPSHOT_V3"} and snapshot.manifest.get("badges"):
        if snapshot.badge_catalog.empty:
            raise ValueError("Snapshot V2: tabella badge_catalog mancante o vuota.")
        if snapshot.badge_assignments.empty:
            raise ValueError("Snapshot V2/V3: tabella badge_assignments mancante o vuota.")
    if schema_version == "DAPSS_SNAPSHOT_V3":
        if snapshot.badge_competency_map.empty:
            raise ValueError("Snapshot V3: tabella badge_competency_map mancante o vuota.")
        if snapshot.certified_competencies.empty:
            raise ValueError("Snapshot V3: tabella certified_competencies mancante o vuota.")


def _build_snapshot(
    *,
    manifest: dict,
    frames: dict[str, pd.DataFrame],
    source_label: str,
    source_hash: str,
    badge_assets: dict[str, bytes],
    clinical_profile_badge_assets: dict[str, bytes],
    brand_assets: dict[str, bytes],
) -> SnapshotData:
    optional = _empty_optional_frames()
    optional.update({name: frames.get(name, pd.DataFrame()) for name in OPTIONAL_TABLES})
    snapshot = SnapshotData(
        manifest=manifest,
        source_label=source_label,
        source_hash=source_hash,
        badge_assets=badge_assets,
        clinical_profile_badge_assets=clinical_profile_badge_assets,
        brand_assets=brand_assets,
        **{name: frames[name] for name in REQUIRED_TABLES},
        **optional,
    )
    snapshot = _coerce_snapshot_types(snapshot)
    snapshot = _enrich_professionals_with_badges(snapshot)
    snapshot = _enrich_professionals_with_clinical_profile_badges(snapshot)
    _validate_snapshot(snapshot)
    return snapshot


def load_snapshot_directory(path: str | Path) -> SnapshotData:
    root = Path(path)
    manifest_path = root / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"manifest.json non trovato in {root}")
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    tables = manifest.get("tables", {})
    missing_tables = REQUIRED_TABLES - set(tables)
    if missing_tables:
        raise ValueError(f"Manifest incompleto: {sorted(missing_tables)}")

    frames: dict[str, pd.DataFrame] = {}
    digest = hashlib.sha256(manifest_bytes)
    for table_name in sorted(REQUIRED_TABLES | OPTIONAL_TABLES):
        if table_name not in tables:
            continue
        table_path = root / tables[table_name]
        if not table_path.exists():
            if table_name in REQUIRED_TABLES:
                raise FileNotFoundError(f"Tabella {table_name} non trovata: {table_path}")
            continue
        payload = table_path.read_bytes()
        digest.update(payload)
        frames[table_name] = _read_csv_bytes(payload)

    badge_assets: dict[str, bytes] = {}
    assets_dir = root / "badge_assets"
    if assets_dir.exists():
        for image_path in assets_dir.iterdir():
            if image_path.is_file():
                payload = image_path.read_bytes()
                badge_assets[image_path.name] = payload
                digest.update(payload)

    clinical_profile_badge_assets: dict[str, bytes] = {}
    clinical_profile_dir = root / "clinical_profile_badge_assets"
    if clinical_profile_dir.exists():
        for image_path in clinical_profile_dir.iterdir():
            if image_path.is_file():
                payload = image_path.read_bytes()
                clinical_profile_badge_assets[image_path.name] = payload
                digest.update(payload)

    brand_assets: dict[str, bytes] = {}
    brand_dir = root / "brand_assets"
    if brand_dir.exists():
        for image_path in brand_dir.iterdir():
            if image_path.is_file():
                payload = image_path.read_bytes()
                brand_assets[image_path.name] = payload
                digest.update(payload)

    return _build_snapshot(
        manifest=manifest,
        frames=frames,
        source_label=str(root),
        source_hash=digest.hexdigest(),
        badge_assets=badge_assets,
        clinical_profile_badge_assets=clinical_profile_badge_assets,
        brand_assets=brand_assets,
    )


def load_snapshot_zip_bytes(data: bytes, source_label: str = "Snapshot caricato") -> SnapshotData:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = set(archive.namelist())
        manifest_name = next((name for name in names if name.endswith("manifest.json")), None)
        if not manifest_name:
            raise ValueError("Lo ZIP non contiene manifest.json.")
        manifest = json.loads(archive.read(manifest_name).decode("utf-8"))
        tables = manifest.get("tables", {})
        missing_tables = REQUIRED_TABLES - set(tables)
        if missing_tables:
            raise ValueError(f"Manifest incompleto: {sorted(missing_tables)}")

        base = Path(manifest_name).parent
        frames: dict[str, pd.DataFrame] = {}
        for table_name in sorted(REQUIRED_TABLES | OPTIONAL_TABLES):
            if table_name not in tables:
                continue
            candidate = (base / tables[table_name]).as_posix()
            if candidate not in names:
                alternative = next(
                    (
                        name
                        for name in names
                        if name.endswith("/" + tables[table_name]) or name == tables[table_name]
                    ),
                    None,
                )
                if not alternative:
                    if table_name in REQUIRED_TABLES:
                        raise ValueError(f"Tabella {table_name} assente nello ZIP.")
                    continue
                candidate = alternative
            frames[table_name] = _read_csv_bytes(archive.read(candidate))

        badge_assets: dict[str, bytes] = {}
        clinical_profile_badge_assets: dict[str, bytes] = {}
        brand_assets: dict[str, bytes] = {}
        for name in names:
            if "/badge_assets/" in f"/{name}" and not name.endswith("/"):
                badge_assets[Path(name).name] = archive.read(name)
            if "/clinical_profile_badge_assets/" in f"/{name}" and not name.endswith("/"):
                clinical_profile_badge_assets[Path(name).name] = archive.read(name)
            if "/brand_assets/" in f"/{name}" and not name.endswith("/"):
                brand_assets[Path(name).name] = archive.read(name)

    return _build_snapshot(
        manifest=manifest,
        frames=frames,
        source_label=source_label,
        source_hash=_hash_bytes(data),
        badge_assets=badge_assets,
        clinical_profile_badge_assets=clinical_profile_badge_assets,
        brand_assets=brand_assets,
    )


def resolve_default_snapshot_path(app_root: Path) -> Path:
    env_path = os.getenv("SNAPSHOT_PATH", "").strip()
    if env_path:
        return Path(env_path).expanduser().resolve()
    return app_root / "data" / "snapshot"


def load_snapshot_path(path: str | Path) -> SnapshotData:
    target = Path(path)
    if target.is_dir():
        return load_snapshot_directory(target)
    if target.is_file() and target.suffix.casefold() == ".zip":
        return load_snapshot_zip_bytes(target.read_bytes(), source_label=str(target))
    raise FileNotFoundError(f"Snapshot non trovato: {target}")
