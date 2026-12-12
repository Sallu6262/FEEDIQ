"""Fit audience segments from standard feedback available before validation."""

import csv
import json
from dataclasses import asdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from feediq.audit import fingerprint
from feediq.features import Candidate, History
from feediq.splits import STANDARD
from feediq.train import SEED

MIN_HISTORY = 5
ROOT = Path("artifacts/experiments")


def load_histories(contract):
    eligible = Path("data/derived/eligible_interactions.csv")
    taxonomy = Path("filtered_categories.csv")
    audit = json.loads(Path("reports/source_audit.json").read_text())
    if (fingerprint(eligible) != contract["eligible_csv_sha256"] or
            fingerprint(taxonomy) != audit["source_sha256"]["filtered_categories.csv"]):
        raise ValueError("Historical inputs differ from the frozen audit")
    with taxonomy.open(encoding="utf-8-sig", newline="") as stream:
        categories = {int(r["final_video_id"]): int(float(r["first_level_category_id"] or 0))
                      for r in csv.DictReader(stream)}
    users = {}
    with eligible.open(newline="") as stream:
        for r in csv.DictReader(stream):
            if (r["source_log"] not in STANDARD or
                    int(r["time_ms"]) + int(r["play_time_ms"]) >= contract["validation_start_ms"]):
                continue
            uid = int(r["user_id"])
            if uid not in users:
                users[uid] = History()
            users[uid].observe(Candidate(categories[int(r["video_id"])], None),
                               float(r["capped_watch_ratio"]), int(r["is_like"]))
    if sum(h.total.count for h in users.values()) != contract["population_at_training_cutoff"]["total"]["count"]:
        raise ValueError("Cutoff histories do not reconcile with M05")
    return users


def vector(history, categories, population):
    total = history.total
    values = [np.log1p(total.count), total.watch_sum / max(total.count, 1), total.likes / max(total.count, 1)]
    for cat in categories:
        prior = population.categories.get(cat, population.total)
        local = history.categories.get(cat)
        count = local.count if local else 0
        for key in ("watch_sum", "likes"):
            mean = getattr(prior, key) / max(1, prior.count)
            values.append(((getattr(local, key) if local else 0) + 5 * mean) / (count + 5))
    return values


def segment(history, fitted):
    if history.total.count < MIN_HISTORY:
        return None
    row = vector(history, fitted["categories"], fitted["population"])
    return int(fitted["model"].predict(fitted["scaler"].transform([row]))[0])


def run():
    contract = json.loads(Path("reports/feature_contract.json").read_text())
    users = load_histories(contract)
    population = History.from_record(contract["population_at_training_cutoff"])
    categories = contract["schema"]["categories"]
    uids = sorted(u for u, h in users.items() if h.total.count >= MIN_HISTORY)
    matrix = np.array([vector(users[u], categories, population) for u in uids])
    scaler = StandardScaler()
    scaled = scaler.fit_transform(matrix)
    rng = np.random.default_rng(SEED)
    subset = rng.choice(len(uids), min(2000, len(uids)), replace=False)
    results, models = {}, {}
    for k in (2, 3, 4, 5):
        model = KMeans(n_clusters=k, random_state=SEED, n_init=10).fit(scaled)
        repeat = KMeans(n_clusters=k, random_state=SEED + 1, n_init=10).fit(scaled)
        results[k] = dict(sizes=np.bincount(model.labels_).tolist(),
                          silhouette=float(silhouette_score(scaled[subset], model.labels_[subset])),
                          seed_ari=float(adjusted_rand_score(model.labels_, repeat.labels_)))
        models[k] = model
    winner = max(results, key=lambda k: results[k]["silhouette"])
    model = models[winner]
    summaries = []
    for i, center in enumerate(scaler.inverse_transform(model.cluster_centers_)):
        top = np.argsort(center[3::2])[-3:][::-1]
        summaries.append(dict(segment=i, viewers=results[winner]["sizes"][i],
                              geometric_mean_count_plus_one=float(np.exp(center[0])),
                              mean_watch_ratio=float(center[1]), mean_like_rate=float(center[2]),
                              top_smoothed_watch_categories=[categories[j] for j in top]))
    ROOT.mkdir(parents=True, exist_ok=True)
    fitted = dict(categories=categories, population=population, scaler=scaler, model=model,
                  labels=dict(zip(uids, model.labels_.tolist(), strict=True)), histories=users)
    joblib.dump(fitted, ROOT / "segments.joblib", compress=3)
    report = dict(seed=SEED, cutoff_ms=contract["validation_start_ms"], history_minimum=MIN_HISTORY,
                  fitted_viewers=len(uids), insufficient_history=len(users)-len(uids),
                  silhouette_sample=len(subset), candidates=results, selected_k=winner, segments=summaries)
    Path("reports/segments.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
