"""Evaluate the approved capped-watch-ratio regressors on the M06 sample."""

import json
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

from feediq.classification import matrices
from feediq.train import SEED, development_sample, regression_scores


def evaluate(y, raw):
    predicted = raw.clip(0, 1)
    return {**regression_scores(y, predicted), "r2": float(r2_score(y, predicted)),
            "raw_range": [float(raw.min()), float(raw.max())],
            "served_range": [float(predicted.min()), float(predicted.max())]}


def group_errors(y, predictions, groups):
    groups = np.asarray(groups)
    return {str(group): {"rows": int(np.sum(groups == group)),
                         **regression_scores(y[groups == group], predictions[groups == group])}
            for group in np.unique(groups)}


def run():
    samples, contract, _ = development_sample(Path.cwd(), 50000, 10000)
    x = matrices(samples, contract)
    y = {p: np.array([float(r["capped_watch_ratio"]) for r in rows]) for p, rows in samples.items()}
    cats = {p: np.array([int(r["category"]) for r in rows]) for p, rows in samples.items()}
    mean = y["train"].mean()
    means = {k: y["train"][cats["train"] == k].mean() for k in np.unique(cats["train"])}
    candidates = {
        "mean": None, "category_mean": None,
        "linear": make_pipeline(StandardScaler(), LinearRegression()),
        "tree": DecisionTreeRegressor(max_depth=8, min_samples_leaf=50, random_state=SEED),
        "forest": RandomForestRegressor(n_estimators=40, max_depth=10, min_samples_leaf=25,
                                        random_state=SEED, n_jobs=2),
    }
    durations = ["missing" if int(r["duration_missing"]) else
                 "under_10s" if float(r["duration_seconds"]) < 10 else
                 "10_to_60s" if float(r["duration_seconds"]) < 60 else "60s_plus"
                 for r in samples["validation"]]
    results = {}
    for name, model in candidates.items():
        start = perf_counter()
        if model is not None:
            model.fit(x["train"], y["train"])
        seconds = perf_counter() - start
        if name == "mean":
            raw = {p: np.full(len(rows), mean) for p, rows in samples.items()}
        elif name == "category_mean":
            raw = {p: np.array([means.get(k, mean) for k in keys]) for p, keys in cats.items()}
        else:
            raw = {p: model.predict(matrix) for p, matrix in x.items()}
        predicted = raw["validation"].clip(0, 1)
        results[name] = {"model_fit_seconds": seconds,
                         **{p: evaluate(y[p], r) for p, r in raw.items()},
                         "validation_by_duration": group_errors(y["validation"], predicted, durations),
                         "validation_by_category": group_errors(y["validation"], predicted, cats["validation"])}
    winner = min(results, key=lambda n: results[n]["validation"]["mae"])
    target = Path("artifacts/experiments")
    target.mkdir(parents=True, exist_ok=True)
    artifact = candidates[winner] if candidates[winner] is not None else dict(mean=mean, categories=means)
    joblib.dump(artifact, target / "regressor.joblib")
    report = dict(seed=SEED, feature_sha256=contract["feature_csv_sha256"],
                  rows={p: len(rows) for p, rows in samples.items()}, results=results,
                  selection="Lowest validation MAE after clipping to [0, 1].", winner=winner)
    Path("reports/regression.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(winner, {n: round(r["validation"]["mae"], 6) for n, r in results.items()})


if __name__ == "__main__":
    run()
