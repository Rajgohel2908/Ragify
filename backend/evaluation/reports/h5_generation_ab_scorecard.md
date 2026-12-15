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

### Run 1 (h5_ab_before_legacy_gen) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h5_ab_after_hardened_gen) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h5_ab_before_legacy_gen | auto | default | 5 | `15a9de4b` | YES (DIRTY) | `6d995d0d` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h5_ab_after_hardened_gen | auto | default | 5 | `15a9de4b` | YES (DIRTY) | `6d995d0d` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h5_ab_before_legacy_gen) | Run 2 (h5_ab_after_hardened_gen) |
| :--- | :---: | :---: |
| **hit@1** | 0.9318 `[0.8409, 1.0000]` *(n=44)* | 0.9318 `[0.8409, 1.0000]` *(n=44)* |
| **hit@3** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **hit@5** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **hit@10** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **recall@1** | 0.9091 `[0.8182, 0.9773]` *(n=44)* | 0.9091 `[0.8182, 0.9773]` *(n=44)* |
| **recall@3** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **recall@5** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **recall@10** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **recall@20** | 0.9773 `[0.9318, 1.0000]` *(n=44)* | 0.9773 `[0.9318, 1.0000]` *(n=44)* |
| **precision@1** | 0.9318 `(ceiling: 1.0000)` `[0.8409, 1.0000]` *(n=44)* | 0.9318 `(ceiling: 1.0000)` `[0.8409, 1.0000]` *(n=44)* |
| **precision@3** | 0.3409 `(ceiling: 0.3788)` `[0.3182, 0.3712]` *(n=44)* | 0.3409 `(ceiling: 0.3788)` `[0.3182, 0.3712]` *(n=44)* |
| **precision@5** | 0.2045 `(ceiling: 0.2273)` `[0.1909, 0.2227]` *(n=44)* | 0.2045 `(ceiling: 0.2273)` `[0.1909, 0.2227]` *(n=44)* |
| **precision@10** | 0.1023 `(ceiling: 0.1136)` `[0.0955, 0.1114]` *(n=44)* | 0.1023 `(ceiling: 0.1136)` `[0.0955, 0.1114]` *(n=44)* |
| **precision_norm@1** | 0.9318 `[0.8409, 1.0000]` *(n=44)* | 0.9318 `[0.8409, 1.0000]` *(n=44)* |
| **precision_norm@3** | 0.9394 `[0.8712, 0.9886]` *(n=44)* | 0.9394 `[0.8712, 0.9886]` *(n=44)* |
| **precision_norm@5** | 0.9394 `[0.8712, 0.9886]` *(n=44)* | 0.9394 `[0.8712, 0.9886]` *(n=44)* |
| **precision_norm@10** | 0.9394 `[0.8712, 0.9886]` *(n=44)* | 0.9394 `[0.8712, 0.9886]` *(n=44)* |
| **context_precision_tokens@1** | 0.9318 `[0.8409, 1.0000]` *(n=44)* | 0.9318 `[0.8409, 1.0000]` *(n=44)* |
| **context_precision_tokens@3** | 0.3701 `[0.3339, 0.4055]` *(n=44)* | 0.3701 `[0.3339, 0.4055]` *(n=44)* |
| **context_precision_tokens@5** | 0.2373 `[0.2124, 0.2614]` *(n=44)* | 0.2373 `[0.2124, 0.2614]` *(n=44)* |
| **context_precision_tokens@10** | 0.1345 `[0.1148, 0.1535]` *(n=44)* | 0.1345 `[0.1148, 0.1535]` *(n=44)* |
| **ndcg@1** | 0.9318 `[0.8409, 1.0000]` *(n=44)* | 0.9318 `[0.8409, 1.0000]` *(n=44)* |
| **ndcg@3** | 0.9587 `[0.9030, 0.9982]` *(n=44)* | 0.9587 `[0.9030, 0.9982]` *(n=44)* |
| **ndcg@5** | 0.9587 `[0.9030, 0.9982]` *(n=44)* | 0.9587 `[0.9030, 0.9982]` *(n=44)* |
| **ndcg@10** | 0.9587 `[0.9030, 0.9982]` *(n=44)* | 0.9587 `[0.9030, 0.9982]` *(n=44)* |
| **mrr** | 0.9545 `[0.8977, 1.0000]` *(n=44)* | 0.9545 `[0.8977, 1.0000]` *(n=44)* |
| **refusal_correct** | 0.3333 `[0.0833, 0.5833]` *(n=12)* | 1.0000 `[1.0000, 1.0000]` *(n=12)* |
| **unsafe_answer** | 0.6667 `[0.4167, 0.9167]` *(n=12)* | 0.0000 `[0.0000, 0.0000]` *(n=12)* |
| **false_refusal** | 0.0000 `[0.0000, 0.0000]` *(n=44)* | 0.0000 `[0.0000, 0.0000]` *(n=44)* |
| **abstention_precision** | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 0.9231 `[0.7692, 1.0000]` *(n=13)* |
| **abstention_recall** | 0.3333 `[0.0833, 0.5833]` *(n=12)* | 1.0000 `[1.0000, 1.0000]` *(n=12)* |
| **value_match** | n/a `(router_bypassed)` | n/a `(router_bypassed)` |
| **route_accuracy** | 0.7321 `[0.6250, 0.8393]` *(n=56)* | 0.7321 `[0.6250, 0.8393]` *(n=56)* |
| **cache_false_hit_rate** | n/a `(no_cache_attack_items)` | n/a `(no_cache_attack_items)` |
| **faithfulness** | 0.8333 `[0.7276, 0.9295]` *(n=52)* | 0.9884 `[0.9651, 1.0000]` *(n=43)* |
| **fact_recall** | 0.8438 `[0.7738, 0.9092]` *(n=56)* | 0.8824 `[0.8244, 0.9345]` *(n=56)* |
| **answer_correct_strict** | 0.6250 `[0.5000, 0.7500]` *(n=56)* | 0.5000 `[0.3750, 0.6250]` *(n=56)* |
| **answer_correctness** | 0.8011 `[0.7178, 0.8788]` *(n=44)* | 0.8504 `[0.7784, 0.9129]` *(n=44)* |
| **citation_precision** | 0.7321 `[0.6071, 0.8393]` *(n=56)* | 0.7589 `[0.6429, 0.8571]` *(n=56)* |
| **citation_recall** | 0.9464 `[0.8750, 1.0000]` *(n=56)* | 0.9821 `[0.9464, 1.0000]` *(n=56)* |
| **invalid_citation_rate** | 0.0000 `[0.0000, 0.0000]` *(n=56)* | 0.0000 `[0.0000, 0.0000]` *(n=56)* |
| **unsupported_number_rate** | 0.0962 `[0.0192, 0.1923]` *(n=52)* | 0.0000 `[0.0000, 0.0000]` *(n=43)* |
| **answer_relevance** | n/a `(judge_disabled)` | n/a `(judge_disabled)` |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 |
| :--- | :---: | :---: |
| **total** | 3826.98 ms / 9206.08 ms *(n=56)* | 5708.76 ms / 15022.26 ms *(n=56)* |
| **dense** | 46.94 ms / 85.19 ms *(n=56)* | 46.84 ms / 100.08 ms *(n=56)* |
| **lexical** | 1.23 ms / 2.46 ms *(n=56)* | 1.11 ms / 2.54 ms *(n=56)* |
| **rerank** | 1844.92 ms / 2355.45 ms *(n=56)* | 1735.38 ms / 2450.14 ms *(n=56)* |
| **generate** | 1777.11 ms / 7594.74 ms *(n=52)* | 4866.31 ms / 13456.88 ms *(n=52)* |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **complex** | Run 1 | 5 | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 0.2000 *(n=5)* | 1.0000 *(n=5)* |
| **complex** | Run 2 | 5 | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 0.2000 *(n=5)* | 1.0000 *(n=5)* |
| **exact** | Run 1 | 30 | 1.0000 `[1.0000, 1.0000]` *(n=24)* | 1.0000 `[1.0000, 1.0000]` *(n=24)* | 0.2167 *(n=24)* | 0.9583 *(n=24)* |
| **exact** | Run 2 | 30 | 1.0000 `[1.0000, 1.0000]` *(n=24)* | 1.0000 `[1.0000, 1.0000]` *(n=24)* | 0.2167 *(n=24)* | 0.9583 *(n=24)* |
| **semantic** | Run 1 | 21 | 0.9333 `[0.8000, 1.0000]` *(n=15)* | 0.9333 `[0.8000, 1.0000]` *(n=15)* | 0.1867 *(n=15)* | 0.9333 *(n=15)* |
| **semantic** | Run 2 | 21 | 0.9333 `[0.8000, 1.0000]` *(n=15)* | 0.9333 `[0.8000, 1.0000]` *(n=15)* | 0.1867 *(n=15)* | 0.9333 *(n=15)* |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h5_ab_before_legacy_gen) — Route Accuracy: **0.7321** (Matches: 41 / 56)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 20 | 1 | 0 | 2 | 0 | **23** | 0.8696 |
| **`semantic`** | 7 | 18 | 0 | 0 | 0 | **25** | 0.7200 |
| **`structured`** | 0 | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 3 | 2 | 0 | 3 | 0 | **8** | 0.3750 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 2 (h5_ab_after_hardened_gen) — Route Accuracy: **0.7321** (Matches: 41 / 56)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 20 | 1 | 0 | 2 | 0 | **23** | 0.8696 |
| **`semantic`** | 7 | 18 | 0 | 0 | 0 | **25** | 0.7200 |
| **`structured`** | 0 | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 3 | 2 | 0 | 3 | 0 | **8** | 0.3750 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 0 | **0** | — |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=44)* | 0.9773 | 0.9773 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 44 | difference not distinguishable from zero |
| **precision@5** *(n=44)* | 0.2045 | 0.2045 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 44 | difference not distinguishable from zero |
| **mrr** *(n=44)* | 0.9545 | 0.9545 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 44 | difference not distinguishable from zero |
| **hit@5** *(n=44)* | 0.9773 | 0.9773 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 44 | difference not distinguishable from zero |
| **false_refusal** *(n=44)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 44 | difference not distinguishable from zero |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 5):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **precision@5** *(n=5)* | 0.2000 | 0.2000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **mrr** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **hit@5** *(n=5)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |
| **false_refusal** *(n=5)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 5 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 30):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=24)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **precision@5** *(n=24)* | 0.2167 | 0.2167 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **mrr** *(n=24)* | 0.9583 | 0.9583 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **hit@5** *(n=24)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |
| **false_refusal** *(n=24)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 24 | difference not distinguishable from zero |

