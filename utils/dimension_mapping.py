"""
DIMENSION MAPPING UFFICIALE DPS
ATTENZIONE:
- indice 0 = PRIMA competenza (colonna 5 excel)
- OneHealth esclusa (None)
- ordine dimensioni è quello stabilito da Mattia DPS
"""

# chiave = indice colonna competenza (a partire da 0 = col 5 excel)
# valore = nome dimensione teorica DPS

DIM_MAP = {}

# 1) Collaborazione e comunicazione (5 competenze → index 0..4)
for i in range(0,5):
    DIM_MAP[i] = "Collaborazione e comunicazione"

# 2) Etica, Equità e Advocacy (4 competenze → index 5..8)
for i in range(5,9):
    DIM_MAP[i] = "Etica, Equità e Advocacy"

# 3) Evidence Based Practice (3 competenze → index 9..11)
for i in range(9,12):
    DIM_MAP[i] = "Evidence Based Practice (EBP)"

# 4) Leadership e cultura assistenziale (6 competenze → index 12..17)
for i in range(12,18):
    DIM_MAP[i] = "Leadership e cultura assistenziale"

# 5) Educazione (2 competenze → index 18..19)
for i in range(18,20):
    DIM_MAP[i] = "Educazione"

# 6) OneHealth scartata
DIM_MAP[20] = None

# 7) Presa in carico e pianificazione dell'assistenza (13 competenze → index 21..33)
for i in range(21,34):
    DIM_MAP[i] = "Presa in carico e pianificazione dell'assistenza"

# 8) Sicurezza e qualità delle cure (4 competenze → index 34..37)
for i in range(34,38):
    DIM_MAP[i] = "Sicurezza e qualità delle cure"

# 9) Sviluppo professionale (4 competenze → index 38..41)
for i in range(38,42):
    DIM_MAP[i] = "Sviluppo professionale"
