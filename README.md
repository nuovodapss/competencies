# competencies

App Streamlit per mappatura competenze infermieristiche.

## Dataset (catalogo e master)

Nel repo sono versionati **solo**:

- `data/catalog_competenze.csv` → metadati (Codice/Etichetta)
- `data/anagrafica.csv` → ID/Nome/Cognome/Struttura *(gestito da steward)*
- `data/master_long.csv` → storico valutazioni in formato **long** *(gestito da steward)*

> Nota: se il repo contiene dati personali, usa repo PRIVATO + branch protection + CODEOWNERS.

## Form IFO → submission (senza scrittura su GitHub)

Pagina: `0_Form_Valutazione_IFO`

- precompila i livelli partendo dall'ultima valutazione disponibile (logica LOCF)
- genera un file CSV di **submission** da scaricare
- l'IFO invia la submission ai 2-3 steward

## Steward: merge submission e commit

Da root del progetto:

```bash
python tools/merge_submissions.py --submissions /percorso/cartella_con_csv
```

Aggiorna i file:
- `data/anagrafica.csv`
- `data/master_long.csv`

Poi fai commit/push su GitHub.

## Inizializzazione da un "Dataset Definitivo" wide

Se hai già un Excel wide iniziale:

```bash
python tools/init_from_definitivo.py --excel "/percorso/Dataset Definitivo.xlsx" --data-valutazione 2026-01-07 --compilatore "IMPORT"
```

## Export (opzionale) del wide corrente

```bash
python tools/build_definitivo_wide.py --out exports/Dataset_Definitivo.xlsx
```

## Due app separate

Questa repo contiene **due applicazioni Streamlit**:

- **App Steward (analisi)**: `app.py` (multipage in `pages/`)
- **App IFO (solo form + submission)**: `ifo_app.py` (single-page)

### Avvio in locale

```bash
streamlit run app.py
streamlit run ifo_app.py
```

### Deploy su Streamlit Community Cloud

Crea **due app** puntando allo stesso repository e imposta il *Main file path* rispettivamente a:
- `app.py`
- `ifo_app.py`

Poi, nelle *App settings → Sharing*, imposta la privacy e invita via email i viewer corretti.
