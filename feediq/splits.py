"""Freeze the evaluation split for a fingerprinted M03 table."""

import argparse
import csv
import json
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from feediq.audit import LOGS, fingerprint


STANDARD = LOGS[:2]
RANDOM = LOGS[2]
PARTITIONS = ("train", "validation", "test", "random")


@dataclass(frozen=True)
class Boundaries:
    validation_start_ms: int
    test_start_ms: int

    def partition(self, source, time_ms):
        if source == RANDOM:
            return "random"
        if source not in STANDARD:
            raise ValueError(f"Unknown exposure source: {source}")
        if time_ms < self.validation_start_ms:
            return "train"
        if time_ms < self.test_start_ms:
            return "validation"
        return "test"


def choose_boundaries(times):
    ordered = sorted(times)
    distinct = sorted(set(ordered))
    if len(distinct) < 3:
        raise ValueError("Three distinct standard timestamps are required")
    # A tied boundary group goes to the later partition. Reserve at least one
    # distinct timestamp for each partition, including on small fixtures.
    validation = max(distinct[1], min(ordered[len(ordered) * 85 // 100], distinct[-2]))
    test = max(distinct[bisect_right(distinct, validation)], ordered[len(ordered) * 90 // 100])
    return Boundaries(validation, test)


def validate_partitions(stats):
    train, validation, test = (stats[p] for p in PARTITIONS[:3])
    if not (train["last_ms"] < validation["first_ms"] <= validation["last_ms"] < test["first_ms"]):
        raise ValueError("Standard partitions overlap in time")
    for part in PARTITIONS:
        expected = {RANDOM} if part == "random" else set(STANDARD)
        if not set(stats[part]["source_counts"]) <= expected:
            raise ValueError(f"Exposure source misplaced in {part}")


def build_manifest(path, expected_sha256):
    digest = fingerprint(path)
    if digest != expected_sha256:
        raise ValueError("Eligible CSV fingerprint differs from the M03 audit")
    times, first_user, first_video = [], {}, {}
    standard_keys = {source: set() for source in STANDARD}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            source = row["source_log"]
            if source not in LOGS or row["is_rand"] != ("1" if source == RANDOM else "0"):
                raise ValueError(f"Exposure flag and source disagree: {source}")
            if source == RANDOM:
                continue
            t, u, v = (int(row[k]) for k in ("time_ms", "user_id", "video_id"))
            times.append(t)
            first_user[u] = min(first_user.get(u, t), t)
            first_video[v] = min(first_video.get(v, t), t)
            standard_keys[source].add((u, v, t))
    bounds = choose_boundaries(times)
    standard_count = len(times)
    del times
    train_users = {u for u, t in first_user.items() if t < bounds.validation_start_ms}
    train_videos = {v for v, t in first_video.items() if t < bounds.validation_start_ms}
    counts = defaultdict(Counter)
    sources = defaultdict(Counter)
    ranges = {}
    random_matches = 0
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            source = row["source_log"]
            t, u, v, duration, label = (int(row[k]) for k in
                                         ("time_ms", "user_id", "video_id", "duration_ms", "long_view"))
            part = bounds.partition(source, t)
            groups = [part]
            if part == "random":
                matched = any((u, v, t) in keys for keys in standard_keys.values())
                random_matches += matched
                if t >= bounds.test_start_ms and not matched:
                    groups.append("random_forward_evaluation")
            for name in groups:
                c = counts[name]
                c["rows"] += 1
                c["long_views"] += label
                c["user_absent_from_train"] += u not in train_users
                c["video_absent_from_train"] += v not in train_videos
                c["duration_5_to_15s"] += 5000 <= duration <= 15000
                c["duration_over_15_to_30s"] += 15000 < duration <= 30000
                sources[name][source] += 1
                lo, hi = ranges.get(name, (t, t))
                ranges[name] = min(lo, t), max(hi, t)
    stats = {p: {**c, "first_ms": ranges[p][0], "last_ms": ranges[p][1],
                 "source_counts": dict(sources[p]), "long_view_rate": c["long_views"] / c["rows"]}
             for p, c in counts.items()}
    if "random" not in stats:
        raise ValueError("No reserved random exposures found")
    validate_partitions(stats)
    if fingerprint(path) != digest:
        raise ValueError("Eligible CSV changed during split construction")
    return {
        "schema_version": 1, "eligible_csv_sha256": digest,
        "validation_start_ms": bounds.validation_start_ms, "test_start_ms": bounds.test_start_ms,
        "standard_target_percentages": [85, 5, 10], "standard_rows": standard_count,
        "partitions": {p: stats[p] for p in PARTITIONS},
        "random_forward_evaluation": stats.get("random_forward_evaluation", {"rows": 0}),
        "overlap": {
            "standard_files_shared_user_video_time_keys": len(standard_keys[STANDARD[0]] & standard_keys[STANDARD[1]]),
            "random_rows_matching_standard_user_video_time": random_matches,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/derived/eligible_interactions.csv"))
    parser.add_argument("--audit", type=Path, default=Path("reports/engagement_audit.json"))
    args = parser.parse_args()
    expected = json.loads(args.audit.read_text(encoding="utf-8"))["eligible_csv_sha256"]
    print(json.dumps(build_manifest(args.input, expected), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
