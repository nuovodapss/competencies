"""
DATA LOADER + PRE-PROCESSING CENTRALE

- carica dataframe sorgente (app.py lo passa)
- recoding competenze:
    0 = NA
    1 = N
    2 = Pav
    3 = C
    4 = A
    5 = E
- standardizzazione 0-100 con formula: (valore / 5) * 100
- computazione dimensioni teoriche DPS (media 0-100)

NOTA:
nessun path hardcoded.
nessun nominativo salvato.
"""

import pandas as pd
from utils.dimension_mapping import DIM_MAP

# --------------------------------------------------
# 1) mapping recoding centralizzato
# --------------------------------------------------
RECODE_MAP = {
    "NA": 0,
    "N": 1,
    "Pav": 2,
    "C": 3,
    "A": 4,
    "E": 5,
}


# --------------------------------------------------
# 2) recode competenze (solo colonne competenze)
# --------------------------------------------------
def recode_competences(df: pd.DataFrame) -> pd.DataFrame:
    """
    Converte le colonne di competenza (dalla 5ª in poi) da stringhe
    a valori numerici 0..5 usando RECODE_MAP.
    Tutto ciò che non mappa viene posto a 0 (NA).
    """
    df = df.copy()
    comp_cols = df.columns[4:]  # prime 4 = identità

    for col in comp_cols:
        df[col] = (
            df[col]
            .astype(str)
            .str.strip()
            .replace({"": "NA", "nan": "NA", "NaN": "NA"})
            .str.replace(".", "", regex=False)  # eventuali puntini
            .map(RECODE_MAP)
            .fillna(0)  # se non mappa → 0 (NA)
        )

    return df


# --------------------------------------------------
# 3) standardizza 0..5 → 0..100 lineare
# --------------------------------------------------
def standardize_0_100(df: pd.DataFrame) -> pd.DataFrame:
    """
    Porta le competenze da scala 0..5 a 0..100 con formula:
        score = (valore / 5) * 100

    Prima clip 0..5 per evitare valori fuori range,
    poi clip 0..100 per sicurezza (evita negativi o >100).
    """
    df = df.copy()
    comp_cols = df.columns[4:]

    for col in comp_cols:
        # forzo 0..5
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
        df[col] = df[col].clip(lower=0, upper=5)

        # scala 0–100
        df[col] = (df[col] / 5.0) * 100.0

        # sicurezza: 0..100
        df[col] = df[col].clip(lower=0, upper=100)

    return df


# --------------------------------------------------
# 4) compute dimensioni DPS teoriche
# --------------------------------------------------
def compute_dimensions(df_standardized: pd.DataFrame) -> pd.DataFrame:
    """
    Restituisce dataframe:
    prime 4 colonne identità
    + 1 colonna per ogni dimensione DPS (media 0–100)
    """

    comp_cols = df_standardized.columns[4:]
    dim_dict = {}

    # DIM_MAP: index colonna competenza -> nome dimensione
    for idx, dim in DIM_MAP.items():
        if dim is None:
            continue
        dim_dict.setdefault(dim, []).append(idx)

    out = df_standardized.iloc[:, :4].copy()

    for dim, indexes in dim_dict.items():
        # mappa indici (int) alle colonne di competenza
        cols = [comp_cols[i] for i in indexes if i < len(comp_cols)]
        if not cols:
            continue
        out[dim] = df_standardized[cols].mean(axis=1)

    return out


# --------------------------------------------------
# 5) funzione master unica da usare in tutte le pagine
# --------------------------------------------------
def prepare_dataframe(df: pd.DataFrame):
    """
    ritorna 3 dataframes:
    - df_recoded      → competenze 0..5
    - df_standardized → competenze 0..100
    - df_dimensions   → 8 dimensioni DPS (0..100)
    """

    # 1) recoding 0..5
    df_recoded = recode_competences(df)

    # 2) standardizzazione 0–100
    df_standardized = standardize_0_100(df_recoded)

    # 3) dimensioni DPS
    df_dimensions = compute_dimensions(df_standardized)

    # -------- FIX identità garantita + ordine sempre uguale
    IDENTITY_COLS = ["ID", "Nome", "Cognome", "Struttura"]
    other_cols = [c for c in df_dimensions.columns if c not in IDENTITY_COLS]
    df_dimensions = df_dimensions[IDENTITY_COLS + other_cols]

    return df_recoded, df_standardized, df_dimensions


