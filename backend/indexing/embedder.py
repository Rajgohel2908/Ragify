"""
indexing/embedder.py — Embedder interface and SentenceTransformer implementation.

Provides a lazy-loaded singleton for CPU sentence embeddings with L2 normalization,
batching in chunks of 32, and an abstract interface for swappability and testing.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
import hashlib
import os
import numpy as np

import config


class Embedder(ABC):
    """Abstract Embedder interface for generating vector representations."""

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of text documents."""
        pass

    @abstractmethod
    def embed_query(self, text: str) -> List[float]:
        """Embed a single search query."""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Embedding vector dimension."""
        pass


class SentenceTransformerEmbedder(Embedder):
    """
    SentenceTransformer implementation using CPU by default.
    Normalizes embeddings to unit length (for cosine similarity) and batches by 32.
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        device: str = "cpu",
        query_prefix: Optional[str] = None,
        passage_prefix: Optional[str] = None,
        max_tokens: Optional[int] = None,
        strict_dim_check: bool = True,
    ):
        import threading
        from retrieval.infra import infer_embedder_spec
        self.model_name = model_name or config.EMBED_MODEL
        spec = infer_embedder_spec(self.model_name)
        self.device = device
        self.query_prefix = spec["query_prefix"] if query_prefix is None else query_prefix
        self.passage_prefix = spec["passage_prefix"] if passage_prefix is None else passage_prefix
        self.max_tokens = int(max_tokens or spec["max_tokens"])
        self.strict_dim_check = strict_dim_check
        self._model = None
        self._dim = int(spec["dim"])
        self._load_lock = threading.Lock()

    def _ensure_loaded(self):
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer
                    self._model = SentenceTransformer(self.model_name, device=self.device)
                    if hasattr(self._model, "max_seq_length") and self.max_tokens:
                        try:
                            self._model.max_seq_length = self.max_tokens
                        except Exception:
                            pass
                    if hasattr(self._model, "get_embedding_dimension"):
                        self._dim = self._model.get_embedding_dimension()
                    else:
                        self._dim = self._model.get_sentence_embedding_dimension()
                    # Fail fast only when writing to fixed-width legacy chunks.embedding column
                    if self.strict_dim_check and self.model_name == config.EMBED_MODEL:
                        config.validate_embed_dim(self._dim)

    def release_loaded_model(self) -> bool:
        """Release the loaded SentenceTransformer model from memory; returns True if unloaded."""
        with self._load_lock:
            if self._model is not None:
                self._model = None
                return True
            return False

    @property
    def dimension(self) -> int:
        if self._dim is None:
            self._ensure_loaded()
        return self._dim

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        self._ensure_loaded()
        prefixed = [f"{self.passage_prefix}{t}" for t in texts] if self.passage_prefix else texts
        embeddings = self._model.encode(
            prefixed,
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return embeddings.tolist()

    def embed_query(self, text: str) -> List[float]:
        self._ensure_loaded()
        prefixed = f"{self.query_prefix}{text}" if self.query_prefix else text
        emb = self._model.encode(
            [prefixed],
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )[0]
        return emb.tolist()


class FakeEmbedder(Embedder):
    """
    Deterministic test embedder for unit tests (requires no downloads or GPU/CPU model weights).
    Generates deterministic normalized vectors of the requested dimension based on text hash.
    """

    def __init__(
        self,
        dim: int = 384,
        model_name: str = "fake-embedder",
        query_prefix: str = "",
        passage_prefix: str = "",
    ):
        self._dim = dim
        self.model_name = model_name
        self.query_prefix = query_prefix
        self.passage_prefix = passage_prefix

    @property
    def dimension(self) -> int:
        return self._dim

    def _hash_to_vec(self, text: str) -> List[float]:
        # Generate reproducible pseudo-random vector from MD5 hash of text
        h = hashlib.md5(text.encode("utf-8"), usedforsecurity=False).digest()
        # Seed a local random generator with hash bytes
        seed = int.from_bytes(h[:4], "little")
        rng = np.random.RandomState(seed)
        vec = rng.randn(self._dim).astype(np.float32)
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        prefixed = [f"{self.passage_prefix}{t}" for t in texts] if self.passage_prefix else texts
        return [self._hash_to_vec(t) for t in prefixed]

    def embed_query(self, text: str) -> List[float]:
        prefixed = f"{self.query_prefix}{text}" if self.query_prefix else text
        return self._hash_to_vec(prefixed)


class FastEmbedder(Embedder):
    """
    Lightweight ONNX Runtime embedder using fastembed (no PyTorch, zero API quota).
    Runs sentence-transformers/all-MiniLM-L6-v2 (384-dim) in ~120-180MB RAM,
    making it safe for Render's 512MB free tier.
    """

    def __init__(
        self,
        model_name: Optional[str] = None,
        query_prefix: Optional[str] = None,
        passage_prefix: Optional[str] = None,
        strict_dim_check: bool = True,
    ):
        import threading
        from retrieval.infra import infer_embedder_spec
        self.model_name = model_name or config.EMBED_MODEL
        spec = infer_embedder_spec(self.model_name)
        self.query_prefix = spec["query_prefix"] if query_prefix is None else query_prefix
        self.passage_prefix = spec["passage_prefix"] if passage_prefix is None else passage_prefix
        self.strict_dim_check = strict_dim_check
        self._model = None
        self._dim = int(spec["dim"])
        self._load_lock = threading.Lock()

    def _ensure_loaded(self):
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    from fastembed import TextEmbedding
                    threads = int(os.getenv("FASTEMBED_THREADS", "1"))
                    self._model = TextEmbedding(model_name=self.model_name, threads=threads)
                    sample = next(iter(self._model.embed(["dimension check"])))
                    self._dim = len(sample)
                    if self.strict_dim_check and self.model_name == config.EMBED_MODEL:
                        config.validate_embed_dim(self._dim)

    def release_loaded_model(self) -> bool:
        """Release the ONNX TextEmbedding model from memory; returns True if unloaded."""
        with self._load_lock:
            if self._model is not None:
                self._model = None
                return True
            return False

    @property
    def dimension(self) -> int:
        return self._dim

    def _normalize(self, vec) -> List[float]:
        arr = np.asarray(vec, dtype=np.float32)
        norm = np.linalg.norm(arr)
        if norm > 0:
            arr = arr / norm
        return arr.tolist()

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        self._ensure_loaded()
        prefixed = [f"{self.passage_prefix}{t}" for t in texts] if self.passage_prefix else texts
        return [self._normalize(v) for v in self._model.embed(prefixed, batch_size=8)]

    def embed_query(self, text: str) -> List[float]:
        self._ensure_loaded()
        prefixed = f"{self.query_prefix}{text}" if self.query_prefix else text
        vec = next(iter(self._model.embed([prefixed])))
        return self._normalize(vec)


# Lazy singleton + per-model registry
import threading as _threading
_embedder_instance: Optional[Embedder] = None
_embedder_registry: dict = {}
_embedder_lock = _threading.Lock()


def _create_embedder_instance(
    model_name: Optional[str] = None,
    query_prefix: Optional[str] = None,
    passage_prefix: Optional[str] = None,
    max_tokens: Optional[int] = None,
    strict_dim_check: bool = True,
) -> Embedder:
    if config.EMBED_PROVIDER == "fastembed":
        try:
            import fastembed  # noqa: F401
            return FastEmbedder(
                model_name=model_name,
                query_prefix=query_prefix,
                passage_prefix=passage_prefix,
                strict_dim_check=strict_dim_check,
            )
        except ImportError:
            pass
    try:
        import sentence_transformers  # noqa: F401
        return SentenceTransformerEmbedder(
            model_name=model_name,
            query_prefix=query_prefix,
            passage_prefix=passage_prefix,
            max_tokens=max_tokens,
            strict_dim_check=strict_dim_check,
        )
    except ImportError:
        return FastEmbedder(
            model_name=model_name,
            query_prefix=query_prefix,
            passage_prefix=passage_prefix,
            strict_dim_check=strict_dim_check,
        )


def get_embedder(
    model_name: Optional[str] = None,
    query_prefix: Optional[str] = None,
    passage_prefix: Optional[str] = None,
    max_tokens: Optional[int] = None,
    strict_dim_check: bool = True,
) -> Embedder:
    """Return the global Embedder singleton or a cached model-specific embedder."""
    global _embedder_instance
    target_model = model_name or config.EMBED_MODEL
    if (
        model_name is None or target_model == config.EMBED_MODEL
    ) and query_prefix is None and passage_prefix is None and max_tokens is None:
        if _embedder_instance is None:
            with _embedder_lock:
                if _embedder_instance is None:
                    _embedder_instance = _create_embedder_instance(model_name=config.EMBED_MODEL)
        return _embedder_instance

    # If tests installed a FakeEmbedder globally and asked for default model with overrides, respect FakeEmbedder
    if isinstance(_embedder_instance, FakeEmbedder) and target_model == config.EMBED_MODEL:
        return _embedder_instance

    key = (target_model, query_prefix, passage_prefix, max_tokens)
    with _embedder_lock:
        if key not in _embedder_registry:
            _embedder_registry[key] = _create_embedder_instance(
                model_name=target_model,
                query_prefix=query_prefix,
                passage_prefix=passage_prefix,
                max_tokens=max_tokens,
                strict_dim_check=strict_dim_check,
            )
        return _embedder_registry[key]


def set_embedder(embedder: Embedder) -> None:
    """Override the global embedder (used in tests to inject FakeEmbedder)."""
    global _embedder_instance
    _embedder_instance = embedder


def release_embedder_model() -> bool:
    """Release any loaded heavyweight model on the global embedder singleton."""
    released = False
    inst = _embedder_instance
    if inst is not None and hasattr(inst, "release_loaded_model"):
        released = bool(inst.release_loaded_model()) or released
    with _embedder_lock:
        for e in _embedder_registry.values():
            if hasattr(e, "release_loaded_model"):
                released = bool(e.release_loaded_model()) or released
    return released
