"""utils/data_loader.py

DATA LOADER + PRE-PROCESSING (CENTRALE)

Nuova struttura dati:
- **Dataset Definitivo**: colonne anagrafiche + colonne competenze a *Codice* (es. COL1, PLA7, ...).
- **Dataset Guida**: catalogo competenze con almeno `Codice` e `Etichetta`.

Obiettivi:
1) Recoding competenze (0..5):
   - 0 = NA (non applicabile / mancante)
   - 1 = N (Novizio)
   - 2 = Pav (Principiante Avanzato)
   - 3 = C (Competente)
   - 4 = A (Avanzato)
   - 5 = E (Esperto)
2) Standardizzazione 0..100:
   score_0_100 = (valore / 5) * 100
3) Aggregazione nelle 8 dimensioni DPS (0..100) usando la *radice* del Codice.
4) UI: l'app mostra l'**Etichetta**, la logica usa i **Codici**.

Importante (gestione Dataset Guida):
- Puoi passare `df_guide` (upload o path), ma se è `None` viene usato il catalogo incluso in repo:
  `data/catalog_competenze.csv`

Robustezza:
- Il matching tra Codici (guida) e colonne (definitivo) è *normalizzato*:
  rimuove spazi/simboli, porta a maiuscolo (es. 'COL 1' ~ 'col_1' ~ 'COL1').

Questa utility restituisce:
- df_recoded      : ID cols + competenze (Codici) 0..5
- df_standardized : ID cols + competenze (Codici) 0..100
- df_dimensions   : ID cols + 8 dimensioni DPS 0..100
- catalog         : tabella guida con Codice, Etichetta, Root, Dimensione
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

from utils.dimension_mapping import DIMENSIONS_ORDER, code_to_dimension, competence_root


# --------------------------------------------------
# Costanti
# --------------------------------------------------
IDENTITY_COLS = ["ID", "Nome", "Cognome", "Struttura"]

# Mapping robusto (case-insensitive) per il recoding.
_RECODE_MAP = {
    "NA": 0,
    "N": 1,
    "PAV": 2,
    "C": 3,
    "A": 4,
    "E": 5,
}

# Normalizzazione Codice/colonna:
# - uppercase
# - elimina spazi, underscore, trattini, punti e ogni carattere non alfanumerico
_NORMALIZE_RE = re.compile(r"[^A-Z0-9]+")


def normalize_code(code: object) -> str:
    """Normalizza un Codice (o un nome colonna) per matching robusto.

    Regole:
    - uppercase
    - elimina caratteri non alfanumerici
    - se termina con una parte numerica, rimuove eventuali zeri iniziali:
        COL001 -> COL1
    """
    s = str(code).strip().upper()
    s = _NORMALIZE_RE.sub("", s)

    # Normalizza la parte numerica (se presente) eliminando zeri iniziali
    m = re.match(r"^([A-Z]+)(\d+)$", s)
    if m:
        root, num = m.groups()
        try:
            return f"{root}{int(num)}"
        except Exception:
            return s

    return s


def load_default_guide() -> pd.DataFrame:
    """Carica il Dataset Guida incluso nella repo.

    File previsto: <repo_root>/data/catalog_competenze.csv
    """
    repo_root = Path(__file__).resolve().parents[1]
    guide_path = repo_root / "data" / "catalog_competenze.csv"
    if not guide_path.exists():
        raise ValueError(
            "Dataset Guida non fornito e file di default non trovato in repo: "
            f"`{guide_path}`.\n"
            "Soluzioni: carica un Dataset Guida via upload / GUIDE_PATH oppure aggiungi il file in `data/`."
        )
    return pd.read_csv(guide_path)


def build_catalog(df_guide: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Costruisce un catalogo pulito a partire dal Dataset Guida.

    Richiede colonne:
    - Codice
    - Etichetta

    Se df_guide è None, carica il catalogo di default dalla repo.
    """
    if df_guide is None:
        df_guide = load_default_guide()

    if df_guide.empty:
        raise ValueError("Dataset Guida vuoto.")

    missing = {"Codice", "Etichetta"} - set(df_guide.columns)
    if missing:
        raise ValueError(
            f"Dataset Guida: colonne mancanti {sorted(missing)}. "
            "Attese: ['Codice', 'Etichetta']."
        )

    cat = df_guide.copy()
    cat = cat[["Codice", "Etichetta"]].copy()

    cat["Codice"] = cat["Codice"].astype(str).str.strip()
    cat["Etichetta"] = cat["Etichetta"].astype(str).str.strip()

    # Drop righe senza codice
    cat = cat[cat["Codice"].replace({"nan": "", "NaN": ""}).str.len() > 0].copy()

    # Normalized key per matching robusto con le colonne del definitivo
    cat["Codice_norm"] = cat["Codice"].apply(normalize_code)

    cat["Root"] = cat["Codice"].apply(competence_root)
    cat["Dimensione"] = cat["Codice"].apply(code_to_dimension)

    # Dedup (se per errore la guida contiene duplicati di Codice, teniamo il primo)
    cat = cat.drop_duplicates(subset=["Codice_norm"], keep="first").reset_index(drop=True)

    return cat


