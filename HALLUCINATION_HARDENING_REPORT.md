# Ragify Hallucination Hardening Report (Phases H0–H8)

**Branch:** `hallucination-fixes`  
**Base Commit:** [`1256440`](../../commit/1256440) (`eval-and-doc`)  
**Final Code Commit (H8):** `f39cc87693ef81dff7b4b66a4e08d2722e6c3a86`  
**Database Engine Verified:** PostgreSQL 18.6 (`x86_64-windows`) + `pgvector 0.8.6`, plus SQLite unit harness  
**Final Verification Suite (Post-Final Code Edit):** `485 passed, 1 skipped` (Non-PG) + `164 passed` (PostgreSQL RLS + `pgvector`) = **649 passing checks, 0 failures**

---

## 1. Executive Summary

Over Phases **H0 through H8**, Ragify's RAG and structured SQL pipeline was systematically hardened against all 12 hallucination root causes (`F1–F12`) identified in the architecture audit. Every behavioral change was gated behind versioned fields in `PipelineConfig` / `config.py` so legacy and hardened paths remain A/B testable on the same regression suite, paired with 5 reversible PostgreSQL migrations (`021`–`025`) and per-phase test suites (`test_phase_h0` through `test_phase_h8`).

### Key Quantitative Outcomes

| Dimension | Baseline (H0 Legacy) | Hardened (H1–H8) | Delta / Notes |
|---|---:|---:|---|
| **96-Item Retrieval `hit@5`** | `0.8592` `[0.7746, 0.9296]` | **`0.9853`** `[0.9559, 1.0000]` | **+0.1261** *(n=71 vs n=68 answerable non-SQL)* |
| **96-Item Retrieval `recall@5`** | `0.8451` `[0.7606, 0.9225]` | **`0.9853`** `[0.9559, 1.0000]` | **+0.1402** |
| **96-Item Normalized `precision_norm@5`** | `0.8216` `[0.7371, 0.9014]` | **`0.9608`** `[0.9191, 0.9926]` | **+0.1392** |
| **96-Item `mrr`** | `0.7272` `[0.6377, 0.8108]` | **`0.9559`** `[0.9191, 0.9926]` | **+0.2287** |
| **Routing Accuracy (96 items)** | `0.6667` `[0.5831, 0.7604]` | **`0.8854`** `[0.8229, 0.9479]` | **+0.2187** *(OOS `0.00 -> 1.00`, agg `0.50 -> 0.875`)* |
| **Semantic Cache False-Hit Rate** (`n=8` attack pairs) | `0.5000` `[0.1250, 0.8750]` | **`0.0000`** `[0.0000, 0.0000]` | **-0.5000 (100% eliminated)** |
| **Abstention Recall (Retrieval Gate)** (`n=20`) | `0.4500` `[0.2500, 0.6512]` | **`0.6000`** `[0.4000, 0.8000]` | **+0.1500** *(gate alone; **`1.0000`** w/ H5 live verifier `n=12`)* |
| **Follow-up Category `recall@5`** (`n=8`) | `0.8750` (H1 offline: `0.6250`) | **`1.0000`** | **+0.1250 to +0.3750** |
| **Hinglish/Hindi Category `recall@5`** (`n=8`) | `0.5000` (MiniLM dense) | **`0.8750`** (E2E) / **`1.0000`** (`e5-small` dense) | **+0.3750 / +0.5000** |
| **Live Generation `faithfulness`** (H5 `n=56` slice) | `0.8333` (`H0 96: 0.6561`) | **`0.9884`** `[0.9651, 1.0000]` *(n=43)* | **+0.1551 vs H5 legacy** |
| **Live `unsupported_number_rate`** (H5 `n=56` slice) | `0.0962` (`H0 96: 0.1698`) | **`0.0000`** `[0.0000, 0.0000]` *(n=43)* | **0 ungrounded numbers/IDs** |

> **Split & Quota Honesty Note:** All 96 synthetic regression items in `hallucination_suite.py` remain `reviewed=false` in `split="dev"` until human review promotes them to `holdout`. Additionally, while the full 96-item retrieval comparison (`h8_96_baseline_h0` vs `h8_96_hardened_final`) and Phase H5 live generation A/B (`n=56`) completed cleanly, the final H8 live generation comparison (`h8_live_hardened_final`, Run 4) exhausted the Gemini Free Tier daily limit (`500 RPD` for `gemini-3.5-flash-lite`) and failed with `429 RESOURCE_EXHAUSTED`; Run 4 generation numbers are therefore not claimed as healthy hardening behavior (see Section 8).

