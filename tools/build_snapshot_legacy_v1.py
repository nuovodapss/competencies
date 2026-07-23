#!/usr/bin/env python3
"""Genera lo snapshot direzionale DAPSS dai file operativi e dalla GOVERNANCE.

Il processo è intenzionalmente separato dall'app Streamlit. Lo snapshot risultante
contiene soltanto tabelle già validate e derivate, pronte per la consultazione.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from sklearn.decomposition import PCA
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

IDENTITY_SOURCE = ["ID", "Nome", "Cognome", "Struttura"]
LEVEL_TO_NUM = {"N": 1.0, "PAV": 2.0, "C": 3.0, "A": 4.0, "E": 5.0}
TRANSVERSAL_PANEL = "Trasversali"
DEFAULT_MIN_SHARED = 8


@dataclass(frozen=True)
class ProfessionAssets:
    code: str
    label: str
    catalog_path: Path
    mapping_path: Path


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.casefold() in {"nan", "none", "nat"}:
        return ""
    return re.sub(r"\s+", " ", text)


def normalize_level(value: object) -> str:
    text = clean_text(value).upper().replace(".", "")
    aliases = {
        "PAV": "PAV",
        "P A V": "PAV",
        "PRINCIPIANTE AVANZATO": "PAV",
        "NOVIZIO": "N",
        "COMPETENTE": "C",
        "ABILE": "A",
        "ESPERTO": "E",
        "N/A": "NA",
        "NON APPLICABILE": "NA",
    }
    text = aliases.get(text, text)
    if text in LEVEL_TO_NUM or text == "NA":
        return text
    try:
        number = float(text.replace(",", "."))
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    rounded = int(round(number))
    return {1: "N", 2: "PAV", 3: "C", 4: "A", 5: "E"}.get(rounded, "")


def score_0_100(values: pd.DataFrame) -> pd.Series:
    numeric = values.apply(pd.to_numeric, errors="coerce")
    count = numeric.notna().sum(axis=1)
    total = numeric.sum(axis=1, skipna=True)
    score = ((total - count) / (4.0 * count)) * 100.0
    return score.where(count > 0)


def profession_from_filename(path: Path) -> str:
    match = re.search(r"_([A-Z0-9]+)\.xlsx$", path.name, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Nome file senza suffisso professione: {path}")
    return match.group(1).upper()


def readable_area(folder_name: str) -> str:
    return clean_text(folder_name.replace("_", " "))


def load_profession_labels(governance_dir: Path) -> dict[str, str]:
    labels: dict[str, str] = {}
    candidates = list(governance_dir.glob("03_Codifiche/Codici_Professioni.xlsx"))
    if not candidates:
        return labels
    df = pd.read_excel(candidates[0], keep_default_na=False)
    df.columns = [clean_text(c) for c in df.columns]
    code_col = next((c for c in df.columns if "cod" in c.casefold()), None)
    label_col = next((c for c in df.columns if "profession" in c.casefold() and c != code_col), None)
    if code_col and label_col:
        for _, row in df.iterrows():
            code = clean_text(row[code_col]).upper()
            label = clean_text(row[label_col])
            if code and label:
                labels[code] = label
    return labels


def find_assets(governance_dir: Path, profession_codes: Iterable[str]) -> dict[str, ProfessionAssets]:
    labels = load_profession_labels(governance_dir)
    result: dict[str, ProfessionAssets] = {}
    for code in sorted(set(profession_codes)):
        catalog = governance_dir / "01_Cataloghi_Competenze" / f"{code}_Catalogo_Competenze.xlsx"
        mapping = governance_dir / "02_Mappe" / f"Mappa_Strutture_Dimensioni_Competenza_{code}.xlsx"
        if not catalog.exists():
            raise FileNotFoundError(f"Catalogo non trovato per {code}: {catalog}")
        if not mapping.exists():
            raise FileNotFoundError(f"Mappa dimensioni non trovata per {code}: {mapping}")
        result[code] = ProfessionAssets(
            code=code,
            label=labels.get(code, {"INF": "Infermieri"}.get(code, code)),
            catalog_path=catalog,
            mapping_path=mapping,
        )
    return result


def read_catalog(asset: ProfessionAssets) -> pd.DataFrame:
    df = pd.read_excel(asset.catalog_path, sheet_name="Competenze Selezionate", keep_default_na=False)
    df.columns = [clean_text(c) for c in df.columns]
    required = {"Pannello", "Dimensione", "Codice", "Competenza"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Catalogo {asset.code}: colonne mancanti {sorted(missing)}")
    df = df[["Pannello", "Dimensione", "Codice", "Competenza"]].copy()
    for col in df.columns:
        df[col] = df[col].map(clean_text)
    df = df[df["Codice"].ne("")].drop_duplicates("Codice").reset_index(drop=True)
    df["profession_code"] = asset.code
    df["profession_label"] = asset.label
    df["type"] = np.where(df["Pannello"].eq(TRANSVERSAL_PANEL), "Trasversale", "Specifica")
    df["catalog_order"] = np.arange(1, len(df) + 1)
    return df.rename(columns={
        "Pannello": "panel",
        "Dimensione": "dimension",
        "Codice": "code",
        "Competenza": "competency",
    })


def read_structure_mapping(asset: ProfessionAssets) -> pd.DataFrame:
    df = pd.read_excel(asset.mapping_path, sheet_name="Mappa", keep_default_na=False)
    df.columns = [clean_text(c) for c in df.columns]
    structure_col = next((c for c in df.columns if c.casefold() == "struttura"), None)
    dimensions_col = next((c for c in df.columns if "dimension" in c.casefold()), None)
    if not structure_col or not dimensions_col:
        raise ValueError(
            f"Mappa {asset.code}: attese le colonne 'Struttura' e 'Dimensioni di Competenza Attivate'."
        )
    out = df[[structure_col, dimensions_col]].copy()
    out.columns = ["structure", "active_dimensions"]
    out["structure"] = out["structure"].map(clean_text)
    out["active_dimensions"] = out["active_dimensions"].map(clean_text)
    out = out[out["structure"].ne("")].drop_duplicates("structure").reset_index(drop=True)
    out["profession_code"] = asset.code
    return out


def collect_operational_files(operational_dir: Path) -> list[Path]:
    files = sorted(operational_dir.glob("**/*_*.xlsx"))
    if not files:
        raise FileNotFoundError(f"Nessun file operativo trovato in {operational_dir}")
    return files




def expand_mapping_for_data(raw_profession: pd.DataFrame, mapping: pd.DataFrame) -> pd.DataFrame:
    """Espande la mappa dalle unità/file alle denominazioni reali della colonna Struttura.

    Alcuni file operativi possono contenere più strutture (es. IFeC e COT) oppure
    una denominazione interna leggermente diversa dal nome del file. In tali casi
    la riga eredita le dimensioni dell'unità indicata dal file sorgente.
    """
    direct = dict(zip(mapping["structure"], mapping["active_dimensions"]))
    rows: list[dict] = []
    for structure, group in raw_profession.groupby("Struttura", dropna=False):
        structure_name = clean_text(structure)
        dimensions = direct.get(structure_name)
        source_file = clean_text(group["source_file"].iloc[0])
        source_unit = re.sub(r"_[A-Z0-9]+\.xlsx$", "", source_file, flags=re.IGNORECASE)
        if not dimensions:
            dimensions = direct.get(source_unit)
        if not dimensions:
            raise ValueError(
                f"Nessuna mappatura per struttura '{structure_name}' (file '{source_file}', unità '{source_unit}')."
            )
        rows.append({
            "structure": structure_name,
            "active_dimensions": dimensions,
            "profession_code": clean_text(group["profession_code"].iloc[0]),
            "source_unit": source_unit,
        })
    return pd.DataFrame(rows).sort_values("structure").reset_index(drop=True)


def merge_operational_data(
    operational_dir: Path,
    assets: dict[str, ProfessionAssets],
    catalogs: dict[str, pd.DataFrame],
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for file_path in collect_operational_files(operational_dir):
        profession_code = profession_from_filename(file_path)
        if profession_code not in assets:
            continue
        df = pd.read_excel(file_path, keep_default_na=False)
        df.columns = [clean_text(c) for c in df.columns]
        missing_identity = set(IDENTITY_SOURCE) - set(df.columns)
        if missing_identity:
            raise ValueError(f"{file_path.name}: colonne anagrafiche mancanti {sorted(missing_identity)}")
        catalog_codes = catalogs[profession_code]["code"].tolist()
        missing_codes = [code for code in catalog_codes if code not in df.columns]
        if missing_codes:
            raise ValueError(f"{file_path.name}: mancano {len(missing_codes)} codici del catalogo")
        selected = df[IDENTITY_SOURCE + catalog_codes].copy()
        selected["profession_code"] = profession_code
        selected["profession_label"] = assets[profession_code].label
        selected["area_code"] = file_path.parent.name
        selected["area_label"] = readable_area(file_path.parent.name)
        selected["source_file"] = file_path.name
        frames.append(selected)
    merged = pd.concat(frames, ignore_index=True)
    for col in ["Nome", "Cognome", "Struttura"]:
        merged[col] = merged[col].map(clean_text)
    merged["ID"] = merged["ID"].map(clean_text)
    merged["person_key"] = merged["profession_code"] + ":" + merged["ID"]
    duplicates = merged[merged.duplicated("person_key", keep=False)][
        ["person_key", "Nome", "Cognome", "Struttura", "source_file"]
    ]
    if not duplicates.empty:
        raise ValueError("Chiavi persona duplicate nello snapshot:\n" + duplicates.to_string(index=False))
    return merged


def parse_dimensions(value: str) -> list[str]:
    result: list[str] = []
    for item in clean_text(value).split(";"):
        dimension = clean_text(item)
        if dimension and dimension not in result:
            result.append(dimension)
    return result


def compute_profession_tables(
    raw_profession: pd.DataFrame,
    catalog: pd.DataFrame,
    mapping: pd.DataFrame,
    min_shared: int,
    cluster_strategy: str,
    random_state: int,
) -> dict[str, pd.DataFrame | dict]:
    code = str(raw_profession["profession_code"].iloc[0])
    catalog_codes = catalog["code"].tolist()
    catalog_by_code = catalog.set_index("code")
    dimensions_order = catalog["dimension"].drop_duplicates().tolist()
    transversal_dimensions = (
        catalog.loc[catalog["type"].eq("Trasversale"), "dimension"].drop_duplicates().tolist()
    )
    transversal_codes = catalog.loc[catalog["type"].eq("Trasversale"), "code"].tolist()

    active_map = {
        row["structure"]: parse_dimensions(row["active_dimensions"])
        for _, row in mapping.iterrows()
    }
    structures_data = set(raw_profession["Struttura"].astype(str))
    missing_structures = sorted(structures_data - set(active_map))
    if missing_structures:
        raise ValueError(f"Mappa {code}: strutture non mappate {missing_structures}")

    normalized_columns = {
        comp_code: raw_profession[comp_code].map(normalize_level)
        for comp_code in catalog_codes
    }
    levels = pd.DataFrame(normalized_columns, index=raw_profession.index)
    numeric = levels.apply(lambda column: column.map(LEVEL_TO_NUM)).astype(float)
    applicable = pd.DataFrame(False, index=raw_profession.index, columns=catalog_codes)

    codes_by_dimension = {
        dimension: catalog.loc[catalog["dimension"].eq(dimension), "code"].tolist()
        for dimension in dimensions_order
    }

    for structure, index in raw_profession.groupby("Struttura").groups.items():
        active_dimensions = active_map[str(structure)]
        active_codes = catalog.loc[catalog["dimension"].isin(active_dimensions), "code"].tolist()
        applicable.loc[index, active_codes] = True

    explicit_na = levels.eq("NA")
    applicable = applicable & ~explicit_na
    numeric = numeric.where(applicable)

    dimension_scores = pd.DataFrame({"person_key": raw_profession["person_key"].values})
    for dimension in dimensions_order:
        dim_codes = codes_by_dimension[dimension]
        dimension_scores[dimension] = score_0_100(numeric[dim_codes]).values

    total_score = dimension_scores[transversal_dimensions].mean(axis=1, skipna=True)
    total_score = total_score.where(dimension_scores[transversal_dimensions].notna().any(axis=1))

    valid_applicable = numeric.notna().sum(axis=1)
    applicable_count = applicable.sum(axis=1)
    completeness = (valid_applicable / applicable_count.replace(0, np.nan)) * 100.0
    valid_transversal = numeric[transversal_codes].notna().sum(axis=1)

    percentile = pd.Series(np.nan, index=raw_profession.index, dtype=float)
    valid_score = total_score.notna()
    if valid_score.any():
        percentile.loc[valid_score] = (
            total_score.loc[valid_score].rank(method="average", pct=True) * 100.0
        )

    professionals = pd.DataFrame({
        "person_key": raw_profession["person_key"],
        "person_id": raw_profession["ID"],
        "profession_code": raw_profession["profession_code"].astype(str).str.strip().str.upper(),
        "profession_label": raw_profession["profession_label"],
        "name": raw_profession["Nome"],
        "surname": raw_profession["Cognome"],
        "full_name": (raw_profession["Nome"] + " " + raw_profession["Cognome"]).str.strip(),
        "area_code": raw_profession["area_code"],
        "area_label": raw_profession["area_label"],
        "structure": raw_profession["Struttura"],
        "source_file": raw_profession["source_file"],
        "total_score": total_score.round(4),
        "profession_percentile": percentile.round(4),
        "completeness": completeness.round(4),
        "valid_applicable": valid_applicable,
        "applicable_count": applicable_count,
        "valid_transversal": valid_transversal,
        "transversal_count": len(transversal_codes),
        "valid_dimensions": dimension_scores[dimensions_order].notna().sum(axis=1),
    })

    values = pd.concat([raw_profession[["person_key"]].reset_index(drop=True), levels.reset_index(drop=True)], axis=1)
    applicability = pd.concat(
        [raw_profession[["person_key"]].reset_index(drop=True), applicable.reset_index(drop=True)], axis=1
    )

    # La similarità è precomputata sui profili dimensionali condivisi.
    # V2 usa una distanza standardizzata con kernel gaussiano (RBF): il coseno
    # su vettori tutti positivi produceva valori quasi sempre prossimi a 100.
    # La scala di ogni dimensione è stimata entro la professione e non può
    # scendere sotto 12,5 punti (mezzo livello Benner), così le dimensioni a
    # bassa varianza non dominano artificialmente il confronto.
    similarity_values = dimension_scores[dimensions_order].to_numpy(dtype=float)
    similarity = compute_similarity(
        person_keys=professionals["person_key"].tolist(),
        values=similarity_values,
        min_shared=min(4, max(1, len(transversal_dimensions))),
        top_n=12,
        gamma=2.0,
        scale_floor=12.5,
    )

    cluster_assignments, cluster_profiles, cluster_meta = compute_clusters(
        professionals=professionals,
        dimension_scores=dimension_scores,
        transversal_dimensions=transversal_dimensions,
        strategy=cluster_strategy,
        random_state=random_state,
    )

    if not cluster_assignments.empty:
        professionals = professionals.merge(
            cluster_assignments[["person_key", "cluster_id", "cluster_probability"]],
            on="person_key",
            how="left",
        )
    else:
        professionals["cluster_id"] = pd.NA
        professionals["cluster_probability"] = np.nan

    department_stats = compute_department_stats(professionals)
    if not department_stats.empty and "cluster_id" in professionals:
        prevalence = (
            professionals.dropna(subset=["cluster_id"])
            .groupby(["profession_code", "structure"])["cluster_id"]
            .agg(lambda s: s.value_counts().index[0] if not s.empty else pd.NA)
            .rename("prevalent_cluster")
            .reset_index()
        )
        department_stats = department_stats.merge(
            prevalence, on=["profession_code", "structure"], how="left"
        )
    else:
        department_stats["prevalent_cluster"] = pd.NA

    return {
        "professionals": professionals,
        "competency_values": values,
        "applicability": applicability,
        "dimension_scores": dimension_scores,
        "similarity": similarity,
        "cluster_assignments": cluster_assignments,
        "cluster_profiles": cluster_profiles,
        "department_stats": department_stats,
        "cluster_meta": cluster_meta,
        "metric_meta": {
            "total_score_version": f"{code}_TOTAL_V1",
            "total_score_definition": "Media non pesata delle dimensioni trasversali disponibili, scala 0-100.",
            "percentile_version": "PCTL_WITHIN_PROFESSION_V1",
            "similarity_version": "SIM_SHARED_DIMENSION_RBF_V2",
            "similarity_definition": (
                "Kernel gaussiano su distanza quadratica media standardizzata delle dimensioni "
                "validamente condivise; gamma=2.0, scala minima=12.5 punti."
            ),
            "similarity_min_shared_dimensions": min(4, max(1, len(transversal_dimensions))),
            "similarity_gamma": 2.0,
            "similarity_scale_floor": 12.5,
        },
    }


def compute_similarity(
    person_keys: list[str],
    values: np.ndarray,
    min_shared: int,
    top_n: int,
    gamma: float = 2.0,
    scale_floor: float = 12.5,
) -> pd.DataFrame:
    """Calcola un indice di affinità 0–100 con distanza RBF pairwise.

    Le sole dimensioni finite per entrambi i profili contribuiscono al
    confronto. Una differenza media pari a circa una deviazione standard
    produce un indice molto inferiore a 100, evitando la saturazione tipica
    della similarità coseno sui punteggi tutti positivi.
    """
    valid = np.isfinite(values)
    with np.errstate(invalid="ignore", divide="ignore"):
        scales = np.nanstd(values, axis=0, ddof=1)
    scales = np.where(np.isfinite(scales), np.maximum(scales, scale_floor), scale_floor)

    rows: list[dict] = []
    for index, key in enumerate(person_keys):
        target = values[index]
        shared_mask = valid & valid[index]
        shared_count = shared_mask.sum(axis=1)
        target_matrix = np.broadcast_to(target, values.shape)
        standardized_delta = np.where(
            shared_mask,
            (values - target_matrix) / scales,
            0.0,
        )
        mean_squared_distance = np.divide(
            np.square(standardized_delta).sum(axis=1),
            shared_count,
            out=np.full(len(values), np.nan),
            where=shared_count > 0,
        )
        similarity = 100.0 * np.exp(-gamma * mean_squared_distance)
        similarity[index] = np.nan
        similarity[shared_count < min_shared] = np.nan

        candidate_indices = np.where(np.isfinite(similarity))[0]
        if not len(candidate_indices):
            continue
        order = candidate_indices[np.argsort(similarity[candidate_indices])[::-1][:top_n]]
        for rank, candidate_index in enumerate(order, start=1):
            rows.append({
                "person_key": key,
                "neighbor_key": person_keys[candidate_index],
                "rank": rank,
                "similarity": float(similarity[candidate_index]),
                "shared_dimensions": int(shared_count[candidate_index]),
            })
    return pd.DataFrame(rows)


def compute_clusters(
    professionals: pd.DataFrame,
    dimension_scores: pd.DataFrame,
    transversal_dimensions: list[str],
    strategy: str,
    random_state: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    if strategy == "skip":
        return pd.DataFrame(), pd.DataFrame(), {
            "strategy": "skip",
            "status": "not_generated",
        }

    merged = professionals[["person_key", "profession_code"]].merge(
        dimension_scores, on="person_key", how="left"
    )
    complete = merged.dropna(subset=transversal_dimensions).copy()
    n = len(complete)
    if n < 30:
        return pd.DataFrame(), pd.DataFrame(), {
            "strategy": strategy,
            "status": "insufficient_profiles",
            "eligible_profiles": n,
        }

    features = complete[transversal_dimensions].to_numpy(dtype=float)
    scaler = StandardScaler()
    standardized = scaler.fit_transform(features)

    k_max = min(8, max(2, n // 20))
    bic_rows = []
    models: dict[int, GaussianMixture] = {}
    for k in range(2, k_max + 1):
        model = GaussianMixture(
            n_components=k,
            covariance_type="full",
            random_state=random_state,
            n_init=3,
            max_iter=300,
        )
        model.fit(standardized)
        models[k] = model
        bic_rows.append((k, float(model.bic(standardized))))
    k_opt = min(bic_rows, key=lambda item: item[1])[0]
    model = models[k_opt]
    labels = model.predict(standardized)
    probabilities = model.predict_proba(standardized).max(axis=1) * 100.0

    pca = PCA(n_components=2, random_state=random_state)
    embedding = pca.fit_transform(standardized)

    assignments = pd.DataFrame({
        "person_key": complete["person_key"].values,
        "cluster_id": [f"C{label + 1}" for label in labels],
        "cluster_probability": probabilities.round(4),
        "embedding_x": embedding[:, 0],
        "embedding_y": embedding[:, 1],
    })

    profile_source = complete[["person_key"] + transversal_dimensions].merge(
        assignments[["person_key", "cluster_id"]], on="person_key", how="inner"
    )
    profession_means = complete[transversal_dimensions].mean()
    profile_rows: list[dict] = []
    for cluster_id, group in profile_source.groupby("cluster_id"):
        for dimension in transversal_dimensions:
            profile_rows.append({
                "profession_code": str(complete["profession_code"].iloc[0]),
                "cluster_id": cluster_id,
                "dimension": dimension,
                "score": float(group[dimension].mean()),
                "profession_score": float(profession_means[dimension]),
                "cluster_size": int(len(group)),
            })
    profiles = pd.DataFrame(profile_rows)
    meta = {
        "strategy": "recompute_snapshot",
        "status": "generated",
        "model": "GaussianMixture",
        "selection": "BIC",
        "k": int(k_opt),
        "eligible_profiles": int(n),
        "bic": [{"k": int(k), "bic": bic} for k, bic in bic_rows],
        "version": f"CL_{str(complete['profession_code'].iloc[0])}_GMM_BIC_V1",
    }
    return assignments, profiles, meta


def compute_department_stats(professionals: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict] = []
    for (profession_code, area_label, structure), group in professionals.groupby(
        ["profession_code", "area_label", "structure"], dropna=False
    ):
        valid = group["total_score"].dropna()
        rows.append({
            "profession_code": profession_code,
            "area_label": area_label,
            "structure": structure,
            "n_total": int(len(group)),
            "n_valid": int(valid.size),
            "median_score": float(valid.median()) if not valid.empty else np.nan,
            "mean_score": float(valid.mean()) if not valid.empty else np.nan,
            "completeness": float(group["completeness"].mean()) if group["completeness"].notna().any() else np.nan,
        })
    output = pd.DataFrame(rows)
    output["department_percentile"] = np.nan
    for profession_code, index in output.groupby("profession_code").groups.items():
        valid_index = output.loc[index, "median_score"].dropna().index
        if len(valid_index):
            output.loc[valid_index, "department_percentile"] = (
                output.loc[valid_index, "median_score"].rank(method="average", pct=True) * 100.0
            )
    return output


def write_gzip_csv(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, index=False, compression="gzip", encoding="utf-8")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_snapshot(args: argparse.Namespace) -> tuple[Path, Path | None]:
    operational_dir = Path(args.operational_dir).resolve()
    governance_dir = Path(args.governance_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    zip_output = Path(args.zip_output).resolve() if args.zip_output else None

    print("[snapshot] elenco file", flush=True)
    files = collect_operational_files(operational_dir)
    profession_codes = [profession_from_filename(path) for path in files]
    print(f"[snapshot] file operativi: {len(files)}", flush=True)
    assets = find_assets(governance_dir, profession_codes)
    catalogs = {code: read_catalog(asset) for code, asset in assets.items()}
    mappings = {code: read_structure_mapping(asset) for code, asset in assets.items()}
    print("[snapshot] lettura e merge Excel", flush=True)
    merged = merge_operational_data(operational_dir, assets, catalogs)
    print(f"[snapshot] righe unite: {len(merged)}", flush=True)

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    table_accumulators: dict[str, list[pd.DataFrame]] = {
        "professionals": [],
        "catalog": [],
        "structure_mapping": [],
        "competency_values": [],
        "applicability": [],
        "dimension_scores": [],
        "similarity": [],
        "cluster_assignments": [],
        "cluster_profiles": [],
        "department_stats": [],
    }
    profession_manifest: dict[str, dict] = {}

    for profession_code in sorted(assets):
        catalog = catalogs[profession_code]
        mapping = mappings[profession_code]
        raw_profession = merged[merged["profession_code"].eq(profession_code)].reset_index(drop=True)
        effective_mapping = expand_mapping_for_data(raw_profession, mapping)
        print(f"[snapshot] calcoli {profession_code}", flush=True)
        result = compute_profession_tables(
            raw_profession=raw_profession,
            catalog=catalog,
            mapping=effective_mapping,
            min_shared=args.min_shared,
            cluster_strategy=args.cluster_strategy,
            random_state=args.random_state,
        )
        table_accumulators["professionals"].append(result["professionals"])
        table_accumulators["catalog"].append(catalog)
        table_accumulators["structure_mapping"].append(effective_mapping)
        for name in (
            "competency_values",
            "applicability",
            "dimension_scores",
            "similarity",
            "cluster_assignments",
            "cluster_profiles",
            "department_stats",
        ):
            frame = result[name]
            if isinstance(frame, pd.DataFrame) and not frame.empty:
                if "profession_code" not in frame.columns and name not in {"catalog", "structure_mapping"}:
                    frame = frame.copy()
                    frame["profession_code"] = profession_code
                table_accumulators[name].append(frame)
        print(f"[snapshot] calcoli {profession_code} completati", flush=True)
        profession_manifest[profession_code] = {
            "label": assets[profession_code].label,
            "professionals": int(len(raw_profession)),
            "catalog_competencies": int(len(catalog)),
            "structures": int(effective_mapping["structure"].nunique()),
            "metrics": result["metric_meta"],
            "clustering": result["cluster_meta"],
        }

    print("[snapshot] scrittura tabelle", flush=True)
    filenames: dict[str, str] = {}
    for table_name, frames in table_accumulators.items():
        if frames:
            frame = pd.concat(frames, ignore_index=True, sort=False)
        else:
            frame = pd.DataFrame()
        filename = f"{table_name}.csv.gz"
        write_gzip_csv(frame, output_dir / filename)
        filenames[table_name] = filename

    manifest = {
        "schema_version": "DAPSS_SNAPSHOT_V1",
        "snapshot_id": args.snapshot_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "VALIDATED" if args.validated else "DRAFT",
        "source": {
            "operational_dir": operational_dir.name,
            "governance_dir": governance_dir.name,
        },
        "professions": profession_manifest,
        "tables": filenames,
        "privacy": {
            "classification": "USO_INTERNO",
            "contains_personal_data": True,
        },
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    checksums = {
        path.name: file_sha256(path)
        for path in sorted(output_dir.iterdir())
        if path.is_file()
    }
    (output_dir / "checksums.json").write_text(
        json.dumps(checksums, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if zip_output:
        zip_output.parent.mkdir(parents=True, exist_ok=True)
        if zip_output.exists():
            zip_output.unlink()
        with zipfile.ZipFile(zip_output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(output_dir.iterdir()):
                if path.is_file():
                    archive.write(path, path.name)
    return output_dir, zip_output


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--operational-dir", required=True)
    parser.add_argument("--governance-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--zip-output")
    parser.add_argument("--snapshot-id", default="DAPSS-DRAFT")
    parser.add_argument("--cluster-strategy", choices=["recompute", "skip"], default="recompute")
    parser.add_argument("--min-shared", type=int, default=DEFAULT_MIN_SHARED)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--validated", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir, zip_output = build_snapshot(args)
    print(f"Snapshot creato: {output_dir}")
    if zip_output:
        print(f"Pacchetto ZIP: {zip_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
