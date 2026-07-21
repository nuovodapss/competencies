#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from utils.snapshot import load_snapshot_path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot")
    args = parser.parse_args()
    snapshot = load_snapshot_path(Path(args.snapshot))
    print(f"Snapshot: {snapshot.snapshot_id}")
    print(f"Stato: {snapshot.status}")
    print(f"Professioni: {', '.join(snapshot.professions)}")
    print(f"Professionisti: {len(snapshot.professionals)}")
    print(f"Strutture: {snapshot.professionals['structure'].nunique()}")
    print(f"Competenze: {len(snapshot.catalog)}")
    print(f"Similarità: {len(snapshot.similarity)} righe")
    print(f"Cluster: {snapshot.cluster_assignments['cluster_id'].nunique() if not snapshot.cluster_assignments.empty else 0}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
