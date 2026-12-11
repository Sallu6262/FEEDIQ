"""The shared pre-playback input contract for offline replay and live scoring."""

import math
from dataclasses import dataclass, field
from statistics import median
from typing import NamedTuple


@dataclass(frozen=True)
class Candidate:
    category: int | None
    duration_ms: float | None


class FeatureRow(NamedTuple):
    category: int
    duration_seconds: float
    duration_missing: int
    user_count: int
    category_count: int
    user_watch_ratio: float
    category_watch_ratio: float
    category_like_rate: float
    population_history_available: int

    @classmethod
    def from_record(cls, record):
        """Read only predictors from a compact replay CSV record."""
        return cls(int(record["category"]), float(record["duration_seconds"]),
                   int(record["duration_missing"]), int(record["user_count"]),
                   int(record["category_count"]), float(record["user_watch_ratio"]),
                   float(record["category_watch_ratio"]), float(record["category_like_rate"]),
                   int(record["population_history_available"]))


@dataclass(frozen=True)
class FeatureSchema:
    categories: tuple
    missing_duration_seconds: float
    prior_weight: float = 5.0

    @classmethod
    def fit(cls, training_candidates):
        """Pass one candidate per distinct video in standard training."""
        categories, durations = set(), []
        for candidate in training_candidates:
            if candidate.category is not None and candidate.category > 0:
                categories.add(candidate.category)
            if valid_duration(candidate.duration_ms):
                durations.append(candidate.duration_ms / 1000)
        return cls(tuple(sorted(categories)), median(durations) if durations else 0.0)

    @property
    def columns(self):
        return (*FeatureRow._fields[1:], "category_unknown",
                *(f"category_{category}" for category in self.categories))

    def encode(self, row):
        """Expand the compact row in the same fitted column order for every caller."""
        return (*row[1:], int(row.category not in self.categories),
                *(int(row.category == category) for category in self.categories))


def valid_duration(ms):
    return ms is not None and math.isfinite(ms) and ms > 0


@dataclass(slots=True)
class Totals:
    count: int = 0
    watch_sum: float = 0
    likes: int = 0

    def add(self, ratio, like):
        self.count += 1
        self.watch_sum += ratio
        self.likes += like


@dataclass(slots=True)
class History:
    total: Totals = field(default_factory=Totals)
    categories: dict = field(default_factory=dict)

    @classmethod
    def from_record(cls, record):
        return cls(Totals(**record["total"]), {
            int(category): Totals(**totals) for category, totals in record["categories"].items()})

    def observe(self, candidate, ratio, like):
        if not 0 <= ratio <= 1 or like not in (0, 1):
            raise ValueError("Feedback requires capped ratio in [0, 1] and binary like")
        self.total.add(ratio, like)
        category = candidate.category
        if category is not None and category > 0:
            if category not in self.categories:
                self.categories[category] = Totals()
            self.categories[category].add(ratio, like)


def features(candidate, viewer, population, schema):
    """Read-only scoring from two histories containing only available feedback."""
    all_users = population.total
    category = candidate.category
    prior = population.categories.get(category, all_users)
    global_watch = all_users.watch_sum / all_users.count if all_users.count else 0.0
    prior_watch = prior.watch_sum / prior.count if prior.count else 0.0
    prior_like = prior.likes / prior.count if prior.count else 0.0
    local = viewer.categories.get(category)
    count = local.count if local else 0
    weight = schema.prior_weight
    if not math.isfinite(weight) or weight <= 0:
        raise ValueError("Smoothing weight must be positive and finite")
    known_duration = valid_duration(candidate.duration_ms)
    return FeatureRow(
        category if category in schema.categories else 0,
        candidate.duration_ms / 1000 if known_duration else schema.missing_duration_seconds,
        int(not known_duration), viewer.total.count, count,
        (viewer.total.watch_sum + weight * global_watch) / (viewer.total.count + weight),
        ((local.watch_sum if local else 0) + weight * prior_watch) / (count + weight),
        ((local.likes if local else 0) + weight * prior_like) / (count + weight),
        int(all_users.count > 0),
    )
