"""
generation/nli.py — Phase V5 Independent NLI & Judge Entailment Layer.

Provides a lightweight local CrossEncoder NLI verifier (`cross-encoder/nli-deberta-v3-small`,
zero API cost, completely independent of the generator LLM) plus a fixed-rubric
temperature=0 LLM judge fallback (`JudgeNLIWrapper`) and a deterministic `FakeNLIModel`.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

import config

logger = logging.getLogger(__name__)

_NLI_CACHE_LOCK = threading.Lock()
_NLI_INSTANCES: Dict[str, "LocalCrossEncoderNLI"] = {}


def _softmax(logits: np.ndarray) -> np.ndarray:
    x = np.asarray(logits, dtype=np.float64)
    if x.ndim == 1:
        x = x - np.max(x)
        e = np.exp(x)
        return e / np.sum(e)
    x = x - np.max(x, axis=-1, keepdims=True)
    e = np.exp(x)
    return e / np.sum(e, axis=-1, keepdims=True)


class BaseNLIModel(ABC):
    """Abstract 3-class NLI model interface (`entailment`, `neutral`, `contradiction`)."""

    model_name: str = "unknown"
    is_mock: bool = False

    @abstractmethod
    def predict(self, premise: str, hypothesis: str) -> Dict[str, Any]:
        pass

    def predict_batch(self, pairs: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        return [self.predict(p, h) for p, h in pairs]


class LocalCrossEncoderNLI(BaseNLIModel):
    """
    CPU local NLI CrossEncoder (default: `cross-encoder/nli-deberta-v3-small`).
    Lazy loads weights once per model_name; tracks latency per call, $0 API cost.
    """

    def __init__(self, model_name: Optional[str] = None):
        self.model_name = model_name or getattr(
            config, "VERIFIER_NLI_MODEL", "cross-encoder/nli-deberta-v3-small"
        )
        self._model = None
        self._label_map: Optional[Dict[int, str]] = None
        self._lock = threading.Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder
                    logger.info("Loading local NLI CrossEncoder on CPU: %s", self.model_name)
                    m = CrossEncoder(self.model_name, device="cpu")
                    raw_id2label = getattr(getattr(m, "model", None), "config", None)
                    id2label = getattr(raw_id2label, "id2label", None) or {
                        0: "contradiction",
                        1: "entailment",
                        2: "neutral",
                    }
                    self._label_map = {
                        int(k): str(v).strip().lower() for k, v in id2label.items()
                    }
                    self._model = m
        return self._model

    def _probs_to_dict(self, row_probs: np.ndarray, latency_ms: float) -> Dict[str, Any]:
        lmap = self._label_map or {0: "contradiction", 1: "entailment", 2: "neutral"}
        probs = {"entailment": 0.0, "neutral": 0.0, "contradiction": 0.0}
        for idx, val in enumerate(row_probs):
            lbl = lmap.get(idx, "neutral")
            if "contradict" in lbl:
                probs["contradiction"] = round(float(val), 4)
            elif "entail" in lbl:
                probs["entailment"] = round(float(val), 4)
            else:
                probs["neutral"] = round(float(val), 4)
        best_label = max(probs.items(), key=lambda kv: kv[1])[0]
        return {
            "label": best_label,
            "probs": probs,
            "model": self.model_name,
            "latency_ms": round(latency_ms, 2),
            "cost_usd": 0.0,
        }

    def predict(self, premise: str, hypothesis: str) -> Dict[str, Any]:
        res = self.predict_batch([(premise, hypothesis)])
        return res[0]

    def predict_batch(self, pairs: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        if not pairs:
            return []
        t0 = time.perf_counter()
        model = self._get_model()
        clipped = [(str(p or "")[:1800], str(h or "")[:600]) for p, h in pairs]
        raw_logits = model.predict(clipped, batch_size=16, apply_softmax=False)
        arr = np.asarray(raw_logits, dtype=np.float64)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        probs_mat = _softmax(arr)
        total_ms = (time.perf_counter() - t0) * 1000.0
        per_ms = total_ms / max(1, len(pairs))
        return [self._probs_to_dict(probs_mat[i], per_ms) for i in range(len(pairs))]


class JudgeNLIWrapper(BaseNLIModel):
    """
    Independent LLM judge fallback using a fixed 3-class NLI rubric at temperature=0.0.
    Must use a different client/model instance than the generating call.
    """

    def __init__(self, llm_client: Any, model_name: Optional[str] = None):
        self.llm_client = llm_client
        self.model_name = model_name or getattr(llm_client, "model_name", "judge_llm")
        self.call_count = 0

    def predict(self, premise: str, hypothesis: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        prompt = (
            "You are an independent NLI factuality judge (temperature=0).\n"
            "Classify whether HYPOTHESIS is strictly entailed ONLY by PREMISE:\n"
            "- entailment: every fact, entity, scope, qualifier, quantity, and polarity in HYPOTHESIS follows from PREMISE.\n"
            "- contradiction: HYPOTHESIS directly conflicts with PREMISE (wrong entity, value, unit, polarity, or quantifier like all/only).\n"
            "- neutral: HYPOTHESIS adds unstated qualifiers, scope, or facts not established by PREMISE.\n"
            'Respond ONLY with JSON: {"label": "entailment|neutral|contradiction", "reason": "short phrase"}\n\n'
            f"PREMISE:\n{premise[:2000]}\n\nHYPOTHESIS:\n{hypothesis[:600]}\n"
        )
        orig_temp = getattr(self.llm_client, "temperature", None)
        if orig_temp is not None:
            try:
                self.llm_client.temperature = 0.0
            except Exception:
                pass
        try:
            self.call_count += 1
            raw = self.llm_client.generate(prompt) if hasattr(self.llm_client, "generate") else str(self.llm_client(prompt))
            m = re.search(r"\{.*\}", str(raw or ""), re.DOTALL)
            obj = json.loads(m.group(0)) if m else {}
            lbl = str(obj.get("label") or "neutral").strip().lower()
            if lbl not in ("entailment", "neutral", "contradiction"):
                lbl = "neutral"
            probs = {
                "entailment": 1.0 if lbl == "entailment" else 0.0,
                "neutral": 1.0 if lbl == "neutral" else 0.0,
                "contradiction": 1.0 if lbl == "contradiction" else 0.0,
            }
            return {
                "label": lbl,
                "probs": probs,
                "reason": str(obj.get("reason") or lbl),
                "model": self.model_name,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "cost_usd": None,
            }
        finally:
            if orig_temp is not None:
                try:
                    self.llm_client.temperature = orig_temp
                except Exception:
                    pass


class FakeNLIModel(BaseNLIModel):
    """Deterministic test double for NLI verifier unit tests."""

    is_mock: bool = True

    def __init__(self, predict_fn: Optional[Callable[[str, str], Dict[str, Any]]] = None, model_name: str = "fake-nli"):
        self.predict_fn = predict_fn
        self.model_name = model_name
        self.call_count = 0

    def predict(self, premise: str, hypothesis: str) -> Dict[str, Any]:
        self.call_count += 1
        if self.predict_fn is not None:
            res = dict(self.predict_fn(premise, hypothesis))
            res.setdefault("model", self.model_name)
            res.setdefault("latency_ms", 0.5)
            res.setdefault("cost_usd", 0.0)
            return res
        return {
            "label": "entailment",
            "probs": {"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05},
            "model": self.model_name,
            "latency_ms": 0.5,
            "cost_usd": 0.0,
        }


def get_nli_model(model_name: Optional[str] = None) -> Optional[LocalCrossEncoderNLI]:
    """Return cached local CrossEncoder NLI singleton if locally enabled, else None."""
    if not getattr(config, "VERIFIER_ENABLE_LOCAL_NLI", False):
        return None
    name = model_name or getattr(config, "VERIFIER_NLI_MODEL", "cross-encoder/nli-deberta-v3-small")
    with _NLI_CACHE_LOCK:
        inst = _NLI_INSTANCES.get(name)
        if inst is None:
            inst = LocalCrossEncoderNLI(model_name=name)
            _NLI_INSTANCES[name] = inst
        return inst