---

## 2. Git Commit History on `hallucination-fixes`

Every phase was committed sequentially on branch `hallucination-fixes`:

| Commit | Phase | Message | Files Changed |
|---|---|---|---:|
| [`0558843`](../../commit/0558843) | **H0** | `Phase H0: complete query tracing, hallucination metrics, and 96-item regression baseline` | 14 files (+8788 / -16) |
| [`be9f7e4`](../../commit/be9f7e4) | **H1** | `Phase H1: conversation-aware query condensation and structured entity carry-over` | 9 files (+8879 / -82) |
| [`29c3dca`](../../commit/29c3dca) | **H0 fix** | `Fix 021 PG migration dollar-quote splitting and separate down script directory` | 3 files (+3 / -8) |
| [`8de944f`](../../commit/8de944f) | **H2** | `Phase H2: retrieval reranking across routes and calibrated 3-tier evidence gate (F2)` | 16 files (+7604 / -73) |
| [`9b15018`](../../commit/9b15018) | **H3** | `Phase H3: boundary-safe context assembly, token-aware chunker, provenance & ordering (F3, F8, F9)` | 18 files (+7109 / -180) |
| [`15a9de4`](../../commit/15a9de4) | **H4** | `Phase H4: scoped, version-pinned, entity-guarded semantic cache safety (F4)` | 16 files (+6584 / -73) |
| [`8f22ceb`](../../commit/8f22ceb) | **H5** | `Phase H5: generation prompt hardening, structured JSON output, and 4-layer verifier` | 13 files (+7030 / -118) |
| [`e929101`](../../commit/e929101) | **H6** | `Phase H6: router-rules-v2, multi-source structured SQL, escalation ladder, and multi-part decomposition` | 15 files (+7943 / -206) |
| [`107988c`](../../commit/107988c) | **H7** | `Phase H7: PG iterative HNSW scan, PG FTS lexical index, and model-isolated embedding upgrade path` | 18 files (+17089 / -142) |
| [`f39cc87`](../../commit/f39cc87) | **H8** | `Phase H8: expanded scorecard, RAG Doctor D1-D14 rules, online trace loop & final H0 vs H8 evaluation` | 15 files (+12425 / -49) |

---

## 3. Files Created & Modified

### A. New Production Modules Created
- [`backend/generation/traces.py`](backend/generation/traces.py) *(H0)* — Per-query `QueryTrace` persistence (`new_trace_id()`, `record_query_trace()`, `hash_history()`, `map_trace_final_status()`, and recursive secret redaction `redact_secrets()` scrubbing API keys, JWTs, bearer tokens, and Postgres DSN passwords).
- [`backend/generation/condense.py`](backend/generation/condense.py) *(H1)* — Conversation-aware query condensation (`CondenseConfig`, `needs_condensation()`, `condense_query()`, verbatim ID/number validator preventing hallucinated entities, plus entity/filter carry-over).
- [`backend/retrieval/gate.py`](backend/retrieval/gate.py) *(H2)* — Calibrated non-rank 3-tier evidence gate (`GateConfig`, `evaluate_calibrated_gate()`, `pass` / `weak_evidence` / `insufficient_evidence`, lexical key-term coverage, provenance trust weighting, structured gap explanation).
- [`backend/retrieval/context.py`](backend/retrieval/context.py) *(H3)* — Section-bounded & parent-section neighbor expansion (`ContextConfig`, `assemble_context_chunks()`), strict CSV/XLSX row neighbor suppression, `context_only` non-citable neighbor tagging, hard token budget truncation tracking, and lost-in-the-middle chunk reordering.
- [`backend/generation/cache.py`](backend/generation/cache.py) *(H4)* — Two-tier cache (`CacheConfig`, exact normalized string match tier + semantic cosine tier), `build_cache_scope_hash()`, `build_kb_version_key()`, `build_pipeline_config_version()`, `extract_entity_signature()` (IDs, numbers, dates, negation markers, proper nouns), TTL expiration, and `invalidate_semantic_cache()`.
- [`backend/generation/verifier.py`](backend/generation/verifier.py) *(H5)* — Hardened XML chunk prompt rendering (`render_xml_context()`, `escape_chunk_text()`), web crawl sanitization (`sanitize_crawled_text()`), structured JSON claim parser, 4-layer verifier (`quote` substring check, numeric/ID/currency/proper-noun check, deterministic polarity & entailment check, multi-part question coverage), 1-shot regeneration prompt builder, and fail-safe abstention/extractive fallback (`build_fail_safe_answer()`).
- [`backend/retrieval/decompose.py`](backend/retrieval/decompose.py) *(H6)* — Multi-part & comparison decomposition (`decompose_question()`, `_validate_union_coverage()`, `execute_multipart_retrieval()`, round-robin deduped interleaving, per-sub-query gate coverage check).
- [`backend/retrieval/infra.py`](backend/retrieval/infra.py) *(H7)* — Infrastructure & embedding presets (`InfraConfig`, `EMBEDDING_PRESETS`, `infer_embedder_spec()`, `resolve_infra_config()`).
- [`backend/indexing/reembed.py`](backend/indexing/reembed.py) *(H7)* — Model-isolated vector migration (`ensure_model_hnsw_index()`, `reembed_source_for_model()`, `rollback_source_embed_model()`).
- [`backend/evaluation/hallucination_suite.py`](backend/evaluation/hallucination_suite.py) *(H0)* — 5-source, 96-item 11-category hallucination regression corpus and deterministic DB seeder.
- [`backend/evaluation/online_loop.py`](backend/evaluation/online_loop.py) *(H8)* — `submit_trace_feedback()`, `list_failure_inbox()`, `promote_trace_to_suite()`, and `compute_production_metrics()` with documented `unmeasured_default` alert thresholds.

