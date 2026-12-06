# Whole-Project Engineering Review Report — `d:\PROJECT\sift` (Ragify / Locus)

**Review Date:** 2026-12-06  
**Target Workspace:** `d:\PROJECT\sift` (Windows NTFS directory junction to `D:\PROJECT\locus`)  
**Review Mode:** Read-only whole-codebase audit across all 4 balanced review shards (0 product/test files modified)  
**Scope:** ~329+ active source, configuration, migration, script, test, security-test, frontend, and documentation files (excluding `venv/`, `test_venv/`, `node_modules/`, `.next/`, `.git/`, `backend/uploads/`, and `frontend/SCREENSHOTS/`)

---

## 1. Executive Summary

**Ragify** (formerly **Sift** / **Locus**) is a multi-tenant Retrieval-Augmented Generation (RAG) and data-quality platform built on **FastAPI + SQLAlchemy 2.0 + PostgreSQL 16 (`pgvector` + Row-Level Security)**, **Next.js 14 (App Router) + Tailwind CSS**, and an embeddable JS widget (`frontend/public/widget.js`). It implements multi-modal ingestion, SSRF-guarded web crawling, deterministic profiling and versioned tabular cleaning, hybrid dense/BM25/cross-encoder retrieval, rule-based query routing with deterministic SQL aggregation, quantitative evaluation + **RAG Doctor v1**, a strategy recommender, and a RaaS control plane (auth/MFA, Spaces, Assistants, scoped API keys, PostgreSQL connectors, AES-256-GCM credential vault, and an access-controlled semantic layer).

### Overall Production-Readiness Assessment: **NOT READY FOR MULTI-TENANT PRODUCTION**
While core algorithms (hybrid RRF fusion, text-span evaluation metrics, paired bootstrap statistics, AES-256-GCM envelope encryption, deterministic SQL aggregation) are thoughtfully engineered and **409 / 416** backend tests pass in a complete Python 3.13 environment, **five systemic issues** currently block safe production deployment:

1. **Broken Auth, RBAC & Multi-Tenant Isolation Boundaries:**
   - `get_current_auth()` trusts client-supplied `X-Tenant-Id` without rejecting non-members (`BUG-C01`), exposing other tenants' Spaces, Assistants, Connectors, and live external DB schemas.
   - `POST /auth/forgot-password` unconditionally returns raw `reset_token` in HTTP 200 JSON responses (`BUG-C02`), enabling unauthenticated account takeover.
   - 82 allowlisted Phase 1–8.1 workspace endpoints (`ingest`, `sources`, `documents`, `cleaning`, `indexing`, `rag`, `recommender`, `eval`, `doctor`, `/upload`, `/reports`) lack `get_current_auth`/`set_tenant_context` (`BUG-C04`, `BUG-C05`).
   - Stage C/D access classes (`private`/`user_scoped`) are bypassed because `connectors/pipeline.py` auto-indexes `'private'` tables into public `chunks` and `public_chat.py` never invokes `access.scope.resolve_request_scope` or `SemanticExecutor` (`BUG-C03`), while `hosted_chat_endpoint` passes `source_ids=[]` into `build_schema_context()`, scanning structured tables across all tenants (`BUG-C07`).
2. **Broken Frontend-to-Backend Contracts & MFA Lockout:**
   - `/console/settings` calls non-existent `/api/tenants/*` endpoints (`BUG-H20`), `/sources/[id]` fails on roles/proposals/rows/quality/chunks contracts (`BUG-H21`), `/evaluation` & `/pipeline` send wrong query parameters (`BUG-H22`), and `/login` aborts on HTTP 401 before inspecting `X-Locus-MFA-Required: true`, locking out all MFA-enabled users (`BUG-H23`).
3. **Production Runtime & Scale Hazards:**
   - `ENABLE_LOCAL_RERANKER=0` in production returns `PassThroughReranker`, causing `hybrid_rerank` and `complex` auto-routed queries to fail the `0.50` rerank evidence gate (`BUG-H08`).
   - `BM25Retriever` caches are never invalidated on `delete_source()` (`BUG-H11`); `eval` background tasks use a suspended `next(get_db())` with `tenant_id=-1` and ignore `max_llm_calls` (`BUG-C08`); `connectors/scheduler.py` uses session-level advisory locks across commits and lacks a background worker (`BUG-H05`); `crawler` `robots_cache.py` and `sitemap_parser.py` bypass `ssrf_guard` (`BUG-C06`).
4. **Closed-Loop RAG Doctor & Metric Integrity Defects:**
   - Doctor patches for `D1`, `D2`, `D5`, `D6`, and `D7` silently no-op or verify the wrong metric (`BUG-H16`); `lint_eval_suite` crashes with `AttributeError` on page-numbered items (`ch.metadata` vs `ch.metadata_`, `BUG-H17`); `invalid_citation_rate` is mathematically forced to `0.0` (`BUG-H18`).
5. **Broken Local Test Environment & Severe Documentation/OpenAPI Drift:**
   - `venv` lacks `pytest`/`bandit`/`pip-audit`, `test_venv` lacks `email_validator`/`pyjwt` (and `backend/conftest.py` unconditionally imports `main` on every unit test, causing 331 setup errors), 4 tests fail in the baseline suite, `backend/openapi.json` is missing 91 of 131 live routes and mounts duplicate `/eval/eval/items/{id}/review` (`BUG-H19`), and `docs/` + `project_audit/` exhibit widespread endpoint, model, and branding drift (`BUG-M19`).

---

## 2. Coverage Summary (Even Whole-Project Review Across All 4 Shards)

All areas of `d:\PROJECT\sift` were partitioned into 4 balanced shards and reviewed evenly without modifying any repository files:

| Shard | Areas & Directories Covered | Approximate Scope | Raw Shard Findings (C / H / M / L) | Consolidated Unique Findings | Verification Executed |
|---|---|---|---|---|---|
| **Shard 1: Platform Foundation, Auth, RLS, Vault, Connectors & Semantic** | Root configs (`pytest.ini`, `conftest.py`, `.gitignore`), `backend/{main,config,db,conftest,requirements*,.env*}`, `migrations/` (16 SQL + README), `auth/` (11), `access/` (3), `vault/` (2), `connectors/` (6), `semantic/` (3), `routers/{auth,api_keys,spaces,assistants,connectors,access}.py`, 12 ops scripts, `security_tests/` (25), 11 Shard 1 tests | ~84 files | **21** (4 C, 7 H, 7 M, 3 L) | **21** (4 C*, 7 H, 7 M, 3 L) | Baseline `pytest` (4 failures in Shard 1), Bandit `B324`/`B310`/`B608`, `scan_credentials.py`, `test_venv` on `test_connectors_enhancements.py` & `test_prod_config.py` |
| **Shard 2: Ingestion, Data Quality, Indexing, Retrieval, Routing, Structured & Chat** | `parsers/` (5), `crawler/` (6), `profiler/` (6), `cleaning/` (3), `indexing/` (3), `retrieval/` (7), `routing/` (4), `structured/` (3), `generation/` (4), `routers/{ingest,sources,documents,cleaning,indexing,rag,public_chat,workspace_chat,insights}.py`, 6 demo/calib scripts, `sample_data/` (15), 19 Shard 2 tests | ~89 files | **22** (3 C, 8 H, 9 M, 2 L) | **21** (2 C*, 8 H, 9 M, 2 L) | `test_venv` on 10 unit test files (194 errors); Python 3.13 `pytest` across all 19 files (**228 passed, 3 skipped**); Bandit `B324`/`B608`/`B113` audited |
| **Shard 3: Recommender, Evaluation, RAG Doctor, Docs, Scripts & `project_audit/`** | `recommender/` (4), `routers/recommender.py`, `evaluation/` (12 incl. `doctor/`), `routers/{eval,doctor}.py`, `reports/`, `demo_phase6b.py`, `demo_phase7.py`, 11 Shard 3 tests, `README.md`, `LICENSE`, `backend/README.md`, `backend/openapi.json`, `docs/` (12), `scripts/` (5), `project_audit/` (10) | ~74 files | **10** (2 C, 4 H, 3 M, 1 L) | **10** (2 C, 4 H, 3 M, 1 L) | `scripts/check_docs.py` (exit `0`); `test_venv --noconftest` on pure unit tests (**61 passed**); `app.openapi()` vs `backend/openapi.json` diff (`131` vs `40` paths) |
| **Shard 4: Frontend App, Console, Components, Lib, Widget & Scripts** | `frontend/` config/docs (11), `public/` incl. `widget.js` (14), `src/lib/` (5), all `src/app/` routes (31 incl. gitignored `app/docs/*`), all `src/components/` (23 incl. `docs/*` & `landing/*`), `frontend/scripts/` (9) | ~93 files | **14** (0 C, 6 H, 7 M, 1 L) | **14** (0 C, 6 H, 7 M, 1 L) | `tsc --noEmit --incremental false` (exit `0`); `eslint src/` (exit `0`, 8 warnings); `next build` baseline (exit `0`); `LocusLogo` grep (0 dangling imports) |
| **Total** | **100% of active repository modules & subsystems** | **~329+ files** | **67 raw shard findings** | **66 unique consolidated bugs** (8 C, 25 H, 26 M, 7 L) | Full backend & frontend tooling executed/recorded |

*\*Note: `S1-BUG-04` and `S2-BUG-01` (unauthenticated legacy Phase 1–6 endpoints across `main.py` and Shard 2 routers) are consolidated into `BUG-C04` (counted once under Shard 1 in the consolidated column; all file paths from both shards are preserved).*

---

## 3. Existing Tooling & Verification Evidence (Read-Only)

All existing test, lint, typecheck, build, security, and doc-verification tools in `d:\PROJECT\sift` were executed or attempted read-only (verified by identical pre- and post-run `git status --short`: `45 M, 1 D, 7 ??`; see `GATE_RESULT.md` for full logs):

| Tool / Check | Exact Command | Exit Code | Recorded Result & Corroborated Findings |
|---|---|---|---|
| **Backend `pytest` (`venv`)** | `d:\PROJECT\sift\venv\Scripts\python.exe -m pytest --version` | `1` | `No module named pytest` (`pytest`, `bandit`, `pip-audit` missing from `venv`). |
| **Backend `pytest` (`test_venv`)** | `d:\PROJECT\sift\test_venv\Scripts\pytest.exe backend/tests backend/security_tests -v --tb=short` | `2` | Aborted collection: `321 collected / 13 errors` (`ModuleNotFoundError: No module named 'email_validator'` and `'jwt'`). With `--continue-on-collection-errors`: exit `1`, **`331 errors, 3 skipped, 0 passed`** (`backend/conftest.py:140` imports `main`). |
| **Backend `pytest` (`test_venv --noconftest`)** | `$env:PYTHONPATH="D:\PROJECT\sift\backend"; .\test_venv\Scripts\pytest.exe --noconftest backend/tests/test_eval_matching.py backend/tests/test_eval_metrics_stats.py backend/tests/test_phase6b_rules.py -v` | `0` | **61 passed in 2.09s** (confirms `test_venv` fails only because of `backend/conftest.py` + missing auth packages). |
| **Backend `pytest` (Python 3.13 PATH — Complete Env)** | `C:\Users\91966\AppData\Local\Programs\Python\Python313\Scripts\pytest.exe backend/tests backend/security_tests -v --tb=short` | `1` | **416 collected: 409 passed, 4 failed, 3 skipped** (754 warnings, 401.26s). Postgres (`localhost:8887/ragstudio_test`) is running, so all **58 `-m pg`** tests ran and passed; **3 skipped** (`RUN_SLOW` unset). |
| **Backend `bandit`** | `bandit.exe -r backend -x backend/tests,backend/security_tests -ll` | `1` | Scanned 25,071 LOC: **2 High** (`B324` MD5 in `connectors/postgres/connector.py:385` & `indexing/embedder.py:103`), **29 Medium** (`B310` in `access/tokens.py:110`, `B608` SQL f-strings, `B113` missing `requests` timeouts in demo scripts), **85 Low**. |
| **Backend `pip-audit`** | `pip-audit.exe -r backend/requirements.txt [--no-deps --disable-pip]` | Timeout | `pip-audit` 2.10.1 absent from `venv`/`test_venv`; global `pip-audit` timed out in both default (>6m21s) and `--no-deps --disable-pip` (30s / 90s) modes. |
| **Credential Scan** | `d:\PROJECT\sift\venv\Scripts\python.exe backend/scripts/scan_credentials.py` | `0` | Always exits `0`; reported **62 matched lines** (5 actual hardcoded DB passwords + test fixtures/docs/param names). |
| **Docs Verification** | `d:\PROJECT\sift\venv\Scripts\python.exe scripts/check_docs.py` | `0` | **PASS** (`8/8` docs in `docs/` validated — passes despite broken endpoint docs & stale `facts.json`). |
| **Frontend `tsc`** | `.\node_modules\.bin\tsc.cmd --noEmit --incremental false` (in `frontend/`) | `0` | **PASS** — 0 TypeScript errors (`tsconfig.tsbuildinfo` preserved). |
| **Frontend `eslint`** | `.\node_modules\.bin\eslint.cmd src/` (in `frontend/`) | `0` | **PASS** — 0 errors, **8 warnings** (6 `react-hooks/exhaustive-deps`, 2 `@next/next/no-page-custom-font`). |
| **Frontend `next build` (Baseline)** | `npm run build` (recorded in `TOOLING_BASELINE.md`) | `0` | **PASS** — 33 routes built; emits same 8 ESLint warnings + 3 `metadataBase` warnings. |
| **Live OpenAPI Diff** | `app.openapi()` vs `backend/openapi.json` | `0` | **131** live paths vs **40** in `backend/openapi.json` (**91 missing endpoints**; duplicate `/eval/eval/items/{id}/review` found). |

### Corroborated Baseline `pytest` Failures (4)
1. `backend/tests/test_auth.py:194` (`TestAuthLifecycle::test_signup_verify_login_me_logout`): asserts `"locus_session" in res_login.cookies`, but backend now sets `ragify_session` and `ragify_csrf` (**BUG-M01**).
2. `backend/tests/test_route_security_policy.py:235` (`test_default_deny_all_routes_classified`): fails on unclassified `GET /health` (**BUG-M03**).
3. `backend/security_tests/test_sec_fixes.py:75` (`test_sec_stat_01_no_tracked_secrets`): fails on 5 tracked files containing hardcoded local DB password fallback (**BUG-H07**).
4. `backend/security_tests/test_sec_fixes.py:284` (`test_sec_dep_01_vulnerable_dependencies_upgraded`): fails asserting `"requests>=2.33.0"` in `backend/requirements.txt`, which removed `requests` in favor of `httpx` (**BUG-M07**).

---

## 4. R1 — Whole-Project Bugs & Proposed Fixes

> **Note:** **66 unique bugs** (**8 Critical, 25 High, 26 Medium, 7 Low**) evenly covering Shards 1–4. All secrets from `backend/.env` and fallback DB URLs are redacted.

