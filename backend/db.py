"""
db.py — Database connection, table definitions, and init logic.
Phase 1: files, quality_reports
Phase 2: sources, documents, records  (added — Phase 1 tables untouched)
Phase 3: source_versions, column_roles, cleaning_proposals, transform_log
          records.version_no / records.status
          documents.version_no / documents.status
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import (
    create_engine, text,
    Column, Integer, String, Text, DateTime, ForeignKey, Float, Boolean, UniqueConstraint, JSON, LargeBinary
)
from sqlalchemy.types import TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB

class JSONB(TypeDecorator):
    """JSONB for PostgreSQL, JSON for SQLite (enables unit testing with SQLite)."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_JSONB())
        return dialect.type_descriptor(JSON())

from sqlalchemy.orm import declarative_base, sessionmaker, Session
from env_loading import load_app_dotenv

# backend/.env, else the nearest parent .env; never under pytest (see env_loading.py)
load_app_dotenv()

# ── Connection ──────────────────────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL environment variable is required but not set. "
        "Please configure DATABASE_URL in your environment or backend/.env file. "
        "See backend/.env.example for reference."
    )

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]

# Defence in depth: under pytest the engine may only target the local ragstudio_test,
# even if the conftest guard was bypassed (e.g. `pytest --noconftest`), in which case
# load_dotenv() above may have picked up the production URL from the root .env.
# Production processes never import pytest, so this is a no-op there.
if "pytest" in sys.modules or "_pytest" in sys.modules:
    from db_test_guard import validate_test_database_url
    validate_test_database_url(DATABASE_URL)

_engine_kwargs = {"echo": False}
if not DATABASE_URL.startswith("sqlite"):
    _engine_kwargs.update({
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "10")),
    })
    _is_prod = os.getenv("ENV", "development").strip().lower() in ("prod", "production")
    if "sslmode=" not in DATABASE_URL and (_is_prod or "supabase" in DATABASE_URL):
        _engine_kwargs["connect_args"] = {"sslmode": "require"}

engine = create_engine(DATABASE_URL, **_engine_kwargs)


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


_legacy_default_warned: set = set()


def _legacy_default_tenant(context) -> int:
    """
    Column default kept ONLY for sessions with no tenant bound (tests, scripts, startup
    jobs). Authenticated request paths never reach it: the before_flush guard fills
    tenant_id from the bound tenant, or refuses the insert under the -1 sentinel.
    Logged so any remaining implicit-ownership path is visible.
    """
    table = getattr(getattr(context, "compiled", None), "statement", None)
    name = getattr(getattr(table, "table", None), "name", "?")
    if name not in _legacy_default_warned:
        _legacy_default_warned.add(name)
        import logging
        logging.getLogger(__name__).warning(
            "tenant_id defaulted to 1 for %s (no tenant bound to the session)", name
        )
    return 1


def _tenant_from_parent_source(context):
    """
    Column default for child rows (documents, records, source_versions) created
    without an explicit tenant_id: inherit the parent source's tenant instead of a
    hard-coded 1. If the source is not visible (missing, or hidden by RLS), returns
    None so the NOT NULL constraint fails closed rather than assigning a wrong tenant.
    """
    source_id = context.get_current_parameters().get("source_id")
    if source_id is None:
        return None
    return context.connection.execute(
        text("SELECT tenant_id FROM sources WHERE id = :sid"), {"sid": source_id}
    ).scalar()


# ── Phase 1 Table Models ──────────────────────────────────────────────────────

class FileRecord(Base):
    """One row per uploaded file."""
    __tablename__ = "files"

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    filename    = Column(Text, nullable=False)
    format      = Column(String(20), nullable=False)   # csv / xlsx / pdf / docx / image
    uploaded_at = Column(DateTime, default=datetime.utcnow)


class QualityReport(Base):
    """One row per quality report, linked to a file."""
    __tablename__ = "quality_reports"

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    file_id     = Column(Integer, ForeignKey("files.id"), nullable=False)
    report      = Column(JSONB, nullable=False)          # full profiler output
    created_at  = Column(DateTime, default=datetime.utcnow)


# ── Phase 2 Table Models ──────────────────────────────────────────────────────

class Source(Base):
    """
    One row per logical origin:
      source_type='file'  for uploaded files  (file_id set)
      source_type='web'   for web crawl runs  (origin set to seed URL)
    """
    __tablename__ = "sources"

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_type = Column(Text, nullable=False)   # 'file' | 'web'
    name        = Column(Text)                   # filename or seed URL label
    origin      = Column(Text)                   # base URL for web; NULL for file
    file_id     = Column(Integer, ForeignKey("files.id"), nullable=True)
    active_embed_model = Column(Text, nullable=True)
    previous_embed_model = Column(Text, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)


class Document(Base):
    """
    One row per piece of text content:
      - one per PDF page
      - one per DOCX / TXT file
      - one per image (OCR result)
      - one per fetched web page
    """
    __tablename__ = "documents"

    id                    = Column(Integer, primary_key=True, index=True)
    tenant_id             = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_tenant_from_parent_source)
    source_id             = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    modality              = Column(Text)          # 'text' | 'ocr' | 'ocr_low_confidence' | 'web'
    title                 = Column(Text)
    url                   = Column(Text)          # set for web pages
    page_number           = Column(Integer, nullable=True)   # 1-based; set for PDF pages
    content               = Column(Text)
    content_hash          = Column(Text)          # SHA-256 of whitespace-normalised lowercase content
    word_count            = Column(Integer)
    extraction_confidence = Column(Float, nullable=True)    # OCR confidence 0-100; NULL otherwise
    published_at          = Column(DateTime, nullable=True)
    fetched_at            = Column(DateTime, default=datetime.utcnow)
    metadata_             = Column("metadata", JSONB, default=dict)   # raw fetch metadata
    quality               = Column(JSONB, default=dict)               # output of text_quality checks
    # Phase 3
    version_no            = Column(Integer, nullable=False, default=1)
    status                = Column(Text, nullable=False, default="active")


