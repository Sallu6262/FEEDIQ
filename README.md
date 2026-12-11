# FeedIQ

FeedIQ is a CS351 Entertainment & Media project for personalized short-video ranking. The planned models predict long views and capped watch ratio, segment audience preferences and score upcoming videos.

## Run the environment checks

From the repository root, use uv with the pinned Python version and dependency lock.

```sh
uv sync --locked
uv run --locked python -m unittest discover -s tests -v
```

The environment checks work without the historical dataset. For data modules, place the supplied `KuaiRand-Pure.tar.gz` and `filtered_categories.csv` at the repository root. Git ignores both inputs. The archive contains its own license.

See the [module plan](FeedIQ_Implementation_Modules.md) for acceptance criteria and the [project tracker](FeedIQ_Project_Tracker.md) for current evidence and the next step.
