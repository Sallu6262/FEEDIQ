"""Release checks for feature integrity, population shift and supervised validation."""

import json
import math
from collections import Counter
from pathlib import Path

import joblib

from feediq.bundle import ModelBundle, save_bundle, verify
from feediq.features import Candidate, FeatureRow, History, features
from feediq.train import SEED, classification_scores, development_sample, regression_scores


def validate(rows):
    if not rows:
        raise ValueError("Empty evaluation partition")
    for r in rows:
        row = FeatureRow.from_record(r)
        if (not all(math.isfinite(v) for v in row) or row.category < 0 or
                row.duration_seconds < 0 or row.duration_missing not in (0, 1) or
                row.population_history_available not in (0, 1) or
                not 0 <= row.category_count <= row.user_count or
                not all(0 <= v <= 1 for v in (row.user_watch_ratio, row.category_watch_ratio,
                                               row.category_like_rate, float(r["capped_watch_ratio"]))) or
                int(r["long_view"]) not in (0, 1)):
            raise ValueError("Invalid feature or label")
    if len({int(r["long_view"]) for r in rows}) != 2:
        raise ValueError("Both classes are required for the release comparison")


def distribution(rows, field):
    counts = Counter(r[field] for r in rows)
    return {str(k): v / len(rows) for k, v in counts.items()}


def drift(reference, current):
    # Total variation on discrete categories and missingness; a bounded effect size.
    return max(0.5 * sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a.keys() | b.keys())
               for field in ("category", "duration_missing")
               for a, b in [(distribution(reference, field), distribution(current, field))])


def evaluate(model, samples, limits):
    try:
        for rows in samples.values():
            validate(rows)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return {"status": "block", "reasons": ["schema: " + str(exc)]}
    rows = samples["validation"]
    shift = drift(samples["train"], rows)
    predictions = model.predict(FeatureRow.from_record(r) for r in rows)
    actual = [int(r["long_view"]) for r in rows]
    probabilities = [p["long_view_probability"] for p in predictions]
    ratios = [p["capped_watch_ratio"] for p in predictions]
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in probabilities + ratios):
        return {"status": "block", "reasons": ["invalid model output"]}
    ap = classification_scores(actual, probabilities)["average_precision"]
    mae = regression_scores([float(r["capped_watch_ratio"]) for r in rows], ratios)["mae"]
    return verdict(ap, mae, shift, limits)


def verdict(ap, mae, shift, limits):
    if not all(math.isfinite(v) and 0 <= v <= 1 for v in (ap, mae, shift)):
        return {"status": "block", "reasons": ["invalid evaluation evidence"]}
    reasons = []
    if shift > limits["drift_block"]:
        reasons.append("population shift")
    if ap < limits["ap_floor"] or mae > limits["mae_ceiling"]:
        reasons.append("validation performance")
    warn = shift > limits["drift_warn"]
    return dict(status="block" if reasons else "warn" if warn else "pass",
                reasons=reasons or (["population shift"] if warn else []),
                max_total_variation=shift, average_precision=ap, mae=mae)


def run():
    samples, contract, _ = development_sample(Path.cwd(), 50000, 10000)
    def read(name):
        return json.loads(Path("reports", name + ".json").read_text())
    classification, regression = read("classification"), read("regression")
    limits_path = Path("reports/gate_limits.json")
    limits = json.loads(limits_path.read_text())
    model_dir = Path("artifacts/experiments")
    models = tuple(joblib.load(model_dir / f"{name}.joblib") for name in ("classifier", "regressor"))
    model = ModelBundle(contract, models)
    result = evaluate(model, samples, limits)
    if result["status"] == "block":
        raise ValueError(json.dumps(result))
    cases = [features(c, History(), model.population, model.schema) for c in
             (Candidate(model.schema.categories[0], 15000), Candidate(None, None))]
    metadata = {**contract, "purpose": "development release candidate", "seed": SEED,
                "selected_models": [classification["winner"], regression["winner"]],
                "validation_metrics": {"average_precision": result["average_precision"], "mae": result["mae"]},
                "gates": result, "gate_limits": limits,
                "reload_cases": [dict(features=r._asdict(), expected=p)
                                 for r, p in zip(cases, model.predict(cases), strict=True)]}
    directory = save_bundle(Path("artifacts/candidates"), models, metadata)
    verify(directory)
    report = dict(bundle_id=directory.name, **result, limits=limits)
    Path("reports/release_candidate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-report", type=Path)
    args = parser.parse_args()
    if args.check_report:
        report = json.loads(args.check_report.read_text())
        limits = json.loads(Path("reports/gate_limits.json").read_text())
        result = verdict(report["average_precision"], report["mae"], report["max_total_variation"], limits)
        print(json.dumps(result))
        raise SystemExit(int(result["status"] == "block" or result["status"] != report["status"]))
    run()
