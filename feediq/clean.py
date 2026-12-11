"""Build the M03 eligible interaction table and measure within-source deduplication."""

import argparse
import csv
import io
import json
import tarfile
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from feediq.audit import BASIC, LOGS, checked_reader, fingerprint


@contextmanager
def table(tar, name):
    path = f"KuaiRand-Pure/data/{name}"
    members = [member for member in tar.getmembers() if member.name == path]
    if len(members) != 1 or not members[0].isfile():
        raise ValueError(f"Expected one regular archive member at {path}")
    with io.TextIOWrapper(tar.extractfile(members[0]), encoding="utf-8-sig", newline="") as stream:
        yield stream


@dataclass
class Engagement:
    rows: int = 0
    likes: int = 0
    long_views: int = 0
    completions: int = 0
    under_two_seconds: int = 0
    ratio_sum: float = 0
    label_disagreements: int = 0

    def observe(self, play, duration, like, long_view, ratio):
        self.rows += 1
        self.likes += like
        self.long_views += long_view
        self.completions += play >= duration
        self.under_two_seconds += play < 2000
        self.ratio_sum += ratio
        self.label_disagreements += long_view != int(play >= min(duration, 18000))

    def summary(self):
        totals = dict(like_rate=self.likes, long_view_rate=self.long_views,
                      completion_rate=self.completions, under_two_seconds_rate=self.under_two_seconds,
                      mean_capped_watch_ratio=self.ratio_sum)
        return {"rows": self.rows, "label_disagreements": self.label_disagreements,
                **{k: v / self.rows if self.rows else None for k, v in totals.items()}}


def duration_band(ms):
    lower = 0
    for cutoff in (15, 30, 60, 120):
        if ms <= cutoff * 1000:
            return f"over_{lower}_through_{cutoff}s"
        lower = cutoff
    return "over_120s"


def clean_log(stream, name, types, writer, output_header):
    required = ["video_id", "duration_ms", "play_time_ms", "tab", "is_like", "long_view",
                "time_ms", "is_rand", "user_id"]
    header, rows = checked_reader(stream, required)
    if header != output_header:
        raise ValueError(f"{name}: source columns differ from the first log")
    vid, dur, played, tab, liked, long = [header.index(col) for col in required[:6]]
    counts = Counter(dict.fromkeys(("raw", "excess_exact_rows", "eligible_duplicates_removed",
                                    "retained", "excluded_video_type", "excluded_feed_tab",
                                    "excluded_duration", "excluded_play_time"), 0))
    seen = set()
    stages = {key: defaultdict(Engagement) for key in
              ("all_valid_playback", "eligible_before_dedup", "eligible_after_dedup")}
    for groups in stages.values():
        groups["all"] = Engagement()
    for source_row, row in enumerate(rows, start=1):
        if len(row) != len(header):
            raise ValueError(f"{name}: wrong field count at data row {source_row}")
        counts["raw"] += 1
        # Same exact parsed-field identity as the M02 audit, before any projections.
        key = repr(row)
        duplicate = key in seen
        seen.add(key)
        counts["excess_exact_rows"] += duplicate
        duration, play = int(row[dur]), int(row[played])
        video_type = types[row[vid]]
        if video_type != "NORMAL":
            reason = "video_type"
        elif row[tab] != "1":
            reason = "feed_tab"
        elif duration <= 0:
            reason = "duration"
        elif play < 0:
            reason = "play_time"
        else:
            reason = None
        if reason:
            counts[f"excluded_{reason}"] += 1
        if duration <= 0 or play < 0:
            continue
        like, long_view = int(row[liked]), int(row[long])
        if like not in (0, 1) or long_view not in (0, 1):
            raise ValueError(f"{name}: nonbinary feedback at data row {source_row}")
        ratio = min(play / duration, 1.0)
        band = duration_band(duration)
        for stage, groups in stages.items():
            if stage != "all_valid_playback" and reason:
                continue
            if stage == "eligible_after_dedup" and duplicate:
                continue
            for group in ("all", band):
                groups[group].observe(play, duration, like, long_view, ratio)
        if reason is None:
            if duplicate:
                counts["eligible_duplicates_removed"] += 1
            else:
                writer.writerow([name, source_row, *row, ratio])
                counts["retained"] += 1
    return {"counts": dict(counts), "engagement": {
        stage: {band: stats.summary() for band, stats in groups.items()}
        for stage, groups in stages.items()}}


def clean(archive, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "eligible_interactions.csv"
    if target.resolve() == archive.resolve():
        raise ValueError("Output collides with input archive")
    reports = {}
    with tempfile.NamedTemporaryFile(dir=output_dir, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with tarfile.open(archive, "r:gz") as tar, temp.open("w", newline="", encoding="utf-8") as out:
            with table(tar, BASIC) as stream:
                header, rows = checked_reader(stream, ["video_id", "video_type"])
                video, kind = header.index("video_id"), header.index("video_type")
                types = {row[video]: row[kind] for row in rows}
            with table(tar, LOGS[0]) as stream:
                output_header, _ = checked_reader(stream, [])
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(["source_log", "source_row", *output_header, "capped_watch_ratio"])
            for name in LOGS:
                with table(tar, name) as stream:
                    reports[name] = clean_log(stream, name, types, writer, output_header)
        report = {"archive_sha256": fingerprint(archive), "eligible_csv_sha256": fingerprint(temp),
                  "sources": reports}
        temp.replace(target)
        return report
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("KuaiRand-Pure.tar.gz"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/derived"))
    args = parser.parse_args()
    print(json.dumps(clean(args.archive, args.output_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
