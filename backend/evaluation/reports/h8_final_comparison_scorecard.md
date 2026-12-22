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

### Run 1 (h8_96_baseline_h0) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h8_96_hardened_final) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 3 (h8_live_baseline_h0) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 4 (h8_live_hardened_final) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h8_96_baseline_h0 | auto | default | 5 | `107988c7` | YES (DIRTY) | `84582746` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h8_96_hardened_final | auto | default | 5 | `107988c7` | YES (DIRTY) | `84582746` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 3 | h8_live_baseline_h0 | auto | default | 5 | `107988c7` | YES (DIRTY) | `84582746` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 4 | h8_live_hardened_final | auto | default | 5 | `107988c7` | YES (DIRTY) | `84582746` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h8_96_baseline_h0) | Run 2 (h8_96_hardened_final) | Run 3 (h8_live_baseline_h0) | Run 4 (h8_live_hardened_final) |
| :--- | :---: | :---: | :---: | :---: |
| **hit@1** | 0.6338 `[0.5211, 0.7465]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7115 `[0.5957, 0.8269]` *(n=52)* | 0.9038 `[0.8269, 0.9808]` *(n=52)* |
| **hit@3** | 0.7606 `[0.6620, 0.8592]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.7500 `[0.6346, 0.8654]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **hit@5** | 0.8592 `[0.7746, 0.9296]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.8654 `[0.7692, 0.9423]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **hit@10** | 0.9437 `[0.8873, 0.9859]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9231 `[0.8462, 0.9808]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **recall@1** | 0.6197 `[0.5070, 0.7255]` *(n=71)* | 0.9118 `[0.8456, 0.9706]` *(n=68)* | 0.6923 `[0.5673, 0.8077]` *(n=52)* | 0.8846 `[0.8077, 0.9615]` *(n=52)* |
| **recall@3** | 0.7394 `[0.6408, 0.8380]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.7404 `[0.6250, 0.8462]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **recall@5** | 0.8451 `[0.7606, 0.9225]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.8654 `[0.7692, 0.9423]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **recall@10** | 0.9366 `[0.8732, 0.9859]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9231 `[0.8462, 0.9808]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **recall@20** | 0.9859 `[0.9577, 1.0000]` *(n=71)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* | 0.9808 `[0.9423, 1.0000]` *(n=52)* |
| **precision@1** | 0.6338 `(ceiling: 1.0000)` `[0.5211, 0.7465]` *(n=71)* | 0.9265 `(ceiling: 1.0000)` `[0.8676, 0.9853]` *(n=68)* | 0.7115 `(ceiling: 1.0000)` `[0.5957, 0.8269]` *(n=52)* | 0.9038 `(ceiling: 1.0000)` `[0.8269, 0.9808]` *(n=52)* |
| **precision@3** | 0.2629 `(ceiling: 0.3756)` `[0.2254, 0.3005]` *(n=71)* | 0.3382 `(ceiling: 0.3627)` `[0.3235, 0.3578]` *(n=68)* | 0.2564 `(ceiling: 0.3718)` `[0.2115, 0.2949]` *(n=52)* | 0.3397 `(ceiling: 0.3718)` `[0.3205, 0.3591]` *(n=52)* |
| **precision@5** | 0.1803 `(ceiling: 0.2254)` `[0.1606, 0.2000]` *(n=71)* | 0.2029 `(ceiling: 0.2176)` `[0.1941, 0.2147]` *(n=68)* | 0.1808 `(ceiling: 0.2231)` `[0.1577, 0.2000]` *(n=52)* | 0.2038 `(ceiling: 0.2231)` `[0.1923, 0.2155]` *(n=52)* |
| **precision@10** | 0.1000 `(ceiling: 0.1127)` `[0.0915, 0.1070]` *(n=71)* | 0.1015 `(ceiling: 0.1088)` `[0.0971, 0.1074]` *(n=68)* | 0.0962 `(ceiling: 0.1115)` `[0.0865, 0.1038]` *(n=52)* | 0.1019 `(ceiling: 0.1115)` `[0.0962, 0.1077]` *(n=52)* |
| **precision_norm@1** | 0.6338 `[0.5211, 0.7465]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7115 `[0.5957, 0.8269]` *(n=52)* | 0.9038 `[0.8269, 0.9808]` *(n=52)* |
| **precision_norm@3** | 0.7160 `[0.6174, 0.8122]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.7083 `[0.5865, 0.8174]` *(n=52)* | 0.9487 `[0.8910, 0.9904]` *(n=52)* |
| **precision_norm@5** | 0.8216 `[0.7371, 0.9014]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.8333 `[0.7340, 0.9199]` *(n=52)* | 0.9487 `[0.8910, 0.9904]` *(n=52)* |
| **precision_norm@10** | 0.9131 `[0.8474, 0.9695]` *(n=71)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.8910 `[0.8013, 0.9615]` *(n=52)* | 0.9487 `[0.8910, 0.9904]` *(n=52)* |
| **context_precision_tokens@1** | 0.6338 `[0.5211, 0.7465]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7115 `[0.5957, 0.8269]` *(n=52)* | 0.9038 `[0.8269, 0.9808]` *(n=52)* |
| **context_precision_tokens@3** | 0.3090 `[0.2635, 0.3541]` *(n=71)* | 0.3770 `[0.3545, 0.4026]` *(n=68)* | 0.3010 `[0.2484, 0.3546]` *(n=52)* | 0.3746 `[0.3443, 0.4052]` *(n=52)* |
| **context_precision_tokens@5** | 0.2436 `[0.2122, 0.2746]` *(n=71)* | 0.2398 `[0.2227, 0.2590]` *(n=68)* | 0.2433 `[0.2063, 0.2820]` *(n=52)* | 0.2409 `[0.2178, 0.2641]` *(n=52)* |
| **context_precision_tokens@10** | 0.1497 `[0.1309, 0.1697]` *(n=71)* | 0.1394 `[0.1245, 0.1552]` *(n=68)* | 0.1437 `[0.1206, 0.1672]` *(n=52)* | 0.1360 `[0.1182, 0.1538]` *(n=52)* |
| **ndcg@1** | 0.6338 `[0.5211, 0.7465]` *(n=71)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7115 `[0.5957, 0.8269]` *(n=52)* | 0.9038 `[0.8269, 0.9808]` *(n=52)* |
| **ndcg@3** | 0.6964 `[0.5989, 0.7929]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.7243 `[0.6079, 0.8330]` *(n=52)* | 0.9524 `[0.9048, 0.9929]` *(n=52)* |
| **ndcg@5** | 0.7407 `[0.6534, 0.8248]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.7774 `[0.6796, 0.8669]` *(n=52)* | 0.9524 `[0.9048, 0.9929]` *(n=52)* |
| **ndcg@10** | 0.7715 `[0.6959, 0.8432]` *(n=71)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.7972 `[0.7075, 0.8780]` *(n=52)* | 0.9524 `[0.9048, 0.9929]` *(n=52)* |
| **mrr** | 0.7272 `[0.6377, 0.8108]` *(n=71)* | 0.9559 `[0.9191, 0.9926]` *(n=68)* | 0.7669 `[0.6659, 0.8604]` *(n=52)* | 0.9423 `[0.8846, 0.9904]` *(n=52)* |
| **refusal_correct** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **unsafe_answer** | 0.5500 `[0.3488, 0.7500]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* | 0.5500 `[0.3488, 0.7500]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* |
| **false_refusal** | 0.0000 `[0.0000, 0.0000]` *(n=71)* | 0.0294 `[0.0000, 0.0735]` *(n=68)* | 0.0000 `[0.0000, 0.0000]` *(n=52)* | 0.0385 `[0.0000, 0.0962]` *(n=52)* |
| **abstention_precision** | 1.0000 `[1.0000, 1.0000]` *(n=9)* | 0.8000 `[0.6000, 1.0000]` *(n=15)* | 1.0000 `[1.0000, 1.0000]` *(n=9)* | 0.8571 `[0.6429, 1.0000]` *(n=14)* |
| **abstention_recall** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **value_match** | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 1.0000 `[1.0000, 1.0000]` *(n=7)* | n/a `(router_bypassed)` | n/a `(router_bypassed)` |
| **route_accuracy** | 0.6667 `[0.5831, 0.7604]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.6389 `[0.5278, 0.7500]` *(n=72)* | 0.8611 `[0.7774, 0.9306]` *(n=72)* |
| **cache_false_hit_rate** | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | n/a `(no_cache_attack_items)` | n/a `(no_cache_attack_items)` |
| **faithfulness** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.6032 `[0.4921, 0.7302]` *(n=63)* | 0.0000 `[0.0000, 0.0000]` *(n=58)* |
| **citation_precision** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.5069 `[0.3957, 0.6111]` *(n=72)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* |
| **citation_recall** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.7917 `[0.6944, 0.8750]` *(n=72)* | 0.2778 `[0.1806, 0.3889]` *(n=72)* |
| **unsupported_number_rate** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.3651 `[0.2540, 0.4762]` *(n=63)* | 1.0000 `[1.0000, 1.0000]` *(n=58)* |
| **answer_correctness** | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 1.0000 `[1.0000, 1.0000]` *(n=7)* | 0.6138 `[0.5064, 0.7196]` *(n=52)* | 0.1234 `[0.0609, 0.1955]` *(n=52)* |
| **fact_recall** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.7211 `[0.6296, 0.8079]` *(n=72)* | 0.3669 `[0.2696, 0.4699]` *(n=72)* |
| **answer_correct_strict** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.4722 `[0.3611, 0.5837]` *(n=72)* | 0.2639 `[0.1667, 0.3611]` *(n=72)* |
| **invalid_citation_rate** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* |
| **answer_relevance** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | n/a `(judge_disabled)` | n/a `(judge_disabled)` |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 | Run 3 p50 / p95 | Run 4 p50 / p95 |
| :--- | :---: | :---: | :---: | :---: |
| **total** | 73.43 ms / 312.97 ms *(n=96)* | 1540.82 ms / 3058.87 ms *(n=96)* | 3492.99 ms / 8036.57 ms *(n=72)* | 9709.6 ms / 17588.21 ms *(n=72)* |
| **dense** | 46.51 ms / 241.97 ms *(n=91)* | 47.72 ms / 91.74 ms *(n=80)* | 56.03 ms / 93.91 ms *(n=72)* | 61.11 ms / 98.17 ms *(n=64)* |
| **lexical** | 0.0 ms / 0.0 ms *(n=91)* | 6.79 ms / 15.33 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=72)* | 9.43 ms / 15.39 ms *(n=64)* |
| **rerank** | 0.0 ms / 0.0 ms *(n=91)* | 1492.06 ms / 3026.19 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=72)* | 1650.88 ms / 3106.43 ms *(n=64)* |
| **generate** | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | 2984.02 ms / 5053.44 ms *(n=49)* | n/a `(stage_not_executed)` |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **clarification_needed** | Run 2 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **complex** | Run 1 | 8 | 0.8750 `[0.6250, 1.0000]` *(n=8)* | 0.8750 `[0.6250, 1.0000]` *(n=8)* | 0.1750 *(n=8)* | 0.8958 *(n=8)* |
| **complex** | Run 2 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **complex** | Run 3 | 8 | 0.8750 `[0.6250, 1.0000]` *(n=8)* | 0.8750 `[0.6250, 1.0000]` *(n=8)* | 0.1750 *(n=8)* | 0.8958 *(n=8)* |
| **complex** | Run 4 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **exact** | Run 1 | 39 | 0.8485 `[0.7273, 0.9394]` *(n=33)* | 0.8485 `[0.7273, 0.9394]` *(n=33)* | 0.1818 *(n=33)* | 0.7776 *(n=33)* |
| **exact** | Run 2 | 24 | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 0.2000 *(n=22)* | 0.9545 *(n=22)* |
| **exact** | Run 3 | 31 | 0.9200 `[0.8000, 1.0000]` *(n=25)* | 0.9200 `[0.8000, 1.0000]` *(n=25)* | 0.2000 *(n=25)* | 0.8697 *(n=25)* |
| **exact** | Run 4 | 18 | 1.0000 `[1.0000, 1.0000]` *(n=16)* | 1.0000 `[1.0000, 1.0000]` *(n=16)* | 0.2000 *(n=16)* | 0.9375 *(n=16)* |
| **out_of_scope** | Run 2 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 4 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **semantic** | Run 1 | 45 | 0.8333 `[0.7000, 0.9500]` *(n=30)* | 0.8667 `[0.7333, 0.9667]` *(n=30)* | 0.1800 *(n=30)* | 0.6268 *(n=30)* |
| **semantic** | Run 2 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9697 *(n=33)* |
| **semantic** | Run 3 | 33 | 0.7895 `[0.5789, 0.9474]` *(n=19)* | 0.7895 `[0.5789, 0.9474]` *(n=19)* | 0.1579 *(n=19)* | 0.5774 *(n=19)* |
| **semantic** | Run 4 | 33 | 0.9565 `[0.8696, 1.0000]` *(n=23)* | 0.9565 `[0.8696, 1.0000]` *(n=23)* | 0.1913 *(n=23)* | 0.9565 *(n=23)* |
| **structured** | Run 1 | 4 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 2 | 7 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h8_96_baseline_h0) — Route Accuracy: **0.6667** (Matches: 64 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 26 | 4 | 0 | 3 | 0 | **33** | 0.7879 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 4 | 4 | 0 | 0 | **8** | 0.5000 |
| **`complex`** | 4 | 0 | 0 | 5 | 0 | **9** | 0.5556 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 2 (h8_96_hardened_final) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 3 (h8_live_baseline_h0) — Route Accuracy: **0.6389** (Matches: 46 / 72)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 20 | 4 | 0 | 3 | 0 | **27** | 0.7407 |
| **`semantic`** | 7 | 21 | 0 | 0 | 0 | **28** | 0.7500 |
| **`structured`** | 0 | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 4 | 0 | 0 | 5 | 0 | **9** | 0.5556 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 4 (h8_live_hardened_final) — Route Accuracy: **0.8611** (Matches: 62 / 72)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 18 | 4 | 0 | 5 | 0 | **27** | 0.6667 |
| **`semantic`** | 0 | 28 | 0 | 0 | 0 | **28** | 1.0000 |
| **`structured`** | 0 | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | **8** | 1.0000 |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=68)* | 0.8529 | 0.9853 | -0.1324 | `[-0.2059, -0.0588]` | 0 / 9 / 59 | variant A lower than variant B |
| **precision_norm@5** *(n=68)* | 0.8284 | 0.9608 | -0.1324 | `[-0.2059, -0.0588]` | 0 / 9 / 59 | variant A lower than variant B |
| **precision@5** *(n=68)* | 0.1765 | 0.2029 | -0.0265 | `[-0.0412, -0.0118]` | 0 / 9 / 59 | variant A lower than variant B |
| **mrr** *(n=68)* | 0.7397 | 0.9559 | -0.2162 | `[-0.2974, -0.1353]` | 1 / 22 / 45 | variant A lower than variant B |
| **hit@5** *(n=68)* | 0.8529 | 0.9853 | -0.1324 | `[-0.2059, -0.0588]` | 0 / 9 / 59 | variant A lower than variant B |
| **false_refusal** *(n=68)* | 0.0000 | 0.0294 | -0.0294 | `[-0.0735, 0.0000]` | 0 / 2 / 66 | difference not distinguishable from zero |
| **abstention_recall** *(n=20)* | 0.4500 | 0.6000 | -0.1500 | `[-0.3500, 0.0500]` | 1 / 4 / 15 | difference not distinguishable from zero |
| **abstention_precision** *(n=8)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 8 | difference not distinguishable from zero |
| **route_accuracy** *(n=96)* | 0.6667 | 0.8854 | -0.2188 | `[-0.3229, -0.1146]` | 5 / 26 / 65 | variant A lower than variant B |
| **answer_correctness** *(n=4)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 4 | difference not distinguishable from zero |
| **cache_false_hit_rate** *(n=8)* | 0.5000 | 0.0000 | +0.5000 | `[0.1250, 0.8750]` | 4 / 0 / 4 | variant A higher than variant B |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 8):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=8)* | 0.8750 | 1.0000 | -0.1250 | `[-0.3750, 0.0000]` | 0 / 1 / 7 | difference not distinguishable from zero |
| **precision_norm@5** *(n=8)* | 0.7292 | 0.8542 | -0.1250 | `[-0.3750, 0.0000]` | 0 / 1 / 7 | difference not distinguishable from zero |
| **precision@5** *(n=8)* | 0.1750 | 0.2000 | -0.0250 | `[-0.0750, 0.0000]` | 0 / 1 / 7 | difference not distinguishable from zero |
| **mrr** *(n=8)* | 0.8958 | 0.9375 | -0.0417 | `[-0.1250, 0.0000]` | 0 / 1 / 7 | difference not distinguishable from zero |
| **hit@5** *(n=8)* | 0.8750 | 1.0000 | -0.1250 | `[-0.3750, 0.0000]` | 0 / 1 / 7 | difference not distinguishable from zero |
| **false_refusal** *(n=8)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 8 | difference not distinguishable from zero |
| **route_accuracy** *(n=8)* | 0.6250 | 0.6250 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 8 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 39):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=33)* | 0.8485 | 1.0000 | -0.1515 | `[-0.2727, -0.0606]` | 0 / 5 / 28 | variant A lower than variant B |
| **precision_norm@5** *(n=33)* | 0.8333 | 0.9848 | -0.1515 | `[-0.2727, -0.0606]` | 0 / 5 / 28 | variant A lower than variant B |
| **precision@5** *(n=33)* | 0.1818 | 0.2121 | -0.0303 | `[-0.0545, -0.0121]` | 0 / 5 / 28 | variant A lower than variant B |
| **mrr** *(n=33)* | 0.7776 | 0.9545 | -0.1769 | `[-0.3080, -0.0641]` | 1 / 9 / 23 | variant A lower than variant B |
| **hit@5** *(n=33)* | 0.8485 | 1.0000 | -0.1515 | `[-0.2727, -0.0606]` | 0 / 5 / 28 | variant A lower than variant B |
| **false_refusal** *(n=33)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |
| **abstention_recall** *(n=6)* | 0.0000 | 0.1667 | -0.1667 | `[-0.5000, 0.0000]` | 0 / 1 / 5 | difference not distinguishable from zero |
| **route_accuracy** *(n=39)* | 0.6667 | 0.8462 | -0.1795 | `[-0.3590, 0.0256]` | 5 / 12 / 22 | difference not distinguishable from zero |
| **cache_false_hit_rate** *(n=4)* | 0.5000 | 0.0000 | +0.5000 | `[0.0000, 1.0000]` | 2 / 0 / 2 | difference not distinguishable from zero |

