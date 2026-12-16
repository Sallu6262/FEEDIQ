# FeedIQ · Personalised video ranking

CS351 Artificial Intelligence · Submission date · 16 December 2026

Live project · [https://feediq-cs351.vercel.app/](https://feediq-cs351.vercel.app/)

GitHub repository · [https://github.com/Sallu6262/FEEDIQ](https://github.com/Sallu6262/FEEDIQ)

## Introduction and problem statement

A viewer who watches eight seconds of a nine-second clip has seen almost all of it. The same eight seconds of a minute-long clip tell a different story. For our Entertainment & Media project, we built FeedIQ to decide which short video to play next using both the fraction watched and the likelihood of a long view.

We trained a classifier and a regressor on KuaiRand-Pure, grouped viewers by their past behaviour and combined the predictions with preferences from similar viewers. On the standard test set, this approach improved the ranking of the first three clips over a content baseline, raising watch NDCG@3 from 0.5823 to 0.6858. It also narrowed the range of videos recommended across viewers.

### System architecture

```mermaid
flowchart TD
    D["Private KuaiRand logs and taxonomy"] --> F["Replay of viewer histories"]
    F --> T["Training and validation"]
    T --> B["Classifier and regressor"]
    T --> R["Segment model and ranking configuration"]
    B --> A["FastAPI inference and sessions"]
    R --> A
    U["React Feed and Insights on Vercel"] -->|Session requests| A
    U -->|Video range requests| V["Supabase Storage"]
    G -->|Successful training request| W["Private Prefect training worker"]
    W -->|Verified model release| A
    A -->|Predictions, observations and queue| U
    A <-->|Session state and event transactions| P[("PostgreSQL")]
    G["GitHub Actions"] -->|Build and HTTP smoke test| I["Serving image"]
    I -->|Publish on successful main run| C["GitHub Container Registry"]
```

Vercel hosts the React interface and FastAPI service in Seoul. The browser streams each of the 15 demonstration clips from Supabase Storage. FastAPI reads and writes session data in PostgreSQL over TLS. The training machine holds the private logs. GitHub Actions tests the containerised system separately.

## Experimental methodology

We made two comparisons. First, we tested how well the models predicted individual plays. Then we used the same viewing history for every candidate in a viewer’s list and checked whether the clips they watched most appeared near the top.

```mermaid
flowchart TD
    A["Check source files and metadata joins"] --> B["Apply eligibility rules and remove within-file exact duplicates"]
    B --> C["Split standard plays by time and reserve random exposures"]
    C --> D["Replay available feedback and build pre-playback features"]
    D --> E["Train classifiers and regressors"]
    D --> F["Fit viewer segments using available training history"]
    E --> G["Compare supervised metrics on standard validation"]
    F --> H["Compare content and neighbour rankings"]
    G --> J["Compare combined scores on validation groups"]
    H --> J
    J --> K["Select models and set release thresholds"]
    K --> L["Test with Docker and GitHub Actions"]
    L --> R["Train with Prefect and verify the saved model"]
    R --> M["Stage the application and verify predictions before promotion"]
    M --> N["Evaluate standard test and random exposures"]
    N --> O["Compare viewer history, clip length and top-three rankings"]
```

## Data preparation

KuaiRand-Pure records videos shown by the platform’s usual feed and videos shown at random. We used the standard feed for model development and reserved the random exposures to see how performance changed under a different selection process. All exposed users and videos matched their metadata. The category file covered 7,583 videos, of which 12 lacked a valid first-level category. [Source audit](source_audit.json)

We kept normal videos on tab 1 with positive duration and nonnegative play time. Within each file we compared all 19 original fields and kept the first copy of any exact repeat. Doing this before adding row numbers meant that the location of a record could never make two identical rows appear different.

| Source | Raw rows | Raw repeats | Eligible rows | Eligible repeats | Retained |
|---|---:|---:|---:|---:|---:|
| Standard, Apr 8–21 | 1,141,112 | 15,609 | 806,539 | 1 | 806,538 |
| Standard, Apr 22–May 8 | 295,497 | 6,378 | 217,490 | 0 | 217,490 |
| Random exposure, Apr 22–May 8 | 1,186,059 | 10 | 1,129,651 | 0 | 1,129,651 |
| Total | 2,622,668 | 21,997 | 2,153,680 | 1 | 2,153,679 |

### How much did duplicates matter?

Of the 21,997 repeated rows in the raw files, only one met the eligibility rules. It came from the April 8–21 standard log. Removing it changed the mean capped watch ratio by 0.000022 percentage points. The table uses additional decimal places to show the size of that change.

| Early standard log | Before (%) | After (%) | Change (percentage points) |
|---|---:|---:|---:|
| Like rate | 2.1631936 | 2.1631963 | +0.0000027 |
| Long-view rate | 39.2291011 | 39.2290258 | −0.0000753 |
| Completion rate | 17.9392441 | 17.9392663 | +0.0000222 |
| Mean capped watch ratio | 37.1327953 | 37.1327733 | −0.0000220 |
| Under-two-second rate | 22.2326509 | 22.2326784 | +0.0000276 |

We counted a completion when play time reached the clip’s duration. To calculate the capped watch ratio, we divided play time by duration and limited each result to one before averaging. That way, a replay of one video could not offset an immediate skip of another. The other two logs had identical engagement rates before and after deduplication. [Engagement audit](engagement_audit.json)

### Dataset limitations

KuaiRand-Pure records timestamps but provides no unique impression ID. Two genuine views could share all 19 fields. We therefore limited deduplication to exact matches within the same file and retained identical rows across files.

The dataset defines a long view as watching at least 18 seconds or reaching the end of a shorter clip. In 4,147 retained rows (0.193%), the source marked a long view although play time fell short. We kept the supplied label for classification and calculated watch ratios and completions from the recorded times. The logs do not explain the discrepancy. [KuaiRand field definitions](https://github.com/chongminggao/KuaiRand#description-of-the-fields-in-log_xxxcsv)

## Evaluation design

We sorted the 1,024,028 eligible standard exposures by time and split them approximately 85% for training, 5% for validation and 10% for testing. Validation began on 26 April 2022 at 05:29:52.758 UTC and testing on 30 April at 13:30:38.166 UTC. At each boundary, all records from the same millisecond went into the later group.

| Exposure group | Rows | Long-view prevalence | Unseen viewer rows | Unseen video rows |
|---|---:|---:|---:|---:|
| Standard train | 870,423 | 39.04% | 0 | 0 |
| Standard validation | 51,202 | 35.22% | 1,109 | 30 |
| Standard test | 102,403 | 34.99% | 4,154 | 54 |
| Random, all reserved | 1,129,651 | 8.75% | 41,485 | 47,377 |
| Random, final evaluation subset | 757,196 | 8.95% | 33,553 | 31,651 |

The last row is a subset of the preceding row. The final random sample includes only exposures from the start of the standard test period onward. We checked for matches on viewer, video and timestamp across the two sources and found none. We excluded all random exposures from fitting and model selection. [Split counts and overlap checks](evaluation_splits.json)

The distinction between an unfamiliar viewer and an empty viewing history matters here. A viewer absent from training may have watched several videos by the time we score a later interaction. We report these groups separately. Only 54 standard test exposures involved videos absent from training, so the corresponding estimates are particularly uncertain.

## Features available before playback

We used the candidate’s category and duration alongside the viewer’s past activity. The model sees how many clips the viewer has seen overall and in that category, the average fraction watched and the category’s watch and like rates. Counts distinguish an empty history from a history of immediate skips.

The 6,956 distinct training videos supplied 38 category indicators and a median duration of 80.1125 seconds. An unseen category has its own indicator. When duration is missing, the model uses the training median and a missing-value flag. All eligible logged durations agreed with the catalogue to the millisecond.

A single full watch would give a raw category average of 100%. To reduce that early swing, we give the population rate the weight of five observations. For example, with a category average of 40%, one full watch raises the estimate to (5 × 0.40 + 1) / 6 = 50%. We use the overall rate when a category has no history.

### When feedback becomes available

We approximated the arrival of feedback by adding play time to the start timestamp. A clip started at 10:00:00 and watched for eight seconds can first affect a prediction after 10:00:08. A second clip shown at 10:00:05 therefore sees no feedback from that play. The logs lack separate timestamps for likes and pauses, so this timing is an approximation.

Population rates stop updating when validation begins. Individual histories continue to use earlier completed standard plays. We score random exposures against those histories without using their outcomes as feedback. The offline replay and the API share the same feature calculations. [Feature definitions](../feediq/features.py) · [Training statistics](feature_contract.json)

### Training sample

We used the last 50,000 standard training exposures for the supervised experiments. Four were still playing at the validation boundary, leaving 49,996 examples. We compared every model on the next 10,000 validation exposures, roughly one day of activity. The larger training partition supplied the historical profiles. [Baseline experiment](development_baseline.json)

## Supervised model comparison

### Predicting a long view

We selected the classifier by average precision (AP) because the feed ranks clips by their predicted scores. AP rewards models that place positive examples early in the list. F1 describes a different decision, where a threshold turns each probability into a yes or no. We tuned those thresholds on validation data.

| Classifier | Train AP | Validation AP | Validation ROC-AUC | Validation F1 |
|---|---:|---:|---:|---:|
| Constant prevalence | 0.36791 | 0.35200 | 0.50000 | 0.52071 |
| Logistic regression | 0.54673 | 0.52485 | 0.67867 | 0.56346 |
| Decision tree | 0.54958 | 0.50045 | 0.66307 | 0.55501 |
| Random forest | 0.57461 | 0.52350 | 0.67737 | 0.56584 |

The random forest had the best training AP and a small lead in validation F1. Its AP dropped by 0.05111 between training and validation, more than twice the drop for logistic regression. That gap suggests some overfitting. We chose logistic regression because it had the highest validation AP and the lowest Brier score (0.20754), a measure of probability error. [Classifier results](classification.json)

### Predicting the fraction watched

We chose the regressor with the lowest mean absolute error (MAE). Root mean squared error (RMSE) gives greater weight to large mistakes. Both metrics use a watch ratio between zero and one.

| Regressor | Train MAE | Validation MAE | Validation RMSE | Validation R² |
|---|---:|---:|---:|---:|
| Training mean | 0.34321 | 0.33735 | 0.37888 | −0.00691 |
| Category mean | 0.33344 | 0.32631 | 0.37145 | 0.03223 |
| Linear regression | 0.29418 | 0.28013 | 0.34011 | 0.18864 |
| Decision tree | 0.28002 | 0.27346 | 0.33882 | 0.19476 |
| Random forest | 0.27240 | 0.27080 | 0.33481 | 0.21375 |

The category mean barely improved on a single average for everyone. Both baselines underfit the differences between viewers. Linear regression reduced the error by 4.62 percentage points of clip duration relative to the category mean. The random forest gained another 0.93 points and had similar training and validation errors. Even so, it explained only about 21% of the variation in the validation sample. [Regression results](regression.json)

We used logistic regression with standardised inputs and a 40-tree regression forest with a maximum depth of 10 and at least 25 examples per leaf in the deployed model. [Training code](../feediq/workflow.py)

## Viewer clustering

At the training cutoff, 22,260 viewers had at least five completed observations and 3,205 had fewer. We fitted K-means to the first group using standardised values for log exposure count, average watch ratio, like rate and smoothed watch and like rates by category.

We tried two to five clusters. On a fixed sample of 2,000 viewers, two clusters had a silhouette score of 0.635. The other choices scored below 0.06. Repeating the two-cluster fit with different seeds gave an adjusted Rand index of 1.0, meaning the assignments agreed. [Clustering results](segments.json)

| Segment | Viewers | Mean watch ratio | Mean like rate |
|---|---:|---:|---:|
| 0 | 21,684 | 38.9% | 1.4% |
| 1 | 576 | 52.4% | 39.1% |

Both groups ranked categories 17, 33 and 8 highest, in that order. The clearest difference was how often the smaller group liked a clip.

## Choosing a ranking method

We compared 24,687 viewer–video pairs from 3,213 validation viewers. Each viewer had seen at least five distinct clips. The content baseline gives 80% of its score to category preference and 20% to the average watch ratio for clips of similar length. Its long-view NDCG@3 was 0.46977. The population, nearest-neighbour and within-cluster alternatives scored 0.46465, 0.46798 and 0.46780. [Baseline rankings](ranking.json)

Normalised discounted cumulative gain at three (NDCG@3) gives more credit for placing a relevant clip first than third. We used the fraction watched as the relevance score when choosing the final ranking method. The long-view version uses the binary label instead.

The best combination gave 60% weight to predicted watch ratio, 25% to long-view probability and 15% to the category and duration signal. For category preference, it averages up to 15 positively similar viewers from the same cluster, weighting each by cosine similarity. When no suitable neighbours are available, it uses the viewer’s own smoothed estimate.

Watch NDCG@3 reached 0.70438 with cluster neighbours, 0.70426 with unrestricted neighbours and 0.70410 with personal preferences. The margin was small. Increasing the personal signal’s weight to 40% reduced the score to 0.69071. [Ranking experiments](hybrid.json)

## Automated model tests

Our automated tests check both input data and model output. A category count cannot exceed the viewer’s total count, a watch ratio must lie between zero and one, and the evaluation sample must contain both classes. The tests also reject missing fields, non-finite predictions and invalid labels. [Validation code](../feediq/gates.py) · [Failure cases](../tests/test_gates.py)

| Release check | Measured | Decision rule |
|---|---:|---|
| Long-view average precision | 0.52485 | Block below 0.438 |
| Watch-ratio MAE | 0.27080 | Block above 0.299 |
| Maximum total variation | 0.04821 | Warn above 0.075 and block above 0.15 |

To check for drift, we compared the training and validation distributions of category and missing duration. For each distribution we summed the absolute differences in proportions and divided by two. The larger distance was 0.04821, below the warning level.

We set the performance thresholds to preserve roughly half of the improvement over the constant classifier and category-mean regressor. Since we chose the limits on the same validation sample, the first pass establishes a reference for subsequent releases. The held-out evaluation provides the independent performance comparison. [Thresholds](gate_limits.json) · [Recorded measurements](release_candidate.json)

## Prefect training and recovery

The Prefect flow reads the cleaned interactions and precomputed histories, checks the source hashes, and rebuilds the training and validation samples. It validates the rows and encodes categories and numeric features in the same column order used by FastAPI. It then fits the classifier and regressor and checks their validation predictions. [Prefect workflow](../feediq/workflow.py)

```mermaid
flowchart TD
    A["Ingest and verify inputs"] --> B["Validate and encode features"]
    A -->|Transient read error| R["Retry up to twice"]
    R --> A
    B --> C["Train both estimators"]
    C --> D["Test for drift and measure AP and MAE"]
    D -->|Pass or warning| E["Save and reload the model"]
    A -->|Permanent input error| X["Fail the run"]
    D -->|Block| X
    E -.-> S["Success email if enabled"]
    X -.-> N["Failure email if enabled"]
```

A passing run saves both models with a manifest containing the feature definitions, software versions, model checksum, metrics and reference predictions. The SHA-256 hash of that manifest identifies the version. A fresh load must reproduce the reference predictions. [Model storage and verification](../feediq/bundle.py)

We simulated a temporary read failure. Prefect waited one second, succeeded on the second attempt and saved the model without a manual restart. A permanent input error stopped the flow before training. With email alerts enabled, the failure message arrived at 18:53:00 PKT on 12 December and the recovered run’s success message arrived at 18:54:10. [Run records](https://github.com/Sallu6262/FEEDIQ/blob/main/FeedIQ_Project_Tracker.md)

## Docker and continuous integration

The Dockerfile uses a slim Python 3.12 base. A build stage installs locked dependencies. A separate training stage adds Prefect, while the serving image contains the runtime environment, FastAPI code, database migration and baseline metadata. Uvicorn runs as a non-root user. We mount the selected model and ranking files read-only, so the same image can serve different verified versions. [Dockerfile](../Dockerfile)

In the first hosted container test, the image occupied 332,892,561 bytes. With the image already on the runner, the API reached readiness in 3.211 seconds and reproduced the offline prediction. That timing excludes the download. [Container test](https://github.com/Sallu6262/FEEDIQ/actions/runs/48957214439)

### What happens on a push

GitHub Actions checks Python syntax, runs unit and API tests with a temporary PostgreSQL database and checks the saved validation metrics against the release limits. It then builds the React site and API image and compares an HTTP prediction from a fresh container with a reference result. Private training data stay on the training machine. The hosted tests use small generated datasets. [Checks](../.github/workflows/checks.yml) · [Container workflow](../.github/workflows/container.yml)

| Compose service | Role in the integration test |
|---|---|
| Prefect training | Fits a model on generated data and saves the version for the API. |
| PostgreSQL | Stores the sample profiles, catalogue and playback events. |
| FastAPI | Loads the saved model and serves predictions and sessions. |
| Nginx | Serves the compiled site and forwards API requests. |

The Docker Compose test sends a like and an advance after 500 ms through Nginx. The session must report one like and one short skip. A successful run on main publishes the image to GitHub Container Registry under its commit identifier. [Compose configuration](../compose.yaml) · [End-to-end test](../scripts/check-compose.sh)

### Failures caught before publication

We deliberately failed a unit test and confirmed that the build and publication steps were skipped. In a separate run, a playback request omitted the rewatch count. FastAPI returned HTTP 422 and the workflow stopped. After we supplied the field, the same sequence passed. [Injected failure](https://github.com/Sallu6262/FEEDIQ/actions/runs/48964306819) · [Rejected event](https://github.com/Sallu6262/FEEDIQ/actions/runs/49003474320) · [Successful Compose run](https://github.com/Sallu6262/FEEDIQ/actions/runs/49003760328)

## Continuous delivery and rollback

Training starts when the repository owner requests a run on main. After the GitHub checks pass, a worker on the private machine verifies that its local commit matches the request. It runs Prefect, packages the model with the segment and ranking files, and records the model version and archive checksum. [Training trigger](../.github/workflows/training.yml) · [Worker](../feediq/training_worker.py)

On 12 December we first tested the training request through a local FastAPI prediction. A later request for commit `94b20c1` ran the full deployment. The worker staged the compiled site and the Python service on Vercel with the model outside the public directory. It compared predictions for known and missing duration with the offline results and opened a database-backed session before assigning the public domain. [First request](https://github.com/Sallu6262/FEEDIQ/actions/runs/48988001228) · [Deployment run](https://github.com/Sallu6262/FEEDIQ/actions/runs/49006335752)

### Deployment time

We timed two releases of the same model from the start of the frontend build to the point when the deployment became public. Both included staging, project linking, a cached Vercel build, verification and promotion. We excluded training, queue time and delays between manual steps.

| Build through promotion of the same candidate | Elapsed time |
|---|---:|
| Automated worker | 90.08 s |
| Equivalent CLI commands run together | 81.27 s |

The automated release took 8.81 seconds longer. The command-line trial ran second and reused files already uploaded. With only one pair of runs, we cannot attribute the difference to automation. The benefit we observed was that every automated release had to pass the same checks before it reached viewers.

### Rollback and runtime compatibility

Our first staging attempt failed because the hosted Python patch version differed from the training environment. The loader now requires matching Python major and minor versions and exact numerical library versions. When the Python patch differs, it also checks saved predictions. In a rollback test, the previous model became ready in 8.12 seconds. Restoring the selected model took 7.81 seconds. [Release history](https://github.com/Sallu6262/FEEDIQ/blob/main/FeedIQ_Project_Tracker.md)

On 16 December we deployed the interface and session policy with the same model, `01eea552`. The staging checks compared the compiled assets, tested the five topic choices and opened both historical profiles. The previous deployment remains available for rollback. [GitHub Actions run](https://github.com/Sallu6262/FEEDIQ/actions/runs/49864972685) · [Promotion checks](../feediq/promote.py)

## Serving predictions with FastAPI

FastAPI loads the model once when each application instance starts. It verifies the manifest, the model checksum and the feature order before accepting predictions. Each request log records the method, route pattern, status, elapsed time and model version. [API implementation](../feediq/api.py)

| Public endpoint | Input and result |
|---|---|
| GET /api/health | Returns readiness and the loaded model version. |
| GET /api/model-info | Reports validation metrics, runtime versions and model checksum. |
| POST /api/predict | Takes a JSON object with a numeric category ID and optional duration in milliseconds. |
| POST /api/predict-batch | Accepts a UTF-8 CSV upload with up to 1,000 rows. |
| POST /api/sessions | Opens a personalised queue from a profile or starting interests. |

The standalone prediction endpoints use an empty viewer history. For category 17 and a duration of 8,485 ms, the live JSON and CSV requests returned identical results. The model estimated a 68.1% watch ratio, 5.78 capped seconds and a 40.05% chance of a long view. A missing duration produced a null value for expected seconds. A negative duration and a CSV file with an invalid header each returned HTTP 422.

### Recording a play

The app sends cumulative watch time, likes, rewatches and advances to the session’s events endpoint. PostgreSQL serialises writes within a session. Retrying the same event concurrently advanced the revision only once. An out-of-order event returned HTTP 409. Two committed events survived a database restart. [Session tests](../tests/test_sessions.py) · [Storage tests](../tests/test_store.py)

In a local replay with 15 clips and two viewer profiles, the median response time over 14 requests was 94.96 ms. The 95th percentile was 199.67 ms. Peak memory use was 409.10 MiB including the test client and setup.

### The first five impressions

For a new viewer who selects a topic, we first score the 15 videos and choose the highest-scoring match. With several interests, the best score across those topics wins. If the viewer leaves the choice open or no clip matches, we use the overall leader. A returning viewer starts with their recorded history.

After the opening clip, every eligible category competes for the next position. For a category with smoothed affinity p after n observed impressions, we use this temporary preference.

p + (1 − p) × 0.5 × max(0, 1 − n/5)

At the start, this moves the category preference halfway towards one. Each observed impression removes one fifth of that adjustment. A like, a replay and an advance on the same impression count once. After five impressions the adjustment is zero. [Session logic](../feediq/sessions.py) · [Category scoring](../feediq/ranking.py)

## Feed and Insights

The viewer chooses a profile and, for a new viewer, an optional topic. Feed shows the current video and its predictions. Opening Insights pauses playback and records the time watched so far. Switching back resumes the same impression. We captured these examples on the public site in Chrome using desktop and phone-sized viewports.

![FeedIQ opening screen with a new viewer and no preference](screenshots/start.png)

**Figure 1. Starting a session.** With “No preference” selected, the first clip is the overall leader. The button in the upper right switches between light and dark mode.

![Historical viewer 0 selected with history in use](screenshots/viewer.png)

**Figure 2. Historical profiles.** Viewer 0 has six previous impressions. Viewer 114 has 71 impressions and 34 likes. Insights keeps these totals separate from activity in the current session.

![New viewer choosing Sports as the opening topic](screenshots/topic.png)

**Figure 3. Choosing Sports.** The five topics correspond to the categories represented in the demonstration catalogue, which contains three clips per topic.

### The first recommendation

![Desktop Feed playing the leading Sports video](screenshots/desktop-feed.png)

**Figure 4. A Sports session.** Basketball had the highest score among the Sports clips at 0.49821. Funny animals scored 0.59214 overall, but the viewer’s topic choice gave Basketball the opening position.

We started a fresh session for each choice and compared its first video with the scores of the other candidates. The difference between the Pets and No preference rows shows how the starting interest affects the score of the same clip.

| Topic | Opening clip | Score |
|---|---|---:|
| Animation | Cartoon adventure | 0.52069 |
| Comedy | Funny situation | 0.61317 |
| Music | Instrumental performance | 0.38698 |
| Pets | Funny animals | 0.61959 |
| Sports | Basketball | 0.49821 |
| No preference | Funny animals | 0.59214 |

### Playback on a phone-sized screen

![Phone-sized dark Feed playing Funny animals](screenshots/mobile-feed.png)

**Figure 5. Feed in dark mode.** The viewer can pause, change the sound, like a video or move on. An upward swipe has the same effect as Next.

![Dark Insights on a mobile viewport](screenshots/mobile-insights.png)

**Figure 6. Insights in dark mode.** The prediction for Playful dogs appears above the activity table. The viewer can return to Feed from the bottom of the screen.

### Interpreting predictions and observations

![Current video prediction with expected seconds and probability](screenshots/prediction.png)

**Figure 7. Predicted viewing time.** For Playful dogs, 55.5% of 26.6 seconds gives about 14.8 seconds of expected watch time. The 38.2% figure estimates the probability of reaching the long-view threshold, which is 18 seconds for this clip.

![Session totals alongside the five strongest smoothed category affinities](screenshots/activity.png)

**Figure 8. Three impressions in one session.** The viewer spent 18.2 seconds watching, liked one clip and skipped another. Two full plays of the 8.485-second Pets clip account for 16.97 seconds, one completion and one rewatch. We count a short skip when the viewer advances before three seconds or the end of the clip, whichever comes first.

The bars show the five highest smoothed watch ratios across the 38 training categories. For example, category 17 (Pets) has an affinity of 53.6%. The bar reflects recorded behaviour and the population prior. We apply the temporary topic adjustment separately when calculating the queue.

### Recommendation scores

![Ranked upcoming clips with predictions and scores](screenshots/queue.png)

**Figure 9. The next recommendation.** Unexpected funny ending leads the queue. Its score is about 0.518 using the displayed values, calculated as 0.60 × 0.587 + 0.25 × 0.436 + 0.15 × 0.378. The server ranks clips using full precision, so two scores that look equal after rounding can have different positions.

The current clip stays in place as each observation changes the remaining scores. Played clips return only after the available list runs out. On 10% of eligible queue calculations, the second slot can go to a less frequently seen category. This gives the viewer a chance to try something different while preserving the highest-ranked next choice. [Queue implementation](../feediq/hybrid.py)

## Performance on held-out exposures

After choosing the models and ranking weights, we evaluated the deployed version on 102,403 standard test exposures and 757,196 random exposures from the same period. We checked the feature file checksum and reconciled the group sizes with the original split. Each prediction used only earlier available feedback. [Evaluation code](../feediq/evaluate.py) · [Full results](final_evaluation.json)

| Cohort | Standard rows | Standard AP ↑ | Standard MAE ↓ | Random rows | Random AP ↑ | Random MAE ↓ |
|---|---:|---:|---:|---:|---:|---:|
| All exposures | 102,403 | 0.5213 | 0.2788 | 757,196 | 0.1628 | 0.2745 |
| Viewer absent from training | 4,154 | 0.5157 | 0.3097 | 33,553 | 0.1575 | 0.3092 |
| Video absent from training | 54 | 0.2535 | 0.2996 | 31,651 | 0.1311 | 0.2780 |
| No prior feedback | 588 | 0.5080 | 0.3277 | 11,412 | 0.1232 | 0.3161 |
| 5–15 seconds | 13,758 | 0.5233 | 0.3110 | 80,837 | 0.2088 | 0.3263 |
| Over 15 through 30 seconds | 16,771 | 0.5173 | 0.3262 | 100,792 | 0.1593 | 0.3327 |

The proportion of long views fell from 34.99% in the standard feed to 8.95% in the random sample. This helps explain why average precision fell so sharply. A constant score would have achieved AP of 0.3499 and 0.0895 respectively. ROC-AUC changed less, from 0.6852 to 0.6758.

On the standard test set, the average absolute error was 27.88 percentage points of clip duration. RMSE was 0.3393 on standard exposures and 0.3116 on random exposures. The groups in the table overlap. A short clip can also be a viewer’s first exposure.

### The first impression

The weakest result came from the 11,412 random exposures where the viewer had no prior feedback. ROC-AUC was 0.4933 and average precision was 0.1232, slightly below the long-view rate of 0.1277. For this group the model offered little guidance on which clip to show first. Asking for an initial topic gives viewers direct control over that choice.

### Short clips

Both short-video groups had higher MAE than the overall result in each sample. For clips longer than 15 seconds and up to 30 seconds, the standard test MAE was 0.3262. This is about 4.7 percentage points higher than the overall error, even though the model knows the duration.

## Ranking the first three clips

We compared the content baseline with the combined model for viewers who saw at least five distinct clips. We kept the first outcome for each viewer–clip pair and scored all candidates from the same history at the training cutoff. This prevents a clip watched earlier in the test period from influencing the score of another clip in the same list.

The standard test contained 74,434 pairs across 7,699 viewers. The random test contained 752,489 pairs across 24,595 viewers. Every viewer had some positive watch time. Long-view NDCG and recall use the 6,854 standard and 15,755 random groups with at least one long view. Recall@3 measures the share of those long views captured by the first three positions.

| Exposure group and ranker | Watch NDCG@3 ↑ | Long-view NDCG@3 ↑ | Recall@3 ↑ | Catalogue coverage |
|---|---:|---:|---:|---:|
| Standard, content | 0.5823 | 0.4577 | 0.3945 | 63.43% |
| Standard, cluster hybrid | 0.6858 | 0.4796 | 0.4079 | 59.16% |
| Random, content | 0.4717 | 0.2105 | 0.1842 | 80.50% |
| Random, cluster hybrid | 0.6145 | 0.2369 | 0.2045 | 67.51% |

On standard exposures, watch NDCG@3 rose from 0.5823 to 0.6858. The improvement was larger on random exposures, from 0.4717 to 0.6145. Catalogue coverage fell in both groups. In the random sample, the share of distinct videos appearing in at least one top three fell from 80.50% to 67.51%.

The top three recommendations still contained a wider mix of categories per viewer. In the random sample the average number of distinct categories per list rose from 2.47 to 2.77. A system can therefore show each viewer a wider mix of topics while drawing from a smaller pool of videos overall.

## Conclusions and future work

Combining viewing predictions with category preferences consistently placed clips with higher observed watch ratios nearer the top. The small validation difference between the three hybrid methods makes it difficult to credit clustering alone for that improvement.

The logs tell us what people watched among the videos they were shown. They cannot tell us how the same people would have responded to a different feed. The 15 demonstration clips also come from a different catalogue. A useful next experiment would compare topic-based and unrestricted openings for consenting new viewers, measuring early skips, watch time and catalogue coverage over the first five impressions.

We would also retrain on a larger chronological window and test on a later period, with particular attention to short clips and viewers with little history. Measuring cold starts and concurrent sessions on the hosted service would help establish how many viewers it can support.
