from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import pandas as pd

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


def _coerce_snapshot_types(snapshot: SnapshotData) -> SnapshotData:
    # Normalizza le chiavi testuali condivise tra le tabelle. Gli snapshot
    # possono essere arricchiti dopo la generazione (es. badge): la
    # normalizzazione qui evita che differenze solo di maiuscole come
    # ``inf`` vs ``INF`` rendano vuoti i join e i filtri dell'interfaccia.
    for table_name in REQUIRED_TABLES:
        frame = getattr(snapshot, table_name)
        if "profession_code" in frame.columns:
            frame["profession_code"] = (
                frame["profession_code"].astype(str).str.strip().str.upper()
            )
        if "structure" in frame.columns:
            frame["structure"] = frame["structure"].astype(str).str.strip()
        if "person_key" in frame.columns:
            frame["person_key"] = frame["person_key"].astype(str).str.strip()
        if "neighbor_key" in frame.columns:
            frame["neighbor_key"] = frame["neighbor_key"].astype(str).str.strip()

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
        ],
        "similarity": ["rank", "similarity", "shared_dimensions"],
        "cluster_assignments": ["cluster_probability", "embedding_x", "embedding_y"],
        "cluster_profiles": ["score", "profession_score", "cluster_size"],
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
                snapshot.applicability[column].astype(str).str.strip().str.casefold().isin({"true", "1", "si", "sì"})
            )
    return snapshot


def _validate_snapshot(snapshot: SnapshotData) -> None:
    schema_version = snapshot.manifest.get("schema_version")
    if schema_version != "DAPSS_SNAPSHOT_V1":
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
    for table_name in sorted(REQUIRED_TABLES):
        table_path = root / tables[table_name]
        if not table_path.exists():
            raise FileNotFoundError(f"Tabella {table_name} non trovata: {table_path}")
        payload = table_path.read_bytes()
        digest.update(payload)
        frames[table_name] = _read_csv_bytes(payload)

    snapshot = SnapshotData(
        manifest=manifest,
        source_label=str(root),
        source_hash=digest.hexdigest(),
        **frames,
    )
    snapshot = _coerce_snapshot_types(snapshot)
    _validate_snapshot(snapshot)
    return snapshot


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
        for table_name in sorted(REQUIRED_TABLES):
            candidate = (base / tables[table_name]).as_posix()
            if candidate not in names:
                alternative = next((name for name in names if name.endswith("/" + tables[table_name]) or name == tables[table_name]), None)
                if not alternative:
                    raise ValueError(f"Tabella {table_name} assente nello ZIP.")
                candidate = alternative
            frames[table_name] = _read_csv_bytes(archive.read(candidate))

    snapshot = SnapshotData(
        manifest=manifest,
        source_label=source_label,
        source_hash=_hash_bytes(data),
        **frames,
    )
    snapshot = _coerce_snapshot_types(snapshot)
    _validate_snapshot(snapshot)
    return snapshot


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
