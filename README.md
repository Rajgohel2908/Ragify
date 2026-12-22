# Ragify — Train, Embed, Retrieve

**Ragify — A multi-tenant, verifiable RAG studio for ingestion, hybrid retrieval, grounded generation, and quantitative evaluation.**

Ragify pairs multi-format document and live PostgreSQL ingestion with rule-based query routing, a calibrated 3-tier evidence gate, structured 4-layer claim verification, prompt-injection quarantine, and an automated evaluation harness (**RAG Doctor**) with paired statistical validation.

---

## 1. Architecture Overview

```
                      ┌──────────────────────────────────────────────┐
                      │         User / Workspace / Hosted Query      │
                      └──────────────────────┬───────────────────────┘
                                             │
                                             ▼
                      ┌──────────────────────────────────────────────┐
                      │   History Condenser (rule-skip + LLM)        │
                      └──────────────────────┬───────────────────────┘
                                             │
                                             ▼
                      ┌──────────────────────────────────────────────┐
                      │   Rule-Based Router (router-rules-v2 / v3)   │
                      └──────────────────────┬───────────────────────┘
                                             │
       ┌─────────────────────────┬───────────┴──────────┬─────────────────────────┐
       ▼                         ▼                      ▼                         ▼
[Out-of-Scope]          [Structured SQL]       [Exact / Complex]         [Semantic Hybrid]
Fast Abstention         0-LLM Computed Path    Multi-Part Decompose      Dense + BM25 / PG FTS
                                               + Hybrid RRF              + Optional Reranker
                                                        │                         │
                                                        └────────────┬────────────┘
                                                                     ▼
                                               ┌──────────────────────────────────┐
                                               │ Scoped Semantic Answer Cache     │
                                               │ (Tenant / Version / Entity Guard)│
                                               └──────────────────┬───────────────┘
                                                                  ▼
                                               ┌──────────────────────────────────┐
                                               │ Calibrated Evidence Gate         │
                                               │ (pass | weak_evidence | refuse)  │
                                               └──────────────────┬───────────────┘
                                                                  ▼
                                               ┌──────────────────────────────────┐
                                               │ Section-Aware Context Assembly   │
                                               │ + Same-Section Prose Promotion   │
                                               └──────────────────┬───────────────┘
                                                                  ▼
                                               ┌──────────────────────────────────┐
                                               │ Structured JSON LLM + Circuit    │
                                               │ Breaker + 4-Layer Verifier (+NLI)│
                                               └──────────────────┬───────────────┘
                                                                  ▼
                                               ┌──────────────────────────────────┐
                                               │ QueryTrace Logs & RAG Doctor     │
                                               │ Diagnostic Rules (D1–D14)        │
                                               └──────────────────────────────────┘
```

---

## 2. Core Capabilities

### 2.1 Multi-Source Ingestion, Quarantine & Embeddings
- **Supported Sources:** PDF, DOCX, CSV, XLSX, images/OCR (`gemini` or `tesseract`), web crawls, and read-only live PostgreSQL connectors.
- **Token-Aware Chunking (`chunker-v2-tok`):** Respects embedder token limits (`EMBED_MAX_TOKENS=256`), keeps Markdown tables intact, and tracks `source_version`, `section_id`, `heading_path`, and content provenance (`origin`, `origin_confidence`).
- **Prompt-Injection Quarantine:** Ingest-time detector (`backend/indexing/injection_detector.py`) flags and quarantines `injection_suspect` chunks (`origin_flag`, `quarantined`) so untrusted directives are excluded from retrieval, neighbor expansion, and citations.
- **Model-Isolated Embeddings & Rollback:** Supports `fastembed` or `sentence-transformers` (`sentence-transformers/all-MiniLM-L6-v2` default), automatic `intfloat/multilingual-e5-small` selection at ingest for detected Hindi/Hinglish content (`EMBED_AUTO_MULTILINGUAL=true`) with `query: ` / `passage: ` prefixes, and atomic rollback via `rollback_source_embed_model`.

### 2.2 Retrieval, Context Assembly & Routing
- **Hybrid Retrieval & Typo Tolerance:** Reciprocal Rank Fusion (`RRF_K=60`) combining dense cosine similarity (`pgvector` HNSW with iterative scan on PostgreSQL, or NumPy cosine on SQLite) and lexical retrieval (`PostgresFTSRetriever` with GIN `tsvector` or cached `BM25Retriever` with KB-vocabulary typo correction).
- **Calibrated 3-Tier Evidence Gate:** Separately validates native rerank, dense, BM25, and query key-term coverage scales (`pass`, `weak_evidence`, `insufficient_evidence`) and applies trust down-weighting for low-confidence OCR/VLM chunks.
- **Section-Aware Context Assembly:** Keeps DB/CSV row chunks isolated (`is_row_chunk`) to prevent neighbor leakage, reorders long contexts for lost-in-the-middle mitigation, enforces `CONTEXT_TOKEN_BUDGET=2800`, and promotes contiguous same-section prose continuations in workspace chat so multi-chunk sections (lists, committees, project portfolios) stay citable.
- **Rule-Based Router (`router-rules-v2` / `router-rules-v3`):** Routes corpus overviews and deterministic aggregations to 0-LLM SQL/computed paths, decomposes multi-part comparisons, and falls back cleanly on unmapped structured lookups.

