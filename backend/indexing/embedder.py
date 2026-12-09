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

    def __init__(self, model_name: Optional[str] = None, device: str = "cpu"):
        self.model_name = model_name or config.EMBED_MODEL
        self.device = device
        self._model = None
        self._dim = None

    def _ensure_loaded(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device=self.device)
            if hasattr(self._model, "get_embedding_dimension"):
                self._dim = self._model.get_embedding_dimension()
            else:
                self._dim = self._model.get_sentence_embedding_dimension()
            # Fail fast if dimension does not match database column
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
        self._ensure_loaded()
        return self._dim

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        self._ensure_loaded()
        embeddings = self._model.encode(
            texts,
            batch_size=32,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return embeddings.tolist()

    def embed_query(self, text: str) -> List[float]:
        self._ensure_loaded()
        emb = self._model.encode(
            [text],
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

    def __init__(self, dim: int = 384):
        self._dim = dim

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
        return [self._hash_to_vec(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._hash_to_vec(text)


class FastEmbedder(Embedder):
    """
    Lightweight ONNX Runtime embedder using fastembed (no PyTorch, zero API quota).
    Runs sentence-transformers/all-MiniLM-L6-v2 (384-dim) in ~120-180MB RAM,
    making it safe for Render's 512MB free tier.
    """

    def __init__(self, model_name: Optional[str] = None):
        import threading
        self.model_name = model_name or config.EMBED_MODEL
        self._model = None
        self._dim = config.EMBED_DIM_COLUMN
        self._load_lock = threading.Lock()

    def _ensure_loaded(self):
        if self._model is None:
            with self._load_lock:
                if self._model is None:
                    from fastembed import TextEmbedding
                    threads = int(os.getenv("FASTEMBED_THREADS", "1"))
                    self._model = TextEmbedding(model_name=self.model_name, threads=threads)
                    sample = next(iter(self._model.embed(["dimension check"])))
                    config.validate_embed_dim(len(sample))

    def release_loaded_model(self) -> bool:
        """Release the ONNX TextEmbedding model from memory; returns True if unloaded."""
        with self._load_lock:
            if self._model is not None:
                self._model = None
                return True
            return False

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
        return [self._normalize(v) for v in self._model.embed(texts, batch_size=8)]

    def embed_query(self, text: str) -> List[float]:
        self._ensure_loaded()
        vec = next(iter(self._model.embed([text])))
        return self._normalize(vec)


# Lazy singleton instance
import threading as _threading
_embedder_instance: Optional[Embedder] = None
_embedder_lock = _threading.Lock()


def get_embedder(model_name: Optional[str] = None) -> Embedder:
    """Return the global Embedder singleton (ONNX fastembed or local SentenceTransformer)."""
    global _embedder_instance
    if _embedder_instance is None:
        with _embedder_lock:
            if _embedder_instance is None:
                if config.EMBED_PROVIDER == "fastembed":
                    try:
                        import fastembed  # noqa: F401
                        _embedder_instance = FastEmbedder(model_name=model_name)
                    except ImportError:
                        _embedder_instance = SentenceTransformerEmbedder(model_name=model_name)
                else:
                    try:
                        import sentence_transformers  # noqa: F401
                        _embedder_instance = SentenceTransformerEmbedder(model_name=model_name)
                    except ImportError:
                        _embedder_instance = FastEmbedder(model_name=model_name)
    return _embedder_instance


def set_embedder(embedder: Embedder) -> None:
    """Override the global embedder (used in tests to inject FakeEmbedder)."""
    global _embedder_instance
    _embedder_instance = embedder


def release_embedder_model() -> bool:
    """Release any loaded heavyweight model on the global embedder singleton."""
    inst = _embedder_instance
    if inst is not None and hasattr(inst, "release_loaded_model"):
        return bool(inst.release_loaded_model())
    return False