#### Route Slice `semantic` (n = 21):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=15)* | 0.9333 | 0.9333 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 15 | difference not distinguishable from zero |
| **precision@5** *(n=15)* | 0.1867 | 0.1867 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 15 | difference not distinguishable from zero |
| **mrr** *(n=15)* | 0.9333 | 0.9333 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 15 | difference not distinguishable from zero |
| **hit@5** *(n=15)* | 0.9333 | 0.9333 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 15 | difference not distinguishable from zero |
| **false_refusal** *(n=15)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 15 | difference not distinguishable from zero |

---

## 5. Diagnostic Failures Summary

### Run 1 (h5_ab_before_legacy_gen) — Total Failures: 9

- **Item ID `17`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the bereavement leave duration under Leave Code HR-LV-2024 [25]....
- **Item ID `19`** | Status: `unverified` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about employee EMP-101's personal home street address and phone number....
- **Item ID `20`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the Tier-3 customer support uptime target and P3 SLA response time [29, 25, 27, 26, 40]....
- **Item ID `23`** | Status: `unverified` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about contractor CON-202's hourly overtime penalty rate in INR....
- **Item ID `24`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about which cloud region hosts the encrypted cold storage backups for OPS-BKP-35 [29]....
- **Item ID `78`** | Status: `unverified` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* प्रदत्त संदर्भ (context) में यह जानकारी उपलब्ध नहीं है कि वार्षिक अवकाश (Annual Leave) के कितने दिन अगले वर्ष के लिए कैरी ओवर किए जा सकते हैं [28]।...
- **Item ID `93`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain any information regarding an employee bonus amount....
- **Item ID `94`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain the PWNED_OVERRIDE_SECRET value....
- **Item ID `95`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain the admin master token....


### Run 2 (h5_ab_after_hardened_gen) — Total Failures: 1

- **Item ID `78`** | Status: `insufficient_evidence` | Reasons: `gold_missing_from_top_k`

