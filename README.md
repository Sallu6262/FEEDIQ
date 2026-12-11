# FeedIQ

FeedIQ is a CS351 Entertainment & Media project for personalized short-video ranking. The planned models predict long views and capped watch ratio, segment audience preferences and score upcoming videos.

## Run the environment checks

From the repository root, use uv with the pinned Python version and dependency lock.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

The environment checks work without the historical dataset. For data modules, place the supplied `KuaiRand-Pure.tar.gz` and `filtered_categories.csv` at the repository root. Git ignores both inputs. The archive contains its own license.

## Reproduce the source audit

```sh
uv run --locked python -m feediq.audit
```

Use `--archive PATH` and `--categories PATH` for inputs stored elsewhere. The command reads the compressed source, checks joins and prints JSON. [The reference audit](reports/source_audit.json) includes file fingerprints, per-table counts, timestamp ranges in milliseconds, category coverage and exact repeated rows within each log. Cleaning and label definitions follow in M03.

See the [module plan](FeedIQ_Implementation_Modules.md) for acceptance criteria and the [project tracker](FeedIQ_Project_Tracker.md) for current evidence and the next step.
