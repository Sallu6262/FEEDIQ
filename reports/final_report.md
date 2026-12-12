# FeedIQ · CS351 project report

**Working report · Development experiments, local session replay and dashboard verified. Public deployment and final held-out evaluation pending.**

## Problem and system architecture

FeedIQ ranks short videos for a new or returning viewer in the Entertainment & Media domain. Before playback, it estimates the fraction of a clip the viewer will watch and the probability of a long view. As the viewer interacts, observed engagement updates the profile used to rank upcoming clips. The current clip stays in place until the viewer advances.

```mermaid
flowchart LR
    D["Private KuaiRand logs and taxonomy"] --> F["Offline replay and feature schema"]
    F --> T["Training and validation"]
    T --> B["Versioned supervised bundle"]
    T --> R["Segment model and ranking configuration"]
    B --> A["FastAPI inference and sessions"]
    R --> A
    U["React dashboard"] -->|Session requests| A
    A -->|Predictions, observations and queue| U
    A <-->|Session state and event transactions| P[("PostgreSQL")]
    G["GitHub Actions"] -->|Build and HTTP smoke test| I["Serving image"]
    I -->|Publish on successful main run| C["GitHub Container Registry"]
```

The tested runtime uses a local PostgreSQL instance or an isolated CI database. The intended instructor-facing deployment uses Vercel for the dashboard and Supabase for PostgreSQL and video storage. The Python inference runtime and remote release checks are pending. [Repository and reproduction commands](../README.md)

## Experimental methodology

```mermaid
flowchart TD
    A["Audit input fingerprints and joins"] --> B["Apply eligibility rules and remove within-file exact duplicates"]
    B --> C["Freeze chronological standard splits and reserve random exposures"]
    C --> D["Replay available feedback and build pre-playback features"]
    D --> E["Fit approved classifiers and regressors on standard training rows"]
    D --> F["Fit viewer segments using available training history"]
    E --> G["Compare supervised metrics on standard validation"]
    F --> H["Compare content and neighbour ranking on observed candidate groups"]
    G --> J["Evaluate hybrid recipes on the same validation groups"]
    H --> J
    J --> K["Freeze development recipe and check release thresholds"]
    K --> L["Final standard-test and random-exposure evaluation pending"]
```

## Data preparation

FeedIQ uses KuaiRand-Pure interaction logs in the Entertainment & Media domain. An eligible observation has video type NORMAL, tab 1, a positive logged video duration and nonnegative play time. We retained the first occurrence of each distinct combination of the 19 original fields within each file. We compared rows before adding provenance or deriving targets. The resulting local table carries the original fields, source filename, one-based source data row and capped watch ratio. Both raw inputs still match their M02 SHA-256 fingerprints.

| Source | Raw rows | Excess exact rows in raw source | Eligible before deduplication | Eligible repeats removed | Eligible retained |
|---|---:|---:|---:|---:|---:|
| Standard, Apr 8–21 | 1,141,112 | 15,609 | 806,539 | 1 | 806,538 |
| Standard, Apr 22–May 8 | 295,497 | 6,378 | 217,490 | 0 | 217,490 |
| Random exposure, Apr 22–May 8 | 1,186,059 | 10 | 1,129,651 | 0 | 1,129,651 |
| **Total** | **2,622,668** | **21,997** | **2,153,680** | **1** | **2,153,679** |

### Effect on engagement

The comparison uses the same eligibility criteria on both sides. Each rate uses the eligible interaction count at that stage as its denominator. Completion means play time reached the logged duration. The watch ratio caps each interaction at 1 before averaging, and an under-two-second watch has play time strictly below 2,000 ms.

| Early standard log | Before (%) | After (%) | Change (percentage points) |
|---|---:|---:|---:|
| Like rate | 2.1631936 | 2.1631963 | +0.0000027 |
| Long-view rate | 39.2291011 | 39.2290258 | −0.0000753 |
| Completion rate | 17.9392441 | 17.9392663 | +0.0000222 |
| Mean capped watch ratio | 37.1327953 | 37.1327733 | −0.0000220 |
| Under-two-second rate | 22.2326509 | 22.2326784 | +0.0000276 |

All five measures were identical before and after deduplication in the later standard and random-exposure logs. The aggregate audit includes the corresponding rates by source and video duration, plus mutually exclusive counts for each eligibility exclusion. [Engagement audit](engagement_audit.json)

### Dataset limitations

**Impression identity.** KuaiRand-Pure supplies timestamps and interaction fields but lacks a unique impression ID. We assumed an exact repeat of all fields within one file represented a repeated record of the same impression. Two genuine impressions could have identical logged fields, and duplicate recordings could differ in one field. The logs cannot resolve either case. We retained rows differing in any original field and retained identical observations across separate files. The sensitivity comparison above measures the effect of our rule on engagement in this eligible cohort.