### Severity × Area Summary Matrix

| Severity | Shard 1 (Foundation/Auth/Vault/Connectors/Semantic) | Shard 2 (Pipeline/Crawler/Retrieval/Routing/Chat) | Shard 3 (Recommender/Eval/Doctor/Docs) | Shard 4 (Frontend/Widget/Scripts) | Total |
|---|---:|---:|---:|---:|---:|
| **Critical** | 4 | 2 | 2 | 0 | **8** |
| **High** | 7 | 8 | 4 | 6 | **25** |
| **Medium** | 7 | 9 | 3 | 7 | **26** |
| **Low** | 3 | 2 | 1 | 1 | **7** |
| **Total** | **21** | **21** | **10** | **14** | **66** |

---

### CRITICAL SEVERITY (8)

#### [BUG-C01] Cross-Tenant IDOR & RLS Bypass via `X-Tenant-Id` Header on `get_current_auth` Routes *(Shard 1 — `S1-BUG-01`)*
- **Severity:** `Critical` | **Area:** Auth / RBAC / Multi-Tenant RLS
- **Location:** `backend/auth/dependencies.py:137-172`, `backend/routers/spaces.py:33-51, 93-142`, `backend/routers/assistants.py:74-98, 153-186`, `backend/routers/connectors.py:110-120, 201-244, 329-356, 385-408`
- **Observed Behavior:** `get_current_auth()` resolves `target_tenant_id` from the client-supplied `X-Tenant-Id` header (`dependencies.py:137-138`), loads `Tenant` and `Membership(user_id=user.id, tenant_id=target_tenant_id)`. When `membership` is `None` (the user is not a member of `target_tenant_id`) and `not user.is_platform_admin`, `get_current_auth()` does **not** raise `403`. Instead, it sets PostgreSQL RLS context to the victim's tenant (`set_tenant_context(db, tenant.id)` at line `172`), returns `AuthContext(tenant=tenant, membership=None, role=None)`, and—if `session_rec.tenant_id` was `None`—persists `session_rec.tenant_id = tenant.id` (`166-168`). Every endpoint using `get_current_auth` without `require_role` (all read routes in `spaces.py`, `assistants.py`, `connectors.py`, including `POST /connectors/{id}/discover` which decrypts the victim's DB secret and connects to their DB) serves Tenant B's data to any user from Tenant A.
- **Impact:** Complete cross-tenant data breach and external database schema exposure across workspaces.
- **Proposed Fix:** Immediately after resolving `tenant` and `membership` in `backend/auth/dependencies.py` (`~line 163`), raise `HTTPException(status_code=403, detail="You do not have membership access to the requested workspace.")` whenever `tenant and not membership and not user.is_platform_admin`. Never persist `session_rec.tenant_id` without verified membership, and add `require_role(["owner", "admin", "member", "viewer"])` (or `["owner", "admin"]` for `discover_catalog`) on all routes in `spaces.py`, `assistants.py`, and `connectors.py`.

#### [BUG-C02] Unauthenticated Account Takeover via Password Reset Token Leak (`POST /auth/forgot-password`) *(Shard 1 — `S1-BUG-02`)*
- **Severity:** `Critical` | **Area:** Authentication Lifecycle (`backend/routers/auth.py`)
- **Location:** `backend/routers/auth.py:129, 219-221, 598-605, 735`
- **Observed Behavior:** `forgot_password()` (`598-605`) unconditionally attaches `resp["reset_token"] = raw_reset_token` to the HTTP 200 JSON response (`# Return reset_token in dev/test mode for automation`) with **no** `if not config.IS_PRODUCTION` guard. Similarly, `signup()` auto-verifies `email_verified_at=now` (`129`) and returns `verification_token`, `session_token`, and `csrf_token` in the JSON body (`219-221`), and `invite_user()` returns `invite_token` (`735`).
- **Impact:** Any unauthenticated attacker knowing a user's email address can call `/auth/forgot-password`, extract `reset_token`, and take over any account (including `owner` and `is_platform_admin` accounts).
- **Proposed Fix:** Strip `reset_token`, `verification_token`, and `invite_token` from HTTP JSON responses whenever `config.IS_PRODUCTION` is `True` (or require an explicit `EXPOSE_AUTH_TOKENS_FOR_TEST=1` flag gated on `not config.IS_PRODUCTION`), and leave `email_verified_at=None` at `signup()` until `/verify-email` completes.

#### [BUG-C03] Stage C/D Access Controls (`private` / `user_scoped` & `X-Locus-User-Token`) Bypassed in Live RAG & Public Chat *(Shard 1 — `S1-BUG-03`)*
- **Severity:** `Critical` | **Area:** Cross-Module Security — Access / Semantic / Connectors / Public Chat
- **Location:** `backend/connectors/pipeline.py:127-140, 255-280`, `backend/access/scope.py:129-167`, `backend/routers/assistants.py:41-71, 102-245`, `backend/routers/public_chat.py:278-316`
- **Observed Behavior:** `run_connector_sync()` creates `SemanticTable` rows with `access_class='private'` (`pipeline.py:258-266`) to fail closed until configured, yet immediately calls `perform_indexing()` (`271-279`), embedding every active row of that `'private'` table into `chunks` and attaching the `Source` to `SpaceSource` (`134-139`). Meanwhile, `public_chat.py:278-316` only uses `auth.scope.Scope` (space-to-source mapping) and **never** calls `access.scope.resolve_request_scope()`, `access.tokens.verify_user_token()`, or `semantic.executor.SemanticExecutor` (which are wired only to `/console/access/simulate` in `routers/access.py`). Furthermore, `Assistant.user_token_config` (`db.py:692`) is not exposed in `AssistantCreate`/`AssistantUpdate`/`get_assistant` in `routers/assistants.py`.
- **Impact:** Any PostgreSQL table synced into a Space connected to a public Assistant is immediately searchable and exfiltrable by anonymous visitors via `/v1/chat` and `/v1/hosted/{slug}/chat`, completely bypassing `private` and `user_scoped` isolation.
- **Proposed Fix:** Skip chunk indexing in `connectors/pipeline.py` when `SemanticTable.access_class != 'public'` (or tag chunks with `access_class` + `owner_key` and enforce access filtering in retrieval/generation), wire `access.scope.resolve_request_scope()` and `SemanticExecutor` into `public_chat.py` (and `workspace_chat.py`/`rag.py`), and expose `user_token_config` in `routers/assistants.py`.

#### [BUG-C04] Unauthenticated Legacy Phase 1–6 Routers & Broken `main.py:/upload` Session/Tenant Handling *(Shards 1 & 2 — `S1-BUG-04` + `S2-BUG-01`)*
- **Severity:** `Critical` | **Area:** Core Entrypoint & Phase 1–6 Workspace Routers
- **Location:** `backend/main.py:526-752`, `backend/routers/ingest.py:58-59, 161-190`, `backend/routers/sources.py:44-71, 153-189, 223-286`, `backend/routers/documents.py:26-69, 131-164`, `backend/routers/cleaning.py:53-622`, `backend/routers/indexing.py:166-281`, `backend/routers/rag.py:54-451`, `backend/tests/test_route_security_policy.py:45-128`
- **Observed Behavior:** 37 Phase 1–6 endpoints (`test_route_security_policy.py:46-81`: `/upload`, `/reports*`, `/ingest/url`, `/sources/*` except `GET /sources/{id}` and `DELETE /sources/{id}`, `/documents/*`, `/proposals/*`, `/index*`, `/query*`, `/route`, `/retrieve/compare`; 82 total routes when combined with Phase 7–8.1 in `BUG-C05`) are allowlisted in `PUBLIC_ROUTE_ALLOWLIST` without `get_current_auth`. Ad-hoc session lookups in `main.py:543`, `sources.py:50,160`, and `rag.py:128` hardcode `"locus_session"` (ignoring `"ragify_session"`), skip `expires_at`/`revoked_at`/`user.status`/`Membership` checks, silently fall back to `tenant_id = 1`, never call `set_tenant_context()`, and in `main.py:646,651` omit `tenant_id` on `FileRecord`/`QualityReport`.
- **Impact:** Any unauthenticated caller can read any tenant's documents/chunks/reports/traces, upload files, trigger SSRF-capable crawls, mutate cleaning proposals, and run indexing; logged-in `ragify_session` users silently write `FileRecord`/`QualityReport` to Tenant 1.
- **Proposed Fix:** Require `auth: AuthContext = Depends(get_current_auth)` + `require_role` across `/upload`, `/reports*`, `ingest.py`, `sources.py`, `documents.py`, `cleaning.py`, `indexing.py`, and `rag.py`; remove hand-rolled cookie queries and `tenant_id = 1` fallbacks; filter/stamp `tenant_id=auth.tenant_id` on all ORM queries/inserts; and remove these routes from `PUBLIC_ROUTE_ALLOWLIST`.

#### [BUG-C05] Unauthenticated Endpoints & Missing Tenant / RLS Scoping in Recommender, Evaluation, and RAG Doctor Routers *(Shard 3 — `S3-01`)*
- **Severity:** `Critical` | **Area:** Evaluation, RAG Doctor & Recommender APIs (`backend/routers/`)
- **Location:** `backend/routers/recommender.py:93-490`, `backend/routers/eval.py:140-780`, `backend/routers/doctor.py:55-153`, `backend/db.py:387-550, 961-980`, `backend/migrations/013_tenants_rls.sql:169-251`
- **Observed Behavior:** `get_db()` (`db.py:973-978`) initializes every session with `set_tenant_context(db, None)` (`locus.tenant_id = '-1'`), while `013_tenants_rls.sql:169-251` enables `FORCE ROW LEVEL SECURITY` on `recommendations`, `pipeline_configs`, `eval_suites`, `eval_items`, `eval_runs`, `eval_results`, `doctor_reports`, and `doctor_findings`. None of the endpoints in `recommender.py`, `eval.py`, or `doctor.py` depend on `get_current_auth`/`require_role` or call `set_tenant_context()`, and created ORM rows never set `tenant_id` (defaulting to `1`).
- **Impact:** Under `locus_app` (`NOBYPASSRLS`), all reads return 0 rows and all writes fail with RLS `42501`; under `BYPASSRLS`, all evaluation suites, benchmarks, recommendations, and doctor reports are globally unauthenticated and cross-tenant exposed.
- **Proposed Fix:** Add `auth: AuthContext = Depends(get_current_auth)` + `require_role` across `recommender.py`, `eval.py`, and `doctor.py`; validate ownership of supplied `source_ids`; and propagate `tenant_id=auth.tenant_id or 1` into all created `Recommendation`, `PipelineConfig`, `EvalSuite`, `EvalItem`, `EvalRun`, `EvalResult`, `DoctorReport`, and `DoctorFinding` rows.

#### [BUG-C06] SSRF Guard Bypassed in `robots_cache.py` and `sitemap_parser.py` via Unvalidated URLs & `follow_redirects=True` *(Shard 2 — `S2-BUG-02`)*
- **Severity:** `Critical` | **Area:** Web Crawler & SSRF Guard (`backend/crawler/`)
- **Location:** `backend/crawler/robots_cache.py:44-55`, `backend/crawler/sitemap_parser.py:40-55, 81-88, 104-112`
- **Observed Behavior:** Unlike `fetcher.py:60-64` (which sets `follow_redirects=False` to check every hop), `robots_cache.py:49` passes `follow_redirects=True`. Worse, `sitemap_parser.py:40-55` follows arbitrary `Sitemap:` directives from untrusted `robots.txt` and lines `104-112` recurse into arbitrary `<sitemap><loc>...</loc></sitemap>` URLs from untrusted XML **without calling `validate_url()`**, without checking same-domain, and without enforcing `MAX_RESPONSE_BYTES` (`5 MB`), fetching them at line `82` with `follow_redirects=True`.
- **Impact:** A malicious target site can redirect `/robots.txt` or embed `Sitemap: http://169.254.169.254/latest/meta-data/` or `<sitemap><loc>http://127.0.0.1:8000/...</loc></sitemap>` to probe internal/metadata endpoints or trigger unbounded response OOMs.
- **Proposed Fix:** Route all fetches in `robots_cache.py` and `sitemap_parser.py` through `crawler.fetcher.fetch_page()` (with `follow_redirects=False`, hop-by-hop `validate_url()`, and streaming 5 MB limit) and validate every `Sitemap:` and child `<sitemap><loc>` URL via `validate_url()` + same-host checks before fetching.

#### [BUG-C07] Hosted Chat Passes `source_ids=[]` While `auto` Routing Loads Structured Schemas Across All Tenants *(Shard 2 — `S2-BUG-03`)*
- **Severity:** `Critical` | **Area:** Public Chat / Routing / Generation (`public_chat.py`, `generation/answer.py`, `routing/context.py`)
- **Location:** `backend/routers/public_chat.py:453-463`, `backend/generation/answer.py:409`, `backend/routing/context.py:122-125`
- **Observed Behavior:** `hosted_chat_endpoint` (`public_chat.py:453`) calls `execute_query(..., source_ids=[], scope=scope)` without resolving `source_ids` from `assistant.space_ids` (unlike `/v1/chat` at `281-284`). Inside `execute_query()` (`answer.py:409`), when `strategy == "auto"`, `build_schema_context(db=db, source_ids=source_ids, version=version)` runs **before** `scope` filtering. Inside `build_schema_context()` (`context.py:123`), `if source_ids:` treats `[]` identically to `None`, querying `db.query(Source)` across **all tenants** and letting `execute_aggregation()` (`answer.py:447`) query another tenant's structured rows.
- **Impact:** Cross-tenant data leakage via deterministic SQL aggregation whenever `strategy="auto"` is called with `source_ids=[]` (via hosted chat or `POST /route`).
- **Proposed Fix:** Intersect `source_ids` with `scope.resolve_allowed_source_ids(db)` at the top of `execute_query()` *before* `build_schema_context()` (returning `insufficient_evidence` if empty); distinguish `source_ids is None` vs `[]` in `build_schema_context()` (returning an empty context for `[]` and filtering by `tenant_id`); and resolve `source_ids` from `SpaceSource` in `hosted_chat_endpoint`.

