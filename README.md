# Applicativo Competenze DAPSS — Cockpit Direzione

Applicazione Streamlit a schermata unica per la consultazione direzionale delle competenze professionali.

## Viste

- **Panoramica**: totale professionale, completezza, distribuzione, reparti e cluster.
- **Rosa reparto**: card Football Manager e matrice selezionabile.
- **Professionista**: totale `/100`, percentile entro professione, attribute grid, similarità e cluster.
- **Similarità**: shortlist e confronto dimensionale entro la stessa professione.
- **Cluster**: mappa, profili medi e rosa del cluster.

Ogni vista dispone di un report PDF nativo. Il PDF non è uno screenshot: usa testo e grafici vettoriali e impaginazione controllata.

## Contratto dati

L'app non legge direttamente i 97 file operativi. Legge uno **snapshot ufficiale** generato dal merge:

```text
manifest.json
professionals.csv.gz
catalog.csv.gz
structure_mapping.csv.gz
competency_values.csv.gz
applicability.csv.gz
dimension_scores.csv.gz
similarity.csv.gz
cluster_assignments.csv.gz
cluster_profiles.csv.gz
department_stats.csv.gz
```

Il catalogo e la mappa non sono hard-coded. Lo snapshot deriva da:

```text
00_GOVERNANCE/
  01_Cataloghi_Competenze/<PROF>_Catalogo_Competenze.xlsx
  02_Mappe/Mappa_Strutture_Dimensioni_Competenza_<PROF>.xlsx
10_DATI_OPERATIVI/
  <Area>/<Struttura>_<PROF>.xlsx
```

L'applicabilità viene stabilita usando il valore esatto della colonna **Dimensione** del catalogo.

## Generazione snapshot

```bash
python tools/build_snapshot.py \
  --operational-dir /percorso/10_DATI_OPERATIVI \
  --governance-dir /percorso/00_GOVERNANCE \
  --output-dir data/snapshot \
  --zip-output Snapshot_DAPSS.zip \
  --snapshot-id DAPSS-INF-2026-07-01 \
  --cluster-strategy recompute \
  --validated
```

La formula `TOTAL_<PROF>_V1` conserva il comportamento dell'app precedente: media non pesata delle dimensioni trasversali disponibili, in scala 0–100. Il percentile è calcolato entro la professione.

Il clustering è precalcolato nello snapshot. L'app è indipendente dalla strategia di pubblicazione: potrà leggere sia cluster ricalcolati a ogni snapshot sia assegnazioni basate su centroidi di riferimento, purché fornite nello stesso contratto.

## Avvio

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

È possibile impostare uno snapshot esterno senza copiarlo nella cartella dell'app:

```bash
SNAPSHOT_PATH=/percorso/Snapshot_DAPSS.zip streamlit run app.py
```

In alternativa, la Direzione può sostituire lo snapshot dalla piccola azione `Snapshot` nell'header.

## Privacy

- Nessuna API OneDrive/Graph.
- Nessun database esterno.
- Il dataset viene caricato nella sessione dell'app.
- I PDF sono classificati `Uso interno` e riportano snapshot e data di generazione.
- Non pubblicare la cartella `data/snapshot` in repository accessibili a soggetti non autorizzati.

## Versione Streamlit

Il progetto richiede Streamlit 1.59 o successivo della serie 1.x per navigazione a `segmented_control`, selezione delle righe nelle tabelle e cache con scope di sessione.

## Legacy

La cartella `legacy/competencies_original` conserva una copia dell'applicazione precedente e dell'app IFO, senza influenzare la nuova navigazione.