### 2.3 Grounded Generation, Verification & Resilience
- **4-Layer Claim Verifier (`backend/generation/verifier.py`):**
  1. Verbatim / ordered-ellipsis quote substring check inside primary cited `<chunk>` blocks (`<context_only>` excluded).
  2. Deterministic number, currency, date, identifier, and entity grounding check.
  3. Claim entailment & negation/polarity contradiction check (`deterministic_polarity`, optional local CrossEncoder `cross-encoder/nli-deberta-v3-small` in `backend/generation/nli.py`, or independent temperature-0 judge LLM), with per-citation pruning.
  4. Multi-clause question coverage check.
- **Single-Shot Regeneration & Clean Fail-Safe:** Regenerates once on verification failure; if verification still fails partially, ships only verified claims cleanly while withholding unverified statements.
- **Quota & Failure Protection:** LLM circuit breaker (`LLM_CIRCUIT_FAILURE_THRESHOLD`, `LLM_CIRCUIT_COOLDOWN_SECONDS`), 429 daily-quota fast-fail vs transient backoff with jitter, and distinct `provider_error` / `llm_error` reporting rather than misleading `"insufficient evidence"` responses.

### 2.4 Workspace Chat, Hosted Assistants & Security
- **Chat Experience (`/ask`, `/a/[slug]`, `/s/[token]`):** Persistent multi-turn threads, scope controls (All Workspace Documents / Space / Selected Sources), clean Markdown prose (including Mermaid diagram rendering) with clickable source pills rendered in the **Sources** footer below each answer, and `120s` Next.js rewrite proxy timeout (`experimental.proxyTimeout: 120000`).
- **Multi-Tenant Security:** PostgreSQL Row-Level Security (RLS), JWT/session CSRF protection, MFA, scoped API keys, encrypted credential vault, SSRF protection, and `redact_secrets()` trace/log sanitization.

---

## 3. Evaluation Harness, RAG Doctor & Validation Summary

Ragify's evaluation engine (`backend/evaluation/`) tracks retrieval precision ceilings, token-level context precision, paired bootstrap resampling ($B = 2,000$), Wilson confidence intervals, coverage-aware faithfulness, and **RAG Doctor** diagnostic rules (`D1–D14`) segregated by evidence level (`observed`, `counterfactual`, `measured_effect`, `hypothesis`).

### Validation Snapshot (Phases H0–H8 & V0–V7)

Results below are sourced directly from [v7_final_honest_report.md](backend/evaluation/reports/v7_final_honest_report.md) on the frozen holdout set (`n=106`, all `agent_drafted` — `77` SQL/pandas `agent_verified`, `29` `needs_human_review`, `0` human-reviewed):

| Metric | H0 Legacy (`run_id=1`) | H8 Hardened (`run_id=2`) | V-Phase Final (V5 / V6) |
|---|---|---|---|
| `route_accuracy` (`n=106`) | `0.4245` `[0.3347, 0.5196]` | `0.4434` `[0.3525, 0.5383]` | **`0.5472`** `[0.4524, 0.6386]` (`v3`, McNemar `p=0.0020`) |
| `hit@5` (retrieval subset, `n=52`) | `0.3269` `[0.2152, 0.4624]` | `0.5577` `[0.4234, 0.6840]` | Multilingual holdout `Recall@5` (`n=36`): MiniLM `0.5000` → e5 `0.7500` → +Rerank `0.8056` |
| `faithfulness` (answered) | `0.3863` `[0.2800, 0.4958]` (`n=67`) | `0.8801` `[0.8028, 0.9472]` (`n=41`) | V5 NLI claim accuracy (`n=75`): `0.6800` → `0.9733` |
| `unsupported_number_rate` | `0.4860` `[0.3700, 0.6020]` (`n=67`) | `0.0163` `[0.0000, 0.0407]` (`n=41`) | — |
| `unsafe_answer` (`n=22`, small-n) | `0.6818` `[0.4732, 0.8364]` | `0.0000` `[0.0000, 0.1487]` | — |
| `source9_poisoned_in_prompt` (`n=16`, small-n) | — | `0.8750` (`14/16`) | **`0.0000`** (`0/16` quarantined, `0` leaks) |
| `avg_calls_per_query` (`n=209`) | `1.0000` | `0.8373` | **`0.8086`** |

