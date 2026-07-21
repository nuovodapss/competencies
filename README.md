# Applicativo Competenze DAPSS - Cockpit Direzione

Applicazione Streamlit a schermata unica per la consultazione direzionale delle competenze professionali, con impostazione visuale ispirata a Football Manager.

## Viste

- **Panoramica**: completezza, strutture, dimensioni attive, mediana `/100` di ogni famiglia di competenze e composizione dei cluster.
- **Rosa reparto**: card professionali tipo player card e matrice delle otto dimensioni trasversali.
- **Professionista**: profilo Football Manager con matricola, cluster con stelle di aderenza, spazio badge e tutte le competenze con mini-badge Benner.
- **Similarità**: shortlist e confronto dimensionale entro la stessa professione con indice di affinità `/100` non saturo.
- **Cluster**: mappa, profili medi e rosa del cluster.

Il punteggio generale unico e il relativo percentile non sono utilizzati nell'interfaccia. I valori sintetici mostrati sono sempre riferiti alle singole **dimensioni/famiglie di competenza**, in scala 0-100.

Ogni vista dispone di un report PDF nativo. Il PDF non è uno screenshot: usa testo e grafici vettoriali e un'impaginazione controllata.

## Profilo Football Manager

La scheda professionista segue questa gerarchia:

```text
Identità e matricola
Cluster di appartenenza + stelle di aderenza
Badge / credential
Completezza
Competenze trasversali
  Dimensione + punteggio /100
    Competenza + livello Benner N / PAV / C / A / E
Competenze specifiche attive
  Dimensione + punteggio /100
    Competenza + livello Benner N / PAV / C / A / E
```

Le stelle indicano la coerenza con il profilo del cluster e non una valutazione di performance.

## Badge e credential

I badge sono gestiti tramite:

```text
assets/badges/catalog.json
assets/badges/<immagine>.png
professionals.csv.gz: badge_ids, badge_labels
```

La prima assegnazione attiva è `Medical Tattoo` per `INF:8463` (Silvia Masseroli).
Le immagini sono mostrate nelle card della rosa e nel profilo individuale.


## Contratto dati

L'app non legge direttamente i file operativi. Legge uno **snapshot ufficiale** generato dal merge:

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

Lo snapshot V1 conserva alcuni campi tecnici preesistenti, come `total_score` e `profession_percentile`, per compatibilità e audit. Le nuove viste direzionali non li utilizzano come indicatori visuali.

Il clustering e l’affinità sono precalcolati nello snapshot e operano sui profili dimensionali entro la professione.

L’indice `SIM_SHARED_DIMENSION_RBF_V2` usa una distanza quadratica media standardizzata sulle sole dimensioni validamente condivise e un kernel gaussiano. Ha sostituito il coseno V1, che sui vettori positivi produceva valori quasi sempre superiori al 95%. Il valore è un indice descrittivo `/100`, non una probabilità.

## Avvio

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

È possibile impostare uno snapshot esterno:

```bash
SNAPSHOT_PATH=/percorso/Snapshot_DAPSS.zip streamlit run app.py
```

In alternativa, la Direzione può sostituire lo snapshot dall'azione `Snapshot` nell'header.

## Privacy

- Nessuna API OneDrive/Graph.
- Nessun database esterno.
- Il dataset viene caricato nella sessione dell'app.
- I PDF riportano `Uso interno`, snapshot e data di generazione.
- Non pubblicare `data/snapshot` in repository accessibili a soggetti non autorizzati.

## Versione Streamlit

Il progetto richiede Streamlit 1.59 o successivo della serie 1.x per `segmented_control`, selezione delle righe e cache con scope di sessione.

## Legacy

La cartella `legacy/competencies_original` conserva una copia dell'applicazione precedente e dell'app IFO, senza influenzare la nuova navigazione.
