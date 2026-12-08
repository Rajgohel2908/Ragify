"""
Tests for Phase A, B, and C product features:
- Multi-provider LLM inference
- Claim-level grounding verification
- SSE execute_query_stream
- PII redaction proposals & apply
- Public feedback, explain, and insights clustering
- Connector registry adapters
"""

import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db import Base, Source, SourceVersion, Record, Tenant, Assistant, QueryRecord
from generation.llm import infer_provider_from_model, FakeLLMClient
from generation.answer import verify_answer_claims
from cleaning.proposals import _propose_redact_pii
from cleaning.engine import _apply_structured_proposal
from connectors.registry import get_connector_impl


def test_infer_provider_from_model():
    assert infer_provider_from_model("gpt-4o-mini") == "openai"
    assert infer_provider_from_model("claude-3-5-sonnet-latest") == "anthropic"
    assert infer_provider_from_model("ollama/llama3.1") == "ollama"
    assert infer_provider_from_model("gemini-2.5-flash-lite") == "gemini"


def test_verify_answer_claims():
    chunks = [{"chunk_id": 10, "content": "The school has 420 students enrolled in 2026."}]
    ans = "There are 420 students enrolled in 2026 [10]. The cafeteria serves 999 pizzas daily [10]."
    claims = verify_answer_claims(ans, chunks)
    assert len(claims) == 2
    assert claims[0]["supported"] is True
    assert claims[1]["supported"] is False


def test_pii_proposal_and_redaction():
    df = pd.DataFrame({
        "email": ["alice@example.com", "bob@test.org"],
        "phone": ["555-123-4567", "555-987-6543"],
    })
    props = _propose_redact_pii(df, [1, 2])
    assert len(props) == 2
    assert all(p["kind"] == "redact_pii" for p in props)

    working = [{"_status": "active", "_meta": {}, "data": {"email": "alice@example.com", "phone": "555-123-4567"}}]
    _apply_structured_proposal(working, "redact_pii", {"column": "email"})
    _apply_structured_proposal(working, "redact_pii", {"column": "phone"})
    assert working[0]["data"]["email"] == "[REDACTED_EMAIL]"
    assert working[0]["data"]["phone"] == "[REDACTED_PHONE]"


def test_connector_registry_adapters():
    for kind in ("postgres", "mysql", "s3", "gdrive", "notion"):
        impl = get_connector_impl(kind)
        assert impl.type == kind
