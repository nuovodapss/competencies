DAPSS v1.7.0.1 — HOTFIX CACHE SNAPSHOT

Errore corretto:
AttributeError su `clinical_profile_badges` dopo il deploy della v1.7.0.

Causa:
Streamlit poteva riutilizzare dalla cache di sessione un oggetto SnapshotData
serializzato prima dell'aggiunta dei nuovi campi. Il metodo era nuovo ma lo
stato dell'oggetto era vecchio.

Sostituire nel repository:
- app.py
- utils/snapshot.py
- utils/reports.py
- VERSION
- CHANGELOG.md

Dopo il commit:
1. Reboot dell'app Streamlit.
2. Ricaricare manualmente lo snapshot ZIP.
3. Non serve modificare lo snapshot per questo hotfix.