#### [BUG-C08] Evaluation Background Tasks Use Suspended `get_db()` Generator, Drop Tenant Context, and Ignore `max_llm_calls` *(Shard 3 — `S3-02`)*
- **Severity:** `Critical` | **Area:** Evaluation Execution & Resource/Budget Safety (`backend/routers/eval.py`, `backend/evaluation/`)
- **Location:** `backend/routers/eval.py:123, 140-147, 456-498, 668-694`, `backend/evaluation/engine.py:852-940`, `backend/evaluation/matrix.py:106-110`
- **Observed Behavior:** `run_evaluation_background(run_id: int)` (`eval.py:140-147`) acquires a DB session via `db = next(get_db())` without running the generator's `finally` block or setting `locus.tenant_id`, and takes no `tenant_id` or `max_llm_calls`. Additionally, `CreateRunRequest.max_llm_calls` (`eval.py:123`) is accepted in the schema but **completely ignored** in both `wait=True` (`483`) and background (`486`) paths, and `generate_matrix_runs` (`matrix.py:108`) never passes a `CallBudgetTracker` to `execute_eval_run()`.
- **Impact:** Under PostgreSQL RLS (`locus_app`), background eval runs cannot see `EvalRun(id=run_id)` (`locus.tenant_id = -1`) and remain `queued` indefinitely; `max_llm_calls` never bounds actual Gemini LLM/Judge spend.
- **Proposed Fix:** Pass `tenant_id` and `max_llm_calls` to `run_evaluation_background`, open `with SessionLocal() as db:`, call `set_tenant_context(db, tenant_id)`, construct `CallBudgetTracker(max_calls=max_llm_calls)` when specified, and wire `budget_tracker` into `execute_eval_run` for both single and matrix runs.

---

### HIGH SEVERITY (25)

#### [BUG-H01] Hardcoded Fallback Cryptographic Keys Permitted in Production (`Vault` & `MFA`) *(Shard 1 — `S1-BUG-05`)*
- **Severity:** `High` | **Area:** Cryptography / Vault / MFA
- **Location:** `backend/vault/keys.py:32, 76-83, 116-119`, `backend/config.py:156`, `backend/auth/mfa.py:21-32`
- **Observed Behavior:** `MasterKeyRing._load_keys()` falls back to `_DEV_FALLBACK_SEED = b"locus-development-envelope-master-key-seed-2026"` when `LOCUS_MASTER_KEYS` is empty/invalid even when `config.IS_PRODUCTION` is `True`. `config.RAGIFY_MFA_ENCRYPTION_KEY` defaults to `"ragify_mfa_key_change_in_prod_32b!"` with no production startup validation. `auth/mfa.py:21-32` also re-runs 100,000-iteration PBKDF2 on every encrypt/decrypt call without caching.
- **Impact:** Omitting env secrets in production encrypts connector credentials and TOTP secrets under hardcoded repo constants.
- **Proposed Fix:** Raise `RuntimeError`/`VaultError` at startup and in `_load_keys()` when `config.IS_PRODUCTION` and either `LOCUS_MASTER_KEYS` is unset or `RAGIFY_MFA_ENCRYPTION_KEY` equals the dev default; cache the derived Fernet cipher in `auth/mfa.py`.

#### [BUG-H02] `016_semantic_layer.sql` Omitted from `db.py::init_db()`, Missing RLS/Migrations for `chat_threads`/`chat_messages`, and Missing `ColumnRole.tenant_id` *(Shard 1 — `S1-BUG-06`)*
- **Severity:** `High` | **Area:** Database Schema & Migrations
- **Location:** `backend/db.py:184-196, 739-765, 918`, `backend/migrations/013_tenants_rls.sql:82-92`, `backend/migrations/016_semantic_layer.sql:1-89`
- **Observed Behavior:** `db.py:918` runs `"002_phase2.sql"`..`"015_connectors_vault.sql"`, omitting `"016_semantic_layer.sql"`; existing DBs miss `assistants.user_token_config` (`UndefinedColumn`) and RLS/grants on `semantic_tables`/`semantic_columns`/`metrics`. `ChatThread` and `ChatMessage` (`db.py:739-765`) lack any `.sql` migration or RLS policies. `013_tenants_rls.sql:83-91` adds `tenant_id INT NOT NULL` to `column_roles`, yet ORM `ColumnRole` (`db.py:184-196`) has no `tenant_id` field.
- **Impact:** Existing DB upgrades break `Assistant` queries, `chat_threads`/`chat_messages` lack RLS isolation, and `ColumnRole` inserts fail `NOT NULL`/`WITH CHECK` under PostgreSQL.
- **Proposed Fix:** Add `"016_semantic_layer.sql"` to `db.py:918`, create `017_chat_threads_rls.sql` enabling `FORCE ROW LEVEL SECURITY` + `locus_app` grants on `chat_threads` and `chat_messages`, and add `tenant_id` to `ColumnRole` in `db.py`.

#### [BUG-H03] `SemanticExecutor` Aggregates Across All Historical Versions and Ignores Metric Table Ownership *(Shard 1 — `S1-BUG-07`)*
- **Severity:** `High` | **Area:** Semantic Layer / Data Integrity
- **Location:** `backend/semantic/executor.py:70-95, 139-148, 199-206`
- **Observed Behavior:** `SemanticExecutor.execute()` queries `Record` filtering only `tenant_id` and `status == "active"`, **never filtering `Record.version_no`** to the latest `SourceVersion` (while `connectors/pipeline.py` inserts full active snapshots per version), multiplying `SUM`/`COUNT`/`AVG` by sync count. If `target_table.source_id is None`, it scans all `Record` rows across all sources in the tenant. When `metric_name` is given without `table_name`, it guesses the table from question text rather than `target_metric.table_id`.
- **Impact:** Inflated/corrupted metric totals after 2+ connector syncs and cross-source data mixing.
- **Proposed Fix:** Resolve `target_table` via `target_metric.table_id` when `metric_name` is specified, fail closed (`status="empty"`) if `target_table.source_id is None`, and filter `Record.version_no == latest_version_no`.

#### [BUG-H04] `atomic_limiter` Fails Open on Errors & `Assistant.rate_limit_rpd` / `RAGIFY_DEFAULT_RPD` Never Enforced *(Shard 1 — `S1-BUG-08`)*
- **Severity:** `High` | **Area:** Rate Limiting / Public API Protection
- **Location:** `backend/auth/atomic_limiter.py:35, 92-99`, `backend/db.py:694`, `backend/config.py:113`
- **Observed Behavior:** `atomic_limiter.check_rate_limit()` catches any DB/SQLite exception (`92-99`), rolls back without logging, and returns `remaining: 1` (unlimited pass-through). Meanwhile `Assistant.rate_limit_rpd` and `config.RAGIFY_DEFAULT_RPD` are never referenced or enforced anywhere in `auth/` or `routers/`.
- **Impact:** DB errors disable rate limiting silently, and per-assistant daily request caps (`rate_limit_rpd`) have zero effect.
- **Proposed Fix:** Log exceptions and use a bounded in-memory fallback (or fail closed in production) in `atomic_limiter.py`, and add daily (`YYYY-MM-DD`) window enforcement for `assistant.rate_limit_rpd` in `public_chat.py`.

#### [BUG-H05] `connectors/scheduler.py` Advisory Lock Unsafe Across Pool Commits & Scheduled Syncs Never Run *(Shard 1 — `S1-BUG-09`)*
- **Severity:** `High` | **Area:** Connectors / Concurrency & Scheduling
- **Location:** `backend/connectors/scheduler.py:37-72`, `backend/connectors/pipeline.py:57, 124, 233, 251, 327`, `backend/db.py:806`
- **Observed Behavior:** `trigger_sync()` holds a session-level `pg_try_advisory_lock` across `run_connector_sync()`, which performs 7 `db.commit()`/`rollback()` calls—allowing SQLAlchemy's connection pool (or PgBouncer) to return the connection and execute `pg_advisory_unlock` on a *different* connection, leaving the lock stuck. Additionally, `Connector.schedule` (`'hourly' | 'daily'`) has no scheduler worker executing it.
- **Impact:** Connectors can become permanently locked in `"in_progress"`, and scheduled syncs never run automatically.
- **Proposed Fix:** Replace session advisory locks with a partial unique index on active `SyncRun` rows (`WHERE status = 'running'`) plus stale-run timeout recovery (or a pinned connection), and add a background worker/cron dispatcher for due `hourly`/`daily` connectors.

#### [BUG-H06] `access/tokens.py` JWKS SSRF & Wrong Env Var (`APP_ENV`), Plus `Scope.simulate_as` Fallthrough *(Shard 1 — `S1-BUG-10`)*
- **Severity:** `High` | **Area:** End-User JWT Verification & Access Scope
- **Location:** `backend/access/tokens.py:89-93, 105-128` (Bandit `B310`), `backend/access/scope.py:56-82, 103-126`
- **Observed Behavior:** `verify_user_token()` fetches `config.jwks_url` via `urllib.request.urlopen` (`tokens.py:110`) with no SSRF protection (`169.254.169.254`, `127.0.0.1`, `file://`) and no caching. Line `92` checks `os.getenv("APP_ENV")` instead of `config.ENV`/`IS_PRODUCTION`. In `access/scope.py:56-82`, any unrecognized `simulate_as["type"]` (neither `"anonymous"` nor `"user"`) makes `is_staff` return `False` yet falls through at lines `80-81` to grant full `STAFF` classes (`["public", "user_scoped", "private"]`).
- **Impact:** SSRF via `jwks_url`, inconsistent HS256 dev-bypass gating, and privilege escalation on malformed `simulate_as` headers.
- **Proposed Fix:** Validate `jwks_url` via `ssrf_guard` (requiring `https://` in production) using `httpx` + TTL cache; use `config.IS_PRODUCTION` at `tokens.py:92`; and validate `simulate_as["type"] in ("anonymous", "user", "staff")` defaulting unknown types to `["public"]`.

#### [BUG-H07] Hardcoded DB Credentials in 5 Tracked Files (`SEC-STAT-01` Failure) & `db.py` Superuser / Unsafe `set_tenant_context` *(Shard 1 — `S1-BUG-11`)*
- **Severity:** `High` | **Area:** Configuration / Security Gate / RLS Enforcement
- **Location:** `conftest.py:18`, `backend/scripts/{access_redteam,make_client_db,stage2_acceptance_evidence,verify_foundation_preflight}.py`, `backend/security_tests/test_sec_fixes.py:67-75`, `backend/db.py:44-67, 961-971`
- **Observed Behavior:** All 5 tracked files hardcode `"postgresql+psycopg2://postgres:<REDACTED>@localhost:8887/ragstudio"` as default `DATABASE_URL` (directly failing `test_sec_stat_01_no_tracked_secrets`). `db.py` does not verify at production startup that `current_user` lacks `SUPERUSER`/`BYPASSRLS` (which disables RLS), and `set_tenant_context` uses session-level `set_config(..., false)` inside `except Exception: pass`.
- **Impact:** Fails security test gate; running with superuser DB credentials in production silently voids RLS; swallowed exceptions hide broken tenant context.
- **Proposed Fix:** Remove hardcoded credentials from all 5 files (require `DATABASE_URL`/`TEST_DATABASE_URL` env vars), check `session.bind.dialect.name == "postgresql"` and raise/log errors in `set_tenant_context`, and fail production startup if DB user has `rolsuper` or `rolbypassrls`.

#### [BUG-H08] `PassThroughReranker` Causes `hybrid_rerank` & `complex` Auto-Routed Queries to Fail Evidence Gate in Production *(Shard 2 — `S2-BUG-04`)*
- **Severity:** `High` | **Area:** Retrieval & Routing (`config.py`, `retrieval/rerank.py`, `retrieval/pipeline.py`, `generation/answer.py`)
- **Location:** `backend/config.py:82`, `backend/retrieval/rerank.py:140-179`, `backend/generation/answer.py:412-421`, `backend/retrieval/pipeline.py:137-150`
- **Observed Behavior:** In production (`ENABLE_LOCAL_RERANKER=0`), `get_reranker()` returns `PassThroughReranker`, which writes raw RRF scores (`~0.016–0.033`) into `rerank_score`. Because `answer.py:416` sets `cross_encoder_ok = (_r is not None)`, `decide_route()` selects `hybrid_rerank` for `complex` queries, and `evaluate_evidence_gate()` compares `~0.03` against `min_rerank=0.50`, rejecting valid answers as `insufficient_evidence`.
- **Impact:** Every `hybrid_rerank` and auto-routed `complex` query systematically fails in production.
- **Proposed Fix:** Add `is_neural_reranker = False` on `PassThroughReranker`, check `getattr(_r, "is_neural_reranker", True)` in `answer.py:416`, and evaluate the `"hybrid"` evidence gate when `PassThroughReranker` is active.

#### [BUG-H09] `execute_pipeline()` Ignores `index_run_ids` During Dense Retrieval *(Shard 2 — `S2-BUG-05`)*
- **Severity:** `High` | **Area:** Retrieval Pipeline (`backend/retrieval/pipeline.py`, `backend/retrieval/dense.py`)
- **Location:** `backend/retrieval/pipeline.py:218-221, 254-262, 311-319`, `backend/retrieval/dense.py:17-43, 71-81`
- **Observed Behavior:** `execute_pipeline()` resolves `run_ids` from `index_run_ids` and passes them to `resolve_allowed_chunk_ids()` and `lexical_retriever.retrieve()`, but omits `run_ids` when calling `retrieve_dense()` (`254, 311`). If `source_ids=[]` and `index_run_id=None`, `retrieve_dense()` returns `[], [], []`; if `source_ids` is non-empty, it queries the latest run instead of `index_run_ids`.
- **Impact:** Multi-run evaluation/config queries silently drop dense search or query the wrong index version.
- **Proposed Fix:** Add `index_run_ids: Optional[List[int]] = None` to `retrieve_dense()` and pass `index_run_ids=run_ids` from `execute_pipeline()`.

#### [BUG-H10] `QueryRecord` & `RetrievalResult` Omit `tenant_id` on `insufficient_evidence` and `row_identity_not_supported` Paths *(Shard 2 — `S2-BUG-06`)*
- **Severity:** `High` | **Area:** Generation & Analytics (`backend/generation/answer.py`, `backend/routers/insights.py`)
- **Location:** `backend/generation/answer.py:489-504, 635-650, 745-775`, `backend/routers/insights.py:20-31`
- **Observed Behavior:** `execute_query()` sets `tenant_id=q_tenant_id` on `answered` paths but omits `tenant_id` on `no_numeric_values`, `row_identity_not_supported`, and `insufficient_evidence` paths, causing rows to default to `tenant_id = 1`.
- **Impact:** Non-default tenants lose knowledge-gap telemetry in `/insights/summary`, Tenant 1 sees other tenants' unanswered questions, and RLS `WITH CHECK` rejects inserts when `locus.tenant_id != 1`.
- **Proposed Fix:** Compute `q_tenant_id = getattr(scope, "tenant_id", None) or 1` once at the top of `execute_query()` and set `tenant_id=q_tenant_id` on all `QueryRecord` and `RetrievalResult` rows.