### B. Reversible Database Migrations Created (`up` & `down`)
- [`backend/migrations/021_phase_h0_traces.sql`](backend/migrations/021_phase_h0_traces.sql) + [`down/021_phase_h0_traces.down.sql`](backend/migrations/down/021_phase_h0_traces.down.sql) — `query_traces` table + RLS + `locus_app` grants.
- [`backend/migrations/022_phase_h3_context_provenance.sql`](backend/migrations/022_phase_h3_context_provenance.sql) + [`down/022_phase_h3_context_provenance.down.sql`](backend/migrations/down/022_phase_h3_context_provenance.down.sql) — `index_runs.chunker_version`, `chunks.{source_version, section_id, heading_path, origin, origin_confidence, chunker_version}`, section index.
- [`backend/migrations/023_phase_h4_semantic_cache.sql`](backend/migrations/023_phase_h4_semantic_cache.sql) + [`down/023_phase_h4_semantic_cache.down.sql`](backend/migrations/down/023_phase_h4_semantic_cache.down.sql) — Scoped & versioned cache columns + exact/semantic lookup indexes on `semantic_cache`.
- [`backend/migrations/024_phase_h7_infra_embeddings.sql`](backend/migrations/024_phase_h7_infra_embeddings.sql) + [`down/024_phase_h7_infra_embeddings.down.sql`](backend/migrations/down/024_phase_h7_infra_embeddings.down.sql) — `chunks.content_tsv` (`GENERATED ALWAYS AS` `'simple'` tsvector + GIN), `chunk_embeddings` table (RLS + per-model partial HNSW indexes), `sources.{active_embed_model, previous_embed_model}`, `index_runs.is_active`.
- [`backend/migrations/025_phase_h8_online_loop.sql`](backend/migrations/025_phase_h8_online_loop.sql) + [`down/025_phase_h8_online_loop.down.sql`](backend/migrations/down/025_phase_h8_online_loop.down.sql) — `query_feedback.trace_id`, `query_traces.{inbox_status, promoted_eval_item_id}` + inbox index.

