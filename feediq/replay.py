"""Generate M05 compact feature rows in exposure-time order."""

import csv
import heapq
import json
import tarfile
import tempfile
from collections import Counter
from dataclasses import asdict
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from feediq.audit import BASIC, LOGS, fingerprint
from feediq.clean import table
from feediq.features import Candidate, FeatureRow, FeatureSchema, History, features, valid_duration
from feediq.splits import Boundaries, RANDOM


class Event(NamedTuple):
    time_ms: int
    source: int
    source_row: int
    user: int
    video: int
    play_ms: int
    duration_ms: int
    like: int
    long_view: int

    @property
    def ratio(self):
        return min(1.0, self.play_ms / self.duration_ms)


def load_catalogue(archive, category_file):
    with category_file.open(encoding="utf-8-sig", newline="") as f:
        categories = {int(r["final_video_id"]): int(float(r["first_level_category_id"]))
                      if r["first_level_category_id"] else 0 for r in csv.DictReader(f)}
    with tarfile.open(archive, "r:gz") as tar, table(tar, BASIC) as stream:
        catalogue = {}
        for row in csv.DictReader(stream):
            vid = int(row["video_id"])
            category = categories[vid]
            duration = float(row["video_duration"]) if row["video_duration"] else None
            catalogue[vid] = Candidate(category if category > 0 else None, duration)
    return catalogue


def replay(events, catalogue, bounds, schema, population):
    """Score time-ordered events. Release completed standard feedback strictly before scoring."""
    users, pending = {}, []
    if population.total.count or population.categories:
        raise ValueError("Replay must start with an empty population history")
    empty = History()
    previous = None
    for timestamp, batch in groupby(events, key=lambda event: event.time_ms):
        if previous is not None and timestamp <= previous:
            raise ValueError("Replay requires chronological exposures")
        previous = timestamp
        while pending and pending[0][0] < timestamp:
            available, past = heapq.heappop(pending)
            candidate = catalogue[past.video]
            if past.user not in users:
                users[past.user] = History()
            users[past.user].observe(candidate, past.ratio, past.like)
            if available < bounds.validation_start_ms:
                population.observe(candidate, past.ratio, past.like)
        for event in batch:
            source = LOGS[event.source]
            candidate = catalogue[event.video]
            row = features(candidate, users.get(event.user, empty), population, schema)
            yield event, bounds.partition(source, timestamp), row
            if source != RANDOM:
                heapq.heappush(pending, (timestamp + event.play_ms, event))


def build(eligible, archive, categories, output_dir, split_manifest, source_audit):
    if fingerprint(eligible) != split_manifest["eligible_csv_sha256"]:
        raise ValueError("Eligible table differs from the frozen M04 input")
    for path, key in ((archive, "KuaiRand-Pure.tar.gz"), (categories, "filtered_categories.csv")):
        if fingerprint(path) != source_audit["source_sha256"][key]:
            raise ValueError(f"Metadata source differs from M02: {path}")
    bounds = Boundaries(split_manifest["validation_start_ms"], split_manifest["test_start_ms"])
    catalogue = load_catalogue(archive, categories)
    events, train_videos = [], set()
    with eligible.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            time_ms, video = int(row["time_ms"]), int(row["video_id"])
            source = row["source_log"]
            if bounds.partition(source, time_ms) == "train":
                train_videos.add(video)
            events.append(Event(time_ms, LOGS.index(source), int(row["source_row"]), int(row["user_id"]),
                                video, int(row["play_time_ms"]), int(row["duration_ms"]),
                                int(row["is_like"]), int(row["long_view"])))
    events.sort()
    schema = FeatureSchema.fit(catalogue[video] for video in train_videos)
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "interaction_features.csv"
    counts, missing, different = Counter(), Counter(), Counter()
    population = History()
    with tempfile.NamedTemporaryFile(dir=output_dir, delete=False) as f:
        temp = Path(f.name)
    try:
        with temp.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(("source_log", "source_row", "time_ms", "user_id", "video_id", "partition",
                             *FeatureRow._fields, "long_view", "capped_watch_ratio"))
            for event, partition, row in replay(events, catalogue, bounds, schema, population):
                writer.writerow((LOGS[event.source], event.source_row, event.time_ms, event.user,
                                 event.video, partition, *row, event.long_view, event.ratio))
                counts[partition] += 1
                missing[partition] += row.duration_missing
                candidate_ms = catalogue[event.video].duration_ms
                different[partition] += valid_duration(candidate_ms) and candidate_ms != event.duration_ms
        if counts != {p: stats["rows"] for p, stats in split_manifest["partitions"].items()}:
            raise ValueError("Feature rows do not reconcile with M04")
        report = {
            "version": 1, "eligible_csv_sha256": split_manifest["eligible_csv_sha256"],
            "validation_start_ms": bounds.validation_start_ms, "test_start_ms": bounds.test_start_ms,
            "feature_csv_sha256": fingerprint(temp), "schema": asdict(schema),
            "encoded_columns": schema.columns, "training_videos": len(train_videos),
            "population_at_training_cutoff": asdict(population),
            "rows": counts, "missing_catalogue_duration": missing,
            "known_catalogue_duration_differs_from_logged_ms": different,
        }
        temp.replace(target)
        return report
    finally:
        temp.unlink(missing_ok=True)


def main():
    derived = Path("data/derived")
    report = build(derived / "eligible_interactions.csv", Path("KuaiRand-Pure.tar.gz"),
                   Path("filtered_categories.csv"), derived,
                   json.loads(Path("reports/evaluation_splits.json").read_text()),
                   json.loads(Path("reports/source_audit.json").read_text()))
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