#### [BUG-H11] `BM25Retriever` In-Memory Cache Never Invalidates on Source Deletion and Keys Only by `run_id` *(Shard 2 — `S2-BUG-07`)*
- **Severity:** `High` | **Area:** Lexical Retrieval & Source Lifecycle (`backend/retrieval/lexical.py`, `backend/routers/sources.py`)
- **Location:** `backend/retrieval/lexical.py:125-185`, `backend/routers/sources.py:454-458`
- **Observed Behavior:** `BM25Retriever` caches `(bm25, chunk_data, tokenized_corpus)` keyed solely by `run_id` (`int`), and `delete_source()` deletes `Chunk`/`IndexRun` DB rows without invalidating the cache. Reused `run_id`s or deleted sources continue returning stale chunks until restart.
- **Impact:** Deleted sources keep appearing in `lexical`/`hybrid` answers, and `run_id` collisions can serve cross-tenant chunks.
- **Proposed Fix:** Add `invalidate_runs()` on `BM25Retriever`, call it in `delete_source()`, and key the cache by `(tenant_id, run_id)`.

#### [BUG-H12] Assistant Model Selection and `LLM_TIER` Downgrade Are Ignored at Inference Time in `public_chat.py` *(Shard 2 — `S2-BUG-08`)*
- **Severity:** `High` | **Area:** Public Chat & LLM Generation (`backend/routers/public_chat.py`, `backend/generation/answer.py`)
- **Location:** `backend/routers/public_chat.py:264-267, 306-316, 364, 422-425, 453-463, 474`, `backend/generation/answer.py:333-354, 685`
- **Observed Behavior:** `/v1/chat` and `/v1/hosted/{slug}/chat` compute `target_model`, apply `FREE_TIER_MODEL` downgrade headers, and return `"model_used": target_model`, yet never pass `target_model` to `execute_query()` (which always uses global `config.GEMINI_MODEL`).
- **Impact:** Custom assistant models and unpaid-tier downgrades do not affect actual generation while API responses misreport `model_used`.
- **Proposed Fix:** Add `model_name: Optional[str] = None` to `execute_query()` / `get_llm_client(model_name=...)` and pass `target_model` from `public_chat.py`.

#### [BUG-H13] Hosted Chat Rate Limit Bypassed via Client `fingerprint`, and `GET /v1/limits` Double-Charges Quota *(Shard 2 — `S2-BUG-09`)*
- **Severity:** `High` | **Area:** Public Chat & Rate Limiting (`backend/routers/public_chat.py`, `backend/auth/atomic_limiter.py`)
- **Location:** `backend/routers/public_chat.py:51, 371-384, 412-416`, `backend/auth/atomic_limiter.py:18-88`
- **Observed Behavior:** `hosted_chat_endpoint` (`415`) builds `bucket = f"hosted:{assistant.id}:{client_ip}:{fp}"` from untrusted `req.fingerprint` (rotatable on every request) and uses `request.client.host` (the proxy IP behind Render/Vercel). Meanwhile `GET /v1/limits` calls `_resolve_session_or_key()` (which calls `check_rate_limit()` and increments count) and then calls `check_rate_limit()` a second time (`379`) using `LOCUS_DEFAULT_RPM` instead of `key_record.rate_limit_rpm`.
- **Impact:** Public hosted assistants can be abused endlessly by rotating `fingerprint`, and `/v1/limits` consumes 2 quota tokens per read while reporting wrong limits for custom-RPM keys.
- **Proposed Fix:** Key hosted rate limiting by verified proxy-aware client IP without trusting `fingerprint` for separate buckets; add a non-incrementing `get_rate_limit_status()` helper for `GET /v1/limits` using `key_record.rate_limit_rpm`.

#### [BUG-H14] Cleaning Engine Omits `tenant_id` on Version N+1 Rows, Excludes Connector Sources, and Breaks on Stale Proposals *(Shard 2 — `S2-BUG-10`)*
- **Severity:** `High` | **Area:** Data Cleaning Engine (`backend/cleaning/engine.py`)
- **Location:** `backend/cleaning/engine.py:109, 128, 201-203, 219-226, 233-244, 477-494`
- **Observed Behavior:** `_apply_structured` and `_apply_unstructured` omit `tenant_id=source.tenant_id` on new `Record`, `Document`, `SourceVersion`, and `TransformLog` rows (defaulting to `1`). Line `128` checks `source.source_type in ("file",)`, excluding connector-ingested structured sources (`"postgres"`). Line `109` fails to filter approved proposals to `latest_version`, raising `"Version 2 already exists"` if stale `v1` proposals remain `"approved"`.
- **Impact:** RLS `WITH CHECK` failures / cross-tenant data re-attribution on cleaning; broken cleaning on connector tables; stuck approval state.
- **Proposed Fix:** Stamp `tenant_id=source.tenant_id or 1` on all new rows, route via `_has_records(...)` regardless of `source_type`, and filter proposals by `base_version == latest_version`.

#### [BUG-H15] `fetcher.py` Buffers Entire Body Before Size Check & Mishandles Relative Redirects; `ssrf_guard.py` DNS-Rebinding TOCTOU *(Shard 2 — `S2-BUG-11`)*
- **Severity:** `High` | **Area:** Web Crawler (`backend/crawler/fetcher.py`, `backend/crawler/ssrf_guard.py`)
- **Location:** `backend/crawler/fetcher.py:92, 102, 117-120, 128-132`, `backend/crawler/ssrf_guard.py:76-103`
- **Observed Behavior:** `fetch_page()` calls `client.get(current_url)` (`102`), buffering the full body in RAM before checking `MAX_RESPONSE_BYTES` (`128-132`). Relative redirects only handle leading `/` (`117-120`), breaking `//host/path` or relative paths. `ssrf_guard` resolves DNS before `httpx` resolves it again (DNS-rebinding TOCTOU).
- **Impact:** Multi-GB OOM DoS, broken relative redirects, and DNS-rebinding SSRF bypass.
- **Proposed Fix:** Use `with client.stream("GET", current_url) as response:`, resolve redirects with `urllib.parse.urljoin(current_url, location)`, and pin the validated IP address in the HTTP transport.

#### [BUG-H16] RAG Doctor `apply_finding` / `verify_finding` Silently No-Ops for D1, D2, D5, D6, and D7 Patches *(Shard 3 — `S3-03`)*
- **Severity:** `High` | **Area:** RAG Doctor v1 Remediation & Verification Lifecycle
- **Location:** `backend/evaluation/doctor/engine.py:173-201, 241-326`, `backend/evaluation/doctor/rules.py:303, 323, 652, 700`, `backend/evaluation/engine.py:815-849, 882-889, 1048-1074`
- **Observed Behavior:** (1) D5 verification (`doctor/engine.py:296`) evaluates `"recall@5"` instead of `"unsafe_answer"`; (2) D7 `filters` patch is dropped because `execute_eval_run` hardcodes `filters=None` (`engine.py:1068`); (3) D2 `use_rerank: True` never promotes `"dense"`/`"hybrid"` to `"hybrid_rerank"` (`1048-1051`); (4) D1 `route_target` is ignored and applied globally (`884`); (5) D6 `citation_enforcement="strict_validation"` is unimplemented in `engine.py`/`answer.py`; (6) D3 `resolve_variant_index_runs` reuses stale `pcfg.index_runs` even when `chunk_size`/`chunk_overlap` change (`815-819`).
- **Impact:** Applying and verifying D1/D2/D3/D5/D6/D7 produces invalid or meaningless verdicts (`verified_no_change` / false regressions).
- **Proposed Fix:** Verify D5 on `"unsafe_answer"` (with `"false_refusal"` guardrail); wire `filters`, `use_rerank`, `route_target`, and strict citation validation into `execute_eval_run`; and compare `chunk_size`/`chunk_overlap` against `pcfg.spec` before reusing `pcfg.index_runs`.

#### [BUG-H17] `lint_eval_suite` Crashes with `AttributeError` on Page-Numbered Items (`ch.metadata` vs `ch.metadata_`) *(Shard 3 — `S3-04`)*
- **Severity:** `High` | **Area:** Evaluation Suite Label Linting
- **Location:** `backend/evaluation/engine.py:701-712`, `backend/db.py:138, 319`
- **Observed Behavior:** Both `Document` (`db.py:138`) and `Chunk` (`db.py:319`) define `metadata_ = Column("metadata", JSONB, default=dict)`. At `evaluation/engine.py:705, 711`, `lint_eval_suite` accesses `ch.metadata` and `doc_obj.metadata`, which resolve to SQLAlchemy `Base.metadata` (`MetaData`, lacking `.get()`), raising `AttributeError` whenever an item specifies `page_number`.
- **Impact:** HTTP 500 crash on `GET /eval/suites/{id}/lint` for any suite with page-numbered evidence items.
- **Proposed Fix:** Replace `ch.metadata` with `getattr(ch, "metadata_", None)` and `doc_obj.metadata` with `getattr(doc_obj, "metadata_", None)` at `backend/evaluation/engine.py:705, 711`.

#### [BUG-H18] `invalid_citation_rate` Always Evaluates to `0.0` and `run.llm` Never Records Mock Status *(Shard 3 — `S3-05`)*
- **Severity:** `High` | **Area:** Evaluation Metrics & Scorecard Integrity
- **Location:** `backend/evaluation/engine.py:926-929, 1117-1120, 1138, 1460`, `backend/evaluation/metrics.py:242-274`
- **Observed Behavior:** `engine.py:1117-1118` separates `valid_ids` from `invalid_citations`, then passes **only** `citations = list(cit_res["valid_ids"])` to `compute_item_metrics`, forcing `invalid_citation_rate` (`metrics.py:269-270`) to equal `0.0` on every run—even when hallucinated `[999]` citations trigger `status="unverified"`. Additionally, `execute_eval_run` never populates `run.llm`, so `generate_run_report` (`1460`) always reads `mock=False` and omits the `MOCK LLM RUN DETECTED` banner.
- **Impact:** Hallucinated citations are masked as `0.0000` in scorecards/D6, and mock eval runs appear as live LLM runs.
- **Proposed Fix:** Pass all parsed citation IDs (or `invalid_citations=cit_res["invalid_citations"]`) into `compute_item_metrics`, and persist `run.llm` / `run.judge_llm` (`provider`, `model`, `mock`) in `execute_eval_run`.

#### [BUG-H19] Double-Prefixed Route `/eval/eval/items/{id}/review` & `backend/openapi.json` Severe Drift (91 Missing Endpoints) *(Shard 3 — `S3-06`)*
- **Severity:** `High` | **Area:** Evaluation Router & OpenAPI Specification
- **Location:** `backend/routers/eval.py:62, 440-441`, `backend/openapi.json:1-2461`
- **Observed Behavior:** `eval.py:62` declares `APIRouter(prefix="/eval")`, and lines `440-441` stack `@router.patch("/eval/items/{id}/review")` above `@router.patch("/items/{id}/review")`, mounting a broken duplicate route `/eval/eval/items/{id}/review`. Meanwhile `app.openapi()` exposes **131** live paths whereas committed `backend/openapi.json` contains only **40** paths (**91 missing endpoints**: all `/auth/*`, `/api/v1/auth/*`, `/spaces/*`, `/assistants/*`, `/api-keys/*`, `/connectors/*`, `/console/access/*`, `/eval/*`, `/doctor/*`, `/v1/*`, `/workspace-chat/*`, and `/insights/summary`), and `info.title` still reads `"Ragify — Phase 1-4 Baseline RAG"`.
- **Impact:** 69% of live API routes are absent from `backend/openapi.json`, breaking contract tests/SDK generation, while `/eval/eval/...` pollutes the live schema.
- **Proposed Fix:** Remove the redundant `@router.patch("/eval/items/{id}/review")` decorator at `backend/routers/eval.py:440` and regenerate `backend/openapi.json` from `app.openapi()`.

#### [BUG-H20] Workspace Settings (`/console/settings`) Calls Non-Existent `/api/tenants/*` Endpoints *(Shard 4 — `BUG-F01`)*
- **Severity:** `High` | **Area:** Frontend Console Settings (`frontend/src/app/console/settings/page.tsx`)
- **Location:** `frontend/src/app/console/settings/page.tsx:46-52, 71-75, 100-103`, `backend/main.py:150-163`
- **Observed Behavior:** `SettingsPage` calls `GET /api/tenants/${id}/members`, `GET /api/tenants/${id}/invites`, `POST /api/tenants/${id}/invites`, and `DELETE /api/tenants/${id}`, none of which exist on the backend (invites live at `POST /api/v1/auth/invite`), and silently ignores `!res.ok` on initial load.
- **Impact:** Team Members list is always empty, sending invites returns 404, and workspace deletion returns 404.
- **Proposed Fix:** Implement tenant member/invite/delete endpoints on the backend (with owner/admin RBAC + RLS) and align `settings/page.tsx` routes + error states.

#### [BUG-H21] Source Detail (`/sources/[id]`) Cleaning, Roles, Quality, Rows & Chunk Counts Fail Due to Contract Mismatches *(Shard 4 — `BUG-F02`)*
- **Severity:** `High` | **Area:** Frontend Source Detail / `src/lib/api.ts`
- **Location:** `frontend/src/lib/api.ts:212-245`, `frontend/src/app/sources/[id]/page.tsx:67, 101-152, 184-192, 223, 499, 547-628, 684-750, 877, 1172`
- **Observed Behavior:** Six mismatches against `cleaning.py`, `sources.py`, `indexing.py`: (1) `generateProposals` hits `/proposals` instead of `/proposals/generate` (405); (2) `updateRoles` sends raw `{col: role}` instead of `{roles: ...}` (422), while `GET /roles` returns an array instead of a dict; (3) UI reads `proposal_type`/`column_name`/`sample_before_after` instead of `kind`/`target`/`impact`; (4) `getRecords` calls `/records` instead of `/rows` (`rows`/`reason`); (5) UI reads structured stats from `/quality` instead of `/versions/{v}/profile`; (6) UI reads `chunks_created` instead of `chunk_count`.
- **Impact:** Structured health, role editing, cleaning proposals, quarantined rows, and chunk counters on `/sources/[id]` are broken.
- **Proposed Fix:** Align endpoints and payload/response adapters in `api.ts` and `sources/[id]/page.tsx` with backend `cleaning.py`/`indexing.py` schemas.

#### [BUG-H22] Evaluation Compare, Markdown Export, Text Units, and Pipeline Diff Fail (`422` / Broken Pagination) *(Shard 4 — `BUG-F03`)*
- **Severity:** `High` | **Area:** Frontend Evaluation & Pipeline Studio / `src/lib/api.ts`
- **Location:** `frontend/src/lib/api.ts:275-281, 349-355, 371-380`, `frontend/src/app/evaluation/page.tsx:1864-1888`
- **Observed Behavior:** `compareEvalRuns` sends `run_a`/`run_b` (`eval.py` expects `a`/`b`); `getReportMarkdown` sends `run_id` (`eval.py` expects `run_ids`); `comparePipelineConfigs` sends `base_id`/`other_id` (`recommender.py` expects `a`/`b`); `getTextUnits` sends `version_no` (`eval.py` expects `version`) and passes `page` expecting 20-item pagination whereas `eval.py` filters `Document.page_number == page`.
- **Impact:** Paired comparison, Markdown export, and pipeline diff fail with HTTP 422; Gold Set Builder pagination breaks beyond page 1.
- **Proposed Fix:** Update query parameter names in `api.ts` (`a`/`b`, `run_ids`, `version`) and add real `limit`/`offset` pagination to `/eval/sources/{id}/text-units` (or paginate client-side).

