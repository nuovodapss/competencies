DAPSS v1.7.0.1 — Repair Streamlit modules

Errore target:
ModuleNotFoundError all'import `from utils.charts import ...`

Nel repository devono esistere ESATTAMENTE:
utils/
  __init__.py
  charts.py
  snapshot.py
  reports.py
  ui.py

e nella radice:
requirements.txt

Questo pacchetto contiene i file che più frequentemente risultano mancanti
dopo un upload parziale via GitHub Web.

IMPORTANTE
- Non caricare i file di `utils/` nella radice del repository.
- Devono restare dentro la cartella `utils`.
- `requirements.txt` deve restare nella radice, accanto ad `app.py`.

Dopo il commit:
1. Streamlit Cloud > Manage app > Reboot app.
2. Se Streamlit ricostruisce le dipendenze, attendere il completamento del deploy.
3. Ricaricare manualmente lo snapshot.
