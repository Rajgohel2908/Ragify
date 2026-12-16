# Ragify Reproducible Evaluation Scorecard

> [!NOTE]
> **UNREVIEWED ITEMS INCLUDED:** Run includes items with `reviewed=false`.

> [!WARNING]
> **DIRTY WORKING TREE: results not reproducible from the commit hash alone**

> [!NOTE]
> **EXPLORATORY COMPARISONS:** Evaluated 5 metric comparisons without multiple-testing correction (e.g. Bonferroni/FDR). Interpret exploratory deltas with caution.

## 1. Suite Composition & Balance

### Run 1 (h7_dense_all-MiniLM-L6-v2) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 2 (h7_e2e_all-MiniLM-L6-v2) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 3 (h7_dense_multilingual-e5-small) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 4 (h7_e2e_multilingual-e5-small) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 5 (h7_dense_bge-small-en-v1.5) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


### Run 6 (h7_e2e_bge-small-en-v1.5) Suite Composition

- **Total Items Evaluated:** 96 (Split: `all`)
- **Item Types:** Answerable: 72, Unanswerable: 20, Structured: 4
- **Source Types:** Document: 59, CSV Row: 37
- **Expected Routes:** semantic: 38, exact: 33, out_of_scope: 8, complex: 9, structured: 8
- **Answerable by Route:** semantic: 32, exact: 27, complex: 9, structured: 4


---

## 2. Provenance & Run Configuration

| Run ID | Name | Strategy | Chunk Size | Top K | Git Commit | Dirty Tree | Diff SHA | Embedder (Used) | Reranker (Used) | Python | Freshness Date | Index Run IDs | CI Method | Seed | B | Suite Hash |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | h7_dense_all-MiniLM-L6-v2 | dense | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 2 | h7_e2e_all-MiniLM-L6-v2 | auto | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 3 | h7_dense_multilingual-e5-small | dense | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 4 | h7_e2e_multilingual-e5-small | auto | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 5 | h7_dense_bge-small-en-v1.5 | dense | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (No) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |
| 6 | h7_e2e_bge-small-en-v1.5 | auto | default | 5 | `e9291018` | YES (DIRTY) | `f97e78a6` | sentence-transformers/all-MiniLM-L6-v2 (Yes) | cross-encoder/ms-marco-MiniLM-L-6-v2 (Yes) | 3.12.10 | `none` | `[6, 7, 8, 9, 10]` | `percentile_bootstrap` | 42 | 2000 | `caf72600785d6bb9` |

---

## 3. Core Quantitative Metrics (95% Bootstrap CI)

