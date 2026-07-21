from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

IDENTITY_COLS = ["ID", "Nome", "Cognome", "Struttura"]
_NORMALIZE_RE = re.compile(r"[^A-Z0-9]+")
_ROOT_RE = re.compile(r"^([A-Za-z]+)")

LEGACY_ROOT_TO_DIM = {
    "COL": "Collaborazione e comunicazione",
    "ETI": "Etica, Equità e Advocacy",
    "EBP": "Evidence Based Practice (EBP)",
    "LEAD": "Leadership e cultura assistenziale",
    "EDU": "Educazione",
    "PLA": "Presa in carico e pianificazione dell'assistenza",
    "ONE": None,
    "SIC": "Sicurezza e qualità delle cure",
    "SVI": "Sviluppo professionale",
}

RECODE_MAP = {"N": 1, "PAV": 2, "C": 3, "A": 4, "E": 5}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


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


def competence_root(code: object) -> str:
    s = str(code).strip()
    m = _ROOT_RE.match(s)
    return (m.group(1).upper() if m else "")


def legacy_code_to_dimension(code: object) -> Optional[str]:
    return LEGACY_ROOT_TO_DIM.get(competence_root(code), None)


def load_default_guide() -> pd.DataFrame:
    guide_path = repo_root() / "data" / "catalog_competenze.csv"
    if not guide_path.exists():
        raise ValueError(f"Catalogo competenze di default non trovato: {guide_path}")
    return pd.read_csv(guide_path)


def load_default_mapping() -> pd.DataFrame:
    path = repo_root() / "data" / "mappatura_reparto_area.csv"
    if not path.exists():
        return pd.DataFrame(columns=["Struttura", "Dimensione"])
    df = pd.read_csv(path)
    return build_structure_mapping(df)


def build_catalog(df_guide: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df_guide is None:
        df_guide = load_default_guide()
    if df_guide is None or df_guide.empty:
        raise ValueError("Dataset Guida mancante o vuoto.")

    cols = {str(c).strip(): c for c in df_guide.columns}
    df = df_guide.copy()
    df.columns = [str(c).strip() for c in df.columns]

    if {"Pannello", "Dimensione", "Codice", "Competenza"}.issubset(df.columns):
        cat = df[["Pannello", "Dimensione", "Codice", "Competenza"]].copy()
        cat["Etichetta"] = cat["Competenza"]
    elif {"Codice", "Etichetta"}.issubset(df.columns):
        cat = df[["Codice", "Etichetta"]].copy()
        cat["Competenza"] = cat["Etichetta"]
        cat["Pannello"] = cat["Codice"].apply(lambda x: "Trasversali" if legacy_code_to_dimension(x) else "Specifica")
        cat["Dimensione"] = cat["Codice"].apply(legacy_code_to_dimension)
    else:
        raise ValueError(
            "Dataset Guida: colonne non riconosciute. Attese ['Pannello','Dimensione','Codice','Competenza'] "
            "oppure legacy ['Codice','Etichetta']."
        )

    for col in ["Pannello", "Dimensione", "Codice", "Competenza", "Etichetta"]:
        if col not in cat.columns:
            cat[col] = pd.NA
        cat[col] = cat[col].astype(str).str.strip()
        cat.loc[cat[col].isin(["nan", "NaN", "None"]), col] = ""

    cat = cat[cat["Codice"].str.len() > 0].copy()
    cat["Codice_norm"] = cat["Codice"].apply(normalize_code)
    cat["Root"] = cat["Codice"].apply(competence_root)
    cat["Tipo"] = cat["Pannello"].apply(lambda x: "Trasversale" if str(x).strip().lower() == "trasversali" else "Specifica")
    # fallback legacy mapping if dimension missing
    mask_missing_dim = cat["Dimensione"].eq("")
    cat.loc[mask_missing_dim, "Dimensione"] = cat.loc[mask_missing_dim, "Codice"].apply(lambda x: legacy_code_to_dimension(x) or "")
    cat = cat.drop_duplicates(subset=["Codice_norm"], keep="first").reset_index(drop=True)
    return cat


def build_structure_mapping(df_mapping: Optional[pd.DataFrame]) -> pd.DataFrame:
    if df_mapping is None or df_mapping.empty:
        return pd.DataFrame(columns=["Struttura", "Dimensione"])
    df = df_mapping.copy()
    df.columns = [str(c).strip() for c in df.columns]
    if "Dimensioni" in df.columns and "Dimensione" not in df.columns:
        df = df.rename(columns={"Dimensioni": "Dimensione"})
    missing = {"Struttura", "Dimensione"} - set(df.columns)
    if missing:
        raise ValueError(f"Mappatura: colonne mancanti {sorted(missing)}")
    df = df[["Struttura", "Dimensione"]].copy()
    for c in ["Struttura", "Dimensione"]:
        df[c] = df[c].astype(str).str.strip()
        df.loc[df[c].isin(["nan", "NaN", "None"]), c] = ""
    df = df[(df["Struttura"].str.len() > 0) & (df["Dimensione"].str.len() > 0)].drop_duplicates().reset_index(drop=True)
    return df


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


def recode_competences(df_definitivo: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    df = df_definitivo.copy()
    for col in comp_cols:
        s = df[col]
        s_str = s.astype(str).str.strip().str.replace(".", "", regex=False)
        s_up = s_str.str.upper().replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA, "NA": pd.NA})
        mapped = s_up.map(RECODE_MAP)
        num = pd.to_numeric(s_str, errors="coerce")
        mapped = mapped.where(mapped.notna(), num)
        mapped = mapped.where(mapped.isna(), mapped.clip(lower=1, upper=5))
        df[col] = mapped.astype("Float64")
    return df


