# Applicativo Competenze DAPSS - Cockpit Direzione

Applicazione Streamlit **v1.6.0** per la consultazione direzionale delle competenze professionali DAPSS, con impostazione visuale ispirata a Football Manager.

## Viste

- **Panoramica**: completezza, strutture, dimensioni attive, mediana `/100` delle famiglie di competenza e composizione dei cluster.
- **Rosa reparto**: card professionali e matrice delle otto dimensioni trasversali.
- **Professionista**: profilo personale, cluster C1-C5, stelle di aderenza, certificazioni e competenze.
- **Similarità**: confronto dimensionale entro la stessa professione con indice di affinità `/100`.
- **Certificazioni**: riepilogo delle certificazioni attive, filtri, PDF individuali ed export massivo ZIP.
- **Cluster**: mappa, profili medi e rosa del cluster.

Il punteggio generale unico e il relativo percentile non sono usati nell'interfaccia. I valori sintetici sono riferiti alle singole dimensioni, in scala 0-100.

## Certificazioni e competenze riservate

Le certificazioni sono governate dal Drive e non sono valutazioni IFO.

Per le competenze collegate a una certificazione attiva:

- l'IFO non può assegnare o modificare il livello;
- eventuali valori presenti nei file operativi sono ignorati dal generatore;
- il livello è derivato esclusivamente dalla certificazione nello snapshot;
- la pagina personale mostra la fonte `Certificazione` e la valutazione IFO come `Esclusa`.

Regole di conversione:

```text
BRONZO  -> Livello 3 · C - Competente
ARGENTO -> Livello 4 · A - Autonomo
ORO     -> Livello 5 · E - Esperto
NESSUNO -> Livello 5 · E - Esperto
```

`NESSUNO` indica un badge privo di varianti di livello, non l'assenza della certificazione.

Le competenze di **Cure palliative** non producono ancora livelli certificati, perché il relativo set non è stato definito.

## Pagina Certificazioni

La sezione, posizionata prima di Cluster, permette di:

- filtrare per certificazione, livello, struttura e professionista;
- vedere badge, livello, data e numero di competenze attribuite;
- aprire direttamente il profilo personale;
- scaricare il certificato PDF della singola assegnazione;
- scaricare in ZIP tutti i certificati corrispondenti ai filtri.

Il bordo e il testo delle card seguono il livello: oro, argento o bronzo. I badge senza livelli sono visualizzati con stile oro perché attribuiscono il livello 5/E.

## Certificati PDF

Ogni certificato è un PDF nativo **A4 orizzontale** e include:

- intestazione ASST di Cremona;
- Direzione Aziendale delle Professioni Sanitarie e Socio-Sanitarie;
- nome del professionista, professione e struttura;
- badge e livello certificato;
- data di conseguimento;
- numero di competenze collegate;
- logo istituzionale;
- spazio firma `Il Direttore DAPSS`;
- data di stampa generata al momento dell'export.

## Profilo professionista

La scheda segue questa gerarchia:

```text
Identità e matricola
Cluster C1-C5 + stelle di aderenza
Certificazioni attive + PDF
Competenze certificate, con livello e fonte
Completezza
Competenze trasversali
Competenze specifiche attive
```

Le stelle indicano la coerenza con il cluster e non una valutazione di performance.

## Contratto snapshot

L'app supporta:

```text
DAPSS_SNAPSHOT_V1
DAPSS_SNAPSHOT_V2
DAPSS_SNAPSHOT_V3
```

Lo schema V3 aggiunge al contratto precedente:

```text
badge_competency_map.csv.gz
certified_competencies.csv.gz
brand_assets/ASST_CREMONA_SISTEMA_SOCIO_SANITARIO.png
```

Le tabelle fondamentali restano:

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
cluster_catalog.csv.gz
badge_catalog.csv.gz
badge_assignments.csv.gz
badge_assets/*.png
```

L'app non legge direttamente i file degli IFO. Il catalogo, le mappe, le assegnazioni badge e i livelli certificati provengono esclusivamente dallo snapshot ufficiale.

## Generazione snapshot

Lo snapshot V3 deve essere generato dalla radice del Drive DAPSS tramite:

```text
00_GOVERNANCE/07_Strumenti_Snapshot/genera_snapshot.py
```

Input autoritativi:

```text
00_GOVERNANCE
10_DATI_OPERATIVI
40_BADGE_DAPSS
```

Il vecchio generatore incluso nelle versioni precedenti dell'app è stato disattivato per evitare la produzione accidentale di snapshot V1 incompleti.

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
SNAPSHOT_PATH=/percorso/SNAP-DAPSS-....zip streamlit run app.py
```

La Direzione può anche caricare manualmente lo ZIP dal controllo `Snapshot` nell'header.

## Privacy

- Nessuna API OneDrive/Graph.
- Nessun database esterno.
- I dati sono caricati nella sessione dell'app.
- I report riportano snapshot e data di generazione.
- Non pubblicare `data/snapshot` in repository accessibili a soggetti non autorizzati.

## Versione Streamlit

Richiede Streamlit 1.59 o successivo della serie 1.x.