#### [BUG-H23] MFA Login Flow Unreachable (`401` Rejected Early) & `?redirect=` Ignored (`login/page.tsx`) *(Shard 4 — `BUG-F04`)*
- **Severity:** `High` | **Area:** Frontend Authentication (`frontend/src/app/login/page.tsx`)
- **Location:** `frontend/src/app/login/page.tsx:38-68`, `frontend/src/components/ConsoleShell.tsx:56`, `backend/routers/auth.py:384-388`
- **Observed Behavior:** Backend returns HTTP `401` with header `X-Locus-MFA-Required: true` when MFA is required, but `login/page.tsx:38-53` returns early inside `if (!res.ok)` before reaching `if (data.mfa_required)` on line 57. Line 67 also hardcodes navigation to `/console`, ignoring `?redirect=`.
- **Impact:** All MFA-enabled accounts are locked out of web login, and deep links lose their redirect target.
- **Proposed Fix:** Check `res.status === 401 && res.headers.get("X-Locus-MFA-Required") === "true"` inside `!res.ok` to trigger `setNeedsMfa(true)`, and honor safe relative `?redirect=` values.

#### [BUG-H24] Unescaped `RegExp(goldSpan)` in Evaluation Failure Drilldown Crashes React *(Shard 4 — `BUG-F05`)*
- **Severity:** `High` | **Area:** Frontend Evaluation Scorecard (`frontend/src/app/evaluation/page.tsx`)
- **Location:** `frontend/src/app/evaluation/page.tsx:1561`
- **Observed Behavior:** `text.split(new RegExp(\`(${goldSpan})\`, "gi"))` executes without escaping regex metacharacters in `goldSpan`.
- **Impact:** Expanding any failure row whose `goldSpan` contains `(`, `[`, `+`, `*`, `?`, `.`, `$`, or `\` throws `SyntaxError` and crashes `/evaluation`.
- **Proposed Fix:** Escape `goldSpan` (`goldSpan.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")`) or use case-insensitive `indexOf` slicing.

#### [BUG-H25] `public/widget.js` Drops HTTP Errors, Allows CSS Injection via `data-accent`, Crashes in `<head>`, & Assumes Next Proxy Path *(Shard 4 — `BUG-F06`)*
- **Severity:** `High` | **Area:** Embeddable JS Widget (`frontend/public/widget.js`)
- **Location:** `frontend/public/widget.js:2-3, 21-24, 59, 66-84, 178-203`
- **Observed Behavior:** (1) `fetch(...).then(res => res.json())` ignores `!res.ok`, displaying `"No answer returned."` on `404`/`429`/`500`; (2) `document.body.appendChild(host)` (`59`) throws if loaded in `<head>` while `__ragifyWidgetLoaded = true` (`3`) blocks retry; (3) `data-accent` is interpolated raw into `style.textContent` (CSS injection); (4) hardcodes `/api/v1/hosted/...` without CORS headers on `next.config.js` or support for direct backend `/v1/hosted/...`.
- **Impact:** Masked errors, `<head>` embed crash, CSS injection risk, and broken cross-origin embeds.
- **Proposed Fix:** Wait for `DOMContentLoaded` when `!document.body`, validate `accent` as `#hex`, inspect `!res.ok` and display `data.detail`, and align CORS/endpoint paths for cross-origin embeds.

---

### MEDIUM SEVERITY (26)

#### [BUG-M01] Incomplete `locus` -> `ragify` Cookie Rename Breaks `test_auth.py` and Cross-Origin `/auth/csrf` *(Shard 1 — `S1-BUG-12`)*
- **Severity:** `Medium` | **Area:** Auth / Session & Cookies (`backend/config.py`, `backend/routers/auth.py`, `backend/tests/test_auth.py`, `backend/scripts/stage1_acceptance_evidence.py`)
- **Location:** `backend/config.py:126-141, 169-174`, `backend/routers/auth.py:520-546`, `backend/tests/test_auth.py:194, 200, 204, 214, 272, 315, 369, 402`, `backend/scripts/stage1_acceptance_evidence.py:118, 126, 138, 151`
- **Observed Behavior:** `config.py:126-127` changed cookie names to `ragify_session`/`ragify_csrf`, while `test_auth.py:194` still asserts `"locus_session" in res_login.cookies` (failing baseline pytest) and `stage1_acceptance_evidence.py` hardcodes `"locus_session"`. Meanwhile `routers/auth.py:536-545` (`GET /auth/csrf`) honors `config.RAGIFY_COOKIE_SECURE` (`536`), but hardcodes `samesite="lax"` (`541`) and omits `domain=config.RAGIFY_COOKIE_DOMAIN`, ignoring `config.RAGIFY_COOKIE_SAMESITE` (`"none"` in prod).
- **Impact:** Auth integration tests fail out of the box; cross-origin deployments (Vercel + Render) reject the `SameSite=Lax` CSRF cookie on `/auth/csrf`.
- **Proposed Fix:** Update `routers/auth.py:get_csrf_token()` to use `config.RAGIFY_COOKIE_SAMESITE` and `config.RAGIFY_COOKIE_DOMAIN`; update `test_auth.py` and `stage1_acceptance_evidence.py` to use `config.RAGIFY_SESSION_COOKIE_NAME` and `X-Ragify-CSRF`.

#### [BUG-M02] MFA Enforcement Gaps (`mfa/disable` Ignores Code, Unlimited TOTP Guessing, Unbound Setup Secret) & Unbounded IP Limiter Memory *(Shard 1 — `S1-BUG-13`)*
- **Severity:** `Medium` | **Area:** MFA & Brute-Force Protection (`backend/routers/auth.py`, `backend/auth/limiter.py`)
- **Location:** `backend/routers/auth.py:82-85, 288, 366-388, 818-885`, `backend/auth/limiter.py:19-43`
- **Observed Behavior:** `mfa_disable()` (`870-885`) never checks `req.code` (disables MFA with password alone); `mfa_verify()` (`832-844`) accepts arbitrary `req.secret` without binding to a server-stored pending secret from `mfa_setup()` and throws `binascii.Error` (500) on non-base32 secrets; `login()` (`366-388`) rejects bad TOTP/recovery codes without calling `record_failed_login()`; and `auth/limiter.py:19-43` tracks `_ip_attempts` in an unbounded module-level `defaultdict(list)` while `auth.py:288` uses `request.client.host` (shared proxy IP behind Render).
- **Impact:** Compromised passwords can disable MFA or brute-force 6-digit TOTP codes; proxy IP collision can lock out all users; `_ip_attempts` leaks memory.
- **Proposed Fix:** Verify `req.code` in `mfa_disable()`; persist pending `secret_ciphertext` (`confirmed_at=None`) during `mfa_setup()` and validate base32 -> HTTP 400; call `record_failed_login()` on failed MFA login; prune `_ip_attempts` and migrate login IP limiting to `atomic_limiter` with trusted proxy headers.

#### [BUG-M03] `GET /health` Violates Default-Deny Route Policy & Weak Substring Heuristic in `test_route_security_policy.py` *(Shard 1 — `S1-BUG-14`)*
- **Severity:** `Medium` | **Area:** Security Policy & Health Endpoints (`backend/main.py`, `backend/tests/test_route_security_policy.py`)
- **Location:** `backend/main.py:198-201`, `backend/tests/test_route_security_policy.py:20-23, 165, 235`
- **Observed Behavior:** `GET /health` (`main.py:198`) lacks an auth dependency and is absent from `PUBLIC_ROUTE_ALLOWLIST`, failing `test_default_deny_all_routes_classified`. Meanwhile `test_route_security_policy.py:165` classifies any dependency whose name contains `"auth"`, `"role"`, `"admin"`, or `"api_key"` as auth-protected.
- **Impact:** Baseline security policy test fails; permissive substring matching weakens the default-deny policy gate.
- **Proposed Fix:** Add `("GET", "/health", "Lightweight public health check for load balancers")` to `PUBLIC_ROUTE_ALLOWLIST`, and restrict `_has_auth_dependency()` to exact approved dependency callables.

#### [BUG-M04] `vault/keys.py` Race Condition on `TenantKey` Creation, Premature `db.commit()`, and Short-Secret Exposure *(Shard 1 — `S1-BUG-15`)*
- **Severity:** `Medium` | **Area:** Credentials Vault (`backend/vault/keys.py`, `backend/routers/connectors.py`)
- **Location:** `backend/vault/keys.py:165-206, 220-224`, `backend/routers/connectors.py:153-195`
- **Observed Behavior:** `get_or_create_tenant_data_key()` (`171-206`) performs a non-locked `SELECT` followed by `INSERT` + `db.commit()` (`204`), racing on `uq_tenant_keys_tenant_master` under concurrent first-time connector creation and committing unencrypted placeholder `Connector` rows (`secret_ciphertext=b""`) in `connectors.py:168-178`. `compute_last4()` (`220-224`) returns `"..." + secret` when `len(secret) <= 4`.
- **Impact:** Concurrent onboarding raises 500 `IntegrityError`; failed encryptions leave broken `Connector` rows committed; short secrets leak verbatim.
- **Proposed Fix:** Use `INSERT ... ON CONFLICT DO NOTHING` + `db.flush()` (instead of `db.commit()`) in `get_or_create_tenant_data_key()`, and return `"****"` in `compute_last4()` when `len(secret) <= 4`.

#### [BUG-M05] `PostgresConnector` & Pipeline Bugs (`ca_cert` Ignored, Single-IP DNS Check, Identifier Quoting, Inherited Roles, Sync Scalability & Mis-indented Log) *(Shard 1 — `S1-BUG-16`)*
- **Severity:** `Medium` | **Area:** External Connectors (`backend/connectors/`, `backend/routers/connectors.py`)
- **Location:** `backend/connectors/postgres/safety.py:56-75`, `backend/connectors/postgres/connector.py:79, 132-147, 362, 380-386`, `backend/connectors/postgres/privilege.py:28, 66-74`, `backend/connectors/pipeline.py:94, 150-233, 280-287`, `backend/routers/connectors.py:68-75, 115, 158, 222, 358-381`
- **Observed Behavior:** `safety.py:59` checks only `addr_info[0][4][0]` instead of all `getaddrinfo()` IPs; `connector.py:79, 132-147` ignores `PostgresConfig.ca_cert` (`sslrootcert`); `connector.py:380-381` quotes identifiers without escaping embedded `"` (Bandit `B608`) and `362` re-runs full `discover()` per table; `privilege.py:66-74` misses inherited role grants; `pipeline.py:284-287` indents `logger.info` inside `except Exception`, buffers up to 50k `Record` objects in RAM, and sets `status="success"` with an error message when `selected_tables` is empty (`94`); `routers/connectors.py` defines `ConnectorUpdateRequest` (`68-74`) with no update endpoint, doesn't verify `space_id` belongs to `tenant_id`, matches sources by `Source.name.like(f"{connector.name}: %")`, and executes `trigger_sync()` synchronously inside the HTTP handler (`375`).
- **Impact:** Ignored CA certs, missed inherited write privileges, proxy timeouts/OOM on large syncs, prefix collisions on source lookups, and missing connector update API.
- **Proposed Fix:** Validate all `getaddrinfo` IPs; pass `sslrootcert` temp PEM; escape `"` in SQL identifiers; check `has_table_privilege(...)` in `privilege.py`; fix `pipeline.py:284` indentation and batch-flush every ~500 rows; add `PATCH /connectors/{id}` with `space_id` ownership checks, store `connector_id` cleanly, and offload syncs asynchronously.

#### [BUG-M06] Validation & Edge-Case Bugs in `routers/access.py`, `assistants.py`, `spaces.py`, and `auth.py` *(Shard 1 — `S1-BUG-17`)*
- **Severity:** `Medium` | **Area:** Control-Plane Routers (`backend/routers/`)
- **Location:** `backend/routers/access.py:52, 64, 105, 129-140, 154`, `backend/routers/assistants.py:41-71, 107, 196, 253`, `backend/routers/spaces.py:201-205`, `backend/routers/auth.py:789-795`
- **Observed Behavior:** `access.py` dereferences `auth.tenant.id` (500 `AttributeError` for platform admin without `X-Tenant-Id`) and `create_metric()` skips `req.table_id` tenant check and `ValueError -> 400` handling; `assistants.py` lacks Pydantic validation on `strategy`, `answer_type`, `retrieval_k`, `min_score`, and `rate_limit_rpm` and blocks platform admins via `auth.role not in ("owner", "admin")`; `auth.py:789-795` (`accept_invite`) crashes with `IntegrityError` if membership already exists; `spaces.py:201-205` silently ignores nonexistent/foreign `source_id`s with 200 OK.
- **Impact:** Unhandled 500s on edge cases and silent persistence of invalid assistant configs.
- **Proposed Fix:** Guard `auth.tenant_id` and validate `table_id` ownership in `access.py`; add `Field`/`Literal` constraints and `require_role` in `assistants.py`; handle duplicate memberships gracefully in `accept_invite`; return 404/400 for invalid `source_id`s in `spaces.py`.

#### [BUG-M07] Broken Test Environment Isolation (`backend/conftest.py`, `conftest.py`, and `requirements.txt` vs `test_sec_fixes.py`) *(Shard 1 — `S1-BUG-18`)*
- **Severity:** `Medium` | **Area:** Testing & Dependency Baseline (`conftest.py`, `backend/conftest.py`, `backend/requirements.txt`, `backend/security_tests/`)
- **Location:** `backend/conftest.py:133-144`, `conftest.py:29-35`, `backend/requirements.txt:1-50`, `backend/security_tests/test_sec_fixes.py:264-285`, `backend/security_tests/stage1_phase1_audit.py:18`
- **Observed Behavior:** `backend/conftest.py:140` (`_isolate_upload_dir`, `autouse=True`) unconditionally runs `import main as _main_mod`, causing 331 setup errors in `test_venv` (`ModuleNotFoundError: No module named 'email_validator'`). Root `conftest.py:29-35` connects to PostgreSQL on every session even for pure SQLite tests without disposing the engine. `test_sec_dep_01_vulnerable_dependencies_upgraded` (`test_sec_fixes.py:284`) fails asserting `"requests>=2.33.0"` in `requirements.txt` after `requests` was replaced by `httpx` (while `security_tests/stage1..4` still import `requests`).
- **Impact:** `test_venv` cannot run even standalone unit tests; security test suite fails on stale dependency assertions.
- **Proposed Fix:** Patch `UPLOAD_DIR` lazily only if `"main" in sys.modules` (or via env var) in `backend/conftest.py`; scope root `conftest.py` PG setup to `-m pg` and call `engine.dispose()`; unify `requirements-dev.txt`; and migrate `security_tests` from `requests` to `httpx` + `importlib.metadata` checks.

