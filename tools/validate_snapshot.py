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
    parser = argparse.ArgumentParser(description="Valida uno snapshot DAPSS supportato dall'app.")
    parser.add_argument("snapshot")
    args = parser.parse_args()
    snapshot = load_snapshot_path(Path(args.snapshot))
    schema = str(snapshot.manifest.get("schema_version", ""))
    print(f"Snapshot: {snapshot.snapshot_id}")
    print(f"Schema: {schema}")
    print(f"Stato: {snapshot.status}")
    print(f"Professioni: {', '.join(snapshot.professions)}")
    print(f"Professionisti: {len(snapshot.professionals)}")
    print(f"Strutture: {snapshot.professionals['structure'].nunique()}")
    print(f"Competenze catalogo: {len(snapshot.catalog)}")
    print(f"Similarità: {len(snapshot.similarity)} righe")
    print(f"Cluster: {snapshot.cluster_assignments['cluster_id'].nunique() if not snapshot.cluster_assignments.empty else 0}")
    print(f"Certificazioni attive: {len(snapshot.badge_assignments)}")
    print(f"Mappature Badge-Competenza: {len(snapshot.badge_competency_map)}")
    print(f"Competenze certificate assegnate: {len(snapshot.certified_competencies)}")
    print(f"Asset badge: {len(snapshot.badge_assets)}")
    print(f"Asset istituzionali: {len(snapshot.brand_assets)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
