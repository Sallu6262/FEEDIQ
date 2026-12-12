"""Create deterministic, non-private training inputs for the hosted Compose check."""

import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path

from feediq.audit import fingerprint
from feediq.features import FeatureSchema, History
from test_bundle import record
from test_sessions import demo_fixture


def prepare(root):
    derived = root / "data/derived"
    reports = root / "reports"
    ranking = root / "artifacts/experiments"
    for directory in (derived, reports, ranking, root / "artifacts/candidates", root / "media"):
        directory.mkdir(parents=True, exist_ok=True)
    demo_fixture(ranking)
    clips = [dict(id=f"clip-{i}", category=1, duration_ms=10000 + i) for i in range(4)]
    (root / "artifacts/demo-catalogue.json").write_text(json.dumps(clips))
    rows = []
    for i in range(120):
        row = record(1000 * i, i, "train" if i < 100 else "validation", i % 2)
        row["duration_seconds"] = 8.0 if i % 2 else 20.0
        rows.append(row)
    compact = derived / "interaction_features.csv"
    with compact.open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    eligible = derived / "eligible_interactions.csv"
    with eligible.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["source_log", "source_row", "time_ms", "play_time_ms"])
        for row in rows:
            writer.writerow([row["source_log"], row["source_row"], row["time_ms"], 500])
    bounds = dict(validation_start_ms=100000, test_start_ms=120000, eligible_csv_sha256=fingerprint(eligible))
    schema = FeatureSchema((1,), 10.0)
    contract = dict(**bounds, feature_csv_sha256=fingerprint(compact), schema=asdict(schema),
                    encoded_columns=schema.columns, population_at_training_cutoff=asdict(History()))
    (reports / "feature_contract.json").write_text(json.dumps(contract))
    (reports / "evaluation_splits.json").write_text(json.dumps(dict(**bounds, partitions={"train": {"rows": 100}})))
    shutil.copyfile("reports/gate_limits.json", reports / "gate_limits.json")


if __name__ == "__main__":
    prepare(Path("artifacts/compose-check"))
