"""Compare approved long-view classifiers on the frozen development sample."""

import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, f1_score, precision_recall_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from feediq.features import FeatureRow, FeatureSchema
from feediq.train import SEED, classification_scores, development_sample


def matrices(samples, contract):
    schema = FeatureSchema(**contract["schema"])
    return {part: np.asarray([schema.encode(FeatureRow.from_record(r)) for r in rows])
            for part, rows in samples.items()}


def f1_threshold(y, scores):
    precision, recall, thresholds = precision_recall_curve(y, scores)
    f1 = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-15)
    return float(thresholds[np.argmax(f1)])


def evaluate(y, scores, threshold):
    bins = []
    for idx in range(10):
        selected = np.minimum((scores * 10).astype(int), 9) == idx
        if selected.any():
            bins.append(dict(lower=idx / 10, rows=int(selected.sum()),
                             predicted=float(scores[selected].mean()), observed=float(y[selected].mean())))
    return {**classification_scores(y, scores), "prevalence": float(y.mean()),
            "f1": float(f1_score(y, scores >= threshold)), "brier": float(brier_score_loss(y, scores)),
            "calibration_bins": bins}


def run():
    samples, contract, _ = development_sample(Path.cwd(), 50000, 10000)
    x = matrices(samples, contract)
    y = {part: np.array([int(r["long_view"]) for r in rows]) for part, rows in samples.items()}
    candidates = {
        "prevalence": DummyClassifier(strategy="prior"),
        "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=SEED)),
        "tree": DecisionTreeClassifier(max_depth=8, min_samples_leaf=50, random_state=SEED),
        "forest": RandomForestClassifier(n_estimators=40, max_depth=10, min_samples_leaf=25,
                                         random_state=SEED, n_jobs=2),
    }
    results = {}
    for name, model in candidates.items():
        start = perf_counter()
        model.fit(x["train"], y["train"])
        seconds = perf_counter() - start
        scores = {p: model.predict_proba(m)[:, 1] for p, m in x.items()}
        threshold = f1_threshold(y["validation"], scores["validation"])
        results[name] = {"fit_seconds": seconds, "threshold": threshold,
                         **{p: evaluate(y[p], v, threshold) for p, v in scores.items()}}
    winner = max(results, key=lambda name: results[name]["validation"]["average_precision"])
    target = Path("artifacts/experiments")
    target.mkdir(parents=True, exist_ok=True)
    joblib.dump(candidates[winner], target / "classifier.joblib")
    report = dict(seed=SEED, feature_sha256=contract["feature_csv_sha256"],
                  rows={p: len(rows) for p, rows in samples.items()}, results=results,
                  selection="Highest validation average precision (step-wise PR area).", winner=winner)
    Path("reports/classification.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(winner, {n: round(r["validation"]["average_precision"], 6) for n, r in results.items()})


if __name__ == "__main__":
    run()