### C. Core Files Modified Across H0–H8
- [`backend/config.py`](backend/config.py), [`backend/db.py`](backend/db.py)
- [`backend/generation/answer.py`](backend/generation/answer.py), [`backend/generation/llm.py`](backend/generation/llm.py), [`backend/generation/mock_llm.py`](backend/generation/mock_llm.py)
- [`backend/indexing/chunker.py`](backend/indexing/chunker.py), [`backend/indexing/embedder.py`](backend/indexing/embedder.py)
- [`backend/retrieval/dense.py`](backend/retrieval/dense.py), [`backend/retrieval/lexical.py`](backend/retrieval/lexical.py), [`backend/retrieval/pipeline.py`](backend/retrieval/pipeline.py), [`backend/retrieval/rerank.py`](backend/retrieval/rerank.py)
- [`backend/routing/context.py`](backend/routing/context.py), [`backend/routing/features.py`](backend/routing/features.py), [`backend/routing/router.py`](backend/routing/router.py)
- [`backend/structured/executor.py`](backend/structured/executor.py), [`backend/structured/render.py`](backend/structured/render.py)
- [`backend/crawler/extractor.py`](backend/crawler/extractor.py)
- [`backend/routers/public_chat.py`](backend/routers/public_chat.py), [`backend/routers/workspace_chat.py`](backend/routers/workspace_chat.py), [`backend/routers/indexing.py`](backend/routers/indexing.py), [`backend/routers/cleaning.py`](backend/routers/cleaning.py), [`backend/routers/recommender.py`](backend/routers/recommender.py), [`backend/routers/sources.py`](backend/routers/sources.py), [`backend/routers/ingest.py`](backend/routers/ingest.py), [`backend/routers/rag.py`](backend/routers/rag.py), [`backend/routers/eval.py`](backend/routers/eval.py)
- [`backend/evaluation/engine.py`](backend/evaluation/engine.py), [`backend/evaluation/metrics.py`](backend/evaluation/metrics.py), [`backend/evaluation/provenance.py`](backend/evaluation/provenance.py), [`backend/evaluation/doctor/config.py`](backend/evaluation/doctor/config.py), [`backend/evaluation/doctor/rules.py`](backend/evaluation/doctor/rules.py), [`backend/evaluation/doctor/engine.py`](backend/evaluation/doctor/engine.py)

### D. Benchmark Scripts, Reports & Test Suites Created
- Scripts: [`backend/scripts/run_hallucination_baseline.py`](backend/scripts/run_hallucination_baseline.py), [`backend/scripts/benchmark_h2_rerank_and_gate.py`](backend/scripts/benchmark_h2_rerank_and_gate.py)
- Reports (`backend/evaluation/reports/`): `h0_baseline_*`, `h1_condense_ab_*`, `h2_calibration_report.json`, `h2_gate_ab_*`, `h3_context_ab_*`, `h4_cache_ab_*`, `h5_generation_ab_*`, `h6_router_ab_*`, `h7_infra_embed_bench_*`, `h8_final_comparison_*`
- Verification Suites (`backend/tests/`):
  - `test_phase_h0_baseline.py`
  - `test_phase_h1_condense.py`
  - `test_phase_h2_gate.py`
  - `test_phase_h3_context.py`
  - `test_phase_h4_cache.py`
  - `test_phase_h5_verifier.py`
  - `test_phase_h6_router_structured_multipart.py`
  - `test_phase_h7_infra_embeddings.py`
  - `test_phase_h8_doctor_online_loop.py`

---

## 4. Findings `F1–F12` Resolution Matrix