def _match_and_rename_competence_columns(
    df_definitivo: pd.DataFrame,
    catalog: pd.DataFrame,
) -> Tuple[pd.DataFrame, List[str]]:
    """Trova le colonne competenze nel definitivo e rinomina le colonne in modo canonico.

    - Matching basato su normalize_code(colonna) == normalize_code(Codice)
    - Output: dataframe con colonne competenze rinominate ai Codici del catalogo (canonici)
             + lista delle colonne competenze canoniche (Codici)
    """
    df = df_definitivo.copy()

    # Normalizzo le intestazioni (strip) per evitare mismatch banali
    df.columns = [str(c).strip() for c in df.columns]

    # Mappa normalized_col -> original_col (se duplicati, tiene il primo)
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
            comp_cols.append(code)  # colonna canonica
            if orig != code:
                rename_map[orig] = code

    if rename_map:
        df = df.rename(columns=rename_map)

    return df, comp_cols


def recode_competences(df_definitivo: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    """Converte le colonne competenze (Codici) in scala numerica 0..5.

    Input atteso: stringhe ("N", "Pav", "C", "A", "E") oppure vuoto/NaN.
    Supporta anche input numerico (0..5) se già recodato.

    Tutto ciò che non mappa viene posto a 0 (NA).
    """
    df = df_definitivo.copy()

    for col in comp_cols:
        s = df[col]

        # 1) normalizzo stringhe
        s_str = (
            s.astype(str)
            .str.strip()
            .replace({"": "NA", "nan": "NA", "NaN": "NA", "None": "NA"})
            .str.replace(".", "", regex=False)  # eventuali puntini
        )
        s_up = s_str.str.upper()

        # 2) mapping diretto N/PAV/C/A/E
        mapped = s_up.map(_RECODE_MAP)

        # 3) fallback: prova a interpretare come numerico (0..5)
        num = pd.to_numeric(s_str, errors="coerce")
        mapped = mapped.where(mapped.notna(), num)

        # 4) NA e clip
        mapped = mapped.fillna(0).clip(lower=0, upper=5)

        # salvo come numerico (Int64 per gestire eventuali NA, anche se qui li abbiamo già fillati)
        df[col] = mapped.astype("Int64")

    return df


def standardize_0_100(df_recoded: pd.DataFrame, comp_cols: Iterable[str]) -> pd.DataFrame:
    """Porta le competenze da scala 0..5 a 0..100 con formula (val/5)*100."""
    df = df_recoded.copy()
    for col in comp_cols:
        s = pd.to_numeric(df[col], errors="coerce").fillna(0).clip(lower=0, upper=5)
        df[col] = ((s / 5.0) * 100.0).clip(lower=0, upper=100)
    return df


def compute_dimensions(
    df_standardized: pd.DataFrame,
    catalog: pd.DataFrame,
    comp_cols: Iterable[str],
) -> pd.DataFrame:
    """Aggrega le competenze nelle 8 dimensioni DPS (media 0..100)."""
    comp_cols = list(comp_cols)

    # codice -> dimensione (None = esclusa)
    code_dim = dict(zip(catalog["Codice"], catalog["Dimensione"]))

    out = df_standardized[IDENTITY_COLS].copy()

    for dim in DIMENSIONS_ORDER:
        codes_in_dim = [c for c in comp_cols if code_dim.get(c) == dim]
        if not codes_in_dim:
            out[dim] = pd.NA
        else:
            out[dim] = df_standardized[codes_in_dim].mean(axis=1)

    return out


def prepare_dataframe(
    df_definitivo: pd.DataFrame,
    df_guide: Optional[pd.DataFrame] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Pipeline unica da usare in tutte le pagine.

    Args:
        df_definitivo: dataset con anagrafica + colonne competenze (nomi ~ Codici)
        df_guide: opzionale; se None usa il catalogo incluso in repo

    Returns:
        df_recoded, df_standardized, df_dimensions, catalog
    """
    if df_definitivo is None or df_definitivo.empty:
        raise ValueError("Dataset Definitivo mancante o vuoto.")

    # Verifica colonne identità (strip per sicurezza)
    df_definitivo = df_definitivo.copy()
    df_definitivo.columns = [str(c).strip() for c in df_definitivo.columns]

    missing_id = set(IDENTITY_COLS) - set(df_definitivo.columns)
    if missing_id:
        raise ValueError(
            f"Dataset Definitivo: colonne anagrafiche mancanti {sorted(missing_id)}. "
            f"Attese: {IDENTITY_COLS}."
        )

    catalog = build_catalog(df_guide)

    # Matching + rename colonne competenze in forma canonica (Codice)
    df_work, comp_cols = _match_and_rename_competence_columns(df_definitivo, catalog)

    if not comp_cols:
        # Messaggio più diagnostico (aiuta a capire mismatch Codici/colonne)
        guide_sample = catalog["Codice"].head(10).tolist()
        col_sample = [c for c in df_definitivo.columns if c not in IDENTITY_COLS][:15]
        raise ValueError(
            "Nessuna colonna competenza trovata nel Dataset Definitivo in base ai Codici del Dataset Guida.\n"
            "Possibili cause:\n"
            "- i Codici in guida non corrispondono alle intestazioni del definitivo\n"
            "- le colonne competenze nel definitivo hanno prefissi/simboli diversi\n\n"
            f"Esempio Codici guida: {guide_sample}\n"
            f"Esempio colonne definitivo (prime 15 dopo anagrafica): {col_sample}\n\n"
            "Suggerimento: verifica che le colonne competenze del definitivo siano i Codici (o equivalenti, es. 'COL 1')."
        )

    # 1) Recoding 0..5 (lavoro solo su ID + comp)
    df_recoded = df_work[IDENTITY_COLS + comp_cols].copy()
    df_recoded = recode_competences(df_recoded, comp_cols)

    # 2) Standardizzazione 0..100
    df_standardized = standardize_0_100(df_recoded, comp_cols)

    # 3) Dimensioni DPS 0..100
    df_dimensions = compute_dimensions(df_standardized, catalog, comp_cols)
    df_dimensions = df_dimensions[IDENTITY_COLS + DIMENSIONS_ORDER]

    return df_recoded, df_standardized, df_dimensions, catalog


def code_to_label_map(catalog: pd.DataFrame) -> Dict[str, str]:
    """Utility per UI: Codice -> Etichetta."""
    return dict(zip(catalog["Codice"].astype(str), catalog["Etichetta"].astype(str)))
