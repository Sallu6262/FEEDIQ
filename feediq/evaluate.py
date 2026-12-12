"""Evaluate a frozen release on the standard test and forward random exposures."""

import argparse
import csv
import json
from collections import defaultdict
from itertools import batched
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from feediq.audit import fingerprint
from feediq.bundle import load_bundle
from feediq.features import FeatureRow, History, features
from feediq.hybrid import hybrid, watch_ndcg
from feediq.ranking import metadata, metrics
from feediq.sessions import load_ranking
from feediq.train import classification_scores, regression_scores


def evaluate_rows(rows, bundle):
    # Retain only scores and denominators for the rolling evaluation.
    columns = []
    for batch in batched(rows, 8192):
        predictions = bundle.predict(FeatureRow.from_record(r) for r in batch)
        columns.append(np.array([
            (int(r["long_view"]), float(r["capped_watch_ratio"]), p["long_view_probability"],
             p["capped_watch_ratio"], float(r["duration_seconds"]), r["cold_user"], r["cold_video"],
             int(r["user_count"]) == 0, int(r["duration_missing"]))
            for r, p in zip(batch, predictions, strict=True)
        ]))
    actual, ratio, probability, estimate, duration, cold, unseen, empty, missing = np.concatenate(columns).T
    known = missing == 0
    groups = {"all": np.ones(len(actual), dtype=bool), "viewer_absent_from_train": cold == 1,
              "video_absent_from_train": unseen == 1, "no_prior_feedback": empty == 1,
              "duration_5_to_15s": known & (duration >= 5) & (duration <= 15),
              "duration_over_15_to_30s": known & (duration > 15) & (duration <= 30)}
    results = {}
    for name, mask in groups.items():
        labels = actual[mask]
        result = {"rows": len(labels)}
        if len(labels):
            result.update(prevalence=float(labels.mean()), **classification_scores(labels, probability[mask]),
                          **regression_scores(ratio[mask], estimate[mask]))
        results[name] = result
    return results


def exposure_rows(source, partition, split, groups):
    users, videos = set(), set()
    with source.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            user, video = int(row["user_id"]), int(row["video_id"])
            if row["partition"] == "train":
                users.add(user)
                videos.add(video)
            if row["partition"] != partition or int(row["time_ms"]) < split["test_start_ms"]:
                continue
            row["cold_user"] = user not in users
            row["cold_video"] = video not in videos
            # One observed outcome per distinct viewer/video pair for ranking.
            if video not in groups[user]:
                groups[user][video] = {key: row[key] for key in
                                       ("category", "duration_missing", "duration_seconds",
                                        "video_id", "long_view", "capped_watch_ratio")}
            yield row


def rank_groups(groups, bundle, ranker, settings):
    source, weights = settings["recipe"]
    ordered = {uid: list(items.values()) for uid, items in groups.items() if len(items) >= 5}
    reference, selected = {}, {}
    # M14 ranked all candidates for a viewer against the same training-cutoff
    # history. Do not let later candidates see earlier outcomes within a group.
    for batch in batched(ordered, 128):
        inputs = []
        signals = {}
        for uid in batch:
            history = ranker.fitted["histories"].get(uid, History())
            candidates = [metadata(r) for r in ordered[uid]]
            signals[uid] = ranker.scores(uid, candidates)
            inputs.extend(features(c, history, bundle.population, bundle.schema) for c in candidates)
        predictions = bundle.predict(inputs)
        offset = 0
        for uid in batch:
            end = offset + len(ordered[uid])
            subset = predictions[offset:end]
            reference[uid] = signals[uid]["content"]
            selected[uid] = hybrid(np.array([p["capped_watch_ratio"] for p in subset]),
                                   np.array([p["long_view_probability"] for p in subset]),
                                   signals[uid][source], weights)
            offset = end
    return {
        "distinct_candidates": sum(map(len, ordered.values())),
        "groups_with_watch_gain": sum(any(float(r["capped_watch_ratio"]) > 0 for r in rows)
                                      for rows in ordered.values()),
        "results": {name: {**metrics(ordered, scores), "watch_ndcg": watch_ndcg(ordered, scores)}
                    for name, scores in (("content", reference), (settings["winner"], selected))}
    }


def run(directory, ranking, output):
    model = load_bundle(directory)
    ranker, settings = load_ranking(ranking)
    split = json.loads(Path("reports/evaluation_splits.json").read_bytes())
    source = Path("data/derived/interaction_features.csv")
    if (fingerprint(source) != model.manifest["feature_csv_sha256"]
            or model.manifest["test_start_ms"] != split["test_start_ms"]
            or split["overlap"]["random_rows_matching_standard_user_video_time"]):
        raise ValueError("Recheck the frozen split and exposure overlap before evaluation")
    report = {"feature_csv_sha256": model.manifest["feature_csv_sha256"], "bundle": directory.name, "ranking_sha256": fingerprint(ranking / "ranking-config.json"),
              "training_rows": model.manifest["sample_rows"]["train"], "recipe": settings["recipe"]}
    for partition in ("test", "random"):
        groups = defaultdict(dict)
        rows = exposure_rows(source, partition, split, groups)
        result = evaluate_rows(rows, model)
        counts = split["partitions"]["test"] if partition == "test" else split["random_forward_evaluation"]
        for name, key in (("all", "rows"), ("viewer_absent_from_train", "user_absent_from_train"),
                          ("video_absent_from_train", "video_absent_from_train"),
                          ("duration_5_to_15s", "duration_5_to_15s"),
                          ("duration_over_15_to_30s", "duration_over_15_to_30s")):
            if result[name]["rows"] != counts[key]:
                raise ValueError(f"Frozen {partition} sample count differs for {name}")
        print(partition, result["all"], flush=True)
        report[partition] = {"supervised": result, "ranking": rank_groups(groups, model, ranker, settings)}
        print(partition, report[partition]["ranking"], flush=True)
    output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--ranking", type=Path, default=Path("artifacts/experiments"))
    parser.add_argument("--output", type=Path, default=Path("reports/final_evaluation.json"))
    with threadpool_limits(limits=1):
        run(**vars(parser.parse_args()))
