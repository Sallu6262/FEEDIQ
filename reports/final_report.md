# FeedIQ · CS351 project report

**Working report · Data preparation verified through M03**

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
