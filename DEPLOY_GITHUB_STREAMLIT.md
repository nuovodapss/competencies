# Deploy GitHub / Streamlit — DAPSS v1.7.0.2

## Metodo consigliato
Usare questa cartella come contenuto completo del repository GitHub.

La radice deve contenere direttamente:

- `app.py`
- `requirements.txt`
- `VERSION`
- `CHANGELOG.md`
- `.streamlit/`
- `utils/`
- `assets/`

La cartella `utils/` deve contenere:

- `__init__.py`
- `charts.py`
- `snapshot.py`
- `ui.py`
- `reports.py`

## Importante
Non creare una cartella aggiuntiva tipo `DAPSS_GitHub_Production_v1_7_0_2/`
dentro il repository: **il suo contenuto deve essere la radice del repository**.

Lo snapshot DAPSS resta a caricamento manuale nell'app e non va committato su GitHub.

Dopo il commit:
1. Streamlit Cloud → Manage app.
2. Verificare che il Main file path sia `app.py`.
3. Reboot app.
4. Caricare manualmente lo snapshot ZIP.