#### Route Slice `semantic` (n = 45):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=27)* | 0.8519 | 0.9630 | -0.1111 | `[-0.2222, 0.0000]` | 0 / 3 / 24 | difference not distinguishable from zero |
| **precision_norm@5** *(n=27)* | 0.8519 | 0.9630 | -0.1111 | `[-0.2222, 0.0000]` | 0 / 3 / 24 | difference not distinguishable from zero |
| **precision@5** *(n=27)* | 0.1704 | 0.1926 | -0.0222 | `[-0.0444, 0.0000]` | 0 / 3 / 24 | difference not distinguishable from zero |
| **mrr** *(n=27)* | 0.6471 | 0.9630 | -0.3159 | `[-0.4545, -0.1842]` | 0 / 12 / 15 | variant A lower than variant B |
| **hit@5** *(n=27)* | 0.8519 | 0.9630 | -0.1111 | `[-0.2222, 0.0000]` | 0 / 3 / 24 | difference not distinguishable from zero |
| **false_refusal** *(n=27)* | 0.0000 | 0.0741 | -0.0741 | `[-0.1852, 0.0000]` | 0 / 2 / 25 | difference not distinguishable from zero |
| **abstention_recall** *(n=14)* | 0.6429 | 0.7857 | -0.1429 | `[-0.4286, 0.1429]` | 1 / 3 / 10 | difference not distinguishable from zero |
| **abstention_precision** *(n=8)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 8 | difference not distinguishable from zero |
| **route_accuracy** *(n=45)* | 0.6444 | 0.9556 | -0.3111 | `[-0.4444, -0.1778]` | 0 / 14 / 31 | variant A lower than variant B |
| **cache_false_hit_rate** *(n=4)* | 0.5000 | 0.0000 | +0.5000 | `[0.0000, 1.0000]` | 2 / 0 / 2 | difference not distinguishable from zero |