**Long-view labels.** The authors define a long view as reaching the shorter of the video duration and 18 seconds. Among retained rows, 4,147 (0.193%) carry a positive long-view label even though their play time falls below that threshold. We preserved the source label as the classification target and computed completion and watch ratio independently from the logged durations. The cause of the discrepancy is unknown. [KuaiRand field definitions](https://github.com/chongminggao/KuaiRand#description-of-the-fields-in-log_xxxcsv)

## Evaluation design

We used the blueprint's 85/5/10 target on the combined 1,024,028 eligible standard exposures. Cutoffs come from the 85% and 90% positions in chronological order, using timestamps alone. Validation begins at 2022-04-26 05:29:52.758 UTC and test at 2022-04-30 13:30:38.166 UTC. At each cutoff the entire millisecond belongs to the later partition. The timestamp ranges are strictly ordered.

| Exposure group | Rows | Long-view prevalence | Rows with a viewer absent from training | Rows with a video absent from training |
|---|---:|---:|---:|---:|
| Standard train | 870,423 | 39.04% | 0 | 0 |
| Standard validation | 51,202 | 35.22% | 1,109 | 30 |
| Standard test | 102,403 | 34.99% | 4,154 | 54 |
| Random, all reserved | 1,129,651 | 8.75% | 41,485 | 47,377 |
| Random, final evaluation subset | 757,196 | 8.95% | 33,553 | 31,651 |

The last row is a subset of the preceding row. We reserve every randomized exposure from fitting and model selection. The final random comparison uses observations from the standard test cutoff onward, excluding any matching standard viewer/video/timestamp key. The full overlap audit found zero such matches. This timing rule keeps final evaluation forward in time even if a selected model is later refit through validation. Logged exposure groups have different selection mechanisms, so a difference between their engagement rates cannot establish recommendation lift.

Cold-user and unseen-video counts refer to interactions whose corresponding ID is absent from standard training. A viewer may appear repeatedly within that slice. Only 54 standard test interactions qualify for the unseen-video comparison, so report that denominator alongside later metrics. Short-video slices use logged duration in [5, 15] and (15, 30] seconds. The standard test counts are 13,758 and 16,771 respectively. Aggregate prevalence is included for dataset auditing. Model selection uses validation, with final holdout performance measured after the recipe is frozen. [Evaluation split manifest](evaluation_splits.json)

## Features available before playback

Every prediction uses the candidate's first-level category and catalogue duration, plus the viewer's prior exposure counts, average capped watch ratio and category-specific watch and like rates. Counts distinguish a new profile from one with observed zero engagement. The 6,956 distinct videos in standard training determined the category vocabulary and fallback duration. They yielded 38 known categories and a median duration of 80.1125 seconds. A separate indicator encodes an unknown category. Missing duration uses the median and a missingness flag. Across all eligible rows, catalogue duration was present and agreed with logged duration to the millisecond.

For a viewer with sparse history, we add five observations' worth of the population mean to the viewer's sum and divide by the observed count plus five. Category rates use the same calculation with a category prior, falling back to the overall population when the category lacks evidence. Five is an initial smoothing weight. The first exposure can have no population evidence, so it gets zero rates and an explicit availability flag. Population priors grow from available standard feedback during training and freeze at the validation boundary. Viewer histories can continue to update from earlier completed standard exposures during evaluation. Random exposures are scored against this standard history and never update it.

**Feedback timing assumption.** The logs lack a separate timestamp for feedback delivery. We approximate availability of watch and like feedback by adding recorded play time to the interaction timestamp. A prediction can use that feedback only at a strictly later millisecond. This delays an earlier watch that is still in progress and keeps simultaneous events from influencing one another. Actual like times, pauses and delivery delays can differ. The replay and serving code share the same scoring calculation. All 2,153,679 exposures reconcile with their frozen partitions, and a hand-calculated fixture reproduces the same encoded inputs through both paths. [Feature contract and training priors](feature_contract.json)

## First development experiment

We took the last 50,000 standard training exposures and excluded four whose feedback was still unavailable when validation began. We fitted both models and their standardization parameters on the resulting 49,996 examples, preserving the M05 feature contract and its training-only population priors. Both models and all references were scored on the same next 10,000 standard validation examples. The final standard test and random exposures remain reserved.

| Long-view predictor | Average precision ↑ | ROC-AUC ↑ |
|---|---:|---:|
| Constant training prevalence | 0.3520 | 0.5000 |
| Logistic Regression | 0.5248 | 0.6787 |

| Capped watch-ratio predictor | MAE ↓ | RMSE ↓ |
|---|---:|---:|
| Training mean | 0.3374 | 0.3789 |
| Training category mean with global fallback | 0.3263 | 0.3714 |
| Linear Regression, clipped to [0, 1] | 0.2801 | 0.3401 |

On this slice the classifier ranked long views better than a constant score, and the regressor reduced mean absolute error by 0.0462 compared with the category mean. The validation window covers roughly one day. The broader model comparisons in M10–M11 will test whether the improvements persist. We saved the models and preprocessing together, reproduced two inference cases in a fresh process, then independently recomputed all ten table entries from the saved bundle and the recorded validation time range. [Experiment record](development_baseline.json)

## Supervised experiments

The long-view comparison used the M06 development sample and selected by validation average precision. Logistic regression scored 0.52485, random forest 0.52350, decision tree 0.50045 and the prevalence reference 0.35200. The forest had the highest training AP (0.57461) and a slightly better validation F1 at its tuned threshold, but a larger train-to-validation AP drop. Logistic regression also achieved the lowest validation Brier score (0.20754). Per-model thresholds, ten-bin calibration summaries, train/validation metrics and fit times are in [the classifier results](classification.json). Selection and threshold tuning both used validation, so F1 is a development estimate.

The capped watch-ratio experiment selected by validation MAE. The training mean scored 0.33735, category mean 0.32632, linear regression 0.28013, tree 0.27346 and forest 0.27080. The forest's train MAE was 0.2724 and validation RMSE was 0.3348. The small MAE gap gives little evidence of severe overfitting on these samples. Validation R-squared of 0.2137 leaves substantial exposure-level variation unexplained. [Per-category and duration errors, ranges and fit times](regression.json)

## Audience segments

At the training cutoff 22,260 viewers had at least five available feedback events and 3,205 fell below that minimum. K-Means used scaled log exposure count, watch ratio, like rate and smoothed per-category watch and like rates. Two clusters led on the fixed 2,000-viewer silhouette sample (0.635) and reproduced across seeds (adjusted Rand index 1.0). The larger segment had 21,684 viewers, mean capped ratio 0.389 and mean like rate 0.014. The 576-viewer segment watched more (0.524) and liked far more often (0.391). Both had the same three highest smoothed watch categories. The strongest distinction is engagement intensity. [Cluster sizes, centroids and alternative k](segments.json)

## Observed-candidate ranking

M13 ranks each viewer's distinct observed standard-validation videos using only training-cutoff histories. The first observed outcome supplies binary long-view relevance; tied scores preserve exposure order. NDCG and recall average over viewers with a relevant item, while coverage and within-list category diversity include all eligible viewers. The content score combines a smoothed viewer-category watch rate (80%) with the training duration-band mean (20%). Content led at NDCG@3 of 0.46977 versus population 0.46465, cosine neighbours 0.46798 and cluster-restricted neighbours 0.46780. Content also reached 64.84% of the observed candidate catalogue. Unseen viewers can supply category interests or use population rates. Historical exposure determines which items had observed outcomes; these comparisons do not estimate causal lift. [Ranking results](ranking.json)

All M14 recipes used identical M13 groups with features rebuilt from the training cutoff. The selected recipe combines capped watch ratio (60%), long-view probability (25%) and the cluster-neighbour category/duration score (15%). Its graded watch-ratio NDCG@3 was 0.70438 versus 0.70410 using personal content in the same blend; the advantage is small. Binary long-view NDCG@3 was 0.48559. The cold-viewer slice had 66 groups and the under-10-second slice only eight. The queue preserves the top pick, can promote an underexplored category to second position with probability 0.10 and resets repeats after exhaustion. This product policy has no causal estimate from logged exposures. [Recipes and slices](hybrid.json)

## ML release checks

The release check uses schema and range assertions, a statistical effect size and supervised validation thresholds, with executable regression tests as the course's equivalent ML testing framework. It blocks invalid schemas and labels. Maximum total variation across category and duration-missing distributions measured 0.0482 between the development partitions; 0.075 warns and 0.15 blocks. The validation AP floor of 0.438 and MAE ceiling of 0.299 retain roughly half the observed improvement over the prevalence and category-mean references. Freeze these thresholds for subsequent comparisons. The first selected candidate passed on the same validation data used to set the thresholds. CI checks the compact evidence and controlled failure fixtures, while full-data evaluation and bundle saving run where the private inputs reside. [Candidate evidence](release_candidate.json)

## Prefect orchestration and recovery

The flow reads the fingerprint-checked M03 and M05 outputs, rebuilds the bounded development sample and trains the selected logistic classifier and forest regressor. An ordinary run and a rehearsal use the same task sequence.

```mermaid
flowchart TD
    A["Ingest and verify inputs"] --> B["Validate rows and encode the feature matrix"]
    A -->|Transient read error| R["Retry up to twice"]
    R --> A
    B --> C["Train both estimators"]
    C --> D["Check schema, distribution shift and validation metrics"]
    D -->|Pass or warning| E["Save a versioned candidate and verify reload"]
    A -->|Permanent input error| X["Fail the run"]
    D -->|Block| X
    E -.-> S["Success email when configured"]
    X -.-> N["Failure email when configured"]
```

In the transient rehearsal, Prefect retried the failed read after one second, ingested the data on attempt two and saved a candidate with validation AP 0.52485 and MAE 0.27080. In the permanent-error rehearsal, ingestion failed before training or saving. A subsequent rehearsal on 12 December delivered both alerts to the configured inbox. The permanent failure arrived at 18:53:00 PKT and the recovered training success at 18:54:10 PKT. A read-only inbox search verified the failure reason and the successful candidate identifier. [Workflow](../feediq/workflow.py) and [rehearsal evidence](../FeedIQ_Project_Tracker.md)

## Container and delivery evidence

The Docker build installs locked production dependencies, copies the serving code and runs Uvicorn as a non-root user. The host supplies a trusted model directory at runtime. In the M08 hosted preflight the image measured **332,892,561 bytes**. Starting with that image already present, the runner reached HTTP readiness in **3.211 seconds** and matched an HTTP prediction to its offline reference. This measurement excludes image download and does not measure the later dashboard image or public-host cold start. [Container preflight](https://github.com/Sallu6262/FEEDIQ/actions/runs/48957214439)

CI checks syntax, tests the API against fixtures and PostgreSQL, verifies recorded ML metrics, builds the frontend and starts a fresh API container for an HTTP prediction. A successful main-branch run publishes the image. On the same M09 commit, an injected failing test caused GitHub to skip the build, smoke test and publication. The later dashboard commit passed the combined workflow. A deployment-speed comparison still requires comparable manual and automated releases on the selected host. [Passing gate](https://github.com/Sallu6262/FEEDIQ/actions/runs/48964214006), [failure rehearsal](https://github.com/Sallu6262/FEEDIQ/actions/runs/48964306819) and [dashboard CI](https://github.com/Sallu6262/FEEDIQ/actions/runs/48967412322)

On 12 December the owner dispatched the training workflow on main. GitHub checked the code, fixtures, data gates, frontend and container before publishing the image. The local worker matched the successful request to its commit and ran Prefect against the private development inputs. Validation AP was 0.52485 and watch-ratio MAE was 0.27080. A fresh local process loaded the resulting candidate and returned a prediction through FastAPI. An earlier local rollback exercise restored the previous prediction and a playable clip after a media smoke check failed. The complete hosted rollout and a comparable deployment-speed measurement remain pending. [Training request](https://github.com/Sallu6262/FEEDIQ/actions/runs/48988001228)

The [Compose run on hosted Ubuntu](https://github.com/Sallu6262/FEEDIQ/actions/runs/49003760328) trained a fixture model inside a container running Prefect and its temporary server. The API loaded that exact model and a fixture ranker, with a separate PostgreSQL container and Nginx serving the built frontend. A playback event posted through the web proxy appeared in the dashboard as one like and one short skip. The workflow published the API image after these checks passed. The earlier [blocked run](https://github.com/Sallu6262/FEEDIQ/actions/runs/49003474320) omitted the required rewatch count in the smoke request. HTTP 422 prevented publication. These runs test service integration using generated inputs.

## Live session evidence

PostgreSQL serializes writes per session. Concurrent delivery of the same event advanced the revision once. A stale sequence returned HTTP 409, like toggles reconciled with observation totals, and two committed event rows survived a database restart. The real-data API replay used 15 candidate metadata records, a historical viewer with six prior observations and a new viewer. Fourteen local requests in the integration process measured 94.96 ms median and 199.67 ms p95. Peak working set was 409.10 MiB including test setup and client. A production capacity estimate needs measurements on the deployed service. [Session replay](../tests/test_sessions.py) and [persistence checks](../tests/test_store.py)

In Chromium, one submitted observation changed the dashboard to one like and one completion out of one impression. Switching profiles displayed six historical impressions and zero live impressions. With the supplied clips, a like and a later unlike recorded the same 3,003 ms across a pause. Two full passes through an 8,485 ms clip produced 16,970 ms and one rewatch. An early advance added a short skip. The desktop and compact hybrid views kept one player across mode changes, and the displayed upcoming score matched the API after the skip. [Dashboard and playback evidence](../FeedIQ_Project_Tracker.md)
