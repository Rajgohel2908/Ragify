"""
tests/test_phase_h3_context.py — Verification tests for Phase H3 Context Assembly,
Section-Aware Neighbors, Token-Aware Chunker, Provenance, and Ordering (F3, F8 partial, F9 partial).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db import (
    Base,
    Chunk,
    Document,
    IndexRun,
    PipelineConfig,
    QueryTrace,
    Record,
    Source,
    SourceVersion,
    Tenant,
)
from generation.answer import build_rag_prompt, execute_query
from generation.llm import FakeLLMClient
from indexing.chunker import (
    DEFAULT_CHUNKER_VERSION,
    LEGACY_CHUNKER_VERSION,
    chunk_active_source_content,
    count_embedder_tokens,
    derive_chunk_provenance,
    get_embedder_max_tokens,
    serialize_record_row,
    split_document_sections_token_aware,
)
from indexing.embedder import FakeEmbedder
from retrieval.context import (
    ContextConfig,
    assemble_context_chunks,
    is_row_chunk,
    reorder_lost_in_middle,
    resolve_context_config,
)
from retrieval.gate import GateConfig, evaluate_calibrated_gate
from retrieval.rerank import FakeReranker
from routers.indexing import perform_indexing


@pytest.fixture
def h3_db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Tenant(id=1, name="Default", slug="default", status="active"))
    db.commit()
    yield db
    db.close()


def test_context_config_defaults_and_legacy_baseline():
    cfg = resolve_context_config()
    assert cfg.chunker_version == DEFAULT_CHUNKER_VERSION
    assert cfg.neighbor_mode == "section_aware"
    assert cfg.lost_in_middle_reorder is True
    assert cfg.provenance_gate_weighting is True
    assert cfg.low_trust_weight_calibration == "unmeasured_default"

    baseline_pc = PipelineConfig(tenant_id=1, name="baseline", kind="baseline", spec={})
    b_cfg = resolve_context_config(pipeline_cfg=baseline_pc)
    assert b_cfg.chunker_version == LEGACY_CHUNKER_VERSION
    assert b_cfg.neighbor_mode == "legacy_blind"
    assert b_cfg.lost_in_middle_reorder is False
    assert b_cfg.provenance_gate_weighting is False


def test_token_aware_chunker_no_truncation_tables_and_contextual_header():
    # Build multi-section doc with prose + Hinglish + oversized Markdown table
    long_prose = " ".join(
        f"Clause {i}: Employees must submit itemized receipts within 14 business days for travel approval."
        for i in range(1, 45)
    )
    table_rows = "\n".join(
        f"| ITEM-{i:03d} | Policy Category {i} | Limit {1000 + i * 50} INR | Approval Manager {i} |"
        for i in range(1, 28)
    )
    md_doc = (
        "# Finance Handbook\n\n"
        "## Travel Reimbursement\n\n"
        f"{long_prose}\n\n"
        "## Approved Vendor Matrix\n\n"
        "| Code | Category | Budget Cap | Owner |\n"
        "| --- | --- | --- | --- |\n"
        f"{table_rows}\n\n"
        "## Leave Rules\n\n"
        "Permanent staff receive 24 days annual leave per calendar year. Ek saal me 24 din ki chhutti milti hai."
    )

    chunks = split_document_sections_token_aware(
        md_doc,
        doc_id=11,
        doc_title="Employee & Finance Handbook",
        max_tokens=200,
        overlap_tokens=30,
        embed_model="sentence-transformers/all-MiniLM-L6-v2",
    )
    assert len(chunks) >= 4
    embed_limit = get_embedder_max_tokens("sentence-transformers/all-MiniLM-L6-v2")
    assert embed_limit == 256

    for ch in chunks:
        # Prove zero silent embedder truncation on BOTH content and contextual embedded_content
        assert ch["embed_tokens"] <= embed_limit
        assert count_embedder_tokens(ch["embedded_content"], "sentence-transformers/all-MiniLM-L6-v2") <= embed_limit
        assert ch["embedded_content"].startswith("[Document: Employee & Finance Handbook | Section:")
        assert "[Document:" not in ch["content"]  # Raw Chunk.content stays quote-exact

    # Verify table sub-chunks repeat header + separator row
    tbl_chunks = [c for c in chunks if c["is_table"]]
    assert len(tbl_chunks) >= 2
    for tc in tbl_chunks:
        assert "| Code | Category | Budget Cap | Owner |" in tc["content"]
        assert "| --- | --- | --- | --- |" in tc["content"]

    # Verify distinct section_ids across headings
    sec_travel = {c["section_id"] for c in chunks if "Travel" in (c["heading_path"] or "")}
    sec_leave = {c["section_id"] for c in chunks if "Leave" in (c["heading_path"] or "")}
    assert len(sec_travel) == 1
    assert len(sec_leave) == 1
    assert sec_travel != sec_leave


def test_neighbor_enrichment_blocks_rows_cross_section_and_cross_version(h3_db):
    emb = FakeEmbedder(dim=384)
    src_csv = Source(tenant_id=1, name="roster.csv", source_type="file")
    h3_db.add(src_csv)
    h3_db.flush()
    h3_db.add(SourceVersion(tenant_id=1, source_id=src_csv.id, version_no=1, note="v1", profile={}))

    # Seed adjacent CSV rows
    r1 = Record(tenant_id=1, source_id=src_csv.id, row_index=1, data={"emp_id": "EMP-101", "salary": "145000"}, version_no=1, status="active", metadata_={"sheet_name": "Payroll"})
    r2 = Record(tenant_id=1, source_id=src_csv.id, row_index=2, data={"emp_id": "EMP-102", "salary": "122000"}, version_no=1, status="active", metadata_={"sheet_name": "Payroll"})
    r3 = Record(tenant_id=1, source_id=src_csv.id, row_index=3, data={"emp_id": "EMP-103", "salary": "98000"}, version_no=1, status="active", metadata_={"sheet_name": "Payroll"})
    h3_db.add_all([r1, r2, r3])

    # Seed multi-section prose doc across versions 1 and 2
    src_doc = Source(tenant_id=1, name="policy.md", source_type="file")
    h3_db.add(src_doc)
    h3_db.flush()
    h3_db.add(SourceVersion(tenant_id=1, source_id=src_doc.id, version_no=1, note="v1", profile={}))
    run = IndexRun(
        tenant_id=1, source_id=src_doc.id, source_version=1,
        embed_model="test", embed_dim=384, chunk_size=200, chunk_overlap=30,
        chunker_version=DEFAULT_CHUNKER_VERSION, status="completed", chunk_count=5,
    )
    h3_db.add(run)
    h3_db.flush()

    doc = Document(tenant_id=1, source_id=src_doc.id, modality="text", title="Policy", content="x", word_count=1, version_no=1, status="active")
    h3_db.add(doc)
    h3_db.flush()

    # Row chunk test
    row_prepped = chunk_active_source_content(
        source_id=src_csv.id, source_name="roster.csv", source_type="file", source_version=1,
        documents=[], records=[r1, r2, r3], chunker_version=DEFAULT_CHUNKER_VERSION,
    )
    assert all(c["origin"] == "db_record" for c in row_prepped)
    assert all("Source: roster.csv" in c["content"] and "Sheet: Payroll" in c["content"] for c in row_prepped)

    # Insert row chunks & prose chunks (sec A has idx 0,1; sec B has idx 2; sec A version 2 has idx 0)
    db_row_chunks = []
    for i, rc in enumerate(row_prepped):
        ch = Chunk(
            tenant_id=1, index_run_id=run.id, source_id=src_csv.id, record_id=rc["record_id"],
            chunk_index=i, content=rc["content"], content_hash=rc["content_hash"],
            token_estimate=rc["token_estimate"], embedding=emb.embed_query(rc["content"]),
            source_version=1, origin="db_record", chunker_version=DEFAULT_CHUNKER_VERSION,
            metadata_=rc["metadata"],
        )
        h3_db.add(ch)
        db_row_chunks.append(ch)

    c_a0 = Chunk(
        tenant_id=1, index_run_id=run.id, source_id=src_doc.id, document_id=doc.id, chunk_index=0,
        content="Section A intro explaining annual leave eligibility.", content_hash="a0", token_estimate=10,
        embedding=emb.embed_query("a0"), source_version=1, section_id="sec_A", heading_path="Leave",
        origin="native_text", chunker_version=DEFAULT_CHUNKER_VERSION,
        metadata_={"source_name": "policy.md", "section_id": "sec_A", "source_version": 1},
    )
    c_a1 = Chunk(
        tenant_id=1, index_run_id=run.id, source_id=src_doc.id, document_id=doc.id, chunk_index=1,
        content="Section A detail: employees accrue 2 days per month.", content_hash="a1", token_estimate=10,
        embedding=emb.embed_query("a1"), source_version=1, section_id="sec_A", heading_path="Leave",
        origin="native_text", chunker_version=DEFAULT_CHUNKER_VERSION,
        metadata_={"source_name": "policy.md", "section_id": "sec_A", "source_version": 1},
    )
    c_b2 = Chunk(
        tenant_id=1, index_run_id=run.id, source_id=src_doc.id, document_id=doc.id, chunk_index=2,
        content="Section B unrelated termination severance penalty.", content_hash="b2", token_estimate=10,
        embedding=emb.embed_query("b2"), source_version=1, section_id="sec_B", heading_path="Termination",
        origin="native_text", chunker_version=DEFAULT_CHUNKER_VERSION,
        metadata_={"source_name": "policy.md", "section_id": "sec_B", "source_version": 1},
    )
    c_a_v2 = Chunk(
        tenant_id=1, index_run_id=run.id, source_id=src_doc.id, document_id=doc.id, chunk_index=3,
        content="Section A version 2 superseded update.", content_hash="av2", token_estimate=10,
        embedding=emb.embed_query("av2"), source_version=2, section_id="sec_A", heading_path="Leave",
        origin="native_text", chunker_version=DEFAULT_CHUNKER_VERSION,
        metadata_={"source_name": "policy.md", "section_id": "sec_A", "source_version": 2},
    )
    h3_db.add_all([c_a0, c_a1, c_b2, c_a_v2])
    h3_db.commit()

    # 1. Row chunk EMP-102 MUST NOT expand EMP-101 or EMP-103 neighbors
    row_cand = [{
        "chunk_id": db_row_chunks[1].id, "source_id": src_csv.id, "record_id": r2.id,
        "rank": 1, "score": 0.95, "content": db_row_chunks[1].content, "origin": "db_record",
        "metadata": db_row_chunks[1].metadata_,
    }]
    assembled_rows, _ = assemble_context_chunks(h3_db, row_cand, ctx_cfg=ContextConfig(neighbor_mode="section_aware"))
    assert assembled_rows[0].get("enrichment_chunk_ids") is None
    assert "EMP-101" not in (assembled_rows[0].get("prev_context") or "")
    assert "EMP-103" not in (assembled_rows[0].get("next_context") or "")

    # 2. Prose chunk c_a1 expands c_a0 (same section_id & version=1), NEVER crosses to c_b2 (sec_B) or c_a_v2 (version=2)
    prose_cand = [{
        "chunk_id": c_a1.id, "source_id": src_doc.id, "document_id": doc.id,
        "rank": 1, "score": 0.92, "content": c_a1.content, "section_id": "sec_A", "source_version": 1,
        "origin": "native_text", "metadata": c_a1.metadata_,
    }]
    assembled_prose, _ = assemble_context_chunks(h3_db, prose_cand, ctx_cfg=ContextConfig(neighbor_mode="section_aware"))
    enr_ids = assembled_prose[0].get("enrichment_chunk_ids") or []
    assert c_a0.id in enr_ids
    assert c_b2.id not in enr_ids
    assert c_a_v2.id not in enr_ids
    assert "annual leave eligibility" in (assembled_prose[0].get("prev_context") or "")
    assert "severance" not in (assembled_prose[0].get("next_context") or "")

    # 3. Verify prompt places neighbors in <context_only citable="false"> OUTSIDE <chunk id="...">
    prompt = build_rag_prompt("How does annual leave accrue?", assembled_prose)
    assert f'<context_only for_chunk="{c_a1.id}" citable="false">' in prompt
    assert f'<chunk id="{c_a1.id}"' in prompt
    # Extract body strictly inside <chunk id="...">...</chunk> and confirm prev_context is NOT inside <chunk>
    inner_chunk = prompt.split(f'<chunk id="{c_a1.id}"')[1].split("</chunk>")[0]
    assert "Section A intro explaining" not in inner_chunk
    assert "Section A detail" in inner_chunk


def test_provenance_tagging_low_trust_weighting_and_prompt_warnings():
    doc_vlm = SimpleNamespace(id=1, status="active", version_no=1, content="Diagram shows 3 gateways.", title="Arch Diagram", url=None, page_number=2, modality="vlm_caption", extraction_confidence=88.0, published_at=None, metadata_={})
    doc_ocr_low = SimpleNamespace(id=2, status="active", version_no=1, content="Blurry tax code 194C", title="Scan", url=None, page_number=1, modality="ocr_low_confidence", extraction_confidence=42.0, published_at=None, metadata_={})
    doc_web = SimpleNamespace(id=3, status="active", version_no=1, content="Vendor SLA update", title="Notice", url="https://ex.com", page_number=1, modality="web", extraction_confidence=None, published_at=None, metadata_={})

    assert derive_chunk_provenance(doc=doc_vlm) == {"origin": "vlm_caption", "origin_confidence": 0.88, "low_trust": True}
    assert derive_chunk_provenance(doc=doc_ocr_low) == {"origin": "ocr", "origin_confidence": 0.42, "low_trust": True}
    assert derive_chunk_provenance(doc=doc_web, source_type="web") == {"origin": "web_crawl", "origin_confidence": None, "low_trust": False}

    # Gate down-weights VLM-caption-only evidence to weak_evidence & ignores context_only chunks
    cands = [
        {
            "chunk_id": 10,
            "content": "Diagram shows 3 gateways in architecture overview.",
            "score": 0.82,
            "origin": "vlm_caption",
            "origin_confidence": 0.88,
            "signals": {"rerank_score": 0.82, "dense_score": 0.61, "lexical_score": 3.0},
            "metadata": {"source_name": "arch.png", "origin": "vlm_caption", "origin_confidence": 0.88, "low_trust": True},
        },
        {
            "chunk_id": 99,
            "context_only": True,
            "content": "architecture overview high score neighbor",
            "score": 0.99,
            "signals": {"rerank_score": 0.99, "dense_score": 0.95, "lexical_score": 9.0},
            "metadata": {},
        },
    ]
    gate_res = evaluate_calibrated_gate(
        "hybrid_rerank",
        cands,
        question="How many gateways are in the architecture diagram?",
        context_config=ContextConfig(provenance_gate_weighting=True, low_trust_weight=0.85),
    )
    assert gate_res["values"]["low_trust_weighted"] is True
    assert gate_res["values"]["raw_top_rerank"] == pytest.approx(0.82)
    assert gate_res["values"]["top_rerank"] == pytest.approx(round(0.82 * 0.85, 4))
    assert gate_res["decision"] == "weak_evidence"

    # Prompt flags VLM caption explicitly as machine-generated description
    prompt = build_rag_prompt("How many gateways?", [cands[0]])
    assert 'origin="vlm_caption"' in prompt
    assert 'trust="low"' in prompt
    assert "MACHINE-GENERATED VISUAL/OCR EXTRACTION" in prompt


def test_lost_in_middle_reorder_and_budget_truncation(h3_db):
    cands = [
        {"chunk_id": 101, "rank": 1, "content": "Best rank 1 primary chunk. " * 25, "metadata": {"source_name": "a.md"}, "prev_context": "Prev neighbor 1 " * 20},
        {"chunk_id": 102, "rank": 2, "content": "Second best rank 2 chunk. " * 25, "metadata": {"source_name": "a.md"}, "prev_context": "Prev neighbor 2 " * 20},
        {"chunk_id": 103, "rank": 3, "content": "Third rank 3 chunk. " * 25, "metadata": {"source_name": "a.md"}},
        {"chunk_id": 104, "rank": 4, "content": "Fourth rank 4 chunk. " * 25, "metadata": {"source_name": "a.md"}},
        {"chunk_id": 105, "rank": 5, "content": "Weakest rank 5 chunk. " * 25, "metadata": {"source_name": "a.md"}, "next_context": "Next neighbor 5 " * 20},
    ]
    ordered = reorder_lost_in_middle(cands)
    assert [c["chunk_id"] for c in ordered] == [101, 103, 105, 104, 102]

    # Budget cap drops neighbors first, then weaker middle chunks, reporting truncation cleanly
    assembled, stats = assemble_context_chunks(
        None,
        cands,
        ctx_cfg=ContextConfig(lost_in_middle_reorder=True, context_token_budget=420),
    )
    assert stats["reordered"] is True
    assert stats["truncated"] is True
    assert stats["dropped_neighbors"] >= 1
    assert stats["total_tokens"] <= 420
    assert len(assembled) >= 1
    assert assembled[0]["chunk_id"] == 101  # rank 1 preserved first


def test_rechunking_creates_new_immutable_source_version(h3_db):
    emb = FakeEmbedder(dim=384)
    src = Source(tenant_id=1, name="handbook_v.md", source_type="file")
    h3_db.add(src)
    h3_db.flush()
    h3_db.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1, note="initial", profile={}))
    h3_db.add(Document(
        tenant_id=1, source_id=src.id, modality="text", title="Handbook", page_number=1,
        content="# Overview\n\nPermanent employees receive 24 days annual leave.\n\n# Sick Leave\n\nMedical note required after 3 days.",
        word_count=18, version_no=1, status="active",
    ))
    h3_db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        run1 = perform_indexing(db=h3_db, source_id=src.id, chunk_size=800, chunk_overlap=120, chunker_version=LEGACY_CHUNKER_VERSION)
        run2 = perform_indexing(db=h3_db, source_id=src.id, chunk_size=200, chunk_overlap=30, chunker_version=DEFAULT_CHUNKER_VERSION)

    assert run1.source_version == 1
    assert run2.source_version == 2
    svs = h3_db.query(SourceVersion).filter(SourceVersion.source_id == src.id).order_by(SourceVersion.version_no).all()
    assert [sv.version_no for sv in svs] == [1, 2]
    assert svs[1].parent_version == 1
    assert "rechunk" in (svs[1].note or "")

    # Original v1 chunks remain intact and untouched
    v1_chunks = h3_db.query(Chunk).filter(Chunk.index_run_id == run1.id).all()
    v2_chunks = h3_db.query(Chunk).filter(Chunk.index_run_id == run2.id).all()
    assert len(v1_chunks) >= 1 and all(c.chunker_version == LEGACY_CHUNKER_VERSION for c in v1_chunks)
    assert len(v2_chunks) >= 2 and all(c.chunker_version == DEFAULT_CHUNKER_VERSION and c.source_version == 2 for c in v2_chunks)


def test_e2e_context_assembly_stats_logged_in_query_trace(h3_db):
    emb = FakeEmbedder(dim=384)
    src = Source(tenant_id=1, name="policy_e2e.md", source_type="file")
    h3_db.add(src)
    h3_db.flush()
    h3_db.add(SourceVersion(tenant_id=1, source_id=src.id, version_no=1, note="v1", profile={}))
    h3_db.add(Document(
        tenant_id=1, source_id=src.id, modality="text", title="Policy E2E", page_number=1,
        content="# Annual Leave\n\nFull-time employees receive 24 days annual leave.\n\nCarryover up to 5 unused days.",
        word_count=15, version_no=1, status="active",
    ))
    h3_db.commit()

    with patch("routers.indexing.get_embedder", return_value=emb):
        run = perform_indexing(db=h3_db, source_id=src.id)

    c0 = h3_db.query(Chunk).filter(Chunk.index_run_id == run.id).first()
    fake_rr = FakeReranker(score_fn=lambda q, ch: 0.90)
    llm = FakeLLMClient(response=f"Full-time employees receive 24 days annual leave [{c0.id}].")

    with patch("retrieval.rerank.get_reranker", return_value=fake_rr):
        res = execute_query(
            db=h3_db,
            question="How many days of annual leave do full-time employees receive?",
            source_ids=[src.id],
            strategy="auto",
            embedder=emb,
            llm_client=llm,
            reranker=fake_rr,
            min_score=0.0,
        )

    assert res["status"] == "answered"
    assert "context_assembly" in res["config"]
    tr = h3_db.query(QueryTrace).filter(QueryTrace.trace_id == res["trace_id"]).first()
    assert tr is not None
    assert isinstance(tr.gate_inputs, dict)
    assert "context_assembly" in tr.gate_inputs
    assert tr.gate_inputs["context_assembly"]["budget_tokens"] >= 200