#### [BUG-M08] `public_chat.py` SSE Streaming Is Synchronous Pseudo-Streaming, Allows Unbounded `history`, and Drops Hosted Query Linkage *(Shard 2 — `S2-BUG-12`)*
- **Severity:** `Medium` | **Area:** Public Chat (`backend/routers/public_chat.py`)
- **Location:** `backend/routers/public_chat.py:37-45, 52, 306, 334-353, 453-463`
- **Observed Behavior:** Under `req.stream=True`, `POST /v1/chat` blocks synchronously on `execute_query()` and then splits the completed string by spaces (`full_answer.split(" ")`). `ChatRequest.history` and `HostedChatRequest.history` have no `max_length` limit and accept arbitrary `role` strings. `hosted_chat_endpoint` (`453-463`) never sets `QueryRecord.space_id` or `assistant_id`.
- **Impact:** Zero TTFT benefit under streaming, thread-pool starvation, oversized payload risks, and missing hosted assistant analytics.
- **Proposed Fix:** Implement `LLMClient.generate_stream()` (`generate_content_stream`) with post-stream citation validation; bound `history` (`max_length=20`, content `max_length=2000`, `Literal["user", "assistant"]`); and stamp `space_id`/`assistant_id` on hosted `QueryRecord` rows.

#### [BUG-M09] `build_rag_prompt()` Allows XML Delimiter Breakout and Forces Valid LLM Refusals to `status="unverified"` *(Shard 2 — `S2-BUG-13`)*
- **Severity:** `Medium` | **Area:** Prompt Construction & Citation Validation (`backend/generation/answer.py`)
- **Location:** `backend/generation/answer.py:219-221, 226-248, 857, 867-870`
- **Observed Behavior:** `build_rag_prompt()` interpolates raw chunk text, `source_name`, `history`, and `assistant_guidelines` into `<chunk ...>`, `<conversation_history>`, and `<assistant_style_and_business_info>` tags without escaping `</chunk>` or XML attribute quotes. At `867-870`, `if (not valid_citations) or (len(invalid_citations) > 0): status = "unverified"`, labeling honest LLM abstentions or empty outputs as `"unverified"`.
- **Impact:** Prompt-injection boundary breakout risk and misleading `"unverified"` warnings on honest refusals.
- **Proposed Fix:** Escape XML special chars / closing boundary tags (or use randomized per-request boundary nonces) in `build_rag_prompt()`, and classify explicit abstentions/empty outputs distinctly from ungrounded claims.

#### [BUG-M10] `retrieval/filters.py` Crashes on Non-ISO/Non-Float JSONB Metadata in PostgreSQL and Doesn't Escape `ILIKE` Wildcards *(Shard 2 — `S2-BUG-14`)*
- **Severity:** `Medium` | **Area:** Metadata Filtering (`backend/retrieval/filters.py`)
- **Location:** `backend/retrieval/filters.py:90-118` (contrast with `172-197`)
- **Observed Behavior:** PostgreSQL filter SQL casts `(metadata->>'published_at')::timestamp` and `(metadata->>'extraction_confidence')::float` unconditionally, throwing `DataError` (HTTP 500) on any malformed metadata string (unlike the SQLite fallback). Line `118` constructs `f"%{filters.title_contains}%"` without escaping `%` or `_`.
- **Impact:** Unhandled 500s on filtered queries and wildcard over-matching in `title_contains`.
- **Proposed Fix:** Guard PostgreSQL casts with regex checks before casting, and escape `\`, `%`, `_` in `title_contains` with `ESCAPE '\'`.

#### [BUG-M11] `structured/executor.py` Skips Outliers for `group_by`, Truncates `top_n` Ties at 10, & Mishandles SQLite `None` Filters; `routing/context.py` SQLite JSONPath Fails on Spaced Columns *(Shard 2 — `S2-BUG-15`)*
- **Severity:** `Medium` | **Area:** Structured Execution & Schema Context (`backend/structured/executor.py`, `backend/routing/context.py`)
- **Location:** `backend/structured/executor.py:316, 361-363, 593-605, 620, 688-707, 722`, `backend/routing/context.py:94, 237, 278`
- **Observed Behavior:** `used_numeric_items` stays `[]` in `group_by` mode (`722`), always reporting `outliers_count = 0`; `top_n` (`361-363`) slices `tied_rows[:10]`, silently truncating ranks 2–N if rank 1 has 10 ties; SQLite filter matching (`316, 620`) stringifies `None` to `"none"`; `routing/context.py:94, 237, 278` builds `'$.' || :col`, which fails SQLite JSONPath syntax on spaced/dotted column names.
- **Impact:** Missing outlier warnings in `group_by`, truncated `top_n` ties, `NULL` filter false positives, and SQLite errors on spaced columns.
- **Proposed Fix:** Populate `used_numeric_items` in `group_by` mode; cap ties per rank cleanly; check `d.get(col) is not None` in SQLite filters; and quote SQLite JSONPath keys as `'$."' || replace(:col, '"', '\"') || '"'`.

#### [BUG-M12] Parsers Drop DOCX Tables/Headers, Ignore Multi-Sheet XLSX Tabs, Leak File Handles, & Lack Image Pixel Limits *(Shard 2 — `S2-BUG-16`)*
- **Severity:** `Medium` | **Area:** File Parsers (`backend/parsers/`)
- **Location:** `backend/parsers/docx_parser.py:18-24`, `backend/parsers/csv_parser.py:9-16`, `backend/parsers/pdf_parser.py:19-25`, `backend/parsers/image_parser.py:57-60`
- **Observed Behavior:** `parse_docx()` reads only `doc.paragraphs`, dropping `doc.tables`, headers, and footers; `parse_csv()` has no encoding fallback (`utf-8-sig`/`cp1252`/`latin-1`) and `parse_xlsx()` reads only sheet `0`; `parse_pdf()` opens `fitz.open()` without `try/finally` close or encrypted-PDF handling; `parse_image()` opens `Image.open()` without context manager or pixel-bomb limits before Tesseract.
- **Impact:** Silent data loss on DOCX tables and multi-tab spreadsheets, crashes on non-UTF-8 CSVs, descriptor leaks, and image OOMs.
- **Proposed Fix:** Extract `doc.tables` and headers/footers in `docx_parser.py`; add encoding fallbacks and multi-sheet handling in `csv_parser.py`; use `with fitz.open(...)` + encrypted check and `with Image.open(...)` + `MAX_IMAGE_PIXELS` checks.

#### [BUG-M13] `workspace_chat.py` Permits Tenant-Wide Modification of `user_id IS NULL` Threads, Skips Scope Ownership Checks, and Has N+1 Queries *(Shard 2 — `S2-BUG-17`)*
- **Severity:** `Medium` | **Area:** Workspace Chat (`backend/routers/workspace_chat.py`)
- **Location:** `backend/routers/workspace_chat.py:60, 103, 107-118, 135-136, 200-208, 247-256`
- **Observed Behavior:** `_get_owned_thread` (`60`) and `list_threads` (`103`) match `(ChatThread.user_id == auth.user_id) | (ChatThread.user_id.is_(None))`, letting any tenant member (even `viewer`) mutate/delete unowned threads; `create_thread`/`update_thread` store `space_id`/`source_ids` without verifying tenant ownership and ignore invalid `scope_mode`; `list_threads` executes an N+1 message count query and `send_thread_message` loads all messages before slicing `[-8:]`.
- **Impact:** Unauthorized thread tampering within a tenant, invalid cross-tenant scope references, and degrading chat latency.
- **Proposed Fix:** Restrict `user_id IS NULL` threads to admins/owners, validate `space_id`/`source_ids` ownership and `Literal["all", "space", "sources"]`, aggregate counts with `GROUP BY`, and query `ORDER BY id DESC LIMIT 8`.

#### [BUG-M14] `embedder.py` Triggers Bandit `B324`, Uses Unsafe Singleton, & Skips `FastEmbedder` Dim Check; `chunker.py` Overrides `chunk_size` & Drops `chunk_overlap` *(Shard 2 — `S2-BUG-18`)*
- **Severity:** `Medium` | **Area:** Indexing (`backend/indexing/embedder.py`, `backend/indexing/chunker.py`)
- **Location:** `backend/indexing/embedder.py:103, 127-140, 164-180`, `backend/indexing/chunker.py:163-170`
- **Observed Behavior:** `FakeEmbedder._hash_to_vec` (`103`) calls `hashlib.md5(...)` without `usedforsecurity=False` (Bandit High `B324`); `FastEmbedder` hardcodes `_dim = 384` without running `config.validate_embed_dim()`; `get_embedder(model_name)` lacks a `threading.Lock()` and ignores `model_name` after first initialization; `split_document_text()` (`chunker.py:164`) overrides `chunk_size == 800` to `1200` in `"paragraph"` strategy and ignores `chunk_overlap` while `IndexRun` still logs `chunk_size=800, chunk_overlap=120`.
- **Impact:** Bandit failure (`B324`), silent dimension mismatch if `EMBED_MODEL` changes, and inaccurate `IndexRun` config metadata.
- **Proposed Fix:** Pass `usedforsecurity=False` (or `sha256`), validate `FastEmbedder` vector length on load, guard `get_embedder()` with `threading.Lock()`, and honor caller-supplied `chunk_size` or record `chunk_strategy` accurately.

#### [BUG-M15] Duplicate Proposal Emission for Exact+Near Duplicates (`proposals.py`); Unbounded `max_pages <= 0` & Missing Rollback (`ingest.py`) *(Shard 2 — `S2-BUG-19`)*
- **Severity:** `Medium` | **Area:** Cleaning Proposals & Web Ingest (`backend/cleaning/proposals.py`, `backend/routers/ingest.py`)
- **Location:** `backend/cleaning/proposals.py:516-568`, `backend/routers/ingest.py:55, 72, 161-193`
- **Observed Behavior:** `_propose_exclude_duplicate_documents()` runs `check_near_duplicate()` over documents already flagged by `check_exact_duplicate()`, emitting duplicate proposals for identical docs. `IngestUrlRequest.max_pages` (`ingest.py:55`) lacks `ge=1`, so `max_pages <= 0` still ingests `[seed_url]`, and DB persistence in `ingest_url` lacks `try/except: db.rollback()`.
- **Impact:** Redundant cleaning proposals and unexpected crawl behavior on invalid `max_pages`.
- **Proposed Fix:** Exclude exact-duplicate doc IDs before running `check_near_duplicate()`, and constrain `max_pages: int = Field(20, ge=1, le=50)` with rollback handling in `ingest.py`.

#### [BUG-M16] `demo_phase5.py` Has a Startup `NameError`, and Demo Scripts Omit `requests` Timeouts & Depend on Removed `requests` Package *(Shard 2 — `S2-BUG-20`)*
- **Severity:** `Medium` | **Area:** Backend Demo Scripts (`backend/scripts/`)
- **Location:** `backend/scripts/demo_phase5.py:51-58 vs 62-68`, `demo_phase3.py:27, 61, 68, 75`, `demo_phase4.py:79, 114, 120, 126`, `demo_phase5.py:98, 133, 139, 145`, `demo_phase6a.py:202, 244, 250, 256`
- **Observed Behavior:** `demo_phase5.py:51-58` references `BOLD`, `CYAN`, `RESET` before their definition at `62-68` (`NameError` on startup). All 4 demo scripts call `requests.post/get/put(...)` without `timeout=` (Bandit `B113`) and import `requests`, which was removed from `backend/requirements.txt`.
- **Impact:** `demo_phase5.py` crashes on launch, live-server calls can hang indefinitely, and fresh venvs lack `requests`.
- **Proposed Fix:** Move ANSI constants above line 51 in `demo_phase5.py`, migrate demo HTTP calls to `httpx` with `timeout=30`.

#### [BUG-M17] RAG Doctor `rules.py` Multi-Run `not_fired_reasons` Overwrite, D4 Retrieval-Miss Conflation, D9 Mismatched-Length Crash, and Mixed Score Scales *(Shard 3 — `S3-07`)*
- **Severity:** `Medium` | **Area:** RAG Doctor v1 Diagnostic Engine (`backend/evaluation/doctor/rules.py`)
- **Location:** `backend/evaluation/doctor/rules.py:17-34, 219-225, 429-433, 521-524, 778-785`
- **Observed Behavior:** `not_fired_reasons` (`219`) is overwritten across `for run in runs:`, simultaneously claiming a rule fired and did not fire in multi-run reports; D4 (`429-432`) flags pure retrieval misses (`insufficient_evidence` without top-3 relevance) as false refusals; `_extract_dense_score_from_result` (`25-34`) mixes raw RRF/BM25 `score` values into dense threshold sweeps when `dense_score` is missing; and D9 (`780-781`) filters `vals_rerank`/`vals_no_rerank` independently, raising `ValueError: Mismatched paired lengths` in `paired_bootstrap_comparison` when `recall@5` is missing on one run.
- **Impact:** Contradictory Doctor summaries, misdiagnosed D4 gate recommendations, corrupted threshold sweeps, and D9 crashes on mixed runs.
- **Proposed Fix:** Populate `not_fired_reasons` only for rules not in `fired_rule_ids`; restrict D4 to `false_refusal == 1.0`; align `common_ids` in D9 where both runs have non-null `recall@5`; return `None` when `dense_score` is absent on non-dense runs.

#### [BUG-M18] Recommender `profile.py`, `rules.py`, and `graph.py` Accuracy & Staleness Bugs *(Shard 3 — `S3-08`)*
- **Severity:** `Medium` | **Area:** Strategy Recommender (`backend/recommender/`)
- **Location:** `backend/recommender/profile.py:62-69, 194, 248-258, 326, 344-367`, `backend/recommender/rules.py:150-199`, `backend/recommender/graph.py:278-305`
- **Observed Behavior:** `profile.py` sums `total_chunks` without filtering `IndexRun.source_version == latest_version`, checks `Record.id` without `version_no`/`status=="active"`, aggregates `duplicate_rows`/`pending_critical_proposals` across all versions/statuses, silently skips `check_near_duplicate` when `total_docs > 50`, and counts ASCII digits/punctuation (`0x0000–0x024F`) as Latin script; `rules.py:150-198` lets R3 overwrite R2's `"hybrid"` default while leaving a contradictory `rules_fired` entry; `graph.py:279, 293-305` reads non-existent `config.LLM_MODEL` (rendering `"gemini-1.5-flash"`) and marks Phase 7 Evaluator as `"Planned"` (`enabled: False`).
- **Impact:** Stale corpus profiles after cleaning, skewed script ratios on numeric tables, and outdated pipeline graph labels.
- **Proposed Fix:** Filter `IndexRun`, `Record`, and `CleaningProposal` by active version/status; count only alphabetic Latin codepoints; resolve `config.GEMINI_MODEL` and mark Evaluator `"built"` in `graph.py`.

