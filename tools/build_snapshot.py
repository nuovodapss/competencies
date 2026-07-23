#!/usr/bin/env python3
"""Compatibilità: la generazione snapshot è governata dal Drive DAPSS."""
from __future__ import annotations

import sys

MESSAGE = """La generazione degli snapshot non avviene più dal codice Streamlit.

Usare dalla radice del Drive DAPSS:
  00_GOVERNANCE/07_Strumenti_Snapshot/genera_snapshot.py

Input autoritativi:
  00_GOVERNANCE
  10_DATI_OPERATIVI
  40_BADGE_DAPSS

Questo blocco evita la creazione accidentale di uno snapshot legacy privo delle
regole Certificazioni e delle competenze riservate ai badge.
"""

if __name__ == "__main__":
    print(MESSAGE, file=sys.stderr)
    raise SystemExit(2)
