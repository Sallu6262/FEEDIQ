"""Audit the supplied KuaiRand-Pure files without extracting the archive."""

import argparse
import csv
import hashlib
import io
import json
import statistics
import tarfile
from collections import Counter
from pathlib import Path


LOGS = (
    "log_standard_4_08_to_4_21_pure.csv",
    "log_standard_4_22_to_5_08_pure.csv",
    "log_random_4_22_to_5_08_pure.csv",
)
BASIC = "video_features_basic_pure.csv"
STATS = "video_features_statistic_pure.csv"
USERS = "user_features_pure.csv"
LEVELS = ["first", "second", "third", "fourth"]


def checked_reader(stream, required):
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    missing = sorted(set(required) - set(header))
    if missing or len(set(header)) != len(header):
        raise ValueError(f"Invalid header {header}: missing {missing} or repeated columns")
    return header, reader


def same_ids(left, right, label):
    if left != right:
        raise ValueError(f"{label}: {len(left - right)} left-only, {len(right - left)} right-only IDs")


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit_catalogue(stream, name):
    key = {USERS: "user_id", "categories": "final_video_id"}.get(name, "video_id")
    levels = [f"{level}_level_category_id" for level in LEVELS]
    extra = {BASIC: ["video_type", "video_duration"], "categories": levels}.get(name, [])
    header, rows = checked_reader(stream, [key, *extra])
    ids, durations = set(), []
    types, unknown = Counter(), Counter()
    missing_duration = 0
    for values in rows:
        row = dict(zip(header, values, strict=True))
        item = int(row[key])
        if item in ids:
            raise ValueError(f"{name}: duplicate {key} {item}")
        ids.add(item)
        if name == BASIC:
            types[row["video_type"]] += 1
            if row["video_duration"]:
                durations.append(float(row["video_duration"]))
            else:
                missing_duration += 1
        elif name == "categories":
            for column in levels:
                if not row[column] or float(row[column]) <= 0:
                    unknown[column] += 1
    if not ids:
        raise ValueError(f"{name}: empty table")
    report = {"rows": len(ids), "columns": len(header), "unique_ids": len(ids)}
    if name == BASIC:
        report.update(video_types=dict(types), missing_duration=missing_duration)
        if durations:
            report["duration_ms_min_median_max"] = [min(durations), statistics.median(durations), max(durations)]
    if name == "categories":
        report["missing_or_nonpositive_category_ids"] = {level: unknown[level] for level in levels}
    return report, ids


def audit_log(stream):
    required = ("user_id", "video_id", "time_ms", "duration_ms", "play_time_ms",
                "long_view", "is_like", "is_rand", "tab")
    header, rows = checked_reader(stream, required)
    uid, vid, timestamp, duration, play, *_ = [header.index(field) for field in required]
    users, videos, distinct_rows = set(), set(), set()
    count = bad_duration = negative_play = 0
    first_ms = last_ms = None
    for row in rows:
        if len(row) != len(header):
            raise ValueError(f"Invalid field count on CSV line {rows.line_num}")
        count += 1
        users.add(int(row[uid]))
        videos.add(int(row[vid]))
        time_ms = int(row[timestamp])
        first_ms = time_ms if first_ms is None else min(first_ms, time_ms)
        last_ms = time_ms if last_ms is None else max(last_ms, time_ms)
        bad_duration += int(row[duration]) <= 0
        negative_play += int(row[play]) < 0
        # Preserve every field when counting duplicates, including repeat exposures.
        distinct_rows.add(repr(row))
    if not count:
        raise ValueError("Empty interaction log")
    report = dict(rows=count, columns=len(header), unique_users=len(users),
                  unique_videos=len(videos), exact_duplicate_rows=count - len(distinct_rows),
                  nonpositive_duration_ms=bad_duration, negative_play_time_ms=negative_play,
                  first_time_ms=first_ms, last_time_ms=last_ms)
    return report, users, videos


def audit(archive, categories):
    with categories.open(encoding="utf-8-sig", newline="") as stream:
        category_report, category_ids = audit_catalogue(stream, "categories")
    reports, catalogue_ids = {}, {}
    exposed_users, exposed_videos = set(), set()
    expected = {f"KuaiRand-Pure/data/{name}" for name in (*LOGS, USERS, BASIC, STATS)}
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if member.name not in expected:
                continue
            name = Path(member.name).name
            if name in reports or not member.isfile():
                raise ValueError(f"Invalid archive member {member.name}")
            with io.TextIOWrapper(tar.extractfile(member), encoding="utf-8-sig", newline="") as stream:
                if name in LOGS:
                    reports[name], users, videos = audit_log(stream)
                    exposed_users.update(users)
                    exposed_videos.update(videos)
                else:
                    reports[name], catalogue_ids[name] = audit_catalogue(stream, name)
    missing = {Path(path).name for path in expected} - reports.keys()
    if missing:
        raise ValueError(f"Missing archive members: {sorted(missing)}")
    same_ids(catalogue_ids[BASIC], category_ids, "video/category join")
    same_ids(catalogue_ids[BASIC], catalogue_ids[STATS], "video/statistics join")
    for exposed, known, label in ((exposed_users, catalogue_ids[USERS], "users"),
                                  (exposed_videos, category_ids, "videos")):
        if exposed - known:
            raise ValueError(f"Missing metadata for {len(exposed - known)} exposed {label}")
    return {
        "source_sha256": {p.name: fingerprint(p) for p in (archive, categories)},
        "tables": {**reports, categories.name: category_report},
        "interaction_rows": sum(reports[name]["rows"] for name in LOGS),
        "joins": {"matched_basic_category_ids": len(category_ids),
                  "exposed_users_missing_metadata": 0, "exposed_videos_missing_metadata": 0},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("KuaiRand-Pure.tar.gz"))
    parser.add_argument("--categories", type=Path, default=Path("filtered_categories.csv"))
    args = parser.parse_args()
    print(json.dumps(audit(args.archive, args.categories), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
