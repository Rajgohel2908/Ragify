# Ragify Reproducible Evaluation Scorecard

> [!NOTE]
> **UNREVIEWED ITEMS INCLUDED:** Run includes items with `reviewed=false`.

> [!WARNING]
> **DIRTY WORKING TREE: results not reproducible from the commit hash alone**

> [!NOTE]
> **EXPLORATORY COMPARISONS:** Evaluated 5 metric comparisons without multiple-testing correction (e.g. Bonferroni/FDR). Interpret exploratory deltas with caution.

## 1. Suite Composition & Balance

### Run 1 (h6_ab_96_before_v1_router) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h6_ab_96_after_v2_router) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h6_ab_96_before_v1_router | auto | default | 5 | `8f22ceb7` | YES (DIRTY) | `d39b2395` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h6_ab_96_after_v2_router | auto | default | 5 | `8f22ceb7` | YES (DIRTY) | `d39b2395` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h6_ab_96_before_v1_router) | Run 2 (h6_ab_96_after_v2_router) |
| :--- | :---: | :---: |
| **hit@1** | 0.9437 `[0.8873, 0.9859]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **hit@3** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **hit@5** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **hit@10** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@1** | 0.9155 `[0.8521, 0.9718]` *(n=71)* | 0.9118 `[0.8456, 0.9706]` *(n=68)* |
| **recall@3** | 0.9648 `[0.9225, 0.9930]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@5** | 0.9648 `[0.9225, 0.9930]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@10** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@20** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **precision@1** | 0.9437 `(ceiling: 1.0000)` `[0.8873, 0.9859]` *(n=71)* | 0.9265 `(ceiling: 1.0000)` `[0.8676, 0.9853]` *(n=68)* |
| **precision@3** | 0.3380 `(ceiling: 0.3756)` `[0.3239, 0.3521]` *(n=71)* | 0.3382 `(ceiling: 0.3627)` `[0.3235, 0.3578]` *(n=68)* |
| **precision@5** | 0.2028 `(ceiling: 0.2254)` `[0.1944, 0.2113]` *(n=71)* | 0.2029 `(ceiling: 0.2176)` `[0.1941, 0.2147]` *(n=68)* |
| **precision@10** | 0.1056 `(ceiling: 0.1127)` `[0.1000, 0.1127]` *(n=71)* | 0.1015 `(ceiling: 0.1088)` `[0.0971, 0.1074]` *(n=68)* |
| **precision_norm@1** | 0.9437 `[0.8873, 0.9859]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **precision_norm@3** | 0.9413 `[0.8944, 0.9789]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **precision_norm@5** | 0.9413 `[0.8944, 0.9789]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **precision_norm@10** | 0.9624 `[0.9178, 0.9930]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **context_precision_tokens@1** | 0.9437 `[0.8873, 0.9859]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **context_precision_tokens@3** | 0.3773 `[0.3522, 0.4031]` *(n=71)* | 0.3770 `[0.3545, 0.4026]` *(n=68)* |
| **context_precision_tokens@5** | 0.2381 `[0.2201, 0.2569]` *(n=71)* | 0.2398 `[0.2227, 0.2590]` *(n=68)* |
| **context_precision_tokens@10** | 0.1403 `[0.1248, 0.1552]` *(n=71)* | 0.1394 `[0.1245, 0.1552]` *(n=68)* |
| **ndcg@1** | 0.9437 `[0.8873, 0.9859]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **ndcg@3** | 0.9549 `[0.9114, 0.9882]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **ndcg@5** | 0.9549 `[0.9114, 0.9882]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **ndcg@10** | 0.9635 `[0.9255, 0.9913]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **mrr** | 0.9648 `[0.9225, 0.9930]` *(n=71)* | 0.9559 `[0.9191, 0.9926]` *(n=68)* |
| **refusal_correct** | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **gate_pass_unanswerable** | 0.4000 `[0.2000, 0.6000]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* |
| **false_refusal** | 0.0423 `[0.0000, 0.0986]` *(n=71)* | 0.0294 `[0.0000, 0.0735]` *(n=68)* |
| **abstention_precision** | 0.8000 `[0.6000, 1.0000]` *(n=15)* | 0.8000 `[0.6000, 1.0000]` *(n=15)* |
| **abstention_recall** | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **value_match** | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 1.0000 `[1.0000, 1.0000]` *(n=7)* |
| **route_accuracy** | 0.7083 `[0.6250, 0.7917]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* |
| **cache_false_hit_rate** | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 |
| :--- | :---: | :---: |
| **total** | 1839.06 ms / 2113.68 ms *(n=96)* | 1787.04 ms / 3594.52 ms *(n=96)* |
| **dense** | 56.67 ms / 76.14 ms *(n=91)* | 56.78 ms / 110.43 ms *(n=80)* |
| **lexical** | 1.14 ms / 1.89 ms *(n=91)* | 1.23 ms / 2.16 ms *(n=80)* |
| **rerank** | 1751.87 ms / 2020.12 ms *(n=91)* | 1711.67 ms / 3500.07 ms *(n=80)* |
| **generate** | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **clarification_needed** | Run 2 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **complex** | Run 1 | 7 | 1.0000 `[1.0000, 1.0000]` *(n=7)* | 1.0000 `[1.0000, 1.0000]` *(n=7)* | 0.2000 *(n=7)* | 1.0000 *(n=7)* |
| **complex** | Run 2 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **exact** | Run 1 | 43 | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 1.0000 `[1.0000, 1.0000]` *(n=37)* | 0.2108 *(n=37)* | 0.9730 *(n=37)* |
| **exact** | Run 2 | 24 | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 0.2000 *(n=22)* | 0.9545 *(n=22)* |
| **out_of_scope** | Run 2 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **semantic** | Run 1 | 42 | 0.9074 `[0.8148, 0.9815]` *(n=27)* | 0.9630 `[0.8889, 1.0000]` *(n=27)* | 0.1926 *(n=27)* | 0.9444 *(n=27)* |
| **semantic** | Run 2 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9697 *(n=33)* |
| **structured** | Run 1 | 4 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 2 | 7 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h6_ab_96_before_v1_router) — Route Accuracy: **0.7083** (Matches: 68 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 30 | 1 | 0 | 2 | 0 | **33** | 0.9091 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 4 | 4 | 0 | 0 | **8** | 0.5000 |
| **`complex`** | 4 | 0 | 0 | 5 | 0 | **9** | 0.5556 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 2 (h6_ab_96_after_v2_router) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=68)* | 0.9853 | 0.9853 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 68 | difference not distinguishable from zero |
| **precision@5** *(n=68)* | 0.2029 | 0.2029 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 68 | difference not distinguishable from zero |
| **mrr** *(n=68)* | 0.9706 | 0.9559 | +0.0147 | `[0.0000, 0.0368]` | 2 / 0 / 66 | difference not distinguishable from zero |
| **hit@5** *(n=68)* | 0.9853 | 0.9853 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 68 | difference not distinguishable from zero |
| **false_refusal** *(n=68)* | 0.0294 | 0.0294 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 68 | difference not distinguishable from zero |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 7):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=7)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 7 | difference not distinguishable from zero |
| **precision@5** *(n=7)* | 0.2000 | 0.2000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 7 | difference not distinguishable from zero |
| **mrr** *(n=7)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 7 | difference not distinguishable from zero |
| **hit@5** *(n=7)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 7 | difference not distinguishable from zero |
| **false_refusal** *(n=7)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 7 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 43):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=37)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **precision@5** *(n=37)* | 0.2108 | 0.2108 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **mrr** *(n=37)* | 0.9730 | 0.9459 | +0.0270 | `[0.0000, 0.0676]` | 2 / 0 / 35 | difference not distinguishable from zero |
| **hit@5** *(n=37)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |
| **false_refusal** *(n=37)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 37 | difference not distinguishable from zero |

#### Route Slice `semantic` (n = 42):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=24)* | 0.9583 | 0.9583 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **precision@5** *(n=24)* | 0.1917 | 0.1917 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **mrr** *(n=24)* | 0.9583 | 0.9583 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **hit@5** *(n=24)* | 0.9583 | 0.9583 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **false_refusal** *(n=24)* | 0.0833 | 0.0833 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |

#### Route Slice `structured` (n = 4):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

---

## 5. Diagnostic Failures Summary

### Run 1 (h6_ab_96_before_v1_router) — Total Failures: 12

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `34`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `39`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `85`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 2 (h6_ab_96_after_v2_router) — Total Failures: 11

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `34`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `39`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`

