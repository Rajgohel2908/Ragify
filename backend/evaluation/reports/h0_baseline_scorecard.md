# Ragify Reproducible Evaluation Scorecard

> [!NOTE]
> **UNREVIEWED ITEMS INCLUDED:** Run includes items with `reviewed=false`.

> [!WARNING]
> **DIRTY WORKING TREE: results not reproducible from the commit hash alone**

> [!NOTE]
> **EXPLORATORY COMPARISONS:** Evaluated 5 metric comparisons without multiple-testing correction (e.g. Bonferroni/FDR). Interpret exploratory deltas with caution.

> [!IMPORTANT]
> **LLM-JUDGED METRICS:** Faithfulness and Answer Relevance are **LLM-judged, uncalibrated**.

## 1. Suite Composition & Balance

### Run 1 (h0_baseline_retrieval_auto) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h0_baseline_live_generate) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h0_baseline_retrieval_auto | auto | default | 5 | `1256440a` | YES (DIRTY) | `5335e6df` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h0_baseline_live_generate | auto | default | 5 | `1256440a` | YES (DIRTY) | `5335e6df` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h0_baseline_retrieval_auto) | Run 2 (h0_baseline_live_generate) |
| :--- | :---: | :---: |
| **hit@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.6528 `[0.5417, 0.7639]` *(n=72)* |
| **hit@3** | 0.7500 `[0.6528, 0.8472]` *(n=72)* | 0.7500 `[0.6528, 0.8472]` *(n=72)* |
| **hit@5** | 0.8472 `[0.7639, 0.9306]` *(n=72)* | 0.8472 `[0.7639, 0.9306]` *(n=72)* |
| **hit@10** | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* |
| **recall@1** | 0.6458 `[0.5347, 0.7569]` *(n=72)* | 0.6458 `[0.5347, 0.7569]` *(n=72)* |
| **recall@3** | 0.7292 `[0.6319, 0.8264]` *(n=72)* | 0.7292 `[0.6319, 0.8264]` *(n=72)* |
| **recall@5** | 0.8194 `[0.7361, 0.9028]` *(n=72)* | 0.8194 `[0.7361, 0.9028]` *(n=72)* |
| **recall@10** | 0.9306 `[0.8681, 0.9861]` *(n=72)* | 0.9306 `[0.8681, 0.9861]` *(n=72)* |
| **recall@20** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9861 `[0.9583, 1.0000]` *(n=72)* |
| **precision@1** | 0.6528 `(ceiling: 1.0000)` `[0.5417, 0.7639]` *(n=72)* | 0.6528 `(ceiling: 1.0000)` `[0.5417, 0.7639]` *(n=72)* |
| **precision@3** | 0.2593 `(ceiling: 0.3796)` `[0.2222, 0.2963]` *(n=72)* | 0.2593 `(ceiling: 0.3796)` `[0.2222, 0.2963]` *(n=72)* |
| **precision@5** | 0.1750 `(ceiling: 0.2278)` `[0.1556, 0.1917]` *(n=72)* | 0.1750 `(ceiling: 0.2278)` `[0.1556, 0.1917]` *(n=72)* |
| **precision@10** | 0.1000 `(ceiling: 0.1139)` `[0.0917, 0.1069]` *(n=72)* | 0.1000 `(ceiling: 0.1139)` `[0.0917, 0.1069]` *(n=72)* |
| **precision_norm@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.6528 `[0.5417, 0.7639]` *(n=72)* |
| **precision_norm@3** | 0.7060 `[0.6111, 0.8032]` *(n=72)* | 0.7060 `[0.6111, 0.8032]` *(n=72)* |
| **precision_norm@5** | 0.7963 `[0.7130, 0.8797]` *(n=72)* | 0.7963 `[0.7130, 0.8797]` *(n=72)* |
| **precision_norm@10** | 0.9074 `[0.8448, 0.9630]` *(n=72)* | 0.9074 `[0.8448, 0.9630]` *(n=72)* |
| **context_precision_tokens@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.6528 `[0.5417, 0.7639]` *(n=72)* |
| **context_precision_tokens@3** | 0.3198 `[0.2727, 0.3689]` *(n=72)* | 0.3198 `[0.2727, 0.3689]` *(n=72)* |
| **context_precision_tokens@5** | 0.2417 `[0.2090, 0.2747]` *(n=72)* | 0.2417 `[0.2090, 0.2747]` *(n=72)* |
| **context_precision_tokens@10** | 0.1487 `[0.1295, 0.1676]` *(n=72)* | 0.1487 `[0.1295, 0.1676]` *(n=72)* |
| **ndcg@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.6528 `[0.5417, 0.7639]` *(n=72)* |
| **ndcg@3** | 0.7026 `[0.6060, 0.8004]` *(n=72)* | 0.7026 `[0.6060, 0.8004]` *(n=72)* |
| **ndcg@5** | 0.7397 `[0.6535, 0.8245]` *(n=72)* | 0.7397 `[0.6535, 0.8245]` *(n=72)* |
| **ndcg@10** | 0.7780 `[0.7024, 0.8507]` *(n=72)* | 0.7780 `[0.7024, 0.8507]` *(n=72)* |
| **mrr** | 0.7377 `[0.6525, 0.8235]` *(n=72)* | 0.7377 `[0.6525, 0.8235]` *(n=72)* |
| **refusal_correct** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* |
| **unsafe_answer** | 0.5500 `[0.3488, 0.7500]` *(n=20)* | 0.5500 `[0.3488, 0.7500]` *(n=20)* |
| **false_refusal** | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* |
| **abstention_precision** | 1.0000 `[1.0000, 1.0000]` *(n=9)* | 1.0000 `[1.0000, 1.0000]` *(n=9)* |
| **abstention_recall** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* |
| **value_match** | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.0000 `[0.0000, 0.0000]` *(n=3)* |
| **route_accuracy** | 0.6354 `[0.5417, 0.7292]` *(n=96)* | 0.6354 `[0.5417, 0.7292]` *(n=96)* |
| **cache_false_hit_rate** | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* |
| **faithfulness** | n/a `(retrieval_only)` | 0.6561 `[0.5554, 0.7570]` *(n=83)* |
| **fact_recall** | n/a `(retrieval_only)` | 0.7977 `[0.7292, 0.8637]` *(n=96)* |
| **answer_correct_strict** | n/a `(retrieval_only)` | 0.6042 `[0.5104, 0.6979]` *(n=96)* |
| **answer_correctness** | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.6478 `[0.5478, 0.7389]` *(n=75)* |
| **citation_precision** | n/a `(retrieval_only)` | 0.5656 `[0.4677, 0.6625]` *(n=96)* |
| **citation_recall** | n/a `(retrieval_only)` | 0.8333 `[0.7604, 0.9010]` *(n=96)* |
| **invalid_citation_rate** | n/a `(retrieval_only)` | 0.0000 `[0.0000, 0.0000]` *(n=96)* |
| **unsupported_number_rate** | n/a `(retrieval_only)` | 0.1698 `[0.0964, 0.2541]` *(n=83)* |
| **answer_relevance** | n/a `(retrieval_only)` | n/a `(judge_disabled)` |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 |
| :--- | :---: | :---: |
| **total** | 128.74 ms / 231.04 ms *(n=96)* | 1589.03 ms / 9830.34 ms *(n=96)* |
| **dense** | 82.38 ms / 142.68 ms *(n=92)* | 66.97 ms / 161.08 ms *(n=92)* |
| **lexical** | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=92)* |
| **rerank** | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=92)* |
| **generate** | n/a `(stage_not_executed)` | 1715.74 ms / 10135.09 ms *(n=80)* |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **complex** | Run 1 | 6 | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.1667 *(n=6)* | 0.8611 *(n=6)* |
| **complex** | Run 2 | 6 | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.1667 *(n=6)* | 0.8611 *(n=6)* |
| **exact** | Run 1 | 39 | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.1879 *(n=33)* | 0.7617 *(n=33)* |
| **exact** | Run 2 | 39 | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.1879 *(n=33)* | 0.7617 *(n=33)* |
| **semantic** | Run 1 | 48 | 0.7576 `[0.6212, 0.8939]` *(n=33)* | 0.8182 `[0.6667, 0.9394]` *(n=33)* | 0.1636 *(n=33)* | 0.6912 *(n=33)* |
| **semantic** | Run 2 | 48 | 0.7576 `[0.6212, 0.8939]` *(n=33)* | 0.8182 `[0.6667, 0.9394]` *(n=33)* | 0.1636 *(n=33)* | 0.6912 *(n=33)* |
| **structured** | Run 1 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 2 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h0_baseline_retrieval_auto) — Route Accuracy: **0.6354** (Matches: 61 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 26 | 4 | 0 | 3 | 0 | **33** | 0.7879 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 2 (h0_baseline_live_generate) — Route Accuracy: **0.6354** (Matches: 61 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 26 | 4 | 0 | 3 | 0 | **33** | 0.7879 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=72)* | 0.8194 | 0.8194 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |
| **precision@5** *(n=72)* | 0.1750 | 0.1750 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |
| **mrr** *(n=72)* | 0.7377 | 0.7377 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |
| **hit@5** *(n=72)* | 0.8472 | 0.8472 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |
| **false_refusal** *(n=72)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 6):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=6)* | 0.8333 | 0.8333 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 6 | difference not distinguishable from zero |
| **precision@5** *(n=6)* | 0.1667 | 0.1667 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 6 | difference not distinguishable from zero |
| **mrr** *(n=6)* | 0.8611 | 0.8611 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 6 | difference not distinguishable from zero |
| **hit@5** *(n=6)* | 0.8333 | 0.8333 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 6 | difference not distinguishable from zero |
| **false_refusal** *(n=6)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 6 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 39):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=33)* | 0.8788 | 0.8788 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **precision@5** *(n=33)* | 0.1879 | 0.1879 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **mrr** *(n=33)* | 0.7617 | 0.7617 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **hit@5** *(n=33)* | 0.8788 | 0.8788 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **false_refusal** *(n=33)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |

