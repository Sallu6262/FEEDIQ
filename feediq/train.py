"""Train the bounded M06 development bundle using only standard train and validation."""

import argparse
import csv
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from itertools import groupby
from pathlib import Path
from statistics import mean

from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import average_precision_score, mean_absolute_error, roc_auc_score, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from feediq.audit import fingerprint
from feediq.bundle import ModelBundle, save_bundle
from feediq.features import Candidate, FeatureRow, FeatureSchema, History, features
from feediq.splits import STANDARD, Boundaries


SEED = 351


def delayed_training_labels(eligible, cutoff):
    """M05 delays histories. M06 also excludes training targets unfinished at cutoff."""
    delayed = set()
    with eligible.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["source_log"] in STANDARD:
                start = int(row["time_ms"])
                if start < cutoff <= start + int(row["play_time_ms"]):
                    delayed.add((row["source_log"], row["source_row"]))
    return delayed


def sample_records(records, bounds, train_total, delayed, train_limit, validation_limit):
    if min(train_limit, validation_limit) < 1:
        raise ValueError("Sample sizes must be positive")
    samples = {"train": [], "validation": []}
    seen_train = 0
    for timestamp, group in groupby(records, key=lambda r: int(r["time_ms"])):
        if timestamp >= bounds.test_start_ms:
            break
        standard = [r for r in group if r["source_log"] in STANDARD]
        if not standard:
            continue
        part = bounds.partition(standard[0]["source_log"], timestamp)
        if any(r["partition"] != part for r in standard):
            raise ValueError("Feature partition disagrees with frozen time boundaries")
        if part == "train":
            seen_train += len(standard)
            if seen_train <= train_total - train_limit:
                continue
            standard = [r for r in standard if (r["source_log"], r["source_row"]) not in delayed]
        samples[part].extend(standard)
        if part == "validation" and len(samples[part]) >= validation_limit:
            break
    if seen_train != train_total or not all(samples.values()):
        raise ValueError("Training count or validation sample differs from the frozen split")
    return samples


def classification_scores(labels, probability):
    return {"average_precision": float(average_precision_score(labels, probability)),
            "roc_auc": float(roc_auc_score(labels, probability)) if len(set(labels)) == 2 else None}


def regression_scores(actual, predicted):
    return {"mae": float(mean_absolute_error(actual, predicted)),
            "rmse": float(root_mean_squared_error(actual, predicted))}


def fit(samples, contract):
    schema = FeatureSchema(**contract["schema"])
    train, validation = samples["train"], samples["validation"]
    train_rows = [FeatureRow.from_record(r) for r in train]
    validation_rows = [FeatureRow.from_record(r) for r in validation]
    matrix = [schema.encode(row) for row in train_rows]
    labels = [int(r["long_view"]) for r in train]
    ratios = [float(r["capped_watch_ratio"]) for r in train]
    classifier = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=SEED))
    regressor = make_pipeline(StandardScaler(), LinearRegression())
    classifier.fit(matrix, labels)
    regressor.fit(matrix, ratios)
    models = (classifier, regressor)
    bundle = ModelBundle(contract, models)
    scores = bundle.predict(validation_rows)
    by_category = defaultdict(list)
    for row, ratio in zip(train_rows, ratios, strict=True):
        by_category[row.category].append(ratio)
    category_means = {k: mean(v) for k, v in by_category.items()}
    prevalence, global_mean = mean(labels), mean(ratios)
    actual_class = [int(r["long_view"]) for r in validation]
    actual_ratio = [float(r["capped_watch_ratio"]) for r in validation]
    metrics = {
        "training_prevalence_reference": classification_scores(actual_class, [prevalence] * len(validation)),
        "logistic_regression": classification_scores(actual_class, [s["long_view_probability"] for s in scores]),
        "training_mean_reference": regression_scores(actual_ratio, [global_mean] * len(validation)),
        "training_category_mean_reference": regression_scores(actual_ratio, [
            category_means.get(row.category, global_mean) for row in validation_rows]),
        "linear_regression": regression_scores(actual_ratio, [s["capped_watch_ratio"] for s in scores]),
    }
    cold = History()
    cases = [features(candidate, cold, bundle.population, schema) for candidate in
             (Candidate(next(iter(schema.categories), None), 15000), Candidate(None, None))]
    details = {"reference_values": {"prevalence": prevalence, "global_mean_ratio": global_mean,
                                    "category_mean_ratio": category_means},
               "validation_metrics": metrics,
               "reload_cases": [dict(features=row._asdict(), expected=score)
                                for row, score in zip(cases, bundle.predict(cases), strict=True)]}
    return models, details


def development_sample(root, train_limit, validation_limit):
    def report(name):
        return json.loads((root / "reports" / name).read_text(encoding="utf-8"))

    contract, splits = report("feature_contract.json"), report("evaluation_splits.json")
    eligible = root / "data/derived/eligible_interactions.csv"
    features_csv = eligible.with_name("interaction_features.csv")
    if (fingerprint(features_csv) != contract["feature_csv_sha256"]
            or fingerprint(eligible) != contract["eligible_csv_sha256"]
            or any(contract[k] != splits[k] for k in ("eligible_csv_sha256", "validation_start_ms", "test_start_ms"))):
        raise ValueError("Development inputs disagree with the frozen M04/M05 fingerprints or boundaries")
    bounds = Boundaries(contract["validation_start_ms"], contract["test_start_ms"])
    delayed = delayed_training_labels(eligible, bounds.validation_start_ms)
    with features_csv.open(encoding="utf-8", newline="") as stream:
        samples = sample_records(csv.DictReader(stream), bounds, splits["partitions"]["train"]["rows"],
                                 delayed, train_limit, validation_limit)
    return samples, contract, delayed


def train_bundle(root, output, train_limit, validation_limit):
    samples, contract, delayed = development_sample(root, train_limit, validation_limit)
    models, details = fit(samples, contract)
    sources = {}
    for name in ("features.py", "bundle.py", "train.py", "splits.py", "replay.py", "audit.py", "clean.py"):
        source = (root / "feediq" / name).read_text(encoding="utf-8")
        sources[name] = hashlib.sha256(source.encode()).hexdigest()
    metadata = {
        **contract, **details, "purpose": "M06 development", "seed": SEED,
        "git_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
        "source_sha256": sources, "dependency_lock_sha256": hashlib.sha256(
            (root / "uv.lock").read_text(encoding="utf-8").encode()).hexdigest(),
        "requested_limits": {"train": train_limit, "validation": validation_limit},
        "training_labels_unavailable_at_cutoff": len(delayed),
        "sample": {part: {"rows": len(rows), "first_ms": int(rows[0]["time_ms"]),
                          "last_ms": int(rows[-1]["time_ms"])} for part, rows in samples.items()},
    }
    return save_bundle(output, models, metadata)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-limit", type=int, default=50000)
    parser.add_argument("--validation-limit", type=int, default=10000)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/models"))
    args = parser.parse_args()
    target = train_bundle(Path.cwd(), args.output_dir, args.train_limit, args.validation_limit)
    subprocess.run([sys.executable, "-m", "feediq.bundle", str(target)], check=True)
    print(target)


if __name__ == "__main__":
    main()
