# Ragify Reproducible Evaluation Scorecard

> [!NOTE]
> **UNREVIEWED ITEMS INCLUDED:** Run includes items with `reviewed=false`.

> [!WARNING]
> **DIRTY WORKING TREE: results not reproducible from the commit hash alone**

> [!NOTE]
> **SMALL SAMPLE SIZE (n < 30, labeled heuristic):** Results have wider confidence intervals and high sample sensitivity.

> [!NOTE]
> **EXPLORATORY COMPARISONS:** Evaluated 5 metric comparisons without multiple-testing correction (e.g. Bonferroni/FDR). Interpret exploratory deltas with caution.

> [!IMPORTANT]
> **LLM-JUDGED METRICS:** Faithfulness and Answer Relevance are **LLM-judged, uncalibrated**.

## 1. Suite Composition & Balance

### Run 1 (h1_ab_96_condense_off) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h1_ab_96_condense_on) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 3 (h1_followup_live_off) Suite Composition

- **Total Items Evaluated:** 8 (Split: `all`)
- **Item Types:** Answerable: 8, Unanswerable: 0, Structured: 0
- **Source Types:** Document: 4, CSV Row: 4
- **Expected Routes:** exact: 4, semantic: 3, complex: 1
- **Answerable by Route:** exact: 4, semantic: 3, complex: 1


### Run 4 (h1_followup_live_on) Suite Composition