class Record(Base):
    """
    One row per CSV/XLSX data row (structured data, not text).
    Phase 3 adds version_no + status so old versions are kept intact.
    """
    __tablename__ = "records"

    id         = Column(Integer, primary_key=True, index=True)
    tenant_id  = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_tenant_from_parent_source)
    source_id  = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    row_index  = Column(Integer)
    data       = Column(JSONB)
    # Phase 3
    version_no = Column(Integer, nullable=False, default=1)
    status     = Column(Text, nullable=False, default="active")
    # Optional quarantine reason stored here
    metadata_  = Column("metadata", JSONB, default=dict)


# ── Phase 3 Table Models ──────────────────────────────────────────────────────

class SourceVersion(Base):
    """
    One row per (source, version). Stores the re-profile JSON so diffs are cheap.
    Version 1 is the original — it is never modified.
    """
    __tablename__ = "source_versions"
    __table_args__ = (UniqueConstraint("source_id", "version_no", name="uq_source_version"),)

    id             = Column(Integer, primary_key=True, index=True)
    tenant_id      = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_tenant_from_parent_source)
    source_id      = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    version_no     = Column(Integer, nullable=False)
    parent_version = Column(Integer, nullable=True)  # NULL for version 1
    note           = Column(Text)
    profile        = Column(JSONB)       # profiler output for this version
    created_at     = Column(DateTime, default=datetime.utcnow)


class ColumnRole(Base):
    """
    Inferred or user-confirmed role for a column in a structured source.
    Roles drive severity rules for missing-value proposals.
    """
    __tablename__ = "column_roles"
    __table_args__ = (UniqueConstraint("source_id", "column_name", name="uq_column_role"),)

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_id   = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    column_name = Column(Text, nullable=False)
    role        = Column(Text, nullable=False)   # see CHECK constraint in SQL
    confirmed   = Column(Boolean, default=False)


class CleaningProposal(Base):
    """
    One proposed data-quality fix. Status lifecycle:
      pending → approved | rejected
      approved → applied  (after POST /sources/{id}/apply)
    """
    __tablename__ = "cleaning_proposals"

    id           = Column(Integer, primary_key=True, index=True)
    tenant_id    = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_id    = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    base_version = Column(Integer, nullable=False)
    kind         = Column(Text, nullable=False)
    target       = Column(Text, nullable=False)   # column name or '*'
    severity     = Column(Text, nullable=False)
    description  = Column(Text)
    impact       = Column(JSONB)    # {rows_affected, examples}
    params       = Column(JSONB)    # transform-specific parameters
    status       = Column(Text, nullable=False, default="pending")
    created_at   = Column(DateTime, default=datetime.utcnow)
    decided_at   = Column(DateTime, nullable=True)


class TransformLog(Base):
    """
    One row per applied proposal — records what rows changed between versions.
    """
    __tablename__ = "transform_log"

    id            = Column(Integer, primary_key=True, index=True)
    tenant_id     = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    proposal_id   = Column(Integer, ForeignKey("cleaning_proposals.id"), nullable=False)
    version_from  = Column(Integer, nullable=False)
    version_to    = Column(Integer, nullable=False)
    rows_affected = Column(Integer, nullable=False, default=0)
    sample        = Column(JSONB)   # [{before, after}] up to 5 rows
    applied_at    = Column(DateTime, default=datetime.utcnow)


# ── Phase 4 Table Models ──────────────────────────────────────────────────────

from pgvector.sqlalchemy import Vector as PGVector
from sqlalchemy.dialects.postgresql import ARRAY

class VectorType(TypeDecorator):
    """Vector for PostgreSQL pgvector, JSON for SQLite (enables unit testing)."""
    impl = JSON
    cache_ok = True

    def __init__(self, dim=384, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dim = dim

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PGVector(self.dim))
        return dialect.type_descriptor(JSON())


