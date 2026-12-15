# Ragify Reproducible Evaluation Scorecard

> [!NOTE]
> **UNREVIEWED ITEMS INCLUDED:** Run includes items with `reviewed=false`.

> [!WARNING]
> **DIRTY WORKING TREE: results not reproducible from the commit hash alone**

> [!NOTE]
> **EXPLORATORY COMPARISONS:** Evaluated 5 metric comparisons without multiple-testing correction (e.g. Bonferroni/FDR). Interpret exploratory deltas with caution.

## 1. Suite Composition & Balance

### Run 1 (h2_ab_96_before_legacy) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h2_ab_96_after_calibrated) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h2_ab_96_before_legacy | auto | default | 5 | `29c3dca7` | YES (DIRTY) | `15d2ef58` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h2_ab_96_after_calibrated | auto | default | 5 | `29c3dca7` | YES (DIRTY) | `15d2ef58` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h2_ab_96_before_legacy) | Run 2 (h2_ab_96_after_calibrated) |
| :--- | :---: | :---: |
| **hit@1** | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* |
| **hit@3** | 0.9583 `[0.9028, 1.0000]` *(n=72)* | 0.9861 `[0.9583, 1.0000]` *(n=72)* |
| **hit@5** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=72)* |
| **hit@10** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=72)* |
| **recall@1** | 0.6736 `[0.5625, 0.7847]` *(n=72)* | 0.9167 `[0.8611, 0.9722]` *(n=72)* |
| **recall@3** | 0.9375 `[0.8819, 0.9792]` *(n=72)* | 0.9722 `[0.9375, 1.0000]` *(n=72)* |
| **recall@5** | 0.9722 `[0.9375, 1.0000]` *(n=72)* | 0.9792 `[0.9514, 1.0000]` *(n=72)* |
| **recall@10** | 0.9722 `[0.9375, 1.0000]` *(n=72)* | 0.9792 `[0.9514, 1.0000]` *(n=72)* |
| **recall@20** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9931 `[0.9792, 1.0000]` *(n=72)* |
| **precision@1** | 0.6944 `(ceiling: 1.0000)` `[0.5833, 0.8056]` *(n=72)* | 0.9444 `(ceiling: 1.0000)` `[0.8889, 0.9861]` *(n=72)* |
| **precision@3** | 0.3333 `(ceiling: 0.3796)` `[0.3102, 0.3519]` *(n=72)* | 0.3426 `(ceiling: 0.3796)` `[0.3241, 0.3611]` *(n=72)* |
| **precision@5** | 0.2083 `(ceiling: 0.2278)` `[0.1972, 0.2194]` *(n=72)* | 0.2083 `(ceiling: 0.2278)` `[0.2000, 0.2167]` *(n=72)* |
| **precision@10** | 0.1042 `(ceiling: 0.1139)` `[0.0986, 0.1097]` *(n=72)* | 0.1042 `(ceiling: 0.1139)` `[0.1000, 0.1084]` *(n=72)* |
| **precision_norm@1** | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* |
| **precision_norm@3** | 0.9144 `[0.8542, 0.9653]` *(n=72)* | 0.9491 `[0.9051, 0.9861]` *(n=72)* |
| **precision_norm@5** | 0.9491 `[0.9074, 0.9861]` *(n=72)* | 0.9560 `[0.9190, 0.9861]` *(n=72)* |
| **precision_norm@10** | 0.9491 `[0.9074, 0.9861]` *(n=72)* | 0.9560 `[0.9190, 0.9861]` *(n=72)* |
| **context_precision_tokens@1** | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* |
| **context_precision_tokens@3** | 0.3947 `[0.3559, 0.4289]` *(n=72)* | 0.4110 `[0.3824, 0.4396]` *(n=72)* |
| **context_precision_tokens@5** | 0.2731 `[0.2480, 0.2979]` *(n=72)* | 0.2564 `[0.2367, 0.2760]` *(n=72)* |
| **context_precision_tokens@10** | 0.1577 `[0.1409, 0.1738]` *(n=72)* | 0.1400 `[0.1241, 0.1558]` *(n=72)* |
| **ndcg@1** | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* |
| **ndcg@3** | 0.8394 `[0.7775, 0.8989]` *(n=72)* | 0.9662 `[0.9268, 0.9949]` *(n=72)* |
| **ndcg@5** | 0.8551 `[0.7991, 0.9080]` *(n=72)* | 0.9695 `[0.9357, 0.9949]` *(n=72)* |
| **ndcg@10** | 0.8551 `[0.7991, 0.9080]` *(n=72)* | 0.9695 `[0.9357, 0.9949]` *(n=72)* |
| **mrr** | 0.8194 `[0.7512, 0.8843]` *(n=72)* | 0.9681 `[0.9319, 0.9931]` *(n=72)* |
| **refusal_correct** | 0.3500 `[0.1500, 0.5500]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **gate_pass_unanswerable** | 0.6500 `[0.4500, 0.8500]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* |
| **false_refusal** | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0694 `[0.0139, 0.1250]` *(n=72)* |
| **abstention_precision** | 1.0000 `[1.0000, 1.0000]` *(n=7)* | 0.6667 `[0.4444, 0.8889]` *(n=18)* |
| **abstention_recall** | 0.3500 `[0.1500, 0.5500]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **value_match** | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.0000 `[0.0000, 0.0000]` *(n=3)* |
| **route_accuracy** | 0.6771 `[0.5833, 0.7708]` *(n=96)* | 0.6771 `[0.5833, 0.7708]` *(n=96)* |
| **cache_false_hit_rate** | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 |
| :--- | :---: | :---: |
| **total** | 67.17 ms / 79.74 ms *(n=96)* | 3454.63 ms / 7399.03 ms *(n=96)* |
| **dense** | 42.73 ms / 49.69 ms *(n=92)* | 45.11 ms / 71.19 ms *(n=92)* |
| **lexical** | 1.05 ms / 1.78 ms *(n=92)* | 1.08 ms / 1.93 ms *(n=92)* |
| **rerank** | 0.0 ms / 0.0 ms *(n=92)* | 3384.46 ms / 7400.8 ms *(n=92)* |
| **generate** | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **complex** | Run 1 | 5 | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 0.2000 *(n=5)* | 1.0000 *(n=5)* |
| **complex** | Run 2 | 5 | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 0.2000 *(n=5)* | 1.0000 *(n=5)* |
| **exact** | Run 1 | 43 | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 0.2108 *(n=37)* | 0.8401 *(n=37)* |
| **exact** | Run 2 | 43 | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 0.2108 *(n=37)* | 1.0000 *(n=37)* |
| **semantic** | Run 1 | 45 | 0.9333 `[0.8500, 1.0000]` *(n=30)* | 0.9667 `[0.9000, 1.0000]` *(n=30)* | 0.2067 *(n=30)* | 0.7639 *(n=30)* |
| **semantic** | Run 2 | 45 | 0.9500 `[0.9000, 1.0000]` *(n=30)* | 1.0000 `[1.0000, 1.0000]` *(n=30)* | 0.2067 *(n=30)* | 0.9233 *(n=30)* |
| **structured** | Run 1 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 2 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h2_ab_96_before_legacy) — Route Accuracy: **0.6771** (Matches: 65 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 30 | 1 | 0 | 2 | 0 | **33** | 0.9091 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 2 (h2_ab_96_after_calibrated) — Route Accuracy: **0.6771** (Matches: 65 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 30 | 1 | 0 | 2 | 0 | **33** | 0.9091 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=72)* | 0.9722 | 0.9792 | -0.0069 | `[-0.0417, 0.0208]` | 1 / 1 / 70 | difference not distinguishable from zero |
| **precision@5** *(n=72)* | 0.2083 | 0.2083 | +0.0000 | `[-0.0083, 0.0083]` | 1 / 1 / 70 | difference not distinguishable from zero |
| **mrr** *(n=72)* | 0.8194 | 0.9681 | -0.1486 | `[-0.2165, -0.0847]` | 2 / 20 / 50 | variant A lower than variant B |
| **hit@5** *(n=72)* | 0.9861 | 1.0000 | -0.0139 | `[-0.0417, 0.0000]` | 0 / 1 / 71 | difference not distinguishable from zero |
| **false_refusal** *(n=72)* | 0.0000 | 0.0694 | -0.0694 | `[-0.1250, -0.0139]` | 0 / 5 / 67 | variant A lower than variant B |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 5):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **precision@5** *(n=5)* | 0.2000 | 0.2000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **mrr** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **hit@5** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **false_refusal** *(n=5)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 43):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=37)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **precision@5** *(n=37)* | 0.2108 | 0.2108 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **mrr** *(n=37)* | 0.8401 | 1.0000 | -0.1599 | `[-0.2545, -0.0721]` | 0 / 10 / 27 | variant A lower than variant B |
| **hit@5** *(n=37)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **false_refusal** *(n=37)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |

#### Route Slice `semantic` (n = 45):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=30)* | 0.9333 | 0.9500 | -0.0167 | `[-0.1000, 0.0500]` | 1 / 1 / 28 | difference not distinguishable from zero |
| **precision@5** *(n=30)* | 0.2067 | 0.2067 | +0.0000 | `[-0.0200, 0.0200]` | 1 / 1 / 28 | difference not distinguishable from zero |
| **mrr** *(n=30)* | 0.7639 | 0.9233 | -0.1594 | `[-0.2751, -0.0578]` | 2 / 10 / 18 | variant A lower than variant B |
| **hit@5** *(n=30)* | 0.9667 | 1.0000 | -0.0333 | `[-0.1000, 0.0000]` | 0 / 1 / 29 | difference not distinguishable from zero |
| **false_refusal** *(n=30)* | 0.0000 | 0.1667 | -0.1667 | `[-0.3000, -0.0333]` | 0 / 5 / 25 | variant A lower than variant B |

#### Route Slice `structured` (n = 3):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

---

## 5. Diagnostic Failures Summary

### Run 1 (h2_ab_96_before_legacy) — Total Failures: 14

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `29`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 2 (h2_ab_96_after_calibrated) — Total Failures: 13

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `34`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `39`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `86`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `87`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `88`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`

