"""Compare hybrid recipes on M13 groups and order upcoming catalogue items."""

import json
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from feediq.features import FeatureSchema, History, features
from feediq.ranking import CategoryRanker, K, exposure_groups, metadata, metrics
from feediq.segments import ROOT


def upcoming(items, scores, current, seen, category_counts, rng):
    """Keep current playback in place; reset the seen cycle only after exhaustion."""
    available = [item for item in items if item != current]
    pending = [item for item in available if item not in seen]
    reset = bool(available and not pending)
    ordered = sorted(available if reset else pending, key=scores.__getitem__, reverse=True)
    # One exploration slot per queue at most. Preserve the top recommendation.
    if len(ordered) >= 3 and rng.random() < 0.1:
        least = min(ordered[1:], key=lambda i: (category_counts.get(items[i], 0), -scores[i]))
        ordered.remove(least)
        ordered.insert(1, least)
    return ordered, reset


def hybrid(ratio, probability, affinity, weights):
    return weights[0] * ratio + weights[1] * probability + weights[2] * affinity


def watch_ndcg(groups, scores):
    values = []
    for u, rows in groups.items():
        gains = np.array([float(r["capped_watch_ratio"]) for r in rows])
        discount = 1 / np.log2(np.arange(2, 2 + min(K, len(rows))))
        ideal = np.sort(gains)[::-1][:K] @ discount
        if ideal > 0:
            top = np.argsort(-scores[u], kind="stable")[:K]
            values.append(float(gains[top] @ discount / ideal))
    return float(np.mean(values)) if values else None


def compare(groups, all_scores, keep):
    subset, selected = {}, defaultdict(dict)
    for uid, rows in groups.items():
        mask = [i for i, r in enumerate(rows) if keep(uid, r)]
        if len(mask) < 5:
            continue
        subset[uid] = [rows[i] for i in mask]
        for name, scores in all_scores.items():
            selected[name][uid] = scores[uid][mask]
    return {n: {**metrics(subset, selected[n]), "watch_ndcg": watch_ndcg(subset, selected[n])}
            for n in all_scores}


def run():
    contract = json.loads(Path("reports/feature_contract.json").read_text())
    fitted = joblib.load(ROOT / "segments.joblib")
    groups = exposure_groups(contract)
    schema = FeatureSchema(**contract["schema"])
    ranker = CategoryRanker(fitted, json.loads(Path("reports/ranking.json").read_text())["duration_means"])
    classifier = joblib.load(ROOT / "classifier.joblib")
    regressor = joblib.load(ROOT / "regressor.joblib")
    results = defaultdict(dict)
    recipes = {"content_hybrid": ("content", (0.6, 0.25, 0.15)),
               "neighbour_hybrid": ("neighbours", (0.6, 0.25, 0.15)),
               "cluster_hybrid": ("cluster_neighbours", (0.6, 0.25, 0.15)),
               "strong_content": ("content", (0.4, 0.2, 0.4))}
    vectors = []
    for uid, rows in groups.items():
        history = fitted["histories"].get(uid, History())
        candidates = [metadata(r) for r in rows]
        for name, scores in ranker.scores(uid, candidates).items():
            results[name][uid] = scores
        vectors.extend(schema.encode(features(c, history, fitted["population"], schema)) for c in candidates)
    ratios = regressor.predict(vectors).clip(0, 1)
    probabilities = classifier.predict_proba(vectors)[:, 1]
    start = 0
    for uid, rows in groups.items():
        end = start + len(rows)
        for name, (source, weights) in recipes.items():
            results[name][uid] = hybrid(ratios[start:end], probabilities[start:end], results[source][uid], weights)
        start = end
    all_users = compare(groups, results, lambda u, r: True)
    winner = max(all_users, key=lambda n: all_users[n]["watch_ndcg"])
    report = dict(selection="Maximum mean graded NDCG@3 using capped watch ratio as gain.",
                  recipes=recipes, winner=winner, all_users=all_users,
                  cold=compare(groups, results, lambda u, r: u not in fitted["histories"]),
                  short=compare(groups, results, lambda u, r: not int(r["duration_missing"]) and
                                float(r["duration_seconds"]) < 10),
                  exploration_probability=0.1, exploration_slot=2)
    Path("reports/hybrid.json").write_text(json.dumps(report, indent=2) + "\n")
    print(winner, all_users[winner])


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