class IntArray(TypeDecorator):
    """INT[] for PostgreSQL, JSON for SQLite (enables unit testing)."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(Integer))
        return dialect.type_descriptor(JSON())


class TextArray(TypeDecorator):
    """TEXT[] for PostgreSQL, JSON for SQLite (enables unit testing)."""
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(ARRAY(Text))
        return dialect.type_descriptor(JSON())


class IndexRun(Base):
    """
    One row per indexing run for a source.
    Stores chunk size, overlap, model, status, chunk_count.
    """
    __tablename__ = "index_runs"

    id             = Column(Integer, primary_key=True, index=True)
    tenant_id      = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_id      = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    source_version = Column(Integer, nullable=False)
    embed_model    = Column(Text, nullable=False)
    embed_dim      = Column(Integer, nullable=False)
    chunk_size     = Column(Integer, nullable=False)
    chunk_overlap   = Column(Integer, nullable=False)
    chunk_count     = Column(Integer, default=0)
    status          = Column(Text, nullable=False)  # 'running' | 'completed' | 'failed'
    error           = Column(Text, nullable=True)
    chunker_version = Column(Text, nullable=False, default="chunker-v1")
    is_active       = Column(Boolean, nullable=False, default=True)
    created_at      = Column(DateTime, default=datetime.utcnow)
    finished_at     = Column(DateTime, nullable=True)


class Chunk(Base):
    """
    One row per chunk of content from a document or record.
    """
    __tablename__ = "chunks"

    id             = Column(Integer, primary_key=True, index=True)
    tenant_id      = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    index_run_id   = Column(Integer, ForeignKey("index_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id      = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id    = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=True)
    record_id      = Column(Integer, ForeignKey("records.id", ondelete="CASCADE"), nullable=True)
    chunk_index    = Column(Integer, nullable=False)
    content        = Column(Text, nullable=False)
    content_hash   = Column(Text, nullable=False)
    token_estimate    = Column(Integer, nullable=False)
    embedding         = Column(VectorType(384), nullable=True)
    source_version    = Column(Integer, nullable=False, default=1)
    section_id        = Column(Text, nullable=True)
    heading_path      = Column(Text, nullable=True)
    origin            = Column(Text, nullable=False, default="native_text")
    origin_confidence = Column(Float, nullable=True)
    origin_flag       = Column(Text, nullable=False, default="clean")
    quarantined       = Column(Boolean, nullable=False, default=False)
    chunker_version   = Column(Text, nullable=False, default="chunker-v1")
    metadata_         = Column("metadata", JSONB, default=dict)


class ChunkEmbedding(Base):
    """Model-isolated vector storage row (Phase H7: never mix models/dims in one index)."""
    __tablename__ = "chunk_embeddings"

    id           = Column(Integer, primary_key=True, index=True)
    tenant_id    = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    chunk_id     = Column(Integer, ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    index_run_id = Column(Integer, ForeignKey("index_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id    = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    embed_model  = Column(Text, nullable=False)
    embed_dim    = Column(Integer, nullable=False)
    embedding    = Column(VectorType(None), nullable=True)
    created_at   = Column(DateTime, default=datetime.utcnow)


class QueryRecord(Base):
    """
    One row per search question evaluated against the knowledge base.
    """
    __tablename__ = "queries"

    id             = Column(Integer, primary_key=True, index=True)
    tenant_id      = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    question       = Column(Text, nullable=False)
    source_ids     = Column(IntArray, nullable=False)
    index_run_ids  = Column(IntArray, nullable=False)
    top_k          = Column(Integer, nullable=False)
    min_score      = Column(Float, nullable=False)
    strategy       = Column(Text, nullable=False, default="dense")
    filters        = Column(JSONB, nullable=False, default=dict)
    route          = Column(Text, nullable=True)
    route_info     = Column(JSONB, nullable=False, default=dict)
    answer_type    = Column(Text, nullable=False, default="generated")
    status         = Column(Text, nullable=False)  # answered | unverified | insufficient_evidence | llm_error
    answer         = Column(Text, nullable=True)
    latency_ms     = Column(JSONB, default=dict)
    pipeline_config_id = Column(Integer, nullable=True)
    space_id       = Column(Integer, ForeignKey("spaces.id", ondelete="SET NULL"), nullable=True)
    assistant_id   = Column(Integer, ForeignKey("assistants.id", ondelete="SET NULL"), nullable=True)
    api_key_id     = Column(Integer, ForeignKey("api_keys.id", ondelete="SET NULL"), nullable=True)
    created_at     = Column(DateTime, default=datetime.utcnow)


class QueryTrace(Base):
    """Complete per-query observability trace (Phase H0+)."""
    __tablename__ = "query_traces"

    id                      = Column(Integer, primary_key=True, index=True)
    tenant_id               = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    trace_id                = Column(String(64), nullable=False, unique=True, index=True)
    query_id                = Column(Integer, ForeignKey("queries.id", ondelete="SET NULL"), nullable=True, index=True)
    raw_query               = Column(Text, nullable=False)
    history_hash            = Column(String(64), nullable=True)
    condensed_query         = Column(Text, nullable=True)
    features                = Column(JSONB, nullable=True)
    route                   = Column(String(64), nullable=True)
    route_reason            = Column(Text, nullable=True)
    cache_decision          = Column(JSONB, nullable=True)
    retrieved_chunks        = Column(JSONB, nullable=True)
    gate_inputs             = Column(JSONB, nullable=True)
    gate_decision           = Column(String(64), nullable=True)
    enrichment_chunk_ids    = Column(JSONB, nullable=True)
    final_prompt_chunk_ids  = Column(JSONB, nullable=True)
    model_name              = Column(String(128), nullable=True)
    model_params            = Column(JSONB, nullable=True)
    raw_llm_output          = Column(Text, nullable=True)
    verifier_results        = Column(JSONB, nullable=True)
    final_status            = Column(String(64), nullable=False, index=True)
    latency_ms              = Column(JSONB, nullable=True)
    pipeline_config_id      = Column(Integer, ForeignKey("pipeline_configs.id", ondelete="SET NULL"), nullable=True)
    pipeline_config_version = Column(String(64), nullable=True)
    inbox_status            = Column(String(32), nullable=False, default="open")
    promoted_eval_item_id   = Column(Integer, ForeignKey("eval_items.id", ondelete="SET NULL"), nullable=True)
    created_at              = Column(DateTime, default=datetime.utcnow)


class RetrievalResult(Base):
    """
    One row per retrieved chunk for a query.
    """
    __tablename__ = "retrieval_results"

    id             = Column(Integer, primary_key=True, index=True)
    tenant_id      = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    query_id       = Column(Integer, ForeignKey("queries.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id       = Column(Integer, ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False)
    rank           = Column(Integer, nullable=False)
    score          = Column(Float, nullable=False)
    used_in_prompt = Column(Boolean, nullable=False)
    cited          = Column(Boolean, default=False)
    signals        = Column(JSONB, nullable=False, default=dict)


# ── Phase 5 Table Models ──────────────────────────────────────────────────────

class DocumentOverride(Base):
    """
    User overrides for document metadata (published_at, title).
    Original document rows remain completely immutable.
    Overrides take effect only during a NEW index run.
    """
    __tablename__ = "document_overrides"

    id           = Column(Integer, primary_key=True, index=True)
    tenant_id    = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    document_id  = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    published_at = Column(DateTime, nullable=True)
    title        = Column(Text, nullable=True)
    set_at       = Column(DateTime, default=datetime.utcnow)


# ── Phase 6B Table Models ─────────────────────────────────────────────────────

class Recommendation(Base):
    """
    Rule-based strategy recommendation for a set of sources and goal.
    Lifecycle: proposed -> approved -> applied (or proposed -> rejected).
    """
    __tablename__ = "recommendations"

    id              = Column(Integer, primary_key=True, index=True)
    tenant_id       = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_ids      = Column(IntArray, nullable=False)
    goal            = Column(Text, nullable=False)
    rules_version   = Column(Text, nullable=False)
    data_profile    = Column(JSONB, nullable=False)
    pipeline_spec   = Column(JSONB, nullable=False)
    rules_fired     = Column(JSONB, nullable=False)
    rules_not_fired = Column(JSONB, nullable=False)
    warnings        = Column(JSONB, nullable=False)
    status          = Column(Text, nullable=False, default="proposed")
    created_at      = Column(DateTime, default=datetime.utcnow)
    decided_at      = Column(DateTime, nullable=True)


class PipelineConfig(Base):
    """
    Pipeline configuration (baseline or recommended) created from approved recommendation.
    Index runs map source_id (as str) to index_run_id.
    """
    __tablename__ = "pipeline_configs"

    id                = Column(Integer, primary_key=True, index=True)
    tenant_id         = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    name              = Column(Text, nullable=False)
    kind              = Column(Text, nullable=False)  # baseline | recommended
    source_ids        = Column(IntArray, nullable=False)
    spec              = Column(JSONB, nullable=False)
    spec_hash         = Column(Text, nullable=False)
    recommendation_id = Column(Integer, ForeignKey("recommendations.id"), nullable=True)
    index_runs        = Column(JSONB, nullable=False, default=dict)
    created_at        = Column(DateTime, default=datetime.utcnow)


# ── Phase 7 Table Models ─────────────────────────────────────────────────────

class EvalSuite(Base):
    """Evaluation test suite definition."""
    __tablename__ = "eval_suites"

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    name        = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    source_ids  = Column(IntArray, nullable=False)
    suite_hash  = Column(Text, nullable=False)
    created_at  = Column(DateTime, default=datetime.utcnow)


class EvalItem(Base):
    """Single test item within an evaluation suite."""
    __tablename__ = "eval_items"

    id                = Column(Integer, primary_key=True, index=True)
    tenant_id         = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    suite_id          = Column(Integer, ForeignKey("eval_suites.id", ondelete="CASCADE"), nullable=False, index=True)
    position          = Column(Integer, nullable=False, default=0)
    question          = Column(Text, nullable=False)
    item_type         = Column(Text, nullable=False)  # answerable | unanswerable | structured
    expected_facts    = Column(JSONB, nullable=False, default=list)
    reference_answer  = Column(Text, nullable=True)
    expected_evidence = Column(JSONB, nullable=False, default=list)
    expected_value    = Column(JSONB, nullable=True)
    expected_route    = Column(Text, nullable=True)
    origin            = Column(Text, nullable=False, default="agent_drafted")
    reviewed          = Column(Boolean, nullable=False, default=False)
    split             = Column(Text, nullable=True)  # 'dev' | 'holdout' | None
    tags              = Column(JSONB, nullable=False, default=list)
    created_at        = Column(DateTime, default=datetime.utcnow)


class EvalRun(Base):
    """Execution run of an evaluation suite against a specific variant/pipeline config."""
    __tablename__ = "eval_runs"

    id                 = Column(Integer, primary_key=True, index=True)
    tenant_id          = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    suite_id           = Column(Integer, ForeignKey("eval_suites.id", ondelete="CASCADE"), nullable=False, index=True)
    name               = Column(Text, nullable=False)
    variant            = Column(JSONB, nullable=False)
    config_hash        = Column(Text, nullable=False)
    index_run_ids      = Column(JSONB, nullable=False, default=dict)
    generate           = Column(Boolean, nullable=False, default=False)
    judge              = Column(Boolean, nullable=False, default=False)
    include_unreviewed = Column(Boolean, nullable=False, default=False)
    llm                = Column(JSONB, nullable=False, default=dict)
    judge_llm          = Column(JSONB, nullable=False, default=dict)
    status             = Column(Text, nullable=False, default="queued")
    progress           = Column(JSONB, nullable=False, default=dict)
    error              = Column(Text, nullable=True)
    started_at         = Column(DateTime, nullable=True)
    finished_at        = Column(DateTime, nullable=True)
    seed               = Column(Integer, nullable=False, default=42)
    provenance         = Column(JSONB, nullable=False, default=dict)
    created_at         = Column(DateTime, default=datetime.utcnow)


class EvalResult(Base):
    """Detailed result for an item in an evaluation run."""
    __tablename__ = "eval_results"
    __table_args__ = (
        UniqueConstraint("run_id", "item_id", name="uq_run_item"),
    )

    id          = Column(Integer, primary_key=True, index=True)
    tenant_id   = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    run_id      = Column(Integer, ForeignKey("eval_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id     = Column(Integer, ForeignKey("eval_items.id", ondelete="CASCADE"), nullable=False)
    query_id    = Column(Integer, ForeignKey("queries.id", ondelete="SET NULL"), nullable=True)
    route       = Column(Text, nullable=True)
    strategy    = Column(Text, nullable=True)
    retrieved   = Column(JSONB, nullable=False, default=list)
    answer      = Column(Text, nullable=True)
    status      = Column(Text, nullable=False)
    citations   = Column(JSONB, nullable=False, default=list)
    metrics     = Column(JSONB, nullable=False, default=dict)
    latency_ms  = Column(JSONB, nullable=False, default=dict)
    llm_calls   = Column(Integer, nullable=False, default=0)
    judge_calls = Column(Integer, nullable=False, default=0)
    error       = Column(Text, nullable=True)
    created_at  = Column(DateTime, default=datetime.utcnow)


# ── Phase 7 Stage 2 Table Models: RAG Doctor ───────────────────────────────────

class DoctorReport(Base):
    """Diagnoses and recommendations produced by RAG Doctor across evaluation runs."""
    __tablename__ = "doctor_reports"

    id         = Column(Integer, primary_key=True, index=True)
    tenant_id  = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    run_ids    = Column(IntArray, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    summary    = Column(JSONB, nullable=False, default=dict)


class DoctorFinding(Base):
    """Specific actionable finding produced by a Doctor rule."""
    __tablename__ = "doctor_findings"

    id                  = Column(Integer, primary_key=True, index=True)
    tenant_id           = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    report_id           = Column(Integer, ForeignKey("doctor_reports.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_id             = Column(Text, nullable=False)
    severity            = Column(Text, nullable=False)      # critical / warning / info
    title               = Column(Text, nullable=False)
    diagnosis           = Column(Text, nullable=False)
    evidence            = Column(JSONB, nullable=False, default=dict)
    evidence_level      = Column(Text, nullable=False)      # observed / counterfactual / measured_effect / hypothesis
    counterfactual      = Column(JSONB, nullable=False, default=dict)
    proposed_patch      = Column(JSONB, nullable=False, default=dict)
    expected_effect     = Column(Text, nullable=False)
    cost_note           = Column(Text, nullable=False)
    status              = Column(Text, nullable=False, default="proposed", index=True)
    applied_config_id   = Column(Integer, ForeignKey("pipeline_configs.id"), nullable=True)
    verification_run_id = Column(Integer, ForeignKey("eval_runs.id"), nullable=True)
    created_at          = Column(DateTime, default=datetime.utcnow)


# ── Stage 1: Auth Models ──────────────────────────────────────────────────────

class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(Text, nullable=False)
    slug = Column(Text, nullable=False, unique=True, index=True)
    plan = Column(Text, nullable=False, default="free")
    status = Column(Text, nullable=False, default="active")
    limits = Column(JSONB, nullable=False, default=dict)
    settings = Column(JSONB, nullable=False, default=dict, server_default=text("'{}'"))
    support_access_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(Text, nullable=False, unique=True)
    email_verified_at = Column(DateTime, nullable=True)
    password_hash = Column(Text, nullable=False)
    display_name = Column(Text, nullable=False)
    preferences = Column(JSONB, nullable=False, default=dict)
    status = Column(Text, nullable=False, default="active")
    is_platform_admin = Column(Boolean, nullable=False, default=False)
    failed_login_count = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_login_at = Column(DateTime, nullable=True)


class Membership(Base):
    __tablename__ = "memberships"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SessionRecord(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    token_hash = Column(Text, nullable=False, unique=True, index=True)
    csrf_token_hash = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    idle_expires_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    ip = Column(Text, nullable=True)
    user_agent = Column(Text, nullable=True)
    revoked_at = Column(DateTime, nullable=True)


class EmailToken(Base):
    __tablename__ = "email_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True)
    purpose = Column(Text, nullable=False)
    email = Column(Text, nullable=False)
    role = Column(Text, nullable=True)
    token_hash = Column(Text, nullable=False, unique=True, index=True)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class MfaTotp(Base):
    __tablename__ = "mfa_totp"

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret_ciphertext = Column(Text, nullable=False)
    confirmed_at = Column(DateTime, nullable=True)
    recovery_code_hashes = Column(JSONB, nullable=False, default=list)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AuthEvent(Base):
    __tablename__ = "auth_events"

    id = Column(Integer, primary_key=True, index=True)
    ts = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    event = Column(Text, nullable=False)
    ip = Column(Text, nullable=True)
    user_agent = Column(Text, nullable=True)
    details = Column(JSONB, nullable=False, default=dict)


# ── Stage 3 Table Models ─────────────────────────────────────────────────────────

class Space(Base):
    __tablename__ = "spaces"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_spaces_tenant_slug"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(Text, nullable=False)
    slug = Column(Text, nullable=False, index=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SpaceSource(Base):
    __tablename__ = "space_sources"
    __table_args__ = (UniqueConstraint("space_id", "source_id", name="uq_space_sources_space_source"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    space_id = Column(Integer, ForeignKey("spaces.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Assistant(Base):
    __tablename__ = "assistants"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_assistants_tenant_slug"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(Text, nullable=False)
    slug = Column(Text, nullable=False, index=True)
    description = Column(Text, nullable=True)
    system_prompt = Column(Text, nullable=True)
    model = Column(Text, nullable=False, default="gemini-3.5-flash-lite")
    retrieval_k = Column(Integer, nullable=False, default=5)
    min_score = Column(Float, nullable=False, default=0.3)
    strategy = Column(Text, nullable=False, default="hybrid")
    answer_type = Column(Text, nullable=False, default="grounded")
    is_public = Column(Boolean, nullable=False, default=False)
    allowed_origins = Column(TextArray, nullable=False, default=list)
    user_token_config = Column(JSONB, nullable=False, default=dict)
    starter_prompts = Column(JSONB, nullable=False, default=list)
    allow_diagrams = Column(Boolean, nullable=False, default=True)
    strict_citations = Column(Boolean, nullable=False, default=True)
    rate_limit_rpm = Column(Integer, nullable=False, default=60)
    rate_limit_rpd = Column(Integer, nullable=False, default=1000)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class AssistantSpace(Base):
    __tablename__ = "assistant_spaces"
    __table_args__ = (UniqueConstraint("assistant_id", "space_id", name="uq_assistant_spaces_pair"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    assistant_id = Column(Integer, ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True)
    space_id = Column(Integer, ForeignKey("spaces.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ApiKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    key_hash = Column(String(64), nullable=False, unique=True, index=True)
    key_prefix = Column(String(16), nullable=False)
    name = Column(Text, nullable=False)
    kind = Column(String(4), nullable=False)  # 'pk' or 'sk'
    allowed_origins = Column(TextArray, nullable=False, default=list)
    allowed_space_ids = Column(JSONB, nullable=False, default=list)
    default_assistant_id = Column(Integer, ForeignKey("assistants.id", ondelete="SET NULL"), nullable=True)
    persona_config = Column(JSONB, nullable=False, default=dict)
    rate_limit_rpm = Column(Integer, nullable=False, default=60)
    expires_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_used_at = Column(DateTime, nullable=True)


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    api_key_id = Column(Integer, ForeignKey("api_keys.id", ondelete="CASCADE"), nullable=True, index=True)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    origin = Column(Text, nullable=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ChatThread(Base):
    """Persistent multi-turn workspace chat conversation thread."""
    __tablename__ = "chat_threads"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(Text, nullable=False, default="New Chat")
    scope_mode = Column(Text, nullable=False, default="all")  # all | space | sources
    space_id = Column(Integer, ForeignKey("spaces.id", ondelete="SET NULL"), nullable=True)
    source_ids = Column(JSONB, nullable=False, default=list)
    assistant_id = Column(Integer, ForeignKey("assistants.id", ondelete="SET NULL"), nullable=True, index=True)
    llm_override = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class ChatMessage(Base):
    """Individual user or assistant turn inside a ChatThread."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    thread_id = Column(Integer, ForeignKey("chat_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(Text, nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    citations = Column(JSONB, nullable=False, default=list)
    status = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class RateLimitEvent(Base):
    __tablename__ = "rate_limit_events"

    id = Column(Integer, primary_key=True, index=True)
    bucket_key = Column(String(128), nullable=False, index=True)
    window_minute = Column(DateTime, nullable=False, index=True)
    request_count = Column(Integer, nullable=False, default=1)


# ── Stage A: Connectors & Vault Models ────────────────────────────────────────

class TenantKey(Base):
    """Per-tenant data key encrypted by master key (envelope encryption)."""
    __tablename__ = "tenant_keys"
    __table_args__ = (UniqueConstraint("tenant_id", "master_key_id", name="uq_tenant_keys_tenant_master"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    encrypted_data_key = Column(LargeBinary, nullable=False)
    data_key_nonce = Column(LargeBinary, nullable=False)
    master_key_id = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Connector(Base):
    """External data connector configuration and secret references."""
    __tablename__ = "connectors"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(Text, nullable=False)  # 'postgres', etc.
    name = Column(Text, nullable=False)
    space_id = Column(Integer, ForeignKey("spaces.id", ondelete="SET NULL"), nullable=True, index=True)
    config = Column(JSONB, nullable=False, default=dict)
    secret_ciphertext = Column(LargeBinary, nullable=False)
    secret_nonce = Column(LargeBinary, nullable=False)
    key_id = Column(Text, nullable=False)
    secret_fingerprint = Column(Text, nullable=False)
    status = Column(Text, nullable=False, default="active")  # 'active', 'paused', 'error'
    schedule = Column(Text, nullable=False, default="manual")  # 'manual', 'hourly', 'daily'
    last_sync_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class SyncRun(Base):
    """Sync execution run for a connector."""
    __tablename__ = "sync_runs"

    id = Column(Integer, primary_key=True, index=True)
    connector_id = Column(Integer, ForeignKey("connectors.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    status = Column(Text, nullable=False)  # 'running', 'success', 'failed'
    stats = Column(JSONB, nullable=False, default=lambda: {"added": 0, "changed": 0, "removed": 0, "unchanged": 0})
    error = Column(Text, nullable=True)
    source_version_ids = Column(JSONB, nullable=False, default=list)


class ConnectorAudit(Base):
    """Audit log for connector changes, secrets access, and sync operations."""
    __tablename__ = "connector_audit"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    connector_id = Column(Integer, ForeignKey("connectors.id", ondelete="CASCADE"), nullable=True, index=True)
    event = Column(Text, nullable=False)
    actor_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    details = Column(JSONB, nullable=False, default=dict)
    ts = Column(DateTime, default=datetime.utcnow, nullable=False)


# ── Stage D: Semantic Layer Models ───────────────────────────────────────────

class SemanticTable(Base):
    """Catalog table metadata with access class and row-level ownership mapping."""
    __tablename__ = "semantic_tables"
    __table_args__ = (UniqueConstraint("tenant_id", "table_name", name="uq_semantic_tables_tenant_name"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    source_id = Column(Integer, ForeignKey("sources.id", ondelete="CASCADE"), nullable=True, index=True)
    table_name = Column(Text, nullable=False)
    access_class = Column(Text, nullable=False, default="private")  # 'public', 'user_scoped', 'private'
    owner_key_column = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SemanticColumn(Base):
    """Catalog column metadata with synonyms and dimensional semantics."""
    __tablename__ = "semantic_columns"
    __table_args__ = (UniqueConstraint("table_id", "column_name", name="uq_semantic_columns_table_col"),)

    id = Column(Integer, primary_key=True, index=True)
    table_id = Column(Integer, ForeignKey("semantic_tables.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    column_name = Column(Text, nullable=False)
    data_type = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    synonyms = Column(TextArray, nullable=False, default=list)
    is_dimension = Column(Boolean, nullable=False, default=False)
    is_measure = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Metric(Base):
    """Calculated metric with aggregation formula and access class."""
    __tablename__ = "metrics"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_metrics_tenant_name"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    formula = Column(Text, nullable=False)
    table_id = Column(Integer, ForeignKey("semantic_tables.id", ondelete="CASCADE"), nullable=True, index=True)
    access_class = Column(Text, nullable=False, default="private")  # 'public', 'user_scoped', 'private'
    filters = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class QueryFeedback(Base):
    """End-user thumbs up/down and citation flag feedback on generated answers."""
    __tablename__ = "query_feedback"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    query_id = Column(Integer, ForeignKey("queries.id", ondelete="SET NULL"), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    assistant_id = Column(Integer, ForeignKey("assistants.id", ondelete="SET NULL"), nullable=True, index=True)
    rating = Column(Text, nullable=False)  # up | down
    reason = Column(Text, nullable=True)   # wrong_citation | inaccurate | incomplete | other
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class SemanticCacheEntry(Base):
    """Semantic answer cache keyed by tenant, scope_hash, kb_version, config version, language, and TTL."""
    __tablename__ = "semantic_cache"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    scope_key = Column(Text, nullable=False, index=True)
    index_version_key = Column(Text, nullable=False, index=True)
    normalized_question = Column(Text, nullable=True)
    scope_hash = Column(Text, nullable=True, index=True)
    kb_version = Column(Text, nullable=True, index=True)
    pipeline_config_version = Column(Text, nullable=False, default="default")
    answer_language = Column(Text, nullable=False, default="en")
    verified = Column(Boolean, nullable=False, default=True)
    entity_signature = Column(JSONB, nullable=False, default=dict)
    expires_at = Column(DateTime, nullable=True)
    question = Column(Text, nullable=False)
    question_embedding = Column(JSONB, nullable=False)
    answer = Column(Text, nullable=False)
    citations = Column(JSONB, nullable=False, default=list)
    route = Column(Text, nullable=True)
    answer_type = Column(Text, nullable=False, default="generated")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class TenantWebhook(Base):
    """Tenant webhook subscriptions for sync failures and knowledge-gap alerts."""
    __tablename__ = "tenant_webhooks"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True, default=_legacy_default_tenant)
    url = Column(Text, nullable=False)
    events = Column(JSONB, nullable=False, default=list)
    secret_hint = Column(Text, nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class PlatformSetting(Base):
    """Platform-wide key/value settings (encrypted secrets managed via Admin Panel)."""
    __tablename__ = "platform_settings"

    key = Column(Text, primary_key=True)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class SharedChat(Base):
    """Public shareable snapshot of a workspace chat thread."""
    __tablename__ = "shared_chats"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(64), nullable=False, unique=True, index=True)
    tenant_id = Column(Integer, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    thread_id = Column(Integer, ForeignKey("chat_threads.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(Text, nullable=False)
    snapshot_messages = Column(JSONB, nullable=False, default=list)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    revoked_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# ── Init ──────────────────────────────────────────────────────────────────────

def init_db():
    """
    Create extension + tables on startup.
    Phase 1: creates files, quality_reports via ORM (unchanged).
    Phase 2: applies 002_phase2.sql for sources, documents, records.
    Phase 3: applies 003_phase3.sql for versioning, roles, proposals.
    Phase 4: applies 004_phase4.sql for index_runs, chunks, queries, retrieval_results.
    Phase 5: applies 005_phase5.sql for document_overrides, query strategy/filters, signals.
    Phase 6: applies 006_phase6.sql for queries.route, queries.route_info, queries.answer_type.
    Phase 6B: applies 007_phase6b.sql for recommendations, pipeline_configs, queries.pipeline_config_id.
    Phase 7: applies 008_phase7_eval.sql and 009_phase7_doctor.sql.
    Phase 7.1: applies 010_phase7_1.sql.
    Safe to call multiple times — all statements use IF NOT EXISTS.
    """
    with engine.connect() as conn:
        try:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        except Exception:
            pass   # vector extension optional; ignore if not installed
        conn.commit()

    # Idempotent: creates Phase 1 and Phase 5 ORM tables if they don't exist yet
    Base.metadata.create_all(bind=engine)

    # Apply each SQL migration in order (all use IF NOT EXISTS / ON CONFLICT)
    for fname in (
        "002_phase2.sql", "003_phase3.sql", "004_phase4.sql", "005_phase5.sql",
        "006_phase6.sql", "007_phase6b.sql", "008_phase7_eval.sql", "009_phase7_doctor.sql",
        "010_phase7_1.sql", "011_phase8_1.sql", "012_auth.sql", "013_tenants_rls.sql",
        "014_spaces_assistants_keys.sql", "015_connectors_vault.sql",
        "016_semantic_layer.sql", "017_chat_threads_rls.sql",
        "018_product_features.sql", "019_platform_settings.sql", "020_shared_chats.sql",
        "021_phase_h0_traces.sql", "022_phase_h3_context_provenance.sql", "023_phase_h4_semantic_cache.sql",
        "024_phase_h7_infra_embeddings.sql", "025_phase_h8_online_loop.sql", "026_phase_v6_chunk_origin_flag.sql",
        "027_assistants_chat_byo_llm_and_limits.sql", "028_api_key_spaces_and_persona.sql",
    ):
        migration_path = Path(__file__).parent / "migrations" / fname
        if migration_path.exists():
            sql = migration_path.read_text(encoding="utf-8-sig")
            with engine.connect() as conn:
                for statement in _split_sql(sql):
                    if statement.strip():
                        try:
                            conn.execute(text(statement))
                        except Exception:
                            if engine.dialect.name != "postgresql" and any(
                                kw in statement.lower()
                                for kw in ("vector", "tsvector", "using gin", "using hnsw", "row level security", "create policy", "drop policy", "do $$", "grant ", "add column if not exists")
                            ):
                                pass
                            else:
                                raise
                conn.commit()
            print(f"[OK] Migration {fname} applied.")
        else:
            print(f"[WARN] {fname} not found — skipping.")


def _split_sql(sql: str) -> list:
    """
    Split a SQL file into individual statements at semicolons.
    Skips comment-only lines so we don't hand empty strings to execute().
    """
    sql = sql.lstrip("\ufeff")
    statements = []
    current = []
    for line in sql.splitlines():
        stripped = line.strip().lstrip("\ufeff")
        if stripped.startswith("--") and not current:
            continue          # skip leading comment lines
        current.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
    return statements


# ── Helpers ───────────────────────────────────────────────────────────────────

def set_tenant_context(session: Session, tenant_id: Optional[int] = None) -> None:
    """
    Bind the session to a tenant.

    - Records the tenant on the ORM session (session.info["tenant_id"]); the
      application-level tenant guard below enforces it on SELECT / UPDATE / DELETE /
      INSERT for every RLS-protected model, independently of the database role
      (production runs with ALLOW_SUPERUSER_DB=1, which bypasses PostgreSQL RLS).
    - Sets PostgreSQL locus.tenant_id for RLS, transaction-locally. It is re-applied
      at the start of every transaction (see _reapply_tenant_guc) because pooled
      connections can change after a commit.
    If tenant_id is None/<=0, the sentinel -1 is used to fail closed.
    """
    tid_int = int(tenant_id) if (tenant_id is not None and int(tenant_id) > 0) else -1
    session.info["tenant_id"] = tid_int
    if session.bind is not None and session.bind.dialect.name != "postgresql":
        return
    try:
        # is_local=true: transaction-scoped, so the value can never outlive the
        # transaction on a pooled connection (re-applied by _reapply_tenant_guc).
        session.execute(text("SELECT set_config('locus.tenant_id', :tid, true)"), {"tid": str(tid_int)})
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning(
            "Failed to set tenant RLS context (tid=%s): %s", tid_int, type(exc).__name__
        )


# ── Application-level tenant guard ───────────────────────────────────────────
# Mirrors the PostgreSQL policy  tenant_id = current_setting('locus.tenant_id')
# installed by migrations 013-018 on these tables, so isolation holds even when the
# connection role bypasses RLS. Active only once a real tenant (> 0) is bound to the
# session; sessions without a tenant (startup tasks, scripts) are unaffected, except
# that INSERTs without tenant_id under the fail-closed sentinel (-1) are refused.
TENANT_SCOPED_TABLES = frozenset({
    "api_keys", "assistant_spaces", "assistants", "chat_sessions", "chat_threads", "chunk_embeddings", "chunks",
    "cleaning_proposals", "column_roles", "connector_audit", "connectors", "doctor_findings",
    "doctor_reports", "document_overrides", "documents", "eval_items", "eval_results",
    "eval_runs", "eval_suites", "files", "index_runs", "metrics", "pipeline_configs",
    "quality_reports", "queries", "query_feedback", "query_traces", "recommendations", "records",
    "retrieval_results", "semantic_cache", "semantic_columns", "semantic_tables",
    "source_versions", "sources", "space_sources", "spaces", "sync_runs", "tenant_keys",
    "tenant_webhooks", "transform_log",
})


class TenantIsolationError(RuntimeError):
    """Raised when a write would create or move a row outside the session's tenant."""


_scoped_classes_cache: Optional[tuple] = None


def _tenant_scoped_classes() -> tuple:
    global _scoped_classes_cache
    if _scoped_classes_cache is None:
        _scoped_classes_cache = tuple(
            m.class_ for m in Base.registry.mappers
            if getattr(m.local_table, "name", None) in TENANT_SCOPED_TABLES
            and "tenant_id" in m.columns
        )
    return _scoped_classes_cache


def _bound_tenant(session) -> Optional[int]:
    return session.info.get("tenant_id")


from sqlalchemy import event as _sa_event  # noqa: E402
from sqlalchemy.orm import with_loader_criteria as _with_loader_criteria  # noqa: E402
from sqlalchemy.orm.attributes import get_history as _get_history  # noqa: E402


@_sa_event.listens_for(Session, "do_orm_execute")
def _scope_orm_statements(state) -> None:
    tid = _bound_tenant(state.session)
    if tid is None or tid <= 0:
        return
    if state.execution_options.get("skip_tenant_scope"):
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    state.statement = state.statement.options(*[
        _with_loader_criteria(cls, lambda c: c.tenant_id == tid, include_aliases=True)
        for cls in _tenant_scoped_classes()
    ])


@_sa_event.listens_for(Session, "before_flush")
def _guard_tenant_writes(session, flush_context, instances) -> None:
    tid = _bound_tenant(session)
    if tid is None:
        return
    scoped = _tenant_scoped_classes()
    for obj in session.new:
        if not isinstance(obj, scoped):
            continue
        if obj.tenant_id is None:
            if tid > 0:
                obj.tenant_id = tid
            else:
                raise TenantIsolationError(
                    f"Refusing to insert {type(obj).__name__} without tenant_id: no tenant bound to the session."
                )
        elif tid > 0 and obj.tenant_id != tid:
            raise TenantIsolationError(
                f"Refusing to insert {type(obj).__name__} for tenant {obj.tenant_id} "
                f"from a session bound to tenant {tid}."
            )
    if tid > 0:
        for obj in session.dirty:
            if isinstance(obj, scoped):
                hist = _get_history(obj, "tenant_id")
                if hist.added and hist.added[0] != tid:
                    raise TenantIsolationError(
                        f"Refusing to move {type(obj).__name__} to tenant {hist.added[0]} "
                        f"from a session bound to tenant {tid}."
                    )


@_sa_event.listens_for(Session, "after_begin")
def _reapply_tenant_guc(session, transaction, connection) -> None:
    """
    Apply locus.tenant_id at the start of every transaction. The setting is
    transaction-local, so a pooled connection returned by one tenant's session never
    carries that tenant into the next checkout (sessions without a bound tenant then
    see the unset value, i.e. no rows under RLS).
    """
    tid = _bound_tenant(session)
    if tid is None or connection.dialect.name != "postgresql":
        return
    connection.execute(text("SELECT set_config('locus.tenant_id', :tid, true)"), {"tid": str(tid)})




def new_error_reference() -> str:
    """Short correlation id shown to clients and written to logs."""
    import uuid
    return uuid.uuid4().hex[:12]


def describe_exception_safely(exc: BaseException) -> str:
    """
    Describe an exception for logs / stored error fields WITHOUT row contents.
    SQLAlchemy's str(exc) embeds bound parameters (document text, chunks) and PostgreSQL
    messages/details can echo values, so only exception types, SQLSTATE and schema
    identifiers (table / constraint name) are reported.
    """
    orig = getattr(exc, "orig", None)
    pgcode = getattr(orig, "pgcode", None)
    diag = getattr(orig, "diag", None)
    parts = [type(exc).__name__]
    if orig is not None:
        parts.append(type(orig).__name__)
    if pgcode:
        parts.append(f"sqlstate={pgcode}")
    for attr in ("table_name", "constraint_name"):
        val = getattr(diag, attr, None) if diag is not None else None
        if val:
            parts.append(f"{attr}={val}")
    return " ".join(parts)


# ── Raw SQL tenant enforcement ────────────────────────────────────────────────
# The ORM guard above does not see text() statements. Every raw query against a
# tenant-owned table must obtain its tenant from raw_sql_tenant() and put it in the
# SQL itself. On PostgreSQL (every deployed environment) a missing / sentinel tenant
# fails closed. SQLite exists only for in-memory unit tests: there the predicate is
# added when a tenant is bound and omitted otherwise.

def raw_sql_tenant(session) -> Optional[int]:
    tid = _bound_tenant(session)
    if tid is not None and tid > 0:
        return int(tid)
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        raise TenantIsolationError("Tenant context is required for this query.")
    return None


def tenant_sql_predicate(session, column: str = "tenant_id", param: str = "tenant_id"):
    """Return (sql_fragment, params) such as (" AND tenant_id = :tenant_id", {...})."""
    tid = raw_sql_tenant(session)
    if tid is None:
        return "", {}
    return f" AND {column} = :{param}", {param: tid}


def assert_source_owned(session, source_id: int) -> None:
    """Fail closed unless source_id belongs to the session's tenant (checked in SQL)."""
    tid = raw_sql_tenant(session)
    if tid is None:
        return
    owned = (
        session.query(Source.id)
        .filter(Source.id == int(source_id), Source.tenant_id == tid)
        .first()
    )
    if not owned:
        raise TenantIsolationError("Source not found in this workspace.")


def owned_index_run_ids(session, run_ids) -> list:
    """Keep only index runs owned by the session's tenant (checked in SQL)."""
    ids = [int(r) for r in (run_ids or [])]
    if not ids:
        return []
    tid = raw_sql_tenant(session)
    if tid is None:
        return ids
    rows = (
        session.query(IndexRun.id)
        .filter(IndexRun.id.in_(ids), IndexRun.tenant_id == tid)
        .all()
    )
    owned = {r[0] for r in rows}
    return [i for i in ids if i in owned]


def get_db():
    """FastAPI dependency: yields a DB session and closes it after the request."""
    db = SessionLocal()
    try:
        set_tenant_context(db, None)
        yield db
    finally:
        db.close()


def safe_json(obj) -> dict:
    """
    Round-trip through json.dumps / json.loads with default=str so that
    numpy int64, float32, NaT, datetime, etc. don't crash psycopg2 JSONB inserts.
    NUL characters are removed from every string: PostgreSQL JSONB rejects \\u0000.
    """
    return _strip_nul_json(json.loads(json.dumps(obj, default=str)))


def _strip_nul_json(obj):
    if isinstance(obj, str):
        return obj.replace("\x00", "") if "\x00" in obj else obj
    if isinstance(obj, dict):
        return {_strip_nul_json(k): _strip_nul_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_strip_nul_json(v) for v in obj]
    return obj