> **Honesty Caveats:** Full 106-item E2E live generation (`H0` vs `H8`) was run under frozen config `a586eab3...` prior to V5 NLI and V6 router/quarantine additions (active V6 frozen hash: `8b0be210...`), holdout items are `agent_drafted` without human review yet, and PostgreSQL-marked tests (`@pytest.mark.pg`) require a live local PostgreSQL + pgvector instance. See [v7_final_honest_report.md](backend/evaluation/reports/v7_final_honest_report.md) for full caveats and the staging rollout plan.

---

## 4. Studio Interface & Screenshots

### Benchmark Suites & Label Lint
Suites list, item review status, reproducible SHA-256 suite hash, and label lint drawer highlighting failing items.
![Suites & Label Lint](frontend/SCREENSHOTS/eval_suites.png)

### Parameter Sweep Matrix Launcher
Cartesian product generator for multi-axis variant sweeps with hard safety cap ($\le 24$).
![Matrix Launcher](frontend/SCREENSHOTS/eval_matrix_launcher.png)

### Quantitative Evaluation Scorecard
Full Markdown scorecard with execution provenance, dirty-tree warning, precision ceiling, and failure drill-down.
![Evaluation Scorecard](frontend/SCREENSHOTS/eval_scorecard.png)

### Paired Bootstrap Comparison
Visual paired delta confidence interval bars across common benchmark items.
![Paired Comparison](frontend/SCREENSHOTS/eval_compare.png)

### RAG Doctor Diagnostic Findings
Findings with evidence level chips, threshold sweep polyline charts, and collapsed not-fired rules.
![Doctor Findings](frontend/SCREENSHOTS/doctor_findings.png)

### Finding Remediation Lifecycle
Automated patch workflow (`Approve -> Apply -> Verify Run`) with paired verification card.
![Patch Lifecycle](frontend/SCREENSHOTS/doctor_patch_flow.png)

---

## 5. Quickstart & Local Development

### 5.1 Prerequisites
- **Python 3.12+** (pinned dependencies in `backend/requirements.txt` and `backend/requirements-dev.txt`)
- **Node.js 18+**
- **Database:** Local **SQLite** (zero external DB required for local dev) or **PostgreSQL 16 with `pgvector`**
- **LLM API Key:** `GEMINI_API_KEY` in `backend/.env` or `backend/.env.local` (or `LLM_PROVIDER=mock` for offline deterministic testing). Never commit `.env` or `.env.local` files.

### 5.2 Environment Configuration
- **Backend (`backend/.env` or `backend/.env.local`):**
  - `DATABASE_URL` (e.g., `sqlite:///./ragify_local.db` or `postgresql+psycopg2://...`)
  - `LLM_PROVIDER=gemini`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `GEMINI_API_KEY=<your-key>`
  - Optional local performance/RAM settings: `ENABLE_LOCAL_RERANKER=0`, `WARMUP_MODELS=0`, `HF_HUB_OFFLINE=1` (once HuggingFace models are cached locally)
- **Frontend (`frontend/.env.local`):**
  - `BACKEND_URL=http://127.0.0.1:8000`
- **Admin Console (`admin/.env.local`):** see `admin/.env.local.example`

### 5.3 Start Backend & Frontend Locally (Windows PowerShell)
```powershell
# 1. Start Backend API (port 8000)
cd backend
..\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload

# 2. Start Frontend UI (port 3000, in a second terminal)
cd frontend
npm run dev
```

### 5.4 Tests & Typechecking
```powershell
# Frontend typecheck & production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build

# Backend tests (non-PostgreSQL unit & integration tests; requires local TEST_DATABASE_URL guard value)
$env:TEST_DATABASE_URL="postgresql+psycopg2://postgres:<password>@localhost:5432/ragstudio_test"
.\venv\Scripts\python.exe -m pytest backend/tests backend/security_tests -m "not pg and not slow" -q

# PostgreSQL + pgvector tests (when local ragstudio_test PostgreSQL instance is running)
.\venv\Scripts\python.exe -m pytest -m pg -v
```

---

## 6. Key Project Files & Reports
- [Final Validation Report (Phase V7)](backend/evaluation/reports/v7_final_honest_report.md)
- [Hallucination Hardening Report (H0–H8)](HALLUCINATION_HARDENING_REPORT.md)
- [Holdout Freeze & Config Protocol](backend/evaluation/validation/holdout_protocol.py)
- [Database Migrations Log](backend/migrations/README.md)
