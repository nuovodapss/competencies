"""utils/dimension_mapping.py

Nuova logica (Dataset Guida + Dataset Definitivo):

- Il Dataset Definitivo contiene le competenze come *colonne a Codice* (es. COL1, PLA7, ...).
- Il Dataset Guida contiene almeno: Codice, Etichetta.
- Le 8 dimensioni DPS sono derivate dalla *radice* del Codice (prefisso alfabetico):
    COL, ETI, EBP, LEAD, EDU, PLA, SIC, SVI
  e ONE (OneHealth) viene esclusa dal calcolo DPS.

Questo file espone:
- DIMENSIONS_ORDER: ordine ufficiale delle 8 dimensioni
- ROOT_TO_DIM: mapping radice -> dimensione (o None per esclusioni)
- competence_root / code_to_dimension: helper per mappare un Codice.
"""

from __future__ import annotations

import re
from typing import Optional


DIMENSIONS_ORDER = [
    "Collaborazione e comunicazione",
    "Etica, Equità e Advocacy",
    "Evidence Based Practice (EBP)",
    "Leadership e cultura assistenziale",
    "Educazione",
    "Presa in carico e pianificazione dell'assistenza",
    "Sicurezza e qualità delle cure",
    "Sviluppo professionale",
]


# Radice (prefisso alfabetico) -> dimensione DPS.
# NOTE: ONE (OneHealth) esclusa (None) come da impostazione storica del progetto.
ROOT_TO_DIM = {
    "COL": "Collaborazione e comunicazione",
    "ETI": "Etica, Equità e Advocacy",
    "EBP": "Evidence Based Practice (EBP)",
    "LEAD": "Leadership e cultura assistenziale",
    "EDU": "Educazione",
    # Presa in carico / pianificazione (nel dataset attuale: PLA*, e ONE* viene esclusa)
    "PLA": "Presa in carico e pianificazione dell'assistenza",
    "ONE": None,
    "SIC": "Sicurezza e qualità delle cure",
    "SVI": "Sviluppo professionale",
}


_ROOT_RE = re.compile(r"^([A-Za-z]+)")


def competence_root(code: object) -> str:
    """Estrae la radice alfabetica (es. 'COL' da 'COL12')."""
    s = str(code).strip()
    m = _ROOT_RE.match(s)
    return (m.group(1).upper() if m else "")


def code_to_dimension(code: object) -> Optional[str]:
    """Ritorna la dimensione DPS associata al Codice (o None se esclusa / sconosciuta)."""
    return ROOT_TO_DIM.get(competence_root(code), None)
