"""Rank observed validation candidates using cutoff-safe viewer and neighbour profiles."""

import csv
import json
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.preprocessing import normalize
from threadpoolctl import threadpool_limits

from feediq.audit import fingerprint
from feediq.features import Candidate, History
from feediq.segments import MIN_HISTORY, ROOT, segment

K = 3
ONBOARDING_IMPRESSIONS = 5


def duration_band(seconds):
    return "missing" if seconds is None else "short" if seconds < 10 else "medium" if seconds < 60 else "long"


def exposure_groups(contract):
    source = Path("data/derived/interaction_features.csv")
    if fingerprint(source) != contract["feature_csv_sha256"]:
        raise ValueError("Changed feature table")
    groups = defaultdict(dict)
    with source.open(newline="") as stream:
        for r in csv.DictReader(stream):
            if int(r["time_ms"]) >= contract["test_start_ms"]:
                break
            if r["partition"] == "validation":
                # First observed outcome per distinct video; chronological order breaks ties.
                groups[int(r["user_id"])].setdefault(int(r["video_id"]), r)
    return {u: list(rows.values()) for u, rows in groups.items() if len(rows) >= 5}


def metadata(row):
    return Candidate(int(row["category"]), None if int(row["duration_missing"]) else
                     1000 * float(row["duration_seconds"]))


def affinity(totals, prior):
    if totals is None:
        return prior
    return (totals.watch_sum + 5 * prior) / (totals.count + 5)


class CategoryRanker:
    def __init__(self, fitted, duration_means):
        self.fitted = fitted
        self.duration_means = duration_means
        self.categories = fitted["categories"]
        self.columns = {c: i for i, c in enumerate(self.categories)}
        self.users = sorted(fitted["labels"])
        self.indices = {u: i for i, u in enumerate(self.users)}
        self.labels = np.array([fitted["labels"][u] for u in self.users])
        population = fitted["population"]
        self.mean = population.total.watch_sum / population.total.count
        self.priors = np.array([affinity(population.categories.get(c), self.mean) for c in self.categories])
        self.ratings = np.array([self.preferences(fitted["histories"][u]) for u in self.users])
        self.similarity_vectors = normalize(self.ratings - self.priors)

    def preferences(self, history):
        return np.array([affinity(history.categories.get(c), p) for c, p in zip(self.categories, self.priors)])

    def neighbours(self, user, restricted, history=None):
        index = self.indices.get(user)
        if history is None:
            if index is None:
                return None
            query = self.similarity_vectors[index]
            label = self.labels[index]
        else:
            if history.total.count < MIN_HISTORY:
                return None
            query = normalize([self.preferences(history) - self.priors])[0]
            label = segment(history, self.fitted)
        similarity = self.similarity_vectors @ query
        if index is not None:
            similarity[index] = -1
        if restricted:
            similarity[self.labels != label] = -1
        best = np.argpartition(similarity, -min(15, len(similarity)))[-15:]
        best = best[similarity[best] > 0]
        return np.average(self.ratings[best], axis=0, weights=similarity[best]) if len(best) else None

    def scores(self, user, candidates, interests=(), live_history=None):
        history = live_history or self.fitted["histories"].get(user, History())
        personal = self.preferences(history)
        remaining = max(0, ONBOARDING_IMPRESSIONS - history.total.count)
        neighbour = self.neighbours(user, False, live_history)
        cluster = self.neighbours(user, True, live_history)
        result = defaultdict(list)
        for c in candidates:
            col = self.columns.get(c.category)
            prior = self.priors[col] if col is not None else self.mean
            local = personal[col] if col is not None else prior
            if remaining and c.category in interests:
                local += (1 - local) * 0.5 * remaining / ONBOARDING_IMPRESSIONS
            band = duration_band(None if c.duration_ms is None else c.duration_ms / 1000)
            duration_score = self.duration_means.get(band, self.mean)
            for name, score in (("population", prior), ("content", local),
                                ("neighbours", neighbour[col] if neighbour is not None and col is not None else local),
                                ("cluster_neighbours", cluster[col] if cluster is not None and col is not None else local)):
                result[name].append(0.8 * score + 0.2 * duration_score)
        return {name: np.array(values) for name, values in result.items()}


def metrics(groups, scores):
    ndcg, recall, diversity = [], [], []
    recommended, catalogue = set(), set()
    for u, rows in groups.items():
        relevant = np.array([int(r["long_view"]) for r in rows])
        top = np.argsort(-np.asarray(scores[u]), kind="stable")[:K]
        if relevant.sum():
            discount = 1 / np.log2(np.arange(2, 2 + len(top)))
            ideal = discount[:min(int(relevant.sum()), len(top))].sum()
            ndcg.append(float((relevant[top] * discount).sum() / ideal))
            recall.append(float(relevant[top].sum() / relevant.sum()))
        diversity.append(len({rows[i]["category"] for i in top}) / len(top))
        recommended.update(rows[i]["video_id"] for i in top)
        catalogue.update(r["video_id"] for r in rows)
    return dict(users=len(groups), users_with_relevance=len(ndcg),
                ndcg=float(np.mean(ndcg)) if ndcg else None, recall=float(np.mean(recall)) if recall else None,
                coverage=len(recommended) / len(catalogue) if catalogue else None,
                category_diversity=float(np.mean(diversity)) if diversity else None)


def run():
    contract = json.loads(Path("reports/feature_contract.json").read_text())
    groups = exposure_groups(contract)
    # Match the M06 label-availability rule for the duration reference.
    from feediq.train import development_sample
    samples, _, _ = development_sample(Path.cwd(), 50000, 10000)
    bins = defaultdict(list)
    for r in samples["train"]:
        band = duration_band(None if int(r["duration_missing"]) else float(r["duration_seconds"]))
        bins[band].append(float(r["capped_watch_ratio"]))
    means = {k: float(np.mean(v)) for k, v in bins.items()}
    ranker = CategoryRanker(joblib.load(ROOT / "segments.joblib"), means)
    scores = defaultdict(dict)
    for u, rows in groups.items():
        for name, values in ranker.scores(u, [metadata(r) for r in rows]).items():
            scores[name][u] = values
    results = {n: metrics(groups, v) for n, v in scores.items()}
    report = dict(k=K, minimum_distinct_videos=5, relevance="supplied long_view on first validation exposure",
                  candidates=sum(map(len, groups.values())), duration_means=means, results=results)
    Path("reports/ranking.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(results))


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