#### [BUG-M19] Severe Doc-to-Code Drift, Mixed Branding (`Locus` / `Sift` / `Ragify`), Script Output Mismatches, and Stale `project_audit/` *(Shard 3 — `S3-09`)*
- **Severity:** `Medium` | **Area:** Documentation, Root Scripts, Public OpenAPI & `project_audit/`
- **Location:** `README.md:135, 163`, `backend/README.md:78, 310, 827, 945, 994`, `docs/*.md`, `docs/facts.json:7-9, 27`, `docs/public_openapi.json`, `scripts/*.py`, `backend/reports/phase7_demo_scorecard.md:1, 183-187`, `project_audit/*.md` (10 files)
- **Observed Behavior:** `docs/evaluation-doctor.md:85-95` documents wrong endpoint `POST /evaluation/runs` (`suite_id` -> `dataset_id`) and wrong `1,000` resamples / permutation p-values; `README.md` points to non-existent `docs/evaluation.md` and `.\venv\Scripts\pytest.exe`; `backend/README.md` lists outdated `GEMINI_MODEL`, invalid goal `extraction`, and `D3 <= 0.25`; `docs/facts.json` still lists `"locus_session"`; `docs/public_openapi.json` has `"schema": {}` for all `200` responses; `scripts/check_docs.py` exits `0` without checking OpenAPI paths, `facts.json` freshness, `docsData.json` parity, or `README.md` links; `generate_paired_comparison_md` (`evaluation/engine.py:1823-1832`) emits empty `structured` table headers; and all 10 `project_audit/*.md` files claim Phase 7–10/auth/RLS are `PLANNED` despite being implemented.
- **Impact:** Broken onboarding, 404s from docs, contradictory `Locus`/`Sift`/`Ragify` branding, and misleading audit docs.
- **Proposed Fix:** Fix endpoints/links/branding across `docs/`, `README.md`, and `backend/README.md`; add typed `response_model`s and regenerate `public_openapi.json`, `facts.json`, `content_hashes.json`, and `docsData.json`; expand `check_docs.py` parity checks; archive/banner `project_audit/`; and guard empty slice headers in `evaluation/engine.py:1822`.

#### [BUG-M20] `next.config.js` Rewrite Collision on `/console/access` and Permissive CSP (`unsafe-eval` / `unsafe-inline`) *(Shard 4 — `BUG-F07`)*
- **Severity:** `Medium` | **Area:** Next.js Config & Security Headers
- **Location:** `frontend/next.config.js:31, 89-90`
- **Observed Behavior:** `next.config.js:90` defines `{ source: '/console/access', destination: '${backendUrl}/console/access' }` colliding with `src/app/console/access/page.tsx` (only working because flat `rewrites()` run `afterFiles`), and CSP (`31`) permits `script-src 'self' 'unsafe-eval' 'unsafe-inline'`.
- **Impact:** Fragile route collision and weakened XSS protection.
- **Proposed Fix:** Remove the `/console/access` rewrite (use `/api/console/access/:path*`) and adopt nonce/hash CSP via Next middleware.

#### [BUG-M21] `reset-password` and `accept-invite` Crash React on Array-Shaped 422 Validation Errors *(Shard 4 — `BUG-F08`)*
- **Severity:** `Medium` | **Area:** Auth Forms (`/reset-password`, `/accept-invite`)
- **Location:** `frontend/src/app/reset-password/page.tsx:52-55`, `frontend/src/app/accept-invite/page.tsx:47-50`
- **Observed Behavior:** Both pages pass `data.detail` directly to `setError(...)` without `formatApiError(data.detail, ...)` (`src/lib/auth.ts:50`) or guarding `res.json()`.
- **Impact:** FastAPI 422 `detail` arrays crash React with `Objects are not valid as a React child`.
- **Proposed Fix:** Wrap `res.json()` in `try/catch` and use `formatApiError(data?.detail, fallback)`.

#### [BUG-M22] `signup/page.tsx` Disables Submit for Valid 10-Character Passwords and Mishandles Empty Email Local-Parts *(Shard 4 — `BUG-F09`)*
- **Severity:** `Medium` | **Area:** Auth Forms (`/signup`)
- **Location:** `frontend/src/app/signup/page.tsx:21-31, 43, 209`
- **Observed Behavior:** Submit requires `pwdScore >= 2` (`209`), blocking valid 10–11 char passwords (`pwdScore === 1`), and `email.split("@")[0]` when empty (`""`) makes `password.toLowerCase().includes("")` always `true`, forcing `pwdScore = 0`.
- **Impact:** Valid 10-character passwords cannot submit signup.
- **Proposed Fix:** Check `if (localPart && ...)` and align submit enablement with backend `validate_password_strength`.

#### [BUG-M23] `ConsoleShell.tsx` Omits 6 App Router Pages from Navigation, Re-fetches `/auth/me` on Every Route Change, and `logoutAll()` Does Not Revoke Other Sessions *(Shard 4 — `BUG-F10`)*
- **Severity:** `Medium` | **Area:** Navigation Shell & Session Management (`ConsoleShell.tsx`, `src/lib/auth.ts`, `backend/routers/auth.py`)
- **Location:** `frontend/src/components/ConsoleShell.tsx:51-65, 92-106, 244-250`, `frontend/src/lib/auth.ts:147-156`, `backend/routers/auth.py:446-455`
- **Observed Behavior:** Sidebar nav omits `/compare`, `/pipeline`, `/evaluation`, `/doctor`, `/console/access`, and `/console/simulate`; `useEffect` (`51`) depends on `pathname`, refetching `/auth/me` on every click; and `logoutAll()` sends `{ all_sessions: true }` to `POST /api/v1/auth/logout`, which ignores the body and revokes only the current session.
- **Impact:** 6 pages are undiscoverable, extra latency on navigation, and `"Sign Out Other Sessions"` leaves other sessions alive.
- **Proposed Fix:** Add `"Evaluation & Quality"` and `"Access & Simulate"` nav entries, fetch `getMe()` once via context/mount, and make `/auth/logout` honor `all_sessions`.

#### [BUG-M24] Connector Sync Polling Leaks on Unmount with Stale `selectedConnectorId`; Unvalidated `citation.url` in `CitationDrawer`; Permanent Error Cache in `MermaidRenderer` *(Shard 4 — `BUG-F11`)*
- **Severity:** `Medium` | **Area:** Connectors, Citation Drawer & Mermaid Rendering
- **Location:** `frontend/src/app/console/connectors/page.tsx:348-380`, `frontend/src/components/CitationDrawer.tsx:126-135`, `frontend/src/components/MermaidRenderer.tsx:20-47, 94-97`
- **Observed Behavior:** `handleSyncNow` creates a `setInterval` without unmount cleanup and reads stale `selectedConnectorId` closure when saving a new connector; `CitationDrawer.tsx:128` renders unvalidated `citation.url` without `noopener`; `MermaidRenderer` caches a rejected `window.__mermaidLoadPromise` forever and skips `<parsererror>` checks.
- **Impact:** Polling leaks, stale connector detail views, unsafe URI click vector, and permanent diagram failure after transient script load errors.
- **Proposed Fix:** Clean up polling interval via `useRef`/`useEffect`, validate `^https?://` on `citation.url` with `rel="noopener noreferrer"`, reset `window.__mermaidLoadPromise` on error, and check `<parsererror>`.

#### [BUG-M25] Hosted Chat (`/a/[slug]`) & Workspace Chat (`/ask`) Concurrency/State Bugs *(Shard 4 — `BUG-F12`)*
- **Severity:** `Medium` | **Area:** Hosted Chat & Workspace Chat
- **Location:** `frontend/src/app/a/[slug]/page.tsx:65, 115-145, 182-186`, `frontend/src/app/ask/page.tsx:234-265, 326-341, 431-433`
- **Observed Behavior:** `a/[slug]` omits `encodeURIComponent(slug)`, clears `loading` before `streamingIdx` typing finishes (allowing interleaved `history`), and renders `"Active"` even on 404/private slugs. `/ask` orphans empty `"New Chat"` threads if the initial send fails and fires duplicate `handleRenameSubmit` PATCHes on `Enter` + `onBlur`.
- **Impact:** Corrupted message history on rapid messages and orphaned empty threads/duplicate PATCHes.
- **Proposed Fix:** Encode `slug`, disable submit while `loading || streamingIdx !== null`, guard `handleRenameSubmit`, and recover/delete failed first-message threads.

#### [BUG-M26] Docs UI Inconsistencies: Empty `"Business"` Tab, Full-Page Reloads, Duplicate `Cmd+K` Listener, and Missing `/console/docs` Route *(Shard 4 — `BUG-F13`)*
- **Severity:** `Medium` | **Area:** Public Docs (`src/app/docs/*`, `src/components/docs/*`, `src/lib/docsData.json`)
- **Location:** `frontend/src/components/docs/DocsSidebar.tsx:26-58, 97`, `frontend/src/components/docs/DocsSearchModal.tsx:32-44`, `frontend/src/components/docs/DocsPageLayout.tsx:11, 21, 30-34`, `frontend/scripts/capture_docs_screenshots.js:70`
- **Observed Behavior:** `docsData.json` has `0` `business` docs (hiding 6 of 7 guides on `"Business"` tab), `DocsSidebar` uses `<a>` causing full-page reloads, `DocsSearchModal` attaches a duplicate `Cmd+K` listener, and `/console/docs` referenced by comments/scripts returns `404`.
- **Impact:** Empty Business filter UX, slow reloads, and broken `/console/docs` script target.
- **Proposed Fix:** Populate or remove the `"Business"` tab, use Next `<Link>`, remove the duplicate listener, and reconcile `/console/docs` references.

---

### LOW SEVERITY (7)

#### [BUG-L01] Bandit `B324` (`hashlib.md5`) & `B608` Findings in Shard 1 Connector & Scripts *(Shard 1 — `S1-BUG-19`)*
- **Severity:** `Low` | **Area:** Static Analysis / Code Hygiene (`backend/connectors/`, `backend/scripts/`)
- **Location:** `backend/connectors/postgres/connector.py:385` (`B324`), `backend/scripts/stage2_acceptance_evidence.py:72-73` (`B608`), `make_client_db.py:64`, `reset_demo_db.py:91, 93`, `setup_test_db.py:81`
- **Observed Behavior:** `connector.py:385` calls `hashlib.md5(...)` without `usedforsecurity=False` (Bandit High `B324`), and the 4 scripts interpolate identifiers/IDs via f-strings into `cur.execute(...)`.
- **Impact:** Bandit exits `1`; fragile SQL patterns if scripts are adapted.
- **Proposed Fix:** Add `usedforsecurity=False` (or `sha256`) at `connector.py:385` and use `psycopg2.sql.Identifier` / parameterized queries in scripts.

#### [BUG-L02] `.gitignore` Unanchored `docs/` Hides Frontend App Routes & `.env` / `.env.example` Drift *(Shard 1 — `S1-BUG-20`)*
- **Severity:** `Low` | **Area:** Repo Hygiene & Configuration (`/.gitignore`, `backend/.env`, `backend/.env.example`)
- **Location:** `.gitignore:76`, `backend/.env:3, 13` (redacted), `backend/.env.example:1-40`
- **Observed Behavior:** `.gitignore:76` uses unanchored `docs/`, hiding `frontend/src/app/docs/` and `frontend/src/components/docs/` from git tracking; `backend/.env` defines `GEMINI_MODEL` twice (`3, 13`); and `.env.example` specifies `gemini-2.5-flash` vs `config.py` default `gemini-3.5-flash-lite` while omitting `LOCUS_MASTER_KEYS`, `ALLOW_PRIVATE_DB_HOSTS`, `ALLOW_INSECURE_DB`, `LLM_TIER`, `FREE_TIER_MODEL`, and `RAGIFY_MAILER_BACKEND`.
- **Impact:** Frontend docs pages risk omission from commits/CI; deployment env docs are incomplete.
- **Proposed Fix:** Change `.gitignore:76` to `/docs/`, deduplicate `.env`, and document all security/tier env vars in `.env.example`.

#### [BUG-L03] `scan_credentials.py` Always Exits `0` & `main.py` Deprecated Startup Hook / CSP `'unsafe-inline'` *(Shard 1 — `S1-BUG-21`)*
- **Severity:** `Low` | **Area:** Tooling & Web Hardening (`backend/scripts/scan_credentials.py`, `backend/main.py`)
- **Location:** `backend/scripts/scan_credentials.py:40-43`, `backend/main.py:187-194, 213`
- **Observed Behavior:** `scan_credentials.py` exits `0` even with 62 matched lines; `main.py:213` uses deprecated `@app.on_event("startup")` instead of `lifespan`; and `main.py:190-191` sets `script-src 'self' 'unsafe-inline'`.
- **Impact:** Credential scanner cannot gate CI; deprecated FastAPI lifecycle hook; permissive API CSP.
- **Proposed Fix:** Add `--fail-on-match` to `scan_credentials.py`, migrate to FastAPI `lifespan`, and tighten API CSP (`script-src 'none'`).

#### [BUG-L04] Deprecated `infer_datetime_format=True` and `datetime.utcnow()` Usage *(Shard 2 — `S2-BUG-21`)*
- **Severity:** `Low` | **Area:** Profiler / Cleaning / Documents Router
- **Location:** `backend/profiler/structured_profiler.py:124`, `backend/cleaning/engine.py:232, 498`, `backend/routers/documents.py:110, 116`
- **Observed Behavior:** `pd.to_datetime(..., infer_datetime_format=True)` and `datetime.utcnow()` emit deprecation warnings in pandas 2.2.3 and Python 3.12/3.13 during pytest runs.
- **Impact:** Test/runtime warning noise and future pandas 3.0 / Python breakage.
- **Proposed Fix:** Remove `infer_datetime_format=True` (vectorize date parsing) and use `datetime.now(timezone.utc).replace(tzinfo=None)`.

#### [BUG-L05] Test Marker & Tolerance Drift in Shard 2 Tests *(Shard 2 — `S2-BUG-22`)*
- **Severity:** `Low` | **Area:** Test Suite (`backend/tests/`)
- **Location:** `backend/tests/test_rag_integration.py:19-23`, `backend/tests/test_phase5_db.py:221`, `backend/tests/test_engine.py:289`
- **Observed Behavior:** `test_rag_integration.py` skips on `RUN_SLOW` without `@pytest.mark.slow`; `test_phase5_db.py:221` asserts against any freshness bucket instead of pinning `FRESHNESS_REFERENCE_DATE`; `test_engine.py:289` allows either `"2023-01-05"` or `"2023-05-01"` despite `dayfirst=False`.
- **Impact:** Weakened regression checks and `-m "not slow"` filter mismatch.
- **Proposed Fix:** Add `@pytest.mark.slow`, pin `FRESHNESS_REFERENCE_DATE`, and assert exact `"2023-01-05"`.

