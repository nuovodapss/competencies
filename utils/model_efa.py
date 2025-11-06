"""
EFA ENGINE (PAF + VARIMAX) — Kaiser > 1
- Coercizione a numerico delle competenze
- Inf/NaN -> 1 (Novizio)
- Drop colonne a varianza zero (costanti)
- Estrazione: PAF (principal axis factoring)
- Rotazione: Varimax
- Numero fattori: Kaiser (autovalori > 1)
- Output:
    - loadings (STACKED: Competenza, Component, Loading)
    - variance table (Variance, Proportion, Cumulative)
    - factor scores per persona (ID, Nome, Cognome, Struttura, F1..Fk)
    - KMO, Bartlett
    - comp_cols_usate (lista competenze usate)
    - dropped_cols (liste colonne droppate per varianza=0)
"""

from typing import Dict, Any, Tuple, List
import numpy as np
import pandas as pd
from factor_analyzer import FactorAnalyzer
from factor_analyzer.factor_analyzer import calculate_kmo, calculate_bartlett_sphericity
from utils.data_loader import prepare_dataframe


def _kaiser_n_factors(X: np.ndarray) -> int:
    """Numero fattori con autovalore > 1 sulla matrice di correlazione."""
    R = np.corrcoef(X, rowvar=False)
    eigvals, _ = np.linalg.eig(R)
    return int(max(1, np.sum(eigvals > 1.0)))


def _clean_competences(df_recoded: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """
    Pulisce le colonne competenze:
    - forza numerico, invalido -> NaN
    - Inf/-Inf -> NaN
    - NaN -> 1.0 (Novizio)
    - drop colonne con varianza 0
    Ritorna (df_comp_pulito, dropped_cols)
    """
    comp_cols = df_recoded.columns[4:]
    df_comp = df_recoded[comp_cols].copy()

    # Forza numerico: stringhe / simboli -> NaN
    df_comp = df_comp.apply(pd.to_numeric, errors="coerce")

    # Inf/-Inf -> NaN
    df_comp.replace([np.inf, -np.inf], np.nan, inplace=True)

    # Imputazione: NaN -> 1 (Novizio)
    df_comp.fillna(1.0, inplace=True)

    # Drop colonne a varianza zero (tutte uguali)
    var = df_comp.var(axis=0, ddof=0)
    keep = var[var > 0].index.tolist()
    dropped = [c for c in comp_cols if c not in keep]
    df_comp = df_comp[keep]

    return df_comp, dropped


def run_efa(df_raw: pd.DataFrame) -> Dict[str, Any]:
    """
    Esegue EFA PAF + Varimax su dati recodificati 1..5 con cleaning robusto.
    Ritorna dict con: n_factors, loadings, variance, scores, kmo, bartlett,
    comp_cols_usate, dropped_cols.
    """
    # Recoding 1..5 (df_std non serve per EFA)
    df_recoded, _ = prepare_dataframe(df_raw)

    # Pulizia robusta competenze
    df_comp, dropped_cols = _clean_competences(df_recoded)
    comp_cols_used = df_comp.columns.tolist()
    X = df_comp.values

    # Diagnostica KMO / Bartlett
    # (usa DataFrame per mantenere etichette coerenti)
    kmo_all, kmo_model = calculate_kmo(df_comp)
    bartlett_chi2, bartlett_p = calculate_bartlett_sphericity(df_comp)

    # Numero fattori via Kaiser
    n_factors = _kaiser_n_factors(X)

    # Fit EFA — PAF + Varimax
    fa = FactorAnalyzer(
        n_factors=n_factors,
        method="principal",  # PAF
        rotation="varimax",
    )
    fa.fit(df_comp)

    # Loadings -> STACKED
    L = pd.DataFrame(
        fa.loadings_,
        index=comp_cols_used,
        columns=[f"Factor_{i+1}" for i in range(n_factors)],
    )
    loadings_stacked = (
        L.reset_index()
         .melt(id_vars="index", var_name="Component", value_name="Loading")
         .rename(columns={"index": "Competenza"})
    )

    # Varianza spiegata
    variance, prop_var, cum_var = fa.get_factor_variance()
    var_tbl = pd.DataFrame({
        "Component": [f"Factor_{i+1}" for i in range(n_factors)],
        "Variance": variance,
        "Proportion": prop_var,
        "Cumulative": cum_var,
    })

    # Factor scores per persona (regression scores)
    scores = fa.transform(df_comp.values)  # n_obs x n_factors
    scores_df = pd.concat(
        [
            # prime 4 colonne identificative (non toccate)
            df_recoded.iloc[:, :4].reset_index(drop=True),
            pd.DataFrame(scores, columns=[f"Factor_{i+1}" for i in range(n_factors)]),
        ],
        axis=1,
    )

    return {
        "n_factors": n_factors,
        "loadings": loadings_stacked,
        "variance": var_tbl,
        "scores": scores_df,
        "kmo": {"overall": float(kmo_model), "per_variable": kmo_all.tolist()},
        "bartlett": {"chi2": float(bartlett_chi2), "p_value": float(bartlett_p)},
        "comp_cols_usate": comp_cols_used,
        "dropped_cols": dropped_cols,
    }


def assign_dominant_factor(loadings_stacked: pd.DataFrame) -> pd.DataFrame:
    """Assegna ad ogni competenza il fattore con |loading| massimo."""
    df = loadings_stacked.copy()
    df["AbsLoading"] = df["Loading"].abs()
    idx = df.groupby("Competenza")["AbsLoading"].idxmax()
    dominant = df.loc[idx].reset_index(drop=True)
    return dominant.sort_values(["Component", "AbsLoading"], ascending=[True, False])


def run_efa_with_assignment(df_raw: pd.DataFrame) -> Tuple[Dict[str, Any], pd.DataFrame]:
    """Convenience: EFA + tabella fattore dominante."""
    efa_out = run_efa(df_raw)
    dominant = assign_dominant_factor(efa_out["loadings"])
    return efa_out, dominant
