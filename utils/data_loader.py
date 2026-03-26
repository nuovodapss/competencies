
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

IDENTITY_COLS = ["ID", "Nome", "Cognome", "Struttura"]

_NORMALIZE_RE = re.compile(r"[^A-Z0-9]+")
_RECODE_MAP = {"N": 1, "PAV": 2, "C": 3, "A": 4, "E": 5}
_MISSING_TOKENS = {"", "NA", "NAN", "NONE", "NULL", "N/D", "-"}


def normalize_code(code: object) -> str:
    s = str(code).strip().upper()
    s = _NORMALIZE_RE.sub("", s)
    m = re.match(r"^([A-Z]+)(\d+)$", s)
    if m:
        root, num = m.groups()
        try:
            return f"{root}{int(num)}"
        except Exception:
            return s
    return s


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def load_default_guide() -> pd.DataFrame:
    path = repo_root() / "data" / "catalog_competenze.csv"
    if not path.exists():
        raise ValueError(f"Catalogo competenze di default non trovato: {path}")
    return pd.read_csv(path)


def load_default_mapping() -> pd.DataFrame:
    path = repo_root() / "data" / "mappatura_reparto_area.csv"
    if not path.exists():
        return pd.DataFrame(columns=["Struttura", "Dimensioni"])
    return pd.read_csv(path)


def competence_root(code: object) -> str:
    s = str(code).strip()
    m = re.match(r"^([A-Za-z]+)", s)
    return (m.group(1).upper() if m else "")