#### [BUG-L06] `evaluation/engine.py` Judge Calls Wasted on Structured Items & `evaluation/judge.py` Ignores `config.GEMINI_MODEL` *(Shard 3 — `S3-10`)*
- **Severity:** `Low` | **Area:** Evaluation Engine & LLM Judge
- **Location:** `backend/evaluation/engine.py:1147-1157`, `backend/evaluation/judge.py:124`
- **Observed Behavior:** `engine.py:1147` invokes `active_judge.evaluate_faithfulness()` even on `structured` items where `top_contexts` is `[]`, wasting 2 judge calls per item, and `GeminiJudgeClient` (`judge.py:124`) hardcodes `"gemini-2.0-flash"` instead of `config.GEMINI_MODEL`.
- **Impact:** Wasted LLM budget, misleading `0.0` faithfulness on structured items, and inconsistent model defaults.
- **Proposed Fix:** Skip judge faithfulness/relevance calls for `structured` items with empty `retrieved_data`, and default `GeminiJudgeClient.model_name` to `config.GEMINI_MODEL`.

#### [BUG-L07] Frontend Tooling Warnings (`metadataBase`, `exhaustive-deps`, Font Warnings), Tracked `tsconfig.tsbuildinfo`, & Residual Branding/Scripts *(Shard 4 — `BUG-F14`)*
- **Severity:** `Low` | **Area:** Frontend Config, Landing, Assets & Scripts
- **Location:** `frontend/src/app/layout.tsx:7-52, 68-78`, `globals.css:1-4`, `.eslintrc.json:20`, `package.json:2`, `frontend/README.md:9, 63-82`, `public/{ragify-icon,locus-*}.svg`, `frontend/scripts/*`, `tsconfig.tsbuildinfo`, `MagneticCTA.tsx:5, 129, 143`
- **Observed Behavior:** Missing `metadataBase` (3 build warnings), duplicate `<link>` + `@import` fonts (2 lint warnings), 6 `exhaustive-deps` warnings, git-tracked `tsconfig.tsbuildinfo`, `MagneticCTA` invalid `py-4.5` + unused `Sparkles` + `window.location.href`, and residual `locus-frontend` / `#C8F432` lime assets + obsolete Puppeteer selectors (`input[type="text"]` on `/ask`).
- **Impact:** Build/lint noise, dirty `git status`, inconsistent branding, and broken E2E walkthrough scripts.
- **Proposed Fix:** Add `metadataBase`, unify `next/font/google`, fix `exhaustive-deps`, untrack `tsconfig.tsbuildinfo`, update `MagneticCTA.tsx` (`py-4` + `<Link>`), align branding/assets to Ragify burgundy, and update/retire stale Puppeteer scripts.

---

## 5. R2 — Feature Recommendations

### 5.1 Must-Have Features for Production Readiness

These capabilities block safe multi-tenant operation, reliability, or core contract completeness and are required before production launch:

1. **End-to-End Auth, Membership Validation, RBAC & Tenant/RLS Enforcement Across All Routers**
   - *Grounded in:* `backend/auth/dependencies.py:137-172`, `backend/main.py:526-752`, `backend/tests/test_route_security_policy.py:45-128`, `backend/routers/{ingest,sources,documents,cleaning,indexing,rag,recommender,eval,doctor}.py`, `backend/migrations/013_tenants_rls.sql`.
   - *Gap:* `get_current_auth` accepts unverified `X-Tenant-Id` headers (`BUG-C01`), ~80 Phase 1–7 endpoints remain unauthenticated (`BUG-C04`, `BUG-C05`), and `cleaning/engine.py` + `generation/answer.py` omit `tenant_id` on several writes (`BUG-H10`, `BUG-H14`).
   - *Required Capability:* Enforce `get_current_auth` + membership check + `require_role` + `set_tenant_context` across every workspace endpoint, stamp `tenant_id` on every ORM insert, and strip dev/test tokens (`reset_token`, `verification_token`, `invite_token`) when `IS_PRODUCTION=True` (`BUG-C02`).

2. **Live Access-Class (`private`/`user_scoped`) & End-User JWT Enforcement in Chat/RAG Pipelines**
   - *Grounded in:* `backend/access/{scope,tokens}.py`, `backend/semantic/executor.py`, `backend/connectors/pipeline.py:255-280`, `backend/routers/{public_chat,assistants}.py`.
   - *Gap:* Stage C/D access rules are wired only to `/console/access/simulate`; `connectors/pipeline.py` auto-indexes `'private'` tables into public `chunks`, `public_chat.py` never calls `resolve_request_scope` or `SemanticExecutor` (`BUG-C03`), `hosted_chat_endpoint` passes `source_ids=[]` (`BUG-C07`), and `SemanticExecutor` aggregates across all historical versions (`BUG-H03`).
   - *Required Capability:* Enforce `access_class` and row-owner filtering during both indexing and retrieval/generation, resolve `source_ids` + `SemanticExecutor` in `/v1/chat` and `/v1/hosted/{slug}/chat`, validate `jwks_url` against SSRF with TTL caching (`BUG-H06`), and expose `user_token_config` in `routers/assistants.py`.

3. **Production Secret, Database Role, Migration & Readiness Startup Gates**
   - *Grounded in:* `backend/vault/keys.py:76-83`, `backend/config.py:156`, `backend/db.py:918`, `backend/migrations/016_semantic_layer.sql`, `backend/main.py:198`.
   - *Gap:* Production allows hardcoded fallback encryption seeds (`BUG-H01`), superuser/`BYPASSRLS` DB connections (`BUG-H07`), `init_db()` skips `016_semantic_layer.sql` while `chat_threads`/`chat_messages` lack RLS migrations (`BUG-H02`), and `/health` performs no DB/RLS readiness check.
   - *Required Capability:* Fail fast at production startup if `LOCUS_MASTER_KEYS` or `RAGIFY_MFA_ENCRYPTION_KEY` use defaults or if DB user has `rolsuper`/`rolbypassrls`; adopt Alembic (or tracked `schema_migrations`) covering `016` and `chat_threads`/`chat_messages`; expose `/readyz` verifying DB connectivity + RLS role.

4. **Durable Async Worker Queue for Ingestion, Connector Syncs, Indexing, Evaluation & Doctor Verification**
   - *Grounded in:* `backend/connectors/scheduler.py`, `backend/routers/{connectors,ingest,indexing,eval,recommender,doctor}.py`, `backend/evaluation/matrix.py`.
   - *Gap:* Long-running crawls (up to 50 pages), file parsing/OCR, connector syncs (`Connector.schedule` has no worker, advisory lock unsafe across commits — `BUG-H05`), and recommendation/Doctor re-indexing block HTTP handlers synchronously, while async eval tasks use a suspended `get_db()` with `tenant_id=-1` and ignore `max_llm_calls` (`BUG-C08`).
   - *Required Capability:* Offload heavy jobs to a durable DB-backed/worker queue (ARQ/Celery/PG lease queue) with `202 Accepted` status polling, tenant-scoped `SessionLocal` sessions, stale-lock recovery, `CallBudgetTracker` enforcement, and scheduled `hourly`/`daily` connector execution.

5. **Tamper-Proof Rate Limiting, Daily Quota (RPD) Enforcement & Pinned-DNS SSRF Hardening**
   - *Grounded in:* `backend/auth/{atomic_limiter,limiter}.py`, `backend/routers/public_chat.py`, `backend/crawler/{fetcher,robots_cache,sitemap_parser,ssrf_guard}.py`.
   - *Gap:* `atomic_limiter` fails open on DB errors, `Assistant.rate_limit_rpd` is never enforced (`BUG-H04`), hosted chat trusts client `fingerprint` and `/v1/limits` double-counts (`BUG-H13`), `robots_cache`/`sitemap_parser` bypass `ssrf_guard` (`BUG-C06`), and `fetcher.py` buffers full responses before checking 5 MB with DNS-rebinding TOCTOU (`BUG-H15`).
   - *Required Capability:* Enforce RPM + RPD in `atomic_limiter` keyed by verified key/session/trusted proxy IP, fail closed/bounded fallback on errors, and route all crawler HTTP calls through streaming `GET` with pinned resolved IPs and hop-by-hop SSRF validation.

6. **True Token-by-Token LLM Streaming, Model Selection & Closed-Loop Doctor Execution Parity**
   - *Grounded in:* `backend/generation/{llm,answer}.py`, `backend/routers/public_chat.py`, `backend/retrieval/{rerank,lexical,pipeline}.py`, `backend/evaluation/doctor/{engine,rules}.py`.
   - *Gap:* `public_chat.py` pseudo-streams blocking responses and ignores `assistant.model` / `FREE_TIER_MODEL` (`BUG-H12`, `BUG-M08`); `PassThroughReranker` breaks `complex`/`hybrid_rerank` in production (`BUG-H08`); `BM25Retriever` never invalidates on source delete (`BUG-H11`); and Doctor D1/D2/D5/D6/D7 verification patches silently no-op (`BUG-H16`).
   - *Required Capability:* Implement `generate_stream()` with post-stream citation validation + UI `AbortController`; pass `target_model` through `execute_query()`; distinguish `PassThroughReranker` in routing/gates; move lexical search to PG `tsvector`+`pg_trgm` or invalidating `(tenant_id, run_id)` cache; and honor all Doctor patch fields during eval execution/verification.

7. **Frontend-Backend Contract Alignment, Tenant/MFA UI & Automated Full-Stack CI Gates**
   - *Grounded in:* `frontend/src/lib/{api,auth}.ts`, `frontend/src/app/{login/page,sources/[id]/page,evaluation/page,console/settings/page}.tsx`, `frontend/public/widget.js`, `backend/conftest.py`, `backend/openapi.json`, `scripts/check_docs.py`.
   - *Gap:* Broken `/api/tenants/*`, `/sources/[id]`, `/evaluation`, and MFA `/login` contracts (`BUG-H20`–`BUG-H23`), missing MFA enrollment/tenant-switcher UI, no `401` session-expiry handler, non-accessible `alert()`/`confirm()` dialogs, broken `test_venv` (`BUG-M07`), 91 missing routes in `backend/openapi.json` (`BUG-H19`), and zero automated frontend tests in `frontend/package.json`.
   - *Required Capability:* Implement backend tenant/member endpoints and align all `api.ts`/`sources/[id]`/`evaluation`/`login` contracts; add MFA setup + workspace switcher UI + global `401` redirect; unify `requirements-dev.txt` + decouple `backend/conftest.py`; add Vitest/Playwright contract tests; and enforce `pytest` + `bandit` + OpenAPI/docs parity in CI.

---

### 5.2 Really Useful Features for Product Improvement

These enhancements build directly on existing Ragify modules to substantially elevate product utility, accuracy, and operator/developer experience:

1. **Richer Document Parsing & Scanned-PDF OCR Fallback**
   - *Grounded in:* `backend/parsers/{docx_parser,csv_parser,pdf_parser,image_parser}.py`, `backend/profiler/unstructured_profiler.py:44`.
   - *Opportunity:* `unstructured_profiler.py` already detects scanned PDFs (`<50` words) and warns, while `image_parser.py` implements Tesseract OCR, yet `pdf_parser.py` never falls back to OCR, `docx_parser.py` drops `doc.tables`/headers, and `parse_xlsx()` drops sheets beyond index 0 (`BUG-M12`). Adding automatic per-page OCR fallback, DOCX table Markdown extraction, and multi-sheet XLSX ingestion directly boosts retrieval recall on real enterprise documents.

2. **Connector Lifecycle Enhancements & Multi-Source Adapters (`BaseConnector`)**
   - *Grounded in:* `backend/connectors/base.py`, `backend/connectors/postgres/connector.py:81`, `backend/routers/connectors.py:68`.
   - *Opportunity:* `ConnectorUpdateRequest` already exists without an endpoint (`BUG-M05`), and `PostgresConnector` only performs full-table 50k-row snapshots. Exposing `PATCH /connectors/{id}`, supporting incremental watermark sync (`updated_at > last_sync_at`), column exclusion overrides, and adding S3 / Google Drive / Notion / MySQL connectors on `BaseConnector` unlocks real production data pipelines.

3. **Incremental Web Re-Crawling via Stored `etag` / `last_modified` / `content_hash`**
   - *Grounded in:* `backend/routers/ingest.py:151-156`, `backend/db.py` (`Document.content_hash`, `Document.metadata_`).
   - *Opportunity:* Ingestion already persists HTTP `etag`, `last_modified`, and `content_hash`. Adding a `POST /sources/{id}/refresh` action (and optional schedule) using conditional `If-None-Match` / `If-Modified-Since` headers keeps web KBs fresh without re-downloading or re-embedding unchanged pages.

4. **Expanded Deterministic Structured Queries & Cleaning Version Rollback / PII Proposals**
   - *Grounded in:* `backend/routing/features.py:329-348`, `backend/structured/executor.py`, `backend/cleaning/{proposals,engine}.py`, `backend/routers/cleaning.py:428`.
   - *Opportunity:* Adding date-range predicates (`after 2022`), multi-table disambiguation, PII detection/masking proposals before embedding, and wiring `GET /sources/{id}/diff` + version rollback (`POST /sources/{id}/versions/{n}/activate`) + quarantined row pagination in `/sources/[id]` maximizes the value of Ragify's unique data-quality layer.

5. **Automated Eval Suite Drafting, Scheduled Drift Alerts & Pareto Matrix Tradeoff View**
   - *Grounded in:* `backend/evaluation/engine.py:151-195` (`origin="agent_drafted"`, `lint_eval_suite`), `backend/evaluation/matrix.py`, `backend/evaluation/stats.py:55`, `backend/scripts/calibrate_thresholds.py`.
   - *Opportunity:* Adding `POST /eval/suites/{id}/draft` to propose verbatim-grounded answerable and near-miss unanswerable items, automatic regression runs on source cleaning/connector syncs with paired bootstrap alerts, a Pareto frontier chart `(recall@5, unsafe_answer, p95_latency_ms, cost)` on matrix sweeps, and one-click promotion of winning `PipelineConfig`s to `Assistant` defaults turns evaluation into a continuous optimization loop.

6. **Workspace Console Polish: Unified Navigation, Semantic Synonym Editor, Audit Logs & Richer Embed Widget**
   - *Grounded in:* `frontend/src/components/ConsoleShell.tsx`, `frontend/src/app/console/access/page.tsx:25`, `frontend/public/widget.js`, `backend/db.py` (`AuthEvent`, `ConnectorAudit`), `frontend/src/components/docs/DocsRenderer.tsx:14-97`.
   - *Opportunity:* Exposing the 6 hidden studio/eval/access routes in `ConsoleShell`, adding UI controls for `SemanticColumn.synonyms` and `AuthEvent`/`ConnectorAudit` logs, upgrading `widget.js` with Markdown + citations + reset-chat + `ThemeSwitcher` on `/a/[slug]`, and enabling multi-language `CodeBlockGroup` tabs + interactive OpenAPI playground in `/docs` significantly improves usability.