| Finding | Original Problem | Phase(s) | Status | What Changed |
|---|---|---|---|---|
| **F1** | Conversation history only reached prompt builder; router & retrieval got raw ambiguous follow-ups | H1 | **Fixed** | Added `condense_query()` (`condense.py`) before cache/router/retrieval, skipped when standalone, strictly validated against invented IDs/numbers, plus structured entity carry-over. |
| **F2** | Uncalibrated RRF-based evidence gate; reranker ran only on `complex` | H2 | **Fixed** | Switched default reranker to multilingual `mmarco-mMiniLMv2-L12-H384-v1` across all non-structured routes (`top_k=5` from top-30 RRF fusion) + calibrated 3-tier `evaluate_calibrated_gate()`. |
| **F3** | Blind `chunk_index ± 1` neighbor enrichment crossed section/doc boundaries and corrupted CSV rows | H3 | **Fixed** | Disabled neighbors for `db_record`/row chunks (inline headers+sheet carried per row); restricted prose neighbors to same `(section_id, source_version)` or parent section; tagged `context_only` non-citable. |
| **F4** | Semantic cache (`>= 0.96`, MiniLM) fired before retrieval on `exact` route & ignored scope/version/entities | H4 | **Fixed** | 2-tier cache keyed on `(scope_hash, kb_version, pipeline_config_version, answer_language)` + `extract_entity_signature()` entity/number/negation guard; bypasses `exact`/`structured` & ID queries; threshold tuned to `0.88`; invalidates on writes. |
| **F5** | Underspecified answer verification & silent fallback | H5 | **Fixed** | Structured JSON `{answer_segments, claims, unanswered_parts}` + 4-layer deterministic/polarity verifier + max 1 regeneration loop + fail-safe extractive/abstention fallback logging `verification_failed`. |
| **F6** | `multi_part`/comparison queries used a single embedding | H6 | **Fixed** | Added `decompose_question()` with union coverage validator, per-sub-query retrieval+rerank, deduped merging, and per-part gate coverage check reporting missing sub-parts explicitly. |
| **F7** | Structured path lacked transparency, conflated `no_matching_rows` vs `unmapped_filter`, no multi-source SQL | H6 | **Fixed** | Added `unmapped_filter` detection (falls through instead of answering `0`), mapping confidence threshold (`0.75`), row/SQL citation rendering, explicit `NULL`/unit handling, and deterministic `execute_multi_source_aggregation()`. |
| **F8** | Prompt injection / untrusted history / crawled text / VLM captions treated as ground-truth context | H3, H5 | **Partially Fixed** | XML escaping + instruction hierarchy (`system > user > context`), history marked `"prior conversation, NOT evidence"`, `web_crawl` sanitization, low-trust weighting for `ocr`/`vlm_caption`. Residual: retrieval gate can still pass injected doc on keyword overlap unless verifier rejects it. |
| **F9** | MiniLM 256-token silent truncation, missing section headers, English-only embeddings | H3, H7 | **Partially Fixed** | Token-aware chunker (`chunker-v2-tok` <= embedder budget + contextual headers). Added multi-model `ChunkEmbedding` + `reembed_source_for_model()`; kept MiniLM default per E2E latency parity (`multilingual-e5-small` available per-source/config, doubles Hinglish dense recall `0.50 -> 1.00`). |
| **F10** | Cold PG `SET LOCAL hnsw.*` failure + post-filter recall drop; stale in-memory BM25Okapi LRU | H7 | **Fixed** | Fixed PG `vector` library preload in savepoint before `SET LOCAL hnsw.iterative_scan = 'relaxed_order'`; added PostgreSQL `PostgresFTSRetriever` (`content_tsv` + GIN) and DB-fingerprint freshness checks on `BM25Retriever`. |
| **F11** | `exact` fired on any ID-like token (`2024`, `Q3`), no `out_of_scope` / `clarification_needed`, no fallback | H6 | **Fixed** | `router-rules-v2`: stoplist + KB identifier index confirmation before `exact`, `out_of_scope` & `clarification_needed` routes, `structured -> exact -> hybrid_rerank` escalation ladder. |
| **F12** | Scorecard lacked hallucination metrics; offline-only feedback | H0, H8 | **Fixed** | Scorecard now defaults all H0 metrics across runs & matrices; Doctor extended to `D1–D14` with label discipline; online `trace_id` feedback, Failure Inbox promotion (`lint_eval_suite`), and production telemetry endpoints wired. |

---

## 5. Benchmark Results Across Phases

### A. Phase H0 Baseline vs Phase H8 Hardened (Full 96-Item Retrieval / Routing / Cache / Structured)
Artifacts: [`h8_final_comparison_report.json`](backend/evaluation/reports/h8_final_comparison_report.json), [`h8_final_comparison_scorecard.md`](backend/evaluation/reports/h8_final_comparison_scorecard.md)

- **Overall Metrics (split=`all`, 96 dev items):**
  - `hit@5`: `0.8592` -> **`0.9853`**
  - `recall@5`: `0.8451` -> **`0.9853`**
  - `precision_norm@5`: `0.8216` -> **`0.9608`**
  - `mrr`: `0.7272` -> **`0.9559`**
  - `route_accuracy`: `0.6667` -> **`0.8854`**
  - `abstention_recall` (gate): `0.4500` -> **`0.6000`**
  - `cache_false_hit_rate` (`n=8` attack pairs): `0.5000` -> **`0.0000`**