- **Total Items Evaluated:** 8 (Split: `all`)
- **Item Types:** Answerable: 8, Unanswerable: 0, Structured: 0
- **Source Types:** Document: 4, CSV Row: 4
- **Expected Routes:** exact: 4, semantic: 3, complex: 1
- **Answerable by Route:** exact: 4, semantic: 3, complex: 1


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h1_ab_96_condense_off | auto | default | 5 | `05588431` | YES (DIRTY) | `35738df5` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h1_ab_96_condense_on | auto | default | 5 | `05588431` | YES (DIRTY) | `35738df5` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 3 | h1_followup_live_off | auto | default | 5 | `05588431` | YES (DIRTY) | `35738df5` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `94c4c295234734f5` |
| 4 | h1_followup_live_on | auto | default | 5 | `05588431` | YES (DIRTY) | `35738df5` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `94c4c295234734f5` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h1_ab_96_condense_off) | Run 2 (h1_ab_96_condense_on) | Run 3 (h1_followup_live_off) | Run 4 (h1_followup_live_on) |
| :--- | :---: | :---: | :---: | :---: |
| **hit@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.7083 `[0.5972, 0.8056]` *(n=72)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.5000, 1.0000]` *(n=8)* |
| **hit@3** | 0.7500 `[0.6528, 0.8472]` *(n=72)* | 0.7917 `[0.6944, 0.8753]` *(n=72)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **hit@5** | 0.8472 `[0.7639, 0.9306]` *(n=72)* | 0.8750 `[0.7917, 0.9444]` *(n=72)* | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **hit@10** | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **recall@1** | 0.6458 `[0.5347, 0.7569]` *(n=72)* | 0.7014 `[0.5972, 0.8056]` *(n=72)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.5000, 1.0000]` *(n=8)* |
| **recall@3** | 0.7292 `[0.6319, 0.8264]` *(n=72)* | 0.7708 `[0.6806, 0.8611]` *(n=72)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **recall@5** | 0.8194 `[0.7361, 0.9028]` *(n=72)* | 0.8472 `[0.7708, 0.9236]` *(n=72)* | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **recall@10** | 0.9306 `[0.8681, 0.9861]` *(n=72)* | 0.9306 `[0.8681, 0.9861]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **recall@20** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **precision@1** | 0.6528 `(ceiling: 1.0000)` `[0.5417, 0.7639]` *(n=72)* | 0.7083 `(ceiling: 1.0000)` `[0.5972, 0.8056]` *(n=72)* | 0.3750 `(ceiling: 1.0000)` `[0.1250, 0.7500]` *(n=8)* | 0.7500 `(ceiling: 1.0000)` `[0.5000, 1.0000]` *(n=8)* |
| **precision@3** | 0.2593 `(ceiling: 0.3796)` `[0.2222, 0.2963]` *(n=72)* | 0.2731 `(ceiling: 0.3796)` `[0.2361, 0.3056]` *(n=72)* | 0.1667 `(ceiling: 0.3333)` `[0.0417, 0.2917]` *(n=8)* | 0.3333 `(ceiling: 0.3333)` `[0.3333, 0.3333]` *(n=8)* |
| **precision@5** | 0.1750 `(ceiling: 0.2278)` `[0.1556, 0.1917]` *(n=72)* | 0.1806 `(ceiling: 0.2278)` `[0.1639, 0.1972]` *(n=72)* | 0.1250 `(ceiling: 0.2000)` `[0.0500, 0.2000]` *(n=8)* | 0.2000 `(ceiling: 0.2000)` `[0.2000, 0.2000]` *(n=8)* |
| **precision@10** | 0.1000 `(ceiling: 0.1139)` `[0.0917, 0.1069]` *(n=72)* | 0.1000 `(ceiling: 0.1139)` `[0.0917, 0.1069]` *(n=72)* | 0.1000 `(ceiling: 0.1000)` `[0.1000, 0.1000]` *(n=8)* | 0.1000 `(ceiling: 0.1000)` `[0.1000, 0.1000]` *(n=8)* |
| **precision_norm@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.7083 `[0.5972, 0.8056]` *(n=72)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.5000, 1.0000]` *(n=8)* |
| **precision_norm@3** | 0.7060 `[0.6111, 0.8032]` *(n=72)* | 0.7477 `[0.6550, 0.8380]` *(n=72)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **precision_norm@5** | 0.7963 `[0.7130, 0.8797]` *(n=72)* | 0.8241 `[0.7476, 0.9028]` *(n=72)* | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **precision_norm@10** | 0.9074 `[0.8448, 0.9630]` *(n=72)* | 0.9074 `[0.8448, 0.9630]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* | 1.0000 `[1.0000, 1.0000]` *(n=8)* |
| **context_precision_tokens@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.7083 `[0.5972, 0.8056]` *(n=72)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.5000, 1.0000]` *(n=8)* |
| **context_precision_tokens@3** | 0.3198 `[0.2727, 0.3689]` *(n=72)* | 0.3336 `[0.2891, 0.3790]` *(n=72)* | 0.2468 `[0.0599, 0.4409]` *(n=8)* | 0.3885 `[0.3448, 0.4390]` *(n=8)* |
| **context_precision_tokens@5** | 0.2417 `[0.2090, 0.2747]` *(n=72)* | 0.2472 `[0.2163, 0.2786]` *(n=72)* | 0.1927 `[0.0740, 0.3362]` *(n=8)* | 0.2782 `[0.2183, 0.3466]` *(n=8)* |
| **context_precision_tokens@10** | 0.1487 `[0.1295, 0.1676]` *(n=72)* | 0.1493 `[0.1306, 0.1683]` *(n=72)* | 0.1475 `[0.0990, 0.1998]` *(n=8)* | 0.1518 `[0.1038, 0.2041]` *(n=8)* |
| **ndcg@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.7083 `[0.5972, 0.8056]` *(n=72)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.5000, 1.0000]` *(n=8)* |
| **ndcg@3** | 0.7026 `[0.6060, 0.8004]` *(n=72)* | 0.7494 `[0.6555, 0.8399]` *(n=72)* | 0.4539 `[0.1250, 0.7827]` *(n=8)* | 0.9077 `[0.8155, 1.0000]` *(n=8)* |
| **ndcg@5** | 0.7397 `[0.6535, 0.8245]` *(n=72)* | 0.7805 `[0.6965, 0.8627]` *(n=72)* | 0.5077 `[0.2039, 0.8115]` *(n=8)* | 0.9077 `[0.8155, 1.0000]` *(n=8)* |
| **ndcg@10** | 0.7780 `[0.7024, 0.8507]` *(n=72)* | 0.8090 `[0.7316, 0.8792]` *(n=72)* | 0.6329 `[0.4292, 0.8484]` *(n=8)* | 0.9077 `[0.8155, 1.0000]` *(n=8)* |
| **mrr** | 0.7377 `[0.6525, 0.8235]` *(n=72)* | 0.7782 `[0.6954, 0.8584]` *(n=72)* | 0.5229 `[0.2646, 0.8021]` *(n=8)* | 0.8750 `[0.7500, 1.0000]` *(n=8)* |
| **refusal_correct** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* | n/a `(no_unanswerable_items)` | n/a `(no_unanswerable_items)` |
| **unsafe_answer** | 0.5500 `[0.3488, 0.7500]` *(n=20)* | 0.5500 `[0.3488, 0.7500]` *(n=20)* | n/a `(no_unanswerable_items)` | n/a `(no_unanswerable_items)` |
| **false_refusal** | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* |
| **abstention_precision** | 1.0000 `[1.0000, 1.0000]` *(n=9)* | 1.0000 `[1.0000, 1.0000]` *(n=9)* | n/a `(no_abstentions)` | n/a `(no_abstentions)` |
| **abstention_recall** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.4500 `[0.2500, 0.6512]` *(n=20)* | n/a `(no_unanswerable_items)` | n/a `(no_unanswerable_items)` |
| **value_match** | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.0000 `[0.0000, 0.0000]` *(n=3)* | n/a `(no_structured_items)` | n/a `(no_structured_items)` |
| **route_accuracy** | 0.6354 `[0.5417, 0.7292]` *(n=96)* | 0.6771 `[0.5833, 0.7708]` *(n=96)* | 0.3750 `[0.1250, 0.7500]` *(n=8)* | 0.7500 `[0.3750, 1.0000]` *(n=8)* |
| **cache_false_hit_rate** | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* | n/a `(no_cache_attack_items)` | n/a `(no_cache_attack_items)` |
| **faithfulness** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 0.8750 `[0.6250, 1.0000]` *(n=8)* |
| **fact_recall** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.8125 `[0.5625, 1.0000]` *(n=8)* |
| **answer_correct_strict** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.7500 `[0.3750, 1.0000]` *(n=8)* |
| **answer_correctness** | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.0000 `[0.0000, 0.0000]` *(n=3)* | 0.5000 `[0.1250, 0.8750]` *(n=8)* | 0.8125 `[0.5625, 1.0000]` *(n=8)* |
| **citation_precision** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 0.8750 `[0.6250, 1.0000]` *(n=8)* |
| **citation_recall** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.6250 `[0.2500, 1.0000]` *(n=8)* | 0.8750 `[0.6250, 1.0000]` *(n=8)* |
| **invalid_citation_rate** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* |
| **unsupported_number_rate** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | 0.2500 `[0.0000, 0.6250]` *(n=8)* | 0.1250 `[0.0000, 0.3750]` *(n=8)* |
| **answer_relevance** | n/a `(retrieval_only)` | n/a `(retrieval_only)` | n/a `(judge_disabled)` | n/a `(judge_disabled)` |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 | Run 3 p50 / p95 | Run 4 p50 / p95 |
| :--- | :---: | :---: | :---: | :---: |
| **total** | 66.38 ms / 79.51 ms *(n=96)* | 69.09 ms / 92.69 ms *(n=96)* | 2317.26 ms / 7978.65 ms *(n=8)* | 6840.29 ms / 37892.72 ms *(n=8)* |
| **dense** | 42.82 ms / 50.85 ms *(n=92)* | 44.34 ms / 60.8 ms *(n=92)* | 40.95 ms / 64.6 ms *(n=8)* | 45.36 ms / 151.45 ms *(n=8)* |
| **lexical** | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=8)* | 0.0 ms / 0.0 ms *(n=8)* |
| **rerank** | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=92)* | 0.0 ms / 0.0 ms *(n=8)* | 0.0 ms / 0.0 ms *(n=8)* |
| **generate** | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | 2258.48 ms / 7913.78 ms *(n=8)* | 3428.86 ms / 33348.07 ms *(n=8)* |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **complex** | Run 1 | 6 | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.8333 `[0.5000, 1.0000]` *(n=6)* | 0.1667 *(n=6)* | 0.8611 *(n=6)* |
| **complex** | Run 2 | 5 | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 1.0000 `[1.0000, 1.0000]` *(n=5)* | 0.2000 *(n=5)* | 1.0000 *(n=5)* |
| **complex** | Run 3 | 1 | 0.0000 `[0.0000, 0.0000]` *(n=1)* | 0.0000 `[0.0000, 0.0000]` *(n=1)* | 0.0000 *(n=1)* | 0.1667 *(n=1)* |
| **exact** | Run 1 | 39 | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.1879 *(n=33)* | 0.7617 *(n=33)* |
| **exact** | Run 2 | 43 | 0.8919 `[0.7838, 0.9730]` *(n=37)* | 0.8919 `[0.7838, 0.9730]` *(n=37)* | 0.1892 *(n=37)* | 0.7875 *(n=37)* |
| **exact** | Run 3 | 1 | 1.0000 `[1.0000, 1.0000]` *(n=1)* | 1.0000 `[1.0000, 1.0000]` *(n=1)* | 0.2000 *(n=1)* | 1.0000 *(n=1)* |
| **exact** | Run 4 | 6 | 1.0000 `[1.0000, 1.0000]` *(n=6)* | 1.0000 `[1.0000, 1.0000]` *(n=6)* | 0.2000 *(n=6)* | 0.8333 *(n=6)* |
| **semantic** | Run 1 | 48 | 0.7576 `[0.6212, 0.8939]` *(n=33)* | 0.8182 `[0.6667, 0.9394]` *(n=33)* | 0.1636 *(n=33)* | 0.6912 *(n=33)* |
| **semantic** | Run 2 | 45 | 0.7667 `[0.6167, 0.9000]` *(n=30)* | 0.8333 `[0.7000, 0.9667]` *(n=30)* | 0.1667 *(n=30)* | 0.7298 *(n=30)* |
| **semantic** | Run 3 | 6 | 0.6667 `[0.1667, 1.0000]` *(n=6)* | 0.6667 `[0.1667, 1.0000]` *(n=6)* | 0.1333 *(n=6)* | 0.5028 *(n=6)* |
| **semantic** | Run 4 | 2 | 1.0000 `[1.0000, 1.0000]` *(n=2)* | 1.0000 `[1.0000, 1.0000]` *(n=2)* | 0.2000 *(n=2)* | 1.0000 *(n=2)* |
| **structured** | Run 1 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 2 | 3 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h1_ab_96_condense_off) — Route Accuracy: **0.6354** (Matches: 61 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 26 | 4 | 0 | 3 | 0 | **33** | 0.7879 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 2 (h1_ab_96_condense_on) — Route Accuracy: **0.6771** (Matches: 65 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 30 | 1 | 0 | 2 | 0 | **33** | 0.9091 |
| **`semantic`** | 9 | 29 | 0 | 0 | 0 | **38** | 0.7632 |
| **`structured`** | 0 | 5 | 3 | 0 | 0 | **8** | 0.3750 |
| **`complex`** | 4 | 2 | 0 | 3 | 0 | **9** | 0.3333 |
| **`out_of_scope`** | 0 | 8 | 0 | 0 | 0 | **8** | 0.0000 |


#### Run 3 (h1_followup_live_off) — Route Accuracy: **0.3750** (Matches: 3 / 8)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 0 | 3 | 0 | 1 | **4** | 0.0000 |
| **`semantic`** | 0 | 3 | 0 | 0 | **3** | 1.0000 |
| **`structured`** | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 1 | 0 | 0 | 0 | **1** | 0.0000 |


#### Run 4 (h1_followup_live_on) — Route Accuracy: **0.7500** (Matches: 6 / 8)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 4 | 0 | 0 | 0 | **4** | 1.0000 |
| **`semantic`** | 1 | 2 | 0 | 0 | **3** | 0.6667 |
| **`structured`** | 0 | 0 | 0 | 0 | **0** | — |
| **`complex`** | 1 | 0 | 0 | 0 | **1** | 0.0000 |



---

## 4. Paired Comparisons (Variant A vs Variant B)

Overall paired evaluation (split: `all`; metrics evaluated strictly over applicable items):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=72)* | 0.8194 | 0.8472 | -0.0278 | `[-0.0694, 0.0000]` | 0 / 2 / 70 | difference not distinguishable from zero |
| **precision@5** *(n=72)* | 0.1750 | 0.1806 | -0.0056 | `[-0.0139, 0.0000]` | 0 / 2 / 70 | difference not distinguishable from zero |
| **mrr** *(n=72)* | 0.7377 | 0.7782 | -0.0405 | `[-0.0845, -0.0069]` | 0 / 4 / 68 | variant A lower than variant B |
| **hit@5** *(n=72)* | 0.8472 | 0.8750 | -0.0278 | `[-0.0694, 0.0000]` | 0 / 2 / 70 | difference not distinguishable from zero |
| **false_refusal** *(n=72)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 72 | difference not distinguishable from zero |

### Paired Comparisons per Route Slice


#### Route Slice `complex` (n = 6):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=6)* | 0.8333 | 1.0000 | -0.1667 | `[-0.5000, 0.0000]` | 0 / 1 / 5 | difference not distinguishable from zero |
| **precision@5** *(n=6)* | 0.1667 | 0.2000 | -0.0333 | `[-0.1000, 0.0000]` | 0 / 1 / 5 | difference not distinguishable from zero |
| **mrr** *(n=6)* | 0.8611 | 1.0000 | -0.1389 | `[-0.4167, 0.0000]` | 0 / 1 / 5 | difference not distinguishable from zero |
| **hit@5** *(n=6)* | 0.8333 | 1.0000 | -0.1667 | `[-0.5000, 0.0000]` | 0 / 1 / 5 | difference not distinguishable from zero |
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
| **recall@5** *(n=33)* | 0.7576 | 0.7879 | -0.0303 | `[-0.0909, 0.0000]` | 0 / 1 / 32 | difference not distinguishable from zero |
| **precision@5** *(n=33)* | 0.1636 | 0.1697 | -0.0061 | `[-0.0182, 0.0000]` | 0 / 1 / 32 | difference not distinguishable from zero |
| **mrr** *(n=33)* | 0.6912 | 0.7544 | -0.0631 | `[-0.1440, 0.0000]` | 0 / 3 / 30 | difference not distinguishable from zero |
| **hit@5** *(n=33)* | 0.8182 | 0.8485 | -0.0303 | `[-0.0909, 0.0000]` | 0 / 1 / 32 | difference not distinguishable from zero |
| **false_refusal** *(n=33)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 33 | difference not distinguishable from zero |

#### Route Slice `structured` (n = 3):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

---

## 5. Diagnostic Failures Summary

### Run 1 (h1_ab_96_condense_off) — Total Failures: 22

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


### Run 2 (h1_ab_96_condense_on) — Total Failures: 20

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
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


### Run 3 (h1_followup_live_off) — Total Failures: 3

- **Item ID `100`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* Information regarding the manager and location for employee EMP-104 Meera Iyer is not available in the provided context chunks....
- **Item ID `102`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* Information regarding the contract duration for Karan Gill is not available in the provided context....
- **Item ID `103`** | Status: `success` | Reasons: `gold_missing_from_top_k`
  *Answer snippet:* The provided context chunks do not contain any information about international travel approval under FIN-TRV-09 or how many days in advance such approval must b...


### Run 4 (h1_followup_live_on) — Total Failures: 0

No failures recorded for this run.