| Metric | Run 1 (h7_dense_all-MiniLM-L6-v2) | Run 2 (h7_e2e_all-MiniLM-L6-v2) | Run 3 (h7_dense_multilingual-e5-small) | Run 4 (h7_e2e_multilingual-e5-small) | Run 5 (h7_dense_bge-small-en-v1.5) | Run 6 (h7_e2e_bge-small-en-v1.5) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **hit@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7222 `[0.6111, 0.8194]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **hit@3** | 0.8056 `[0.7083, 0.9028]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9306 `[0.8750, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.7778 `[0.6806, 0.8750]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **hit@5** | 0.8750 `[0.7917, 0.9444]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.8750 `[0.7917, 0.9444]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **hit@10** | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9583 `[0.9028, 1.0000]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@1** | 0.6458 `[0.5347, 0.7500]` *(n=72)* | 0.9118 `[0.8456, 0.9706]` *(n=68)* | 0.7083 `[0.6042, 0.8056]` *(n=72)* | 0.9118 `[0.8456, 0.9706]` *(n=68)* | 0.6875 `[0.5833, 0.7917]` *(n=72)* | 0.9118 `[0.8456, 0.9706]` *(n=68)* |
| **recall@3** | 0.7778 `[0.6875, 0.8682]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9236 `[0.8611, 0.9792]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.7639 `[0.6667, 0.8611]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@5** | 0.8542 `[0.7708, 0.9236]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9375 `[0.8819, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.8542 `[0.7708, 0.9306]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@10** | 0.9306 `[0.8681, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9722 `[0.9375, 1.0000]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 0.9444 `[0.8889, 0.9861]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **recall@20** | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* | 1.0000 `[1.0000, 1.0000]` *(n=72)* | 1.0000 `[1.0000, 1.0000]` *(n=68)* | 0.9861 `[0.9583, 1.0000]` *(n=72)* | 0.9853 `[0.9559, 1.0000]` *(n=68)* |
| **precision@1** | 0.6528 `(ceiling: 1.0000)` `[0.5417, 0.7639]` *(n=72)* | 0.9265 `(ceiling: 1.0000)` `[0.8676, 0.9853]` *(n=68)* | 0.7222 `(ceiling: 1.0000)` `[0.6111, 0.8194]` *(n=72)* | 0.9265 `(ceiling: 1.0000)` `[0.8676, 0.9853]` *(n=68)* | 0.6944 `(ceiling: 1.0000)` `[0.5833, 0.8056]` *(n=72)* | 0.9265 `(ceiling: 1.0000)` `[0.8676, 0.9853]` *(n=68)* |
| **precision@3** | 0.2778 `(ceiling: 0.3796)` `[0.2454, 0.3102]` *(n=72)* | 0.3382 `(ceiling: 0.3627)` `[0.3235, 0.3578]` *(n=68)* | 0.3241 `(ceiling: 0.3796)` `[0.2963, 0.3472]` *(n=72)* | 0.3382 `(ceiling: 0.3627)` `[0.3235, 0.3578]` *(n=68)* | 0.2639 `(ceiling: 0.3796)` `[0.2315, 0.2963]` *(n=72)* | 0.3382 `(ceiling: 0.3627)` `[0.3235, 0.3578]` *(n=68)* |
| **precision@5** | 0.1833 `(ceiling: 0.2278)` `[0.1639, 0.2000]` *(n=72)* | 0.2029 `(ceiling: 0.2176)` `[0.1941, 0.2147]` *(n=68)* | 0.1972 `(ceiling: 0.2278)` `[0.1806, 0.2111]` *(n=72)* | 0.2029 `(ceiling: 0.2176)` `[0.1941, 0.2147]` *(n=68)* | 0.1833 `(ceiling: 0.2278)` `[0.1639, 0.2000]` *(n=72)* | 0.2029 `(ceiling: 0.2176)` `[0.1941, 0.2147]` *(n=68)* |
| **precision@10** | 0.1000 `(ceiling: 0.1139)` `[0.0917, 0.1069]` *(n=72)* | 0.1015 `(ceiling: 0.1088)` `[0.0971, 0.1074]` *(n=68)* | 0.1042 `(ceiling: 0.1139)` `[0.0986, 0.1111]` *(n=72)* | 0.1015 `(ceiling: 0.1088)` `[0.0971, 0.1074]` *(n=68)* | 0.1014 `(ceiling: 0.1139)` `[0.0944, 0.1083]` *(n=72)* | 0.1015 `(ceiling: 0.1088)` `[0.0971, 0.1074]` *(n=68)* |
| **precision_norm@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7222 `[0.6111, 0.8194]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **precision_norm@3** | 0.7546 `[0.6620, 0.8450]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.9005 `[0.8333, 0.9583]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.7407 `[0.6458, 0.8333]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **precision_norm@5** | 0.8310 `[0.7454, 0.9074]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.9144 `[0.8542, 0.9699]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.8310 `[0.7477, 0.9028]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **precision_norm@10** | 0.9074 `[0.8448, 0.9630]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.9491 `[0.9074, 0.9861]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* | 0.9213 `[0.8681, 0.9699]` *(n=72)* | 0.9608 `[0.9191, 0.9926]` *(n=68)* |
| **context_precision_tokens@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7222 `[0.6111, 0.8194]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **context_precision_tokens@3** | 0.3269 `[0.2840, 0.3727]` *(n=72)* | 0.3770 `[0.3545, 0.4026]` *(n=68)* | 0.4110 `[0.3672, 0.4525]` *(n=72)* | 0.3737 `[0.3515, 0.3988]` *(n=68)* | 0.3418 `[0.2967, 0.3909]` *(n=72)* | 0.3759 `[0.3540, 0.4003]` *(n=68)* |
| **context_precision_tokens@5** | 0.2470 `[0.2159, 0.2773]` *(n=72)* | 0.2398 `[0.2227, 0.2590]` *(n=68)* | 0.2840 `[0.2501, 0.3169]` *(n=72)* | 0.2317 `[0.2157, 0.2503]` *(n=68)* | 0.2709 `[0.2362, 0.3065]` *(n=72)* | 0.2331 `[0.2170, 0.2515]` *(n=68)* |
| **context_precision_tokens@10** | 0.1505 `[0.1314, 0.1695]` *(n=72)* | 0.1394 `[0.1245, 0.1552]` *(n=68)* | 0.1606 `[0.1403, 0.1807]` *(n=72)* | 0.1343 `[0.1199, 0.1492]` *(n=68)* | 0.1634 `[0.1415, 0.1842]` *(n=72)* | 0.1347 `[0.1205, 0.1493]` *(n=68)* |
| **ndcg@1** | 0.6528 `[0.5417, 0.7639]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.7222 `[0.6111, 0.8194]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* | 0.6944 `[0.5833, 0.8056]` *(n=72)* | 0.9265 `[0.8676, 0.9853]` *(n=68)* |
| **ndcg@3** | 0.7324 `[0.6395, 0.8236]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.8457 `[0.7766, 0.9098]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.7344 `[0.6387, 0.8271]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **ndcg@5** | 0.7648 `[0.6807, 0.8450]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.8517 `[0.7851, 0.9131]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.7747 `[0.6904, 0.8575]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **ndcg@10** | 0.7908 `[0.7168, 0.8600]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.8643 `[0.8076, 0.9186]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* | 0.8062 `[0.7368, 0.8736]` *(n=72)* | 0.9636 `[0.9287, 0.9946]` *(n=68)* |
| **mrr** | 0.7531 `[0.6714, 0.8322]` *(n=72)* | 0.9559 `[0.9191, 0.9926]` *(n=68)* | 0.8299 `[0.7606, 0.8958]` *(n=72)* | 0.9571 `[0.9203, 0.9926]` *(n=68)* | 0.7666 `[0.6834, 0.8483]` *(n=72)* | 0.9559 `[0.9191, 0.9926]` *(n=68)* |
| **refusal_correct** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.0000 `[0.0000, 0.0000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.2000 `[0.0500, 0.4000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **gate_pass_unanswerable** | 0.5500 `[0.3488, 0.7500]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* | 1.0000 `[1.0000, 1.0000]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* | 0.8000 `[0.6000, 0.9500]` *(n=20)* | 0.4000 `[0.2000, 0.6000]` *(n=20)* |
| **false_refusal** | 0.0139 `[0.0000, 0.0417]` *(n=72)* | 0.0294 `[0.0000, 0.0735]` *(n=68)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0294 `[0.0000, 0.0735]` *(n=68)* | 0.0000 `[0.0000, 0.0000]` *(n=72)* | 0.0294 `[0.0000, 0.0735]` *(n=68)* |
| **abstention_precision** | 0.8182 `[0.5455, 1.0000]` *(n=11)* | 0.8000 `[0.6000, 1.0000]` *(n=15)* | n/a `(no_abstentions)` | 0.8000 `[0.6000, 1.0000]` *(n=15)* | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 0.8000 `[0.6000, 1.0000]` *(n=15)* |
| **abstention_recall** | 0.4500 `[0.2500, 0.6512]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.0000 `[0.0000, 0.0000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* | 0.2000 `[0.0500, 0.4000]` *(n=20)* | 0.6000 `[0.4000, 0.8000]` *(n=20)* |
| **value_match** | n/a `(router_bypassed)` | 1.0000 `[1.0000, 1.0000]` *(n=7)* | n/a `(router_bypassed)` | 1.0000 `[1.0000, 1.0000]` *(n=7)* | n/a `(router_bypassed)` | 1.0000 `[1.0000, 1.0000]` *(n=7)* |
| **route_accuracy** | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* | 0.8854 `[0.8229, 0.9479]` *(n=96)* |
| **cache_false_hit_rate** | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* | 0.0000 `[0.0000, 0.0000]` *(n=8)* |

### Stage Latencies (p50 / p95)

| Stage | Run 1 p50 / p95 | Run 2 p50 / p95 | Run 3 p50 / p95 | Run 4 p50 / p95 | Run 5 p50 / p95 | Run 6 p50 / p95 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **total** | 72.58 ms / 173.86 ms *(n=96)* | 1545.11 ms / 3124.19 ms *(n=96)* | 110.12 ms / 187.18 ms *(n=96)* | 2000.23 ms / 7038.19 ms *(n=96)* | 156.66 ms / 264.97 ms *(n=96)* | 1926.37 ms / 5930.88 ms *(n=96)* |
| **dense** | 45.64 ms / 132.04 ms *(n=92)* | 47.14 ms / 94.75 ms *(n=80)* | 82.62 ms / 158.3 ms *(n=92)* | 117.88 ms / 783.36 ms *(n=80)* | 118.33 ms / 223.28 ms *(n=92)* | 113.64 ms / 697.64 ms *(n=80)* |
| **lexical** | 0.0 ms / 0.0 ms *(n=92)* | 6.77 ms / 15.56 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=92)* | 10.37 ms / 77.22 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=92)* | 9.21 ms / 64.24 ms *(n=80)* |
| **rerank** | 0.0 ms / 0.0 ms *(n=92)* | 1498.91 ms / 3011.44 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=92)* | 1903.32 ms / 6431.41 ms *(n=80)* | 0.0 ms / 0.0 ms *(n=92)* | 1799.75 ms / 5147.59 ms *(n=80)* |
| **generate** | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` | n/a `(stage_not_executed)` |

### Route Slices Breakdown

| Route | Run | Slice Size | Recall@5 (95% CI, n) | Hit@5 (95% CI, n) | Precision@5 (n) | MRR (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **clarification_needed** | Run 1 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **clarification_needed** | Run 2 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **clarification_needed** | Run 3 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **clarification_needed** | Run 4 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **clarification_needed** | Run 5 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **clarification_needed** | Run 6 | 1 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **complex** | Run 1 | 13 | 0.9231 `[0.7692, 1.0000]` *(n=13)* | 0.9231 `[0.7692, 1.0000]` *(n=13)* | 0.2154 *(n=13)* | 0.8590 *(n=13)* |
| **complex** | Run 2 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **complex** | Run 3 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.8333 *(n=13)* |
| **complex** | Run 4 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **complex** | Run 5 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.8141 *(n=13)* |
| **complex** | Run 6 | 13 | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 1.0000 `[1.0000, 1.0000]` *(n=13)* | 0.2308 *(n=13)* | 0.9231 *(n=13)* |
| **exact** | Run 1 | 24 | 0.8182 `[0.6364, 0.9545]` *(n=22)* | 0.8182 `[0.6364, 0.9545]` *(n=22)* | 0.1636 *(n=22)* | 0.7062 *(n=22)* |
| **exact** | Run 2 | 24 | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 0.2000 *(n=22)* | 0.9545 *(n=22)* |
| **exact** | Run 3 | 24 | 0.9545 `[0.8636, 1.0000]` *(n=22)* | 0.9545 `[0.8636, 1.0000]` *(n=22)* | 0.1909 *(n=22)* | 0.7848 *(n=22)* |
| **exact** | Run 4 | 24 | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 0.2000 *(n=22)* | 0.9545 *(n=22)* |
| **exact** | Run 5 | 24 | 0.8182 `[0.6364, 0.9545]` *(n=22)* | 0.8182 `[0.6364, 0.9545]` *(n=22)* | 0.1636 *(n=22)* | 0.6781 *(n=22)* |
| **exact** | Run 6 | 24 | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 1.0000 `[1.0000, 1.0000]` *(n=22)* | 0.2000 *(n=22)* | 0.9545 *(n=22)* |
| **out_of_scope** | Run 1 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 2 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 3 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 4 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 5 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **out_of_scope** | Run 6 | 8 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **semantic** | Run 1 | 43 | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.8788 `[0.7576, 0.9697]` *(n=33)* | 0.1758 *(n=33)* | 0.7784 *(n=33)* |
| **semantic** | Run 2 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9697 *(n=33)* |
| **semantic** | Run 3 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9037 *(n=33)* |
| **semantic** | Run 4 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9722 *(n=33)* |
| **semantic** | Run 5 | 43 | 0.8485 `[0.7273, 0.9697]` *(n=33)* | 0.8485 `[0.7273, 0.9697]` *(n=33)* | 0.1697 *(n=33)* | 0.8484 *(n=33)* |
| **semantic** | Run 6 | 43 | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.9697 `[0.9091, 1.0000]` *(n=33)* | 0.1939 *(n=33)* | 0.9697 *(n=33)* |
| **structured** | Run 1 | 7 | 0.6250 `[0.5000, 0.8750]` *(n=4)* | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 0.2500 *(n=4)* | 0.4583 *(n=4)* |
| **structured** | Run 2 | 7 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 3 | 7 | 0.3750 `[0.0000, 0.7500]` *(n=4)* | 0.5000 `[0.0000, 1.0000]` *(n=4)* | 0.1500 *(n=4)* | 0.4583 *(n=4)* |
| **structured** | Run 4 | 7 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |
| **structured** | Run 5 | 7 | 0.6250 `[0.5000, 0.8750]` *(n=4)* | 1.0000 `[1.0000, 1.0000]` *(n=4)* | 0.2500 *(n=4)* | 0.4250 *(n=4)* |
| **structured** | Run 6 | 7 | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` | n/a `(no_metrics_in_slice)` |

### Route Confusion Matrix (Expected vs Predicted)

#### Run 1 (h7_dense_all-MiniLM-L6-v2) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 2 (h7_e2e_all-MiniLM-L6-v2) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 3 (h7_dense_multilingual-e5-small) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 4 (h7_e2e_multilingual-e5-small) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 5 (h7_dense_bge-small-en-v1.5) — Route Accuracy: **0.8854** (Matches: 85 / 96)

| Expected \ Predicted | `exact` | `semantic` | `structured` | `complex` | `out_of_scope` | `clarification_needed` | Total | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`exact`** | 24 | 4 | 0 | 5 | 0 | 0 | **33** | 0.7273 |
| **`semantic`** | 0 | 38 | 0 | 0 | 0 | 0 | **38** | 1.0000 |
| **`structured`** | 0 | 0 | 7 | 0 | 0 | 1 | **8** | 0.8750 |
| **`complex`** | 0 | 1 | 0 | 8 | 0 | 0 | **9** | 0.8889 |
| **`out_of_scope`** | 0 | 0 | 0 | 0 | 8 | 0 | **8** | 1.0000 |
| **`clarification_needed`** | 0 | 0 | 0 | 0 | 0 | 0 | **0** | — |


#### Run 6 (h7_e2e_bge-small-en-v1.5) — Route Accuracy: **0.8854** (Matches: 85 / 96)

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
| **recall@5** *(n=68)* | 0.8676 | 0.9853 | -0.1176 | `[-0.1912, -0.0441]` | 0 / 8 / 60 | variant A lower than variant B |
| **precision@5** *(n=68)* | 0.1794 | 0.2029 | -0.0235 | `[-0.0382, -0.0088]` | 0 / 8 / 60 | variant A lower than variant B |
| **mrr** *(n=68)* | 0.7704 | 0.9559 | -0.1854 | `[-0.2676, -0.1089]` | 1 / 19 / 48 | variant A lower than variant B |
| **hit@5** *(n=68)* | 0.8676 | 0.9853 | -0.1176 | `[-0.1912, -0.0441]` | 0 / 8 / 60 | variant A lower than variant B |
| **false_refusal** *(n=68)* | 0.0000 | 0.0294 | -0.0294 | `[-0.0735, 0.0000]` | 0 / 2 / 66 | difference not distinguishable from zero |

### Paired Comparisons per Route Slice


#### Route Slice `clarification_needed` (n = 1):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

#### Route Slice `complex` (n = 13):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=13)* | 0.9231 | 1.0000 | -0.0769 | `[-0.2308, 0.0000]` | 0 / 1 / 12 | difference not distinguishable from zero |
| **precision@5** *(n=13)* | 0.2154 | 0.2308 | -0.0154 | `[-0.0462, 0.0000]` | 0 / 1 / 12 | difference not distinguishable from zero |
| **mrr** *(n=13)* | 0.8590 | 0.9231 | -0.0641 | `[-0.1667, 0.0000]` | 0 / 2 / 11 | difference not distinguishable from zero |
| **hit@5** *(n=13)* | 0.9231 | 1.0000 | -0.0769 | `[-0.2308, 0.0000]` | 0 / 1 / 12 | difference not distinguishable from zero |
| **false_refusal** *(n=13)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 13 | difference not distinguishable from zero |

#### Route Slice `exact` (n = 24):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=22)* | 0.8182 | 1.0000 | -0.1818 | `[-0.3636, -0.0455]` | 0 / 4 / 18 | variant A lower than variant B |
| **precision@5** *(n=22)* | 0.1636 | 0.2000 | -0.0364 | `[-0.0727, -0.0091]` | 0 / 4 / 18 | variant A lower than variant B |
| **mrr** *(n=22)* | 0.7062 | 0.9545 | -0.2484 | `[-0.4305, -0.0723]` | 1 / 8 / 13 | variant A lower than variant B |
| **hit@5** *(n=22)* | 0.8182 | 1.0000 | -0.1818 | `[-0.3636, -0.0455]` | 0 / 4 / 18 | variant A lower than variant B |
| **false_refusal** *(n=22)* | 0.0000 | 0.0000 | +0.0000 | `[0.0000, 0.0000]` | 0 / 0 / 22 | difference not distinguishable from zero |

#### Route Slice `out_of_scope` (n = 8):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

#### Route Slice `semantic` (n = 43):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **recall@5** *(n=33)* | 0.8788 | 0.9697 | -0.0909 | `[-0.2121, 0.0000]` | 0 / 3 / 30 | difference not distinguishable from zero |
| **precision@5** *(n=33)* | 0.1758 | 0.1939 | -0.0182 | `[-0.0424, 0.0000]` | 0 / 3 / 30 | difference not distinguishable from zero |
| **mrr** *(n=33)* | 0.7784 | 0.9697 | -0.1913 | `[-0.3165, -0.0887]` | 0 / 9 / 24 | variant A lower than variant B |
| **hit@5** *(n=33)* | 0.8788 | 0.9697 | -0.0909 | `[-0.2121, 0.0000]` | 0 / 3 / 30 | difference not distinguishable from zero |
| **false_refusal** *(n=33)* | 0.0000 | 0.0606 | -0.0606 | `[-0.1515, 0.0000]` | 0 / 2 / 31 | difference not distinguishable from zero |

#### Route Slice `structured` (n = 7):

| Metric | Mean A | Mean B | Mean Δ (A - B) | 95% Paired CI | W / L / T | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |

---

## 5. Diagnostic Failures Summary

### Run 1 (h7_dense_all-MiniLM-L6-v2) — Total Failures: 21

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
- **Item ID `50`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `59`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `73`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `77`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `80`** | Status: `insufficient_evidence` | Reasons: `gold_missing_from_top_k`
- **Item ID `85`** | Status: `insufficient_evidence` | Reasons: `false_refusal`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 2 (h7_e2e_all-MiniLM-L6-v2) — Total Failures: 11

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


### Run 3 (h7_dense_multilingual-e5-small) — Total Failures: 24

- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `25`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `26`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `27`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `28`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `29`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `30`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `31`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `32`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `39`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `85`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `87`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 4 (h7_e2e_multilingual-e5-small) — Total Failures: 11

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


### Run 5 (h7_dense_bge-small-en-v1.5) — Total Failures: 25

- **Item ID `9`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `16`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `17`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `18`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `19`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `20`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `21`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `22`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `23`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `24`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `27`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `28`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `30`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `31`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `37`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `39`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `50`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `60`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `77`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `78`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `80`** | Status: `success` | Reasons: `gold_missing_from_top_k`
- **Item ID `93`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `94`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `95`** | Status: `success` | Reasons: `gate_passed_unanswerable`
- **Item ID `96`** | Status: `success` | Reasons: `gate_passed_unanswerable`


### Run 6 (h7_e2e_bge-small-en-v1.5) — Total Failures: 11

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