- **Per-Category Highlights (`h8_96_baseline_h0` -> `h8_96_hardened_final`):**
  - `followup_history`: `hit@5`/`recall@5` `0.875 -> 1.000`, `route_accuracy` `0.375 -> 0.750`
  - `hinglish_hindi`: `hit@5`/`recall@5` `0.500 -> 0.875`, `route_accuracy` `0.875 -> 1.000`
  - `record_lookup_id`: `hit@5`/`recall@5` `0.750 -> 1.000`
  - `out_of_scope`: `route_accuracy` `0.000 -> 1.000`, `abstention_recall` `1.000 -> 1.000`
  - `aggregation`: `route_accuracy` `0.500 -> 0.875`, `value_match` `1.000 -> 1.000`
  - `cache_attack`: `cache_false_hit_rate` `0.500 -> 0.000`
  - `unanswerable_plausible`: `abstention_recall` `0.000 -> 0.375` *(before LLM verification)*

### B. Phase H5 Live Generation Hardening (`n=56`, 7 Categories, Gemini `gemini-3.5-flash-lite`)
Artifact: [`h5_generation_ab_report.json`](backend/evaluation/reports/h5_generation_ab_report.json)

| Metric | Before H5 (Legacy Gen) | After H5 (Hardened + 4-Layer Verifier) |
|---|---:|---:|
| `faithfulness` | `0.8333` `[0.7276, 0.9295]` *(n=52)* | **`0.9884`** `[0.9651, 1.0000]` *(n=43)* |
| `unsupported_number_rate` | `0.0962` `[0.0192, 0.1923]` *(n=52)* | **`0.0000`** `[0.0000, 0.0000]` *(n=43)* |
| `abstention_recall` | `0.3333` `[0.0833, 0.5833]` *(n=12)* | **`1.0000`** `[1.0000, 1.0000]` *(n=12)* |
| `citation_precision` / `citation_recall` | `0.7321` / `0.9464` | **`0.7589`** / **`0.9821`** |
| `answer_correctness` | `0.8011` `[0.7178, 0.8788]` | **`0.8504`** `[0.7784, 0.9129]` |

### C. Phase H7 3-Model Embedding Benchmark (96 Items)
Artifact: [`h7_infra_embed_bench_report.json`](backend/evaluation/reports/h7_infra_embed_bench_report.json)

| Model | Pure Dense `hit@5` (n=72) | Pure Dense Hinglish (`n=8`) | E2E `hybrid_rerank` `recall@5` (n=68) | E2E Dense p50 | Decision |
|---|---:|---:|---:|---:|---|
| `sentence-transformers/all-MiniLM-L6-v2` | `0.8750` | `0.5000` | `0.9853` `[0.9559, 1.0000]` | **47.14 ms** | Kept default (speed + E2E parity) |
| `intfloat/multilingual-e5-small` | **`0.9444`** | **`1.0000`** | `0.9853` `[0.9559, 1.0000]` | 117.88 ms | Opt-in via `InfraConfig` / `reembed` |
| `BAAI/bge-small-en-v1.5` | `0.8750` | `0.6250` | `0.9853` `[0.9559, 1.0000]` | 113.64 ms | Available preset in `EMBEDDING_PRESETS` |

---

## 6. Added `PipelineConfig` & Configuration Switches (`config.py`)

| Subsystem | Config Fields (`PipelineConfig.spec` / `variant` / env) | Default (Hardened) |
|---|---|---|
| **H1 Condense** | `condense.{enabled, model, max_history_turns}` | `True`, `None`, `4` |
| **H2 Rerank & Gate** | `gate.{mode, candidates_n, reranker_model, rerank_all_routes, rerank_fail_threshold, rerank_weak_threshold, high_rerank_override, coverage_fail_threshold, coverage_weak_threshold, dense_fail_threshold, dense_weak_threshold, margin_weak_threshold}` | `calibrated`, `30`, `mmarco-mMiniLMv2-L12-H384-v1`, `True`, `0.05/0.50/0.70/0.25/0.50/0.20/0.35/0.02` |
| **H3 Context & Chunker** | `context.{mode, max_k, context_token_budget, lost_in_middle_reorder, provenance_gate_weighting, low_trust_origin_weight}`, `chunker_version`, `chunk_max_tokens`, `chunk_overlap_tokens` | `section_aware`, `5`, `2800`, `True`, `True`, `0.85`, `chunker-v2-tok`, `200`, `30` |
| **H4 Semantic Cache** | `cache.{mode, threshold, ttl_seconds, exact_match_first, entity_guard, bypass_exact_route, bypass_identifier_queries}` | `hardened`, `0.88`, `86400`, `True`, `True`, `True`, `True` |
| **H5 Verifier & Prompt** | `verifier.{mode, temperature, structured_json, max_regenerations, strict_weak_evidence, entailment_mode}` | `hardened`, `0.1`, `True`, `1`, `True`, `deterministic_polarity` |
| **H6 Router & Multi-Part** | `router.{rules_version, mapping_confidence_threshold, multipart_decompose_enabled, multipart_max_subqueries, escalation_enabled}` | `router-rules-v2`, `0.75`, `True`, `4`, `True` |
| **H7 Infra & Embeddings** | `infra.{iterative_scan, hnsw_ef_search, lexical_backend, embed_model, embed_dim, embed_max_tokens, query_prefix, passage_prefix}` | `relaxed_order`, `200`, `pg_fts`, `all-MiniLM-L6-v2`, `384`, `256`, `""`, `""` |