def build_catalog(df_guide: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df_guide is None:
        df_guide = load_default_guide()
    if df_guide is None or df_guide.empty:
        raise ValueError("Dataset guida mancante o vuoto.")

    guide = df_guide.copy()
    guide.columns = [str(c).strip() for c in guide.columns]

    if "Competenza" not in guide.columns and "Etichetta" in guide.columns:
        guide["Competenza"] = guide["Etichetta"]
    if "Etichetta" not in guide.columns and "Competenza" in guide.columns:
        guide["Etichetta"] = guide["Competenza"]
    if "Pannello" not in guide.columns:
        guide["Pannello"] = "Trasversali"

    required = {"Pannello", "Dimensione", "Codice", "Competenza"}
    missing = required - set(guide.columns)
    if missing:
        raise ValueError(
            f"Dataset guida: colonne mancanti {sorted(missing)}. Attese: Pannello, Dimensione, Codice, Competenza."
        )

    cat = guide[["Pannello", "Dimensione", "Codice", "Competenza", "Etichetta"]].copy()
    for c in ["Pannello", "Dimensione", "Codice", "Competenza", "Etichetta"]:
        cat[c] = cat[c].astype(str).str.strip()

    cat = cat[cat["Codice"].replace({"nan": "", "NaN": ""}).str.len() > 0].copy()
    cat["Codice_norm"] = cat["Codice"].apply(normalize_code)
    cat["Root"] = cat["Codice"].apply(competence_root)
    cat["Tipo"] = np.where(
        cat["Pannello"].str.strip().str.casefold() == "trasversali".casefold(),
        "Trasversale",
        "Specifica",
    )
    cat = cat.drop_duplicates(subset=["Codice_norm"], keep="first").reset_index(drop=True)
    return cat


def build_structure_mapping(df_mapping: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df_mapping is None:
        df_mapping = load_default_mapping()

    if df_mapping is None or df_mapping.empty:
        return pd.DataFrame(columns=["Struttura", "Dimensione"])

    mp = df_mapping.copy()
    mp.columns = [str(c).strip() for c in mp.columns]
    if "Dimensione" not in mp.columns and "Dimensioni" in mp.columns:
        mp = mp.rename(columns={"Dimensioni": "Dimensione"})

    required = {"Struttura", "Dimensione"}
    missing = required - set(mp.columns)
    if missing:
        raise ValueError(
            f"File mappatura: colonne mancanti {sorted(missing)}. Attese: Struttura e Dimensioni/Dimensione."
        )

    mp = mp[["Struttura", "Dimensione"]].copy()
    mp["Struttura"] = mp["Struttura"].astype(str).str.strip()
    mp["Dimensione"] = mp["Dimensione"].astype(str).str.strip()
    mp = mp[(mp["Struttura"] != "") & (mp["Dimensione"] != "")].drop_duplicates().reset_index(drop=True)
    return mp


def transversal_dimensions(catalog: pd.DataFrame) -> List[str]:
    return catalog.loc[catalog["Tipo"] == "Trasversale", "Dimensione"].dropna().drop_duplicates().tolist()


def specific_dimensions(catalog: pd.DataFrame) -> List[str]:
    return catalog.loc[catalog["Tipo"] == "Specifica", "Dimensione"].dropna().drop_duplicates().tolist()


def get_transversal_codes(catalog: pd.DataFrame) -> List[str]:
    return catalog.loc[catalog["Tipo"] == "Trasversale", "Codice"].astype(str).tolist()


def get_active_specific_dimensions(struttura: str, structure_map: pd.DataFrame) -> List[str]:
    if structure_map is None or structure_map.empty:
        return []
    return structure_map.loc[structure_map["Struttura"].astype(str) == str(struttura), "Dimensione"].dropna().drop_duplicates().tolist()


def get_active_specific_codes(struttura: str, catalog: pd.DataFrame, structure_map: pd.DataFrame) -> List[str]:
    active_dims = set(get_active_specific_dimensions(struttura, structure_map))
    if not active_dims:
        return []
    return catalog.loc[(catalog["Tipo"] == "Specifica") & (catalog["Dimensione"].isin(active_dims)), "Codice"].astype(str).tolist()


def get_active_codes(
    struttura: str,
    catalog: pd.DataFrame,
    structure_map: pd.DataFrame,
    include_transversal: bool = True,
    include_specific: bool = True,
) -> List[str]:
    codes: List[str] = []
    if include_transversal:
        codes.extend(get_transversal_codes(catalog))
    if include_specific:
        codes.extend(get_active_specific_codes(struttura, catalog, structure_map))
    return list(dict.fromkeys(codes))


def code_to_label_map(catalog: pd.DataFrame) -> Dict[str, str]:
    return dict(zip(catalog["Codice"].astype(str), catalog["Competenza"].astype(str)))


def _match_and_rename_competence_columns(df_definitivo: pd.DataFrame, catalog: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    df = df_definitivo.copy()
    df.columns = [str(c).strip() for c in df.columns]
    norm_to_orig: Dict[str, str] = {}
    for c in df.columns:
        n = normalize_code(c)
        if n and n not in norm_to_orig:
            norm_to_orig[n] = c

    comp_cols: List[str] = []
    rename_map: Dict[str, str] = {}
    for _, row in catalog.iterrows():
        code = str(row["Codice"]).strip()
        n = str(row["Codice_norm"])
        if n in norm_to_orig:
            orig = norm_to_orig[n]
            comp_cols.append(code)
            if orig != code:
                rename_map[orig] = code
    if rename_map:
        df = df.rename(columns=rename_map)
    return df, comp_cols


def _clean_raw_level(value: object) -> object:
    if pd.isna(value):
        return pd.NA
    s = str(value).strip()
    if s.upper() in _MISSING_TOKENS:
        return pd.NA
    return s


def recode_competences_preserve_missing(df_definitivo: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    df = df_definitivo.copy()
    for col in comp_cols:
        s = df[col]
        num = pd.to_numeric(s, errors="coerce")
        mapped_num = num.where(num.isin([1, 2, 3, 4, 5]), np.nan)
        s_str = s.astype(str).str.strip()
        up = s_str.str.upper()
        mapped_lbl = up.map(_RECODE_MAP)
        vals = mapped_lbl.where(mapped_lbl.notna(), mapped_num)
        df[col] = vals.astype("Float64")
    return df


def standardize_single_competences_0_100(df_recoded: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    df = df_recoded.copy()
    for col in comp_cols:
        s = pd.to_numeric(df[col], errors="coerce")
        df[col] = (((s - 1.0) / 4.0) * 100.0).where(s.notna())
    return df


def score_dimension_from_codes(df_recoded: pd.DataFrame, codes: List[str]) -> pd.Series:
    if not codes:
        return pd.Series(np.nan, index=df_recoded.index, dtype="float64")
    sub = df_recoded[codes].apply(pd.to_numeric, errors="coerce")
    valid_n = sub.notna().sum(axis=1)
    raw_sum = sub.sum(axis=1, min_count=1)
    score = ((raw_sum - valid_n) / (4.0 * valid_n)) * 100.0
    score = score.where(valid_n > 0)
    return score.astype(float)


def aggregate_transversal_dimensions(df_recoded: pd.DataFrame, catalog: pd.DataFrame) -> pd.DataFrame:
    out = df_recoded[IDENTITY_COLS].copy()
    for dim in transversal_dimensions(catalog):
        codes = catalog.loc[(catalog["Tipo"] == "Trasversale") & (catalog["Dimensione"] == dim), "Codice"].astype(str).tolist()
        codes = [c for c in codes if c in df_recoded.columns]
        out[dim] = score_dimension_from_codes(df_recoded, codes)
    return out


def aggregate_specific_dimensions(df_recoded: pd.DataFrame, catalog: pd.DataFrame, structure_map: pd.DataFrame) -> pd.DataFrame:
    out = df_recoded[IDENTITY_COLS].copy()
    spec_dims = specific_dimensions(catalog)
    for dim in spec_dims:
        out[dim] = np.nan
    if structure_map is None or structure_map.empty:
        return out

    code_map = {
        dim: catalog.loc[(catalog["Tipo"] == "Specifica") & (catalog["Dimensione"] == dim), "Codice"].astype(str).tolist()
        for dim in spec_dims
    }

    for struttura in out["Struttura"].dropna().astype(str).unique():
        idx = out["Struttura"].astype(str) == struttura
        active_dims = get_active_specific_dimensions(struttura, structure_map)
        for dim in active_dims:
            codes = [c for c in code_map.get(dim, []) if c in df_recoded.columns]
            if codes:
                out.loc[idx, dim] = score_dimension_from_codes(df_recoded.loc[idx], codes)
    return out


def build_competency_long(df_raw_aligned: pd.DataFrame, df_recoded: pd.DataFrame, df_standardized: pd.DataFrame, catalog: pd.DataFrame, structure_map: pd.DataFrame, comp_cols: List[str]) -> pd.DataFrame:
    raw_part = df_raw_aligned[IDENTITY_COLS + comp_cols].copy()
    for col in comp_cols:
        raw_part[col] = raw_part[col].apply(_clean_raw_level)
    raw_long = raw_part.melt(id_vars=IDENTITY_COLS, var_name="Codice", value_name="Livello_testuale")
    rec_long = df_recoded[IDENTITY_COLS + comp_cols].melt(id_vars=IDENTITY_COLS, var_name="Codice", value_name="Livello_rec")
    std_long = df_standardized[IDENTITY_COLS + comp_cols].melt(id_vars=IDENTITY_COLS, var_name="Codice", value_name="Score_100")

    long_df = raw_long.merge(rec_long[["ID", "Codice", "Livello_rec"]], on=["ID", "Codice"], how="left").merge(
        std_long[["ID", "Codice", "Score_100"]], on=["ID", "Codice"], how="left"
    )

    cat_cols = ["Codice", "Competenza", "Etichetta", "Pannello", "Tipo", "Dimensione", "Root"]
    long_df = long_df.merge(catalog[cat_cols], on="Codice", how="left")

    if structure_map is None or structure_map.empty:
        long_df["Attiva_per_struttura"] = long_df["Tipo"].eq("Trasversale")
    else:
        active_pairs = set(zip(structure_map["Struttura"].astype(str), structure_map["Dimensione"].astype(str)))
        long_df["Attiva_per_struttura"] = long_df.apply(
            lambda r: bool(r["Tipo"] == "Trasversale" or (str(r["Struttura"]), str(r["Dimensione"])) in active_pairs),
            axis=1,
        )
    long_df["Pertinente"] = long_df["Attiva_per_struttura"]
    return long_df


def validate_assets(catalog: pd.DataFrame, structure_map: pd.DataFrame, dataset_cols: List[str]) -> Dict[str, object]:
    dataset_norm = {normalize_code(c): c for c in dataset_cols}
    guide_norm = set(catalog["Codice_norm"].astype(str))
    dataset_code_like = {normalize_code(c): c for c in dataset_cols if c not in IDENTITY_COLS}
    guide_missing_in_dataset = catalog.loc[~catalog["Codice_norm"].isin(dataset_norm.keys()), "Codice"].astype(str).tolist()
    dataset_missing_in_guide = [orig for norm, orig in dataset_code_like.items() if norm not in guide_norm]
    mapping_dims = set(structure_map["Dimensione"].astype(str)) if structure_map is not None and not structure_map.empty else set()
    guide_dims = set(catalog.loc[catalog["Tipo"] == "Specifica", "Dimensione"].astype(str))
    mapping_dims_missing_in_guide = sorted(mapping_dims - guide_dims)
    guide_dims_unused = sorted(guide_dims - mapping_dims)
    status = "warning" if guide_missing_in_dataset or mapping_dims_missing_in_guide else "ok"
    return {
        "guide_codes_missing_in_dataset": guide_missing_in_dataset,
        "dataset_codes_missing_in_guide": dataset_missing_in_guide,
        "mapping_dimensions_missing_in_guide": mapping_dims_missing_in_guide,
        "guide_specific_dimensions_unused_in_mapping": guide_dims_unused,
        "status": status,
    }


def prepare_app_data(df_definitivo: pd.DataFrame, df_guide: Optional[pd.DataFrame] = None, df_mapping: Optional[pd.DataFrame] = None) -> Dict[str, object]:
    if df_definitivo is None or df_definitivo.empty:
        raise ValueError("Dataset Definitivo mancante o vuoto.")
    df_definitivo = df_definitivo.copy()
    df_definitivo.columns = [str(c).strip() for c in df_definitivo.columns]

    missing_id = set(IDENTITY_COLS) - set(df_definitivo.columns)
    if missing_id:
        raise ValueError(f"Dataset Definitivo: colonne anagrafiche mancanti {sorted(missing_id)}. Attese: {IDENTITY_COLS}.")

    catalog = build_catalog(df_guide)
    structure_map = build_structure_mapping(df_mapping)
    validation = validate_assets(catalog, structure_map, df_definitivo.columns.tolist())

    df_work, comp_cols = _match_and_rename_competence_columns(df_definitivo, catalog)
    if not comp_cols:
        raise ValueError("Nessuna colonna competenza del dataset corrisponde ai Codici del catalogo guida.")

    df_raw_aligned = df_work[IDENTITY_COLS + comp_cols].copy()
    for c in IDENTITY_COLS:
        df_raw_aligned[c] = df_raw_aligned[c].astype(str)

    df_rec = recode_competences_preserve_missing(df_raw_aligned.copy(), comp_cols)
    df_std = standardize_single_competences_0_100(df_rec.copy(), comp_cols)
    df_trans_dims = aggregate_transversal_dimensions(df_rec, catalog)
    df_spec_dims = aggregate_specific_dimensions(df_rec, catalog, structure_map)
    df_comp_long = build_competency_long(df_raw_aligned, df_rec, df_std, catalog, structure_map, comp_cols)

    return {
        "catalog": catalog,
        "structure_map": structure_map,
        "validation": validation,
        "df_raw": df_raw_aligned,
        "df_rec": df_rec,
        "df_std": df_std,
        "df_trans_dims": df_trans_dims,
        "df_spec_dims": df_spec_dims,
        "df_comp_long": df_comp_long,
        "transversal_dimensions": transversal_dimensions(catalog),
        "specific_dimensions": specific_dimensions(catalog),
        "transversal_codes": get_transversal_codes(catalog),
        "competence_codes": comp_cols,
    }


def prepare_dataframe(df_definitivo: pd.DataFrame, df_guide: Optional[pd.DataFrame] = None, df_mapping: Optional[pd.DataFrame] = None) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    app_data = prepare_app_data(df_definitivo, df_guide=df_guide, df_mapping=df_mapping)
    return app_data["df_rec"], app_data["df_std"], app_data["df_trans_dims"], app_data["catalog"]