def standardize_0_100(df_recoded: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    df = df_recoded.copy()
    for col in comp_cols:
        s = pd.to_numeric(df[col], errors="coerce")
        df[col] = (((s - 1.0) / 4.0) * 100.0).where(s.notna()).clip(lower=0, upper=100)
    return df


def _score_dimension_from_recoded(df_recoded: pd.DataFrame, codes: List[str]) -> pd.Series:
    if not codes:
        return pd.Series([pd.NA] * len(df_recoded), index=df_recoded.index, dtype="Float64")
    vals = df_recoded[codes].apply(pd.to_numeric, errors="coerce")
    k = vals.notna().sum(axis=1)
    raw_sum = vals.sum(axis=1, skipna=True)
    score = ((raw_sum - k) / (4 * k)) * 100.0
    score = score.where(k > 0)
    return score.astype("Float64")


def get_transversal_dimensions(catalog: pd.DataFrame) -> List[str]:
    dims = catalog.loc[catalog["Tipo"] == "Trasversale", "Dimensione"].tolist()
    out: List[str] = []
    for d in dims:
        d = str(d).strip()
        if d and d not in out:
            out.append(d)
    return out


def get_specific_dimensions(catalog: pd.DataFrame) -> List[str]:
    dims = catalog.loc[catalog["Tipo"] == "Specifica", "Dimensione"].tolist()
    out: List[str] = []
    for d in dims:
        d = str(d).strip()
        if d and d not in out:
            out.append(d)
    return out


def get_codes_for_dimension(catalog: pd.DataFrame, dimension: str, tipo: Optional[str] = None) -> List[str]:
    sub = catalog[catalog["Dimensione"] == dimension].copy()
    if tipo is not None:
        sub = sub[sub["Tipo"] == tipo]
    return sub["Codice"].astype(str).tolist()


def compute_transversal_dimensions(df_recoded: pd.DataFrame, catalog: pd.DataFrame) -> pd.DataFrame:
    dims = get_transversal_dimensions(catalog)
    out = df_recoded[IDENTITY_COLS].copy()
    for dim in dims:
        codes = [c for c in get_codes_for_dimension(catalog, dim, tipo="Trasversale") if c in df_recoded.columns]
        out[dim] = _score_dimension_from_recoded(df_recoded, codes)
    return out


def get_active_specific_dimensions_for_structure(struttura: str, structure_map: Optional[pd.DataFrame] = None) -> List[str]:
    sm = load_default_mapping() if structure_map is None else build_structure_mapping(structure_map)
    sub = sm[sm["Struttura"].astype(str) == str(struttura)]
    return sub["Dimensione"].dropna().astype(str).tolist()


def get_active_specific_dimensions_for_selection(selected_structures: List[str], structure_map: Optional[pd.DataFrame] = None) -> List[str]:
    sm = load_default_mapping() if structure_map is None else build_structure_mapping(structure_map)
    if not selected_structures:
        dims = sm["Dimensione"].dropna().astype(str).tolist()
    else:
        dims = sm[sm["Struttura"].isin([str(x) for x in selected_structures])]["Dimensione"].dropna().astype(str).tolist()
    out: List[str] = []
    for d in dims:
        if d and d not in out:
            out.append(d)
    return out


def compute_specific_dimensions(df_recoded: pd.DataFrame, catalog: pd.DataFrame, structure_map: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    sm = load_default_mapping() if structure_map is None else build_structure_mapping(structure_map)
    dims_all = get_specific_dimensions(catalog)
    out = df_recoded[IDENTITY_COLS].copy()
    for dim in dims_all:
        out[dim] = pd.NA
    codes_by_dim = {dim: [c for c in get_codes_for_dimension(catalog, dim, tipo="Specifica") if c in df_recoded.columns] for dim in dims_all}
    for struttura in df_recoded["Struttura"].astype(str).dropna().unique().tolist():
        active_dims = get_active_specific_dimensions_for_structure(struttura, sm)
        idx = df_recoded["Struttura"].astype(str) == str(struttura)
        for dim in active_dims:
            codes = codes_by_dim.get(dim, [])
            if not codes:
                continue
            out.loc[idx, dim] = _score_dimension_from_recoded(df_recoded.loc[idx], codes).values
    return out




def get_transversal_codes(catalog: pd.DataFrame) -> List[str]:
    return catalog.loc[catalog["Tipo"] == "Trasversale", "Codice"].astype(str).tolist()


def get_specific_codes(catalog: pd.DataFrame) -> List[str]:
    return catalog.loc[catalog["Tipo"] == "Specifica", "Codice"].astype(str).tolist()


def get_active_specific_codes_for_structure(struttura: str, catalog: pd.DataFrame, structure_map: Optional[pd.DataFrame] = None) -> List[str]:
    dims = get_active_specific_dimensions_for_structure(struttura, structure_map)
    out: List[str] = []
    for dim in dims:
        for code in get_codes_for_dimension(catalog, dim, tipo="Specifica"):
            if code not in out:
                out.append(code)
    return out


def get_active_specific_codes_for_selection(selected_structures: List[str], catalog: pd.DataFrame, structure_map: Optional[pd.DataFrame] = None) -> List[str]:
    dims = get_active_specific_dimensions_for_selection(selected_structures, structure_map)
    out: List[str] = []
    for dim in dims:
        for code in get_codes_for_dimension(catalog, dim, tipo="Specifica"):
            if code not in out:
                out.append(code)
    return out


def merge_dimension_frames(df_trans: pd.DataFrame, df_spec: pd.DataFrame) -> pd.DataFrame:
    base_cols = [c for c in IDENTITY_COLS if c in df_trans.columns]
    spec_cols = [c for c in df_spec.columns if c not in base_cols]
    return df_trans.merge(df_spec[base_cols + spec_cols], on=base_cols, how="left")

def code_to_label_map(catalog: pd.DataFrame) -> Dict[str, str]:
    label_col = "Competenza" if "Competenza" in catalog.columns else "Etichetta"
    return dict(zip(catalog["Codice"].astype(str), catalog[label_col].astype(str)))


def prepare_dataframe(df_definitivo: pd.DataFrame, df_guide: Optional[pd.DataFrame] = None) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if df_definitivo is None or df_definitivo.empty:
        raise ValueError("Dataset Definitivo mancante o vuoto.")
    df_definitivo = df_definitivo.copy()
    df_definitivo.columns = [str(c).strip() for c in df_definitivo.columns]
    missing_id = set(IDENTITY_COLS) - set(df_definitivo.columns)
    if missing_id:
        raise ValueError(f"Dataset Definitivo: colonne anagrafiche mancanti {sorted(missing_id)}. Attese: {IDENTITY_COLS}.")

    catalog = build_catalog(df_guide)
    df_work, comp_cols = _match_and_rename_competence_columns(df_definitivo, catalog)
    if not comp_cols:
        guide_sample = catalog["Codice"].head(10).tolist()
        col_sample = [c for c in df_definitivo.columns if c not in IDENTITY_COLS][:15]
        raise ValueError(
            "Nessuna colonna competenza trovata nel Dataset Definitivo in base ai Codici del catalogo.\n"
            f"Esempio Codici catalogo: {guide_sample}\n"
            f"Esempio colonne definitivo: {col_sample}"
        )

    df_recoded = df_work[IDENTITY_COLS + comp_cols].copy()
    df_recoded = recode_competences(df_recoded, comp_cols)
    df_standardized = standardize_0_100(df_recoded, comp_cols)
    df_dimensions = compute_transversal_dimensions(df_recoded, catalog)
    trans_dims = get_transversal_dimensions(catalog)
    df_dimensions = df_dimensions[IDENTITY_COLS + trans_dims]
    return df_recoded, df_standardized, df_dimensions, catalog