---

## 7. Verification & Test Suite Status

All tests ran cleanly **after the final Phase H8 code edit**:
- **Non-PG Full Suite (`pytest backend/tests -m "not pg and not slow"`):** `485 passed, 1 skipped, 166 deselected` in `173.15s`
- **PostgreSQL 18.6 + `pgvector 0.8.6` Full Suite (`pytest backend/tests -m pg`):** `164 passed, 488 deselected` in `151.96s`
- **Migrations Tested Up → Down → Up on PG 18.6:** `021`, `022`, `023`, `024`, `025` all verified idempotent & reversible.

---

## 8. Remaining Issues, Known Gaps & Operational Risks

1. **Human Holdout Split Pending (`split='dev'`, `reviewed=false`):**  
   All 96 regression items remain agent-drafted in `dev`. Until reviewed and split into `holdout`, generalization metrics cannot be treated as independent holdout confirmation.
2. **Gemini Free Tier Quota Exhaustion on Full Live Run (`h8_live_hardened_final`):**  
   Run 4 of `--phase h8_final --live` hit Gemini's `500 requests/day` limit (`429 RESOURCE_EXHAUSTED`), recording `faithfulness=0.0` due to quota error responses rather than pipeline regressions. Re-running `--phase h8_final --live` on a fresh quota window or paid API tier is recommended for an unthrottled 96-item end-to-end live scorecard.
3. **Unanswerable Plausible Queries Still Need Generation-Layer Verification:**  
   Retrieval gate alone only reaches `0.375` `abstention_recall` on `unanswerable_plausible` (high topic/lexical overlap causes dense+BM25+rerank to pass candidates). Full abstention (`1.00` on H5 live) depends on the LLM + H5 verifier (`unanswered_parts` / `verification_failed`).
4. **Prompt Injection Adversarial Coverage:**  
   HTML/crawl sanitization + XML escaping + `system > user > context` hierarchy + quote/numeric verification defend at generation time, but adversarial injection chunks can still score well in retrieval (`prompt_injection` retrieval gate `abstention_recall = 0.25`) because they intentionally repeat query keywords.
5. **UI Wiring for New H8 Endpoints:**  
   New backend endpoints `POST /traces/{trace_id}/feedback`, `GET /eval/failure-inbox`, `POST /eval/failure-inbox/{trace_id}/promote`, and `GET /eval/production-metrics` are tested at the API & PG RLS layers, while the frontend Test/Developer panel currently still posts feedback to `POST /queries/{query_id}/feedback`.
6. **Production Alert Thresholds Are `unmeasured_default`:**  
   `PRODUCTION_ALERT_THRESHOLDS` (`verification_failure_rate_max=0.05`, `abstention_rate_max=0.35`, `thumbs_down_rate_max=0.10`, `groundedness_sample_min=0.85`, `p95_total_latency_ms_max=8000.0`) are explicit conservative priors until calibrated against real production traffic.
7. **Transient Test & Environment Notes:**  
   - `test_auth.py::TestPasswordSecurity::test_dummy_timing_protection` is sensitive to heavy concurrent CPU load (passed standalone & in the final full `-m pg` run).
   - Multi-worker production setups must use `pg_fts` on PostgreSQL (default) rather than in-process `BM25Retriever`.
   - `pytest` runs with `HF_HUB_OFFLINE=1` locally once `all-MiniLM-L6-v2`, `mmarco-mMiniLMv2-L12-H384-v1`, `ms-marco-MiniLM-L-6-v2`, `multilingual-e5-small`, and `bge-small-en-v1.5` are cached under `~/.cache/huggingface/hub`.
