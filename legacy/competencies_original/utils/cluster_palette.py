# utils/cluster_palette.py
"""
Palette Cluster ufficiale DPS Lombardia

Regola fondamentale:
- questa palette viene SEMPRE applicata in ordine.
- Cluster 1 = colore 0
- Cluster 2 = colore 1
- ...
- Se il clustering trova K cluster → si usano SOLO i primi K.

NON mettere condizioni statiche sul numero cluster.
"""

# scala verde Lombardia → dal più scuro al più chiaro
PALETTE_CLUSTER = [
    "#003B20",   # 1 più scuro
    "#0A5A2C",   # 2
    "#0F7A39",   # 3
    "#158B41",   # 4
    "#1DA34E",   # 5
    "#3ABF68",   # 6
    "#68D58C",   # 7
    "#9BEAB3",   # 8 più chiaro
]


def get_cluster_colors(k: int):
    """
    ritorna lista HEX per k cluster (ordinata)
    """
    return PALETTE_CLUSTER[:k]
