# Changelog

## 1.7.0.2 — Production repository repair
- Repository runtime ricostruito come pacchetto coerente.
- Inclusa l'intera cartella `utils/` (`__init__.py`, `charts.py`, `snapshot.py`, `ui.py`, `reports.py`).
- Inclusi `requirements.txt`, `.streamlit/` e asset runtime.
- Nuova invalidazione cache snapshot.
- Rimossi dal pacchetto production file legacy, tool di sviluppo e snapshot locali.

# Changelog

## 1.7.0.1 — Snapshot cache compatibility hotfix
- Invalidazione esplicita della cache dello snapshot caricato dopo l'estensione del modello `SnapshotData`.
- Evita il riuso di oggetti snapshot serializzati da versioni precedenti dell'app.
- Accesso retrocompatibile alle nuove tabelle/asset dei Badge di Profilo Clinico.

# Changelog

## 1.7.0 — Badge di Profilo Clinico
- Lettura delle tabelle `clinical_profile_badge_catalog`, `clinical_profile_badges` e `clinical_profile_badge_history`.
- Caricamento delle immagini da `clinical_profile_badge_assets/`.
- Card dedicata al Badge di Profilo Clinico nella scheda professionista.
- Certificazioni/micro-credenziali mantenute separate.
- Storico dei profili clinici pregressi (`PREGRESSO_VALIDO` / `STORICO`).
- PDF professionista aggiornato con il Badge di Profilo Clinico corrente.
- Compatibilità con snapshot precedenti senza le nuove tabelle.
- Upload manuale dello snapshot invariato.

# Changelog

## 1.6.2.2 — Snapshot manuale + portfolio
- Lo snapshot non viene più letto dal repository o da un percorso locale di default.
- All’avvio è richiesto il caricamento manuale del pacchetto ZIP ufficiale.
- Il caricamento vale per la sessione corrente e può essere sostituito dal menu Snapshot.
- Supporto a `competency_portfolio_values.csv.gz` con fallback ai vecchi snapshot.
- Livelli personali e applicabilità corrente restano separati.

# Changelog

## 1.6.2 — Portfolio competenze
- Supporto opzionale a `competency_portfolio_values.csv.gz`.
- La scheda professionista visualizza i livelli del portfolio personale.
- L'applicabilità continua a dipendere dalla struttura corrente.
- I punteggi e la completezza restano basati sul perimetro attivo.
- Nuova sezione per competenze specifiche già valutate fuori dal perimetro corrente.
- PDF professionista allineato alla stessa logica.

# Changelog

## 1.6.1

- certificato A4 alleggerito e ricentrato;
- cornice istituzionale verde per tutte le certificazioni;
- etichette pubbliche Gold, Silver e Bronze;
- logo ASST ridotto;
- rimossi testo IFO e registro certificazioni;
- pagina Certificazioni ottimizzata: un solo dettaglio alla volta e ZIP generato su richiesta.

## 1.6.0 - 23 luglio 2026

- Nuova vista **Certificazioni** prima della vista Cluster.
- Supporto allo schema `DAPSS_SNAPSHOT_V3` mantenendo compatibilità V1 e V2.
- Introduzione della mappa governata Badge-Competenza.
- Le competenze collegate a badge attivi sono attribuite esclusivamente dalla certificazione e sono escluse dalla valutazione IFO.
- Conversione automatica: Bronzo=C, Argento=A, Oro=E; badge senza livelli=E.
- Competenze certificate visualizzate nella pagina personale e nei pannelli di competenza.
- Card e medaglioni con bordo e testo oro, argento o bronzo.
- Nuova esportazione PDF A4 orizzontale per ogni certificazione.
- Export massivo ZIP dei certificati filtrati.
- Logo istituzionale ASST Cremona incluso nello snapshot e nei certificati.
- Snapshot locale pronto aggiornato a `SNAP-DAPSS-2026-07-23-R05`.
- Cluster mantenuti neutrali come C1-C5.

## 1.3.1

- Corretto il crash `IndexError` nella vista **Rosa reparto**.
- Normalizzati i codici professione tra tutte le tabelle dello snapshot (`inf` → `INF`).
- Aggiunto un fallback sicuro che ricostruisce le statistiche essenziali del reparto se la riga derivata è assente.
- Rafforzata la validazione incrociata delle chiavi professione.

