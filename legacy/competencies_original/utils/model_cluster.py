"""
CLUSTER ENGINE — GMM (auto-K via BIC) su 8 dimensioni DPS + UMAP 3D

Input atteso: df_dimensions (prime 4 colonne = ID, Nome, Cognome, Struttura; poi 8 dimensioni 0–100)
- Seleziona automaticamente K ottimale in {2..8} minimizzando il BIC
- Fit finale GMM su features (standardizzate internamente per stabilità)
- Restituisce:
    - probs_df (probabilità cluster per infermiere, 0–100, con ID/Nome/Cognome/Struttura)
    - labels (assegnazione cluster hard, 1..K)
    - centroids_df (centroidi di cluster nelle 8 dimensioni originali 0–100)
    - bic_table (per ispezione)
    - embedding_3d (UMAP 3D per visualizzazione, con label)
Convenzioni:
- I cluster sono denominati "Cluster 1", "Cluster 2", ... (naming neutro)
- L'ordinamento delle dimensioni segue DIMENSIONS_ORDER passato alla run
"""

from typing import Dict, Any, List, Tuple
import numpy as np
import pandas as pd

from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

try:
    import umap  # umap-learn
except Exception as e:
    umap = None


def _get_feature_matrix(df_dims: pd.DataFrame, dim_order: List[str]) -> Tuple[np.ndarray, List[str]]:
    """Estrae matrice X (n x d) nelle 8 dimensioni nell'ordine richiesto."""
    cols = [c for c in dim_order if c in df_dims.columns]
    X = df_dims[cols].astype(float).values
    return X, cols


def _choose_k_by_bic(Xz: np.ndarray, k_min: int = 2, k_max: int = 8, random_state: int = 42) -> pd.DataFrame:
    """Calcola BIC per K in [k_min, k_max] e ritorna tabella con K e BIC."""
    rows = []
    for k in range(k_min, k_max + 1):
        gmm = GaussianMixture(n_components=k, covariance_type="full", random_state=random_state, n_init=5)
        gmm.fit(Xz)
        rows.append({"K": k, "BIC": gmm.bic(Xz)})
    return pd.DataFrame(rows)


def _fit_gmm(Xz: np.ndarray, k: int, random_state: int = 42) -> GaussianMixture:
    """Fit GMM definitivo."""
    gmm = GaussianMixture(n_components=k, covariance_type="full", random_state=random_state, n_init=10)
    gmm.fit(Xz)
    return gmm


def _compute_centroids(df_dims: pd.DataFrame, labels: np.ndarray, dim_cols: List[str]) -> pd.DataFrame:
    """Centroidi (medie) nelle dimensioni ORIGINALI 0–100 per interpretazione clinica."""
    tmp = df_dims.loc[:, ["ID", "Nome", "Cognome", "Struttura"] + dim_cols].copy()
    tmp["_cluster"] = labels
    cent = tmp.groupby("_cluster")[dim_cols].mean().reset_index()
    cent["_cluster"] = cent["_cluster"].astype(int)
    cent = cent.sort_values("_cluster").reset_index(drop=True)
    cent.rename(columns={"_cluster": "Cluster"}, inplace=True)
    cent["Cluster"] = cent["Cluster"] + 1  # 1..K
    return cent


def _probs_dataframe(df_dims: pd.DataFrame, probs: np.ndarray) -> pd.DataFrame:
    """Costruisce df con probabilità 0–100 per cluster (colonne: Cluster 1..K)."""
    k = probs.shape[1]
    meta = df_dims[["ID", "Nome", "Cognome", "Struttura"]].reset_index(drop=True).copy()
    for j in range(k):
        meta[f"Cluster {j+1}"] = (probs[:, j] * 100.0)
    return meta


def _umap_3d(Xz: np.ndarray, labels: np.ndarray, random_state: int = 42) -> pd.DataFrame:
    """Proiezione UMAP 3D per visualizzazione clustering."""
    if umap is None:
        raise ImportError(
            "umap-learn non è installato. Aggiungi 'umap-learn' a requirements.txt."
        )
    reducer = umap.UMAP(n_components=3, n_neighbors=15, min_dist=0.1, random_state=random_state)
    emb = reducer.fit_transform(Xz)  # (n,3)
    df = pd.DataFrame(emb, columns=["x", "y", "z"])
    df["Cluster"] = labels + 1
    return df


def run_clustering(df_dims: pd.DataFrame, dim_order: List[str], k_min: int = 2, k_max: int = 8,
                   random_state: int = 42) -> Dict[str, Any]:
    """
    Pipeline completa:
      - Estrae features nelle 8 dimensioni (0–100) nell'ordine richiesto
      - Standardizza (Z) per fit stabile del GMM
      - Seleziona K via BIC
      - Fit finale GMM; ottiene probs & labels
      - Centroidi in spazio originale 0–100
      - UMAP 3D su Xz
    Ritorna dict con:
      - 'k_opt'
      - 'bic_table' (pd.DataFrame con K, BIC)
      - 'probs_df' (ID, Nome, Cognome, Struttura, Cluster 1..K con valori 0–100)
      - 'labels' (pd.Series: 1..K)
      - 'centroids' (pd.DataFrame: Cluster + 8 dimensioni)
      - 'embedding_3d' (pd.DataFrame: x,y,z,Cluster)
      - 'dim_cols' (lista colonne dimensioni usate)
    """
    # 1) Features
    X, dim_cols = _get_feature_matrix(df_dims, dim_order)

    # 2) Standardizzazione (tutte 0–100, ma standardizzo per GMM robusto)
    scaler = StandardScaler()
    Xz = scaler.fit_transform(X)

    # 3) Selezione K via BIC
    bic_table = _choose_k_by_bic(Xz, k_min=k_min, k_max=k_max, random_state=random_state)
    k_opt = int(bic_table.loc[bic_table["BIC"].idxmin(), "K"])

    # 4) Fit finale
    gmm = _fit_gmm(Xz, k_opt, random_state=random_state)
    probs = gmm.predict_proba(Xz)                      # (n,k)
    labels = gmm.predict(Xz)                           # (n,)
    labels_series = pd.Series(labels + 1, name="Cluster")  # 1..K

    # 5) Probabilità 0–100 per soggetto
    probs_df = _probs_dataframe(df_dims, probs)

    # 6) Centroidi (media 0–100)
    centroids_df = _compute_centroids(df_dims, labels, dim_cols)

    # 7) UMAP 3D embedding
    embedding_3d = _umap_3d(Xz, labels, random_state=random_state)

    return {
        "k_opt": k_opt,
        "bic_table": bic_table,
        "probs_df": probs_df,
        "labels": labels_series,
        "centroids": centroids_df,
        "embedding_3d": embedding_3d,
        "dim_cols": dim_cols,
    }


def best_for_cluster(probs_df: pd.DataFrame, cluster_name: str, top_n: int = 20) -> pd.DataFrame:
    """
    Restituisce i TOP N per 'cluster_name' (es: 'Cluster 2') ordinati per probabilità discendente.
    Output: ID, Nome, Cognome, Struttura, Probabilità 0–100
    """
    if cluster_name not in probs_df.columns:
        raise ValueError(f"Colonna '{cluster_name}' non trovata in probs_df.")
    out = probs_df[["ID", "Nome", "Cognome", "Struttura", cluster_name]].copy()
    out = out.sort_values(cluster_name, ascending=False).head(top_n).reset_index(drop=True)
    out.rename(columns={cluster_name: "Score Cluster (0–100)"}, inplace=True)
    return out