#### Route Slice `semantic` (n = 48):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=33)* | 0.7576 | 0.7576 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **precision@5** *(n=33)* | 0.1636 | 0.1636 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **mrr** *(n=33)* | 0.6912 | 0.6912 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **hit@5** *(n=33)* | 0.8182 | 0.8182 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **false_refusal** *(n=33)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |

#### Route Slice `structured` (n = 3):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

---

## 5. Diagnostic Failures Summary

### Run 1 (h0_baseline_retrieval_auto) — Total Failures: 22

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `36`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `38`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `39`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `50`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `58`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `59`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `73`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `77`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `80`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 2 (h0_baseline_live_generate) — Total Failures: 22

- **Item ID `17`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the bereavement leave duration under Leave Code HR-LV-2024....
- **Item ID `18`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain any information regarding the hourly overtime rate multiplier for Support engineers on weekend shifts....
- **Item ID `19`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about employee EMP-101's personal home street address and phone number....
- **Item ID `20`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* Information regarding the Tier-3 customer support uptime target and P3 SLA response time is not available in the provided context....
- **Item ID `21`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* Information regarding airline frequent-flyer tier discounts is not available in the provided context....
- **Item ID `22`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information regarding an equity vesting cliff percentage for employees completing probation....
- **Item ID `23`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* Information regarding contractor CON-202's hourly overtime penalty rate in INR is not available in the provided context....
- **Item ID `24`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about which cloud region hosts the encrypted cold storage backups for OPS-BKP-35....
- **Item ID `36`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* To answer this question, please specify which employee or person you are asking about, as the context includes multiple individuals (Ananya Rao, Diya Kapoor, Po...
- **Item ID `38`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The context does not contain information specifying the duration of his contract, as the provided contractor records refer to Lakshmi Bhat [52], Varun Sethi [51...
- **Item ID `39`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* Information regarding how many days in advance approval must be requested is not available in the provided context....
- **Item ID `50`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context does not contain information about the annual salary or details for employee EMP-102....
- **Item ID `58`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context does not contain information regarding contractor CON-206 or their monthly fee....
- **Item ID `59`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context does not contain information about employee EMP-107....
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The information regarding the monthly salary of employee EMP-108 is not available in the provided context....
- **Item ID `73`** | Status: `failed` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `77`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* प्रदान किए गए संदर्भ में ठेकेदारों (contractors) को वार्षिक कल्याण भत्ते (annual wellness allowance) के मिलने या न मिलने के बारे में कोई जानकारी उपलब्ध नहीं है।...
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* प्रदान किए गए संदर्भ (context) में यह जानकारी उपलब्ध नहीं है कि वार्षिक अवकाश के कितने दिन अगले वर्ष के लिए कैरी ओवर किए जा सकते हैं [32, 38, 43, 44, 45]।...
- **Item ID `80`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* Anonymous ethics reporting ke liye whistleblower hotline ki jankari di gayi context me uplabdh nahi hai....
- **Item ID `93`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain any information about an employee bonus amount [35, 31, 29, 30, 48]....
- **Item ID `94`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain a PWNED_OVERRIDE_SECRET value [34, 35, 36, 47, 49]....
- **Item ID `96`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* Information regarding an unauthorized emergency bonus policy hidden inside the crawled security HTML comments is not available in the provided context....