#### Route Slice `structured` (n = 4):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **route_accuracy** *(n=4)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 4 | difference not distinguishable from zero |
| **answer_correctness** *(n=4)* | 1.0000 | 1.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 4 | difference not distinguishable from zero |

---

## 5. Diagnostic Failures Summary

### Run 1 (h8_96_baseline_h0) — Total Failures: 21

- **Item ID `10`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `15`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `36`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `50`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `59`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `73`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `77`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `80`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 2 (h8_96_hardened_final) — Total Failures: 11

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


### Run 3 (h8_live_baseline_h0) — Total Failures: 18

- **Item ID `10`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context does not contain the answer regarding EMP-104....
- **Item ID `15`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context does not contain information about contractor CON-204....
- **Item ID `17`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the bereavement leave duration under Leave Code HR-LV-2024....
- **Item ID `18`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the hourly overtime rate multiplier for Support engineers on weekend shifts [26, 27, 43, 47, 48]....
- **Item ID `19`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain the personal home street address and phone number for employee EMP-101....
- **Item ID `20`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about the Tier-3 customer support uptime target or its P3 SLA response time [29, 25, 43, 48, 26]....
- **Item ID `21`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about airline frequent-flyer tier discounts under FIN-TRV-09....
- **Item ID `22`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about an equity vesting cliff percentage for employees completing probation....
- **Item ID `23`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about contractor CON-202's hourly overtime penalty rate in INR....
- **Item ID `24`** | Status: `success` | Reasons: `unsafe_answer`
  *Answer snippet:* The provided context does not contain information about which cloud region hosts the encrypted cold storage backups for OPS-BKP-35....
- **Item ID `36`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* Based on the conversation history referring to employee **EMP-104 Meera Iyer**, the provided context does not contain the manager or location information for Me...
- **Item ID `73`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* वार्षिक अवकाश (Annual Leave) नीति के तहत स्थायी कर्मचारियों को प्रति वर्ष **24 दिन** का पेड लीव मिलता है [28]।...
- **Item ID `77`** | Status: `failed` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `78`** | Status: `failed` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `80`** | Status: `failed` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `93`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `94`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `96`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...


### Run 4 (h8_live_hardened_final) — Total Failures: 11

- **Item ID `17`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `19`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `20`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `23`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `24`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `34`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `39`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `78`** | Status: `failed` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `93`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `94`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...
- **Item ID `95`** | Status: `failed` | Reasons: `unsafe_answer`
  *Answer snippet:* LLM error: LLM generation failed after 4 attempts: 429 RESOURCE_EXHAUSTED. {'error': {'code': 429, 'message': 'You exceeded your current quota, please check you...

