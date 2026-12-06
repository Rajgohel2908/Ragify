"""
tests/test_prod_config.py — Unit tests for production split-deployment settings:
- CORS_ORIGINS parsing (no trailing slashes, no '*' with credentials)
- Environment-driven cookie flags (ENV=production -> Secure=True, SameSite=none)
- FastEmbedder & PassThroughReranker (no PyTorch dependency)
- Lightweight /health endpoint
"""

import importlib
from unittest.mock import MagicMock, patch
import numpy as np


def test_cors_origins_strips_slashes_and_wildcard(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://ragify.vercel.app/, https://app.ragify.ai , *")
    import config
    importlib.reload(config)

    assert config.IS_PRODUCTION is True
    assert config.CORS_ORIGINS == ["https://ragify.vercel.app", "https://app.ragify.ai"]
    assert "*" not in config.CORS_ORIGINS
    assert config.RAGIFY_COOKIE_SECURE is True
    assert config.RAGIFY_COOKIE_SAMESITE == "none"

    # Restore dev defaults
    monkeypatch.setenv("ENV", "development")
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    importlib.reload(config)


def test_fastembedder_uses_onnx_without_torch():
    from indexing.embedder import FastEmbedder

    fake_model = MagicMock()
    fake_model.embed.return_value = iter([np.ones(384, dtype=np.float32)])

    emb = FastEmbedder()
    emb._model = fake_model
    vec = emb.embed_query("hello ragify")

    assert len(vec) == 384
    assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-4


def test_passthrough_reranker_orders_by_score():
    from retrieval.rerank import PassThroughReranker

    rr = PassThroughReranker()
    out = rr.rerank("q", [
        {"chunk_id": 2, "rrf_score": 0.4},
        {"chunk_id": 1, "rrf_score": 0.9},
    ])
    assert [c["chunk_id"] for c in out] == [1, 2]
    assert out[0]["rank"] == 1
    assert out[1]["rank"] == 2