## 1.3.0 - 21 luglio 2026

- Attivato il primo badge reale del sistema.
- Assegnato il badge **Medical Tattoo** a Silvia Masseroli, matricola 8463.
- Le player card mostrano una miniatura del badge quando presente.
- La scheda professionista mostra il medaglione grafico e la relativa etichetta.
- Aggiunto un catalogo badge estendibile in `assets/badges/catalog.json`.
- Lo snapshot R3 include i campi `badge_ids` e `badge_labels` nella tabella `professionals`.
- I PDF riportano il nome delle credential attive.

## 1.2.0 - 21 luglio 2026

- Corretto il rendering delle card HTML in Panoramica, Rosa reparto e Professionista.
- I componenti HTML vengono ora renderizzati con `st.html` e markup compatto, evitando la visualizzazione del codice sorgente nella pagina.
- Nuovo indice di affinità `SIM_SHARED_DIMENSION_RBF_V2`.
- Sostituita la similarità coseno, che saturava vicino al 100%, con una distanza standardizzata e kernel gaussiano.
- L'indice è mostrato in scala `/100` e non come probabilità.
- Rigenerato lo snapshot ufficiale come `DAPSS-INF-2026-07-01-R2`.
- Aggiornati report PDF, testi metodologici e test automatici.

## 1.1.0 - 21 luglio 2026

- Eliminato il punteggio generale unico dalle viste dell'app.
- Panoramica ridisegnata con mediana `/100` per ogni dimensione di competenza.
- Rimosso l'istogramma della distribuzione del totale.
- Rosa reparto senza totale mediano e percentile di reparto.
- Nuove player card con matricola, nome, cognome, cluster, badge futuri e otto punteggi trasversali `/100`.
- Matrice reparto aggiornata con le otto dimensioni trasversali.
- Profilo professionista ridisegnato in stile Football Manager.
- Cluster rappresentato come ruolo con cinque stelle di aderenza.
- Spazio predisposto per badge e credential.
- Ogni famiglia mostra il proprio punteggio `/100` e tutte le competenze con mini-badge Benner.
- Rimossi totale e percentile anche dalle viste Similarità e Cluster.
- Report PDF nativi riallineati alla nuova semantica dimensionale.
- Nessuna modifica allo schema snapshot V1: retrocompatibilità mantenuta.

## 1.0.0-alpha.1 - 21 luglio 2026

- Nuova UX a schede orizzontali senza cartella `pages`.
- Panoramica Direzione come landing page.
- Rosa reparto con card e matrice selezionabile.
- Scheda professionista con attribute grid per competenza.
- Similarità e clustering precomputati nello snapshot.
- Report PDF nativi per tutte le cinque viste.
- Catalogo e applicabilità letti dallo snapshot e dalla mappa per `Dimensione`.
- Architettura predisposta per più professioni.

## 1.4.0
- Governance riallineata sui nomi esatti delle strutture nello snapshot.
- IFeC e COT mappati come strutture distinte.
- Terapia Intensiva POC/POOP, Pronto Soccorso POC/POOP, Cardiologia POC/POOP, Pediatria POC/POOP e SPDC POOP riallineati.
- Emodinamica separata da Cardiologia usando le matricole del reparto 0173.
- Applicabilità per Dimensione aggiornata; le celle NA delle dimensioni attivate sono rese valutabili.
- Medicina dello Sport e ambulatori generalisti lasciati senza specifiche.

## 1.5.0 — 2026-07-23

- Supporto nativo agli snapshot `DAPSS_SNAPSHOT_V2` mantenendo la compatibilità V1.
- Lettura dinamica di `badge_catalog`, `badge_assignments` e `badge_assets` dallo snapshot.
- Badge con livelli, data di assegnazione e immagine specifica per livello.
- Badge inclusi nel profilo e nel PDF professionale.
- Snapshot locale aggiornato a `SNAP-DAPSS-2026-07-23-R04`.
- Cluster mantenuti con identificazione neutrale `C1–C5`.
