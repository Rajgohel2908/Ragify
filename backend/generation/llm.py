"""
generation/llm.py — LLM client interface and Google Gen AI implementation.

Uses the current google-genai SDK (not the deprecated google-generativeai).
Config-driven (no hardcoded model names in code), with exponential backoff retries.
Production client contains NO demo-specific or keyword-based canned answers.
"""

import json
import os
import random
import re
import threading
import time
import logging
from abc import ABC, abstractmethod
from typing import Optional, List, Iterator, Dict, Any
import httpx
import config

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """Raised when the LLM service fails permanently after retries."""
    pass


class CircuitOpenError(LLMError):
    """Raised when the LLM circuit breaker is open due to recent transient/quota failures."""
    pass


class LLMCircuitBreaker:
    """Thread-safe circuit breaker guarding against cascading LLM provider failures."""

    def __init__(
        self,
        failure_threshold: Optional[int] = None,
        cooldown_seconds: Optional[float] = None,
        name: str = "gemini",
    ):
        self.name = name
        self.failure_threshold = max(
            1,
            int(failure_threshold if failure_threshold is not None else getattr(config, "LLM_CIRCUIT_FAILURE_THRESHOLD", 3)),
        )
        self.cooldown_seconds = max(
            0.01,
            float(cooldown_seconds if cooldown_seconds is not None else getattr(config, "LLM_CIRCUIT_COOLDOWN_SECONDS", 60.0)),
        )
        self._lock = threading.Lock()
        self._consecutive_failures = 0
        self._opened_at: Optional[float] = None
        self._last_error: Optional[str] = None

    @property
    def is_open(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return False
            if (time.monotonic() - self._opened_at) >= self.cooldown_seconds:
                return False
            return True

    def before_call(self) -> None:
        with self._lock:
            if self._opened_at is None:
                return
            elapsed = time.monotonic() - self._opened_at
            if elapsed < self.cooldown_seconds:
                remaining = max(0.0, self.cooldown_seconds - elapsed)
                raise CircuitOpenError(
                    f"LLM circuit breaker '{self.name}' is open ({self._consecutive_failures} consecutive failures; "
                    f"retry after {remaining:.1f}s)."
                )
            # Half-open cooldown elapsed: permit a single probe without clearing opened_at yet until success

    def record_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None
            self._last_error = None

    def record_failure(self, err: Optional[Exception] = None) -> None:
        with self._lock:
            self._consecutive_failures += 1
            if err is not None:
                self._last_error = str(err)[:300]
            if self._consecutive_failures >= self.failure_threshold:
                self._opened_at = time.monotonic()

    def reset(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._opened_at = None
            self._last_error = None

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            if self._opened_at is None:
                state = "closed"
                remaining = 0.0
            else:
                elapsed = time.monotonic() - self._opened_at
                if elapsed < self.cooldown_seconds:
                    state = "open"
                    remaining = round(self.cooldown_seconds - elapsed, 2)
                else:
                    state = "half_open"
                    remaining = 0.0
            return {
                "name": self.name,
                "state": state,
                "consecutive_failures": self._consecutive_failures,
                "failure_threshold": self.failure_threshold,
                "cooldown_seconds": self.cooldown_seconds,
                "remaining_cooldown_s": remaining,
                "last_error": self._last_error,
            }


_BREAKER_REGISTRY_LOCK = threading.Lock()
_BREAKER_REGISTRY: Dict[str, LLMCircuitBreaker] = {}


def get_llm_circuit_breaker(provider: str = "gemini") -> LLMCircuitBreaker:
    key = (provider or "gemini").strip().lower()
    with _BREAKER_REGISTRY_LOCK:
        br = _BREAKER_REGISTRY.get(key)
        if br is None:
            br = LLMCircuitBreaker(name=key)
            _BREAKER_REGISTRY[key] = br
        return br


def reset_llm_circuit_breakers() -> None:
    with _BREAKER_REGISTRY_LOCK:
        for br in _BREAKER_REGISTRY.values():
            br.reset()


class LLMClient(ABC):
    """Abstract interface for LLM text generation."""
    last_usage: Optional[dict] = None

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Generate response text for the provided prompt."""
        pass

    def generate_stream(self, prompt: str) -> Iterator[str]:
        """Stream response text chunks; defaults to single-chunk generate()."""
        text = self.generate(prompt)
        if text:
            yield text


def _clamp_generation_temperature(temperature: Optional[float]) -> float:
    raw = config.LLM_TEMPERATURE if temperature is None else float(temperature)
    return max(0.0, min(0.2, raw))


class GeminiLLMClient(LLMClient):
    """
    Google GenAI client using the official google-genai SDK.
    Configured via environment variables with exponential backoff on transient errors.
    Contains NO fallback mock behavior or keyword canned answers.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: int = 3,
        initial_backoff: float = 1.0,
        temperature: Optional[float] = None,
        circuit_breaker: Optional[LLMCircuitBreaker] = None,
    ):
        self.api_key = api_key if api_key is not None else config.GEMINI_API_KEY
        self.provider = config.LLM_PROVIDER
        self.model_name = model_name or config.GEMINI_MODEL
        self.timeout = timeout or config.LLM_TIMEOUT
        self.max_retries = max_retries
        self.initial_backoff = initial_backoff
        self.temperature = _clamp_generation_temperature(temperature)
        self._client = None
        self.is_mock = False
        self.last_usage = None
        self.circuit_breaker = circuit_breaker or get_llm_circuit_breaker(self.provider)

    def _get_client(self):
        if self._client is None:
            from google import genai
            timeout_ms = int(self.timeout * 1000) if self.timeout else None
            http_options = {"timeout": timeout_ms} if timeout_ms else None
            self._client = genai.Client(
                api_key=self.api_key,
                http_options=http_options,
            )
        return self._client

    def generate(self, prompt: str) -> str:
        # Check if real API key is configured
        if not self.api_key or self.api_key.strip() in ("", "your_gemini_api_key_here"):
            raise LLMError(
                "GEMINI_API_KEY is not configured or empty. "
                "Please configure a valid GEMINI_API_KEY or set LLM_PROVIDER=mock."
            )

        if self.circuit_breaker is not None:
            self.circuit_breaker.before_call()

        client = self._get_client()
        last_exception = None

        from google.genai import types as genai_types
        gen_cfg = genai_types.GenerateContentConfig(temperature=self.temperature)

        for attempt in range(self.max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=gen_cfg,
                )
                usage = getattr(response, "usage_metadata", None)
                if usage is not None:
                    self.last_usage = {
                        "prompt_tokens": int(getattr(usage, "prompt_token_count", 0) or 0),
                        "completion_tokens": int(getattr(usage, "candidates_token_count", 0) or 0),
                        "total_tokens": int(getattr(usage, "total_token_count", 0) or 0),
                    }
                else:
                    self.last_usage = None
                if self.circuit_breaker is not None:
                    self.circuit_breaker.record_success()
                if response and hasattr(response, "text") and response.text:
                    return response.text
                return ""
            except Exception as e:
                last_exception = e
                err_str = str(e).lower()
                is_daily_quota = any(
                    x in err_str
                    for x in ("perday", "per_day", "requestsperday", "free_tier_requests")
                )
                if not is_daily_quota:
                    m_retry = re.search(r"retry\s*(?:delay|in)?\s*[:=]?\s*(\d+(?:\.\d+)?)\s*(h|hr|m|min|s)?", err_str)
                    if m_retry:
                        val = float(m_retry.group(1))
                        unit = (m_retry.group(2) or "s").lower()
                        secs = val * 3600 if unit.startswith("h") else (val * 60 if unit.startswith("m") else val)
                        if secs >= 60:
                            is_daily_quota = True

                is_auth_err = any(x in err_str for x in ("api_key_invalid", "api key not valid", "permission_denied"))
                # Check for rate-limit, quota, transient network timeouts, or 5xx server errors
                is_transient = (not is_daily_quota and not is_auth_err) and any(
                    x in err_str for x in ["429", "rate", "quota", "500", "503", "504", "server", "unavailable", "timeout", "timed out", "connect", "connection", "handshake"]
                )
                if attempt < self.max_retries and is_transient:
                    jitter = random.uniform(0.7, 1.3)
                    backoff = self.initial_backoff * (2 ** attempt) * jitter
                    logger.warning(
                        f"LLM request failed (attempt {attempt + 1}/{self.max_retries + 1}): {e}. Retrying in {backoff:.2f}s..."
                    )
                    time.sleep(backoff)
                else:
                    if self.circuit_breaker is not None and not is_auth_err:
                        self.circuit_breaker.record_failure(e)
                    logger.error(f"Non-retriable LLM error: {e}")
                    break

        raise LLMError(f"LLM generation failed after {self.max_retries + 1} attempts: {last_exception}")

    def generate_stream(self, prompt: str) -> Iterator[str]:
        if not self.api_key or self.api_key.strip() in ("", "your_gemini_api_key_here"):
            raise LLMError(
                "GEMINI_API_KEY is not configured or empty. "
                "Please configure a valid GEMINI_API_KEY or set LLM_PROVIDER=mock."
            )
        if self.circuit_breaker is not None:
            self.circuit_breaker.before_call()
        client = self._get_client()
        try:
            from google.genai import types as genai_types
            gen_cfg = genai_types.GenerateContentConfig(temperature=self.temperature)
            stream = client.models.generate_content_stream(
                model=self.model_name,
                contents=prompt,
                config=gen_cfg,
            )
            for chunk in stream:
                txt = getattr(chunk, "text", None)
                if txt:
                    yield txt
            if self.circuit_breaker is not None:
                self.circuit_breaker.record_success()
        except Exception as e:
            if self.circuit_breaker is not None:
                self.circuit_breaker.record_failure(e)
            raise LLMError(f"LLM streaming failed: {e}")


class FakeLLMClient(LLMClient):
    """
    In-memory mock LLM client for deterministic testing without external API calls.
    Supports canned responses, simulated transient retries, and simulated permanent failure.
    """

    def __init__(
        self,
        response: str = "This is a factual statement [1].",
        fail_times: int = 0,
        always_fail: bool = False,
        is_mock: bool = False,
        temperature: Optional[float] = None,
    ):
        self.response = response
        self.fail_times = fail_times
        self.always_fail = always_fail
        self.call_count = 0
        self.recorded_prompts: List[str] = []
        self.provider = "mock"
        self.model_name = "mock"
        self.is_mock = is_mock
        self.temperature = _clamp_generation_temperature(temperature)

    def generate(self, prompt: str) -> str:
        self.call_count += 1
        self.recorded_prompts.append(prompt)

        if self.always_fail or self.call_count <= self.fail_times:
            raise LLMError("Simulated LLM service failure")

        if callable(self.response):
            return self.response(prompt)
        return self.response


class OpenAILLMClient(LLMClient):
    """OpenAI Chat Completions client over httpx with SSE streaming."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        temperature: Optional[float] = None,
    ):
        self.api_key = (api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")).strip()
        self.provider = "openai"
        self.model_name = model_name or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.base_url = (base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.timeout = timeout or config.LLM_TIMEOUT
        self.temperature = _clamp_generation_temperature(temperature)
        self.is_mock = False

    def _require_key(self):
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY is not configured.")

    def generate(self, prompt: str) -> str:
        self._require_key()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model_name,
                        "temperature": self.temperature,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                r.raise_for_status()
                data = r.json()
                return data["choices"][0]["message"]["content"] or ""
        except Exception as e:
            raise LLMError(f"OpenAI generation failed: {e}")

    def generate_stream(self, prompt: str) -> Iterator[str]:
        self._require_key()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model_name,
                        "temperature": self.temperature,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": True,
                    },
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        chunk = json.loads(payload)
                        delta = (chunk.get("choices") or [{}])[0].get("delta", {}).get("content")
                        if delta:
                            yield delta
        except Exception as e:
            raise LLMError(f"OpenAI streaming failed: {e}")


class AnthropicLLMClient(LLMClient):
    """Anthropic Messages API client over httpx with SSE streaming."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        temperature: Optional[float] = None,
    ):
        self.api_key = (api_key if api_key is not None else os.getenv("ANTHROPIC_API_KEY", "")).strip()
        self.provider = "anthropic"
        self.model_name = model_name or os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
        self.base_url = (base_url or os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1")).rstrip("/")
        self.timeout = timeout or config.LLM_TIMEOUT
        self.temperature = _clamp_generation_temperature(temperature)
        self.is_mock = False

    def _headers(self) -> dict:
        if not self.api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured.")
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

    def generate(self, prompt: str) -> str:
        headers = self._headers()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    f"{self.base_url}/messages",
                    headers=headers,
                    json={
                        "model": self.model_name,
                        "max_tokens": 1024,
                        "temperature": self.temperature,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                r.raise_for_status()
                blocks = r.json().get("content") or []
                return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        except Exception as e:
            raise LLMError(f"Anthropic generation failed: {e}")

    def generate_stream(self, prompt: str) -> Iterator[str]:
        headers = self._headers()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                with client.stream(
                    "POST",
                    f"{self.base_url}/messages",
                    headers=headers,
                    json={
                        "model": self.model_name,
                        "max_tokens": 1024,
                        "temperature": self.temperature,
                        "messages": [{"role": "user", "content": prompt}],
                        "stream": True,
                    },
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        evt = json.loads(line[5:].strip())
                        if evt.get("type") == "content_block_delta":
                            txt = (evt.get("delta") or {}).get("text")
                            if txt:
                                yield txt
        except Exception as e:
            raise LLMError(f"Anthropic streaming failed: {e}")


class OllamaLLMClient(LLMClient):
    """Local Ollama client over httpx with NDJSON streaming."""

    def __init__(
        self,
        model_name: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        temperature: Optional[float] = None,
    ):
        raw_model = model_name or os.getenv("OLLAMA_MODEL", "llama3.1")
        if raw_model.startswith("ollama/"):
            raw_model = raw_model[len("ollama/"):]
        self.model_name = raw_model
        self.provider = "ollama"
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        self.timeout = timeout or config.LLM_TIMEOUT
        self.temperature = _clamp_generation_temperature(temperature)
        self.is_mock = False

    def generate(self, prompt: str) -> str:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                r = client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model_name,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": self.temperature},
                    },
                )
                r.raise_for_status()
                return r.json().get("response", "")
        except Exception as e:
            raise LLMError(f"Ollama generation failed: {e}")

    def generate_stream(self, prompt: str) -> Iterator[str]:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                with client.stream(
                    "POST",
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model_name,
                        "prompt": prompt,
                        "stream": True,
                        "options": {"temperature": self.temperature},
                    },
                ) as resp:
                    resp.raise_for_status()
                    for line in resp.iter_lines():
                        if not line:
                            continue
                        obj = json.loads(line)
                        txt = obj.get("response")
                        if txt:
                            yield txt
        except Exception as e:
            raise LLMError(f"Ollama streaming failed: {e}")


def infer_provider_from_model(model_name: Optional[str]) -> str:
    m = (model_name or "").strip().lower()
    if m.startswith(("gpt-", "o1-", "o3-", "o4-")):
        return "openai"
    if m.startswith("claude-"):
        return "anthropic"
    if m.startswith("ollama/"):
        return "ollama"
    if m.startswith("gemini-"):
        return "gemini"
    return (getattr(config, "LLM_PROVIDER", "gemini") or "gemini").strip().lower()


def _build_provider_client(
    provider: str,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> LLMClient:
    p = provider.strip().lower()
    if p == "openai":
        return OpenAILLMClient(api_key=api_key, model_name=model_name, base_url=base_url)
    if p == "anthropic":
        return AnthropicLLMClient(api_key=api_key, model_name=model_name, base_url=base_url)
    if p == "ollama":
        return OllamaLLMClient(model_name=model_name, base_url=base_url)
    if p == "mock":
        from generation.mock_llm import MockLLMClient
        return MockLLMClient()
    return GeminiLLMClient(api_key=api_key, model_name=model_name)


def serialize_llm_config(container: Optional[Dict[str, Any]], fallback_model: Optional[str] = None) -> Dict[str, Any]:
    """Serialize encrypted LLM settings safely without ever leaking raw API keys."""
    cfg_root = container if isinstance(container, dict) else {}
    llm = cfg_root.get("llm") if isinstance(cfg_root.get("llm"), dict) else {}
    provider = (llm.get("provider") or "gemini").strip().lower()
    model = (llm.get("model") or fallback_model or "").strip()
    has_key = bool(llm.get("api_key_encrypted"))
    return {
        "provider": provider,
        "model": model,
        "base_url": llm.get("base_url") or "",
        "has_api_key": has_key,
        "api_key_hint": llm.get("api_key_hint") or "",
    }


def apply_llm_config_update(
    existing_container: Optional[Dict[str, Any]],
    *,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    clear_api_key: bool = False,
) -> Dict[str, Any]:
    """Validate and store encrypted LLM provider/model/key settings inside a JSONB container."""
    root = dict(existing_container or {})
    prev_llm = dict(root.get("llm") or {}) if isinstance(root.get("llm"), dict) else {}
    eff_provider = (provider if provider is not None else prev_llm.get("provider") or "gemini").strip().lower()
    if eff_provider not in ("gemini", "openai", "anthropic", "ollama"):
        raise ValueError(f"Unsupported LLM provider '{eff_provider}'.")

    eff_base_url = (base_url if base_url is not None else prev_llm.get("base_url") or "").strip()
    eff_model = (model if model is not None else prev_llm.get("model") or "").strip()
    enc_key = prev_llm.get("api_key_encrypted")
    hint = prev_llm.get("api_key_hint")

    if clear_api_key:
        enc_key = None
        hint = None
    elif api_key and api_key.strip():
        from auth.mfa import encrypt_mfa_secret
        raw = api_key.strip()
        enc_key = encrypt_mfa_secret(raw)
        hint = f"••••{raw[-4:]}" if len(raw) >= 4 else "Saved"

    if eff_provider in ("openai", "anthropic") and not enc_key:
        raise ValueError(f"An API key is required when using provider '{eff_provider}'.")
    if eff_provider == "ollama" and not eff_base_url:
        raise ValueError("Base URL is required when using provider 'ollama'.")

    new_llm: Dict[str, Any] = {"provider": eff_provider}
    if eff_model:
        new_llm["model"] = eff_model
    if eff_base_url:
        new_llm["base_url"] = eff_base_url
    if enc_key:
        new_llm["api_key_encrypted"] = enc_key
        new_llm["api_key_hint"] = hint

    root["llm"] = new_llm
    return root


def build_llm_client_from_config(
    llm_cfg: Optional[Dict[str, Any]],
    override_model: Optional[str] = None,
) -> Optional[LLMClient]:
    """Build an LLMClient from an encrypted `llm` config dict, or return None to use platform defaults."""
    if not isinstance(llm_cfg, dict) or not llm_cfg:
        return None

    provider = (llm_cfg.get("provider") or "").strip().lower()
    base_url = (llm_cfg.get("base_url") or "").strip() or None
    cfg_model = (llm_cfg.get("model") or "").strip() or None
    target_model = (override_model or cfg_model or "").strip() or None
    encrypted_key = (llm_cfg.get("api_key_encrypted") or "").strip()

    api_key: Optional[str] = None
    if encrypted_key:
        try:
            from auth.mfa import decrypt_mfa_secret
            api_key = decrypt_mfa_secret(encrypted_key)
        except Exception as exc:
            raise LLMError(f"Failed to decrypt LLM API key: {exc}")

    if not provider and not api_key and not base_url and not cfg_model:
        return None

    target_provider = provider or infer_provider_from_model(target_model)
    if target_provider == "gemini" and not api_key and not cfg_model:
        return None

    return _build_provider_client(
        target_provider,
        model_name=target_model,
        api_key=api_key,
        base_url=base_url,
    )


def build_assistant_llm_client(assistant) -> Optional[LLMClient]:
    """Build a per-assistant LLMClient when custom provider/credentials are configured."""
    if assistant is None:
        return None
    utc = getattr(assistant, "user_token_config", None) or {}
    llm_cfg = utc.get("llm") if isinstance(utc, dict) else None
    return build_llm_client_from_config(llm_cfg, override_model=getattr(assistant, "model", None))


def resolve_workspace_chat_llm(
    user=None,
    tenant=None,
    assistant=None,
) -> tuple[Optional[LLMClient], Optional[str], Dict[str, str]]:
    """
    Resolve effective LLM client, model name, and provenance metadata for Workspace Chat.
    Precedence: Assistant BYO LLM -> Personal User BYO LLM -> Workspace Default LLM -> Platform Default.
    """
    if assistant is not None:
        asst_model = getattr(assistant, "model", None) or config.GEMINI_MODEL
        asst_client = build_assistant_llm_client(assistant)
        asst_utc = getattr(assistant, "user_token_config", None) or {}
        asst_llm = asst_utc.get("llm") if isinstance(asst_utc, dict) else {}
        asst_prov = (asst_llm.get("provider") or infer_provider_from_model(asst_model)).lower()
        return asst_client, asst_model, {
            "source": "assistant",
            "provider": asst_prov,
            "model": asst_model,
        }

    user_prefs = getattr(user, "preferences", None) or {}
    user_llm = user_prefs.get("llm") if isinstance(user_prefs, dict) else None
    if isinstance(user_llm, dict) and (user_llm.get("api_key_encrypted") or user_llm.get("base_url") or (user_llm.get("provider") and user_llm.get("provider") != "gemini") or user_llm.get("model")):
        u_client = build_llm_client_from_config(user_llm)
        u_model = (user_llm.get("model") or config.GEMINI_MODEL).strip()
        u_prov = (user_llm.get("provider") or infer_provider_from_model(u_model)).lower()
        if u_client is not None or user_llm.get("model"):
            return u_client, u_model, {
                "source": "personal",
                "provider": u_prov,
                "model": u_model,
            }

    t_settings = getattr(tenant, "settings", None) or {}
    t_llm = t_settings.get("llm") if isinstance(t_settings, dict) else None
    if isinstance(t_llm, dict) and (t_llm.get("api_key_encrypted") or t_llm.get("base_url") or (t_llm.get("provider") and t_llm.get("provider") != "gemini") or t_llm.get("model")):
        w_client = build_llm_client_from_config(t_llm)
        w_model = (t_llm.get("model") or config.GEMINI_MODEL).strip()
        w_prov = (t_llm.get("provider") or infer_provider_from_model(w_model)).lower()
        if w_client is not None or t_llm.get("model"):
            return w_client, w_model, {
                "source": "workspace",
                "provider": w_prov,
                "model": w_model,
            }

    plat_prov = (getattr(config, "LLM_PROVIDER", "gemini") or "gemini").strip().lower()
    plat_model = (getattr(config, "GEMINI_MODEL", "gemini-3.5-flash-lite") or "gemini-3.5-flash-lite").strip()
    return None, None, {"source": "platform", "provider": plat_prov, "model": plat_model}


def test_llm_connection(
    *,
    provider: str,
    model_name: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    stored_encrypted_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Run a tiny low-token health check against the configured LLM credentials."""
    eff_provider = (provider or "gemini").strip().lower()
    if eff_provider not in ("gemini", "openai", "anthropic", "ollama"):
        raise ValueError(f"Unsupported LLM provider '{eff_provider}'.")

    eff_key = (api_key or "").strip() or None
    if not eff_key and stored_encrypted_key:
        from auth.mfa import decrypt_mfa_secret
        eff_key = decrypt_mfa_secret(stored_encrypted_key)

    eff_base = (base_url or "").strip() or None
    eff_model = (model_name or "").strip() or None
    if eff_provider in ("openai", "anthropic") and not eff_key:
        raise ValueError(f"API key is required for '{eff_provider}'.")
    if eff_provider == "ollama" and not eff_base:
        raise ValueError("Base URL is required for 'ollama'.")
    if eff_provider == "gemini" and not eff_key:
        eff_key = getattr(config, "GEMINI_API_KEY", None) or None
        if not eff_key:
            raise ValueError("GEMINI_API_KEY is not configured.")

    client = _build_provider_client(
        eff_provider,
        model_name=eff_model,
        api_key=eff_key,
        base_url=eff_base,
    )
    t0 = time.perf_counter()
    reply = client.generate("Reply with exactly: OK")
    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
    return {
        "ok": True,
        "provider": eff_provider,
        "model": getattr(client, "model_name", eff_model) or eff_model or "",
        "latency_ms": latency_ms,
        "reply_preview": (reply or "").strip()[:80],
    }


def load_platform_llm_settings(db) -> None:
    """Load platform Gemini key/model overrides from platform_settings into config."""
    global _llm_client_instance
    try:
        from db import PlatformSetting
        from auth.mfa import decrypt_mfa_secret

        rows = {r.key: r.value for r in db.query(PlatformSetting).all()}
        if rows.get("gemini_api_key"):
            decrypted = decrypt_mfa_secret(rows["gemini_api_key"])
            if decrypted:
                config.GEMINI_API_KEY = decrypted
                os.environ["GEMINI_API_KEY"] = decrypted
        if rows.get("gemini_model"):
            config.GEMINI_MODEL = rows["gemini_model"]
            config.FREE_TIER_MODEL = rows["gemini_model"]
            os.environ["GEMINI_MODEL"] = rows["gemini_model"]
        _llm_client_instance = None
    except Exception as exc:
        logger.warning("Failed to load platform_settings: %s", exc)


def save_platform_llm_settings(
    db,
    gemini_api_key: Optional[str] = None,
    gemini_model: Optional[str] = None,
    clear_api_key: bool = False,
) -> None:
    """Persist platform Gemini key/model to platform_settings and update runtime config."""
    global _llm_client_instance
    from db import PlatformSetting
    from auth.mfa import encrypt_mfa_secret

    if clear_api_key:
        db.query(PlatformSetting).filter(PlatformSetting.key == "gemini_api_key").delete()
        env_key = os.getenv("GEMINI_API_KEY", "")
        config.GEMINI_API_KEY = env_key
    elif gemini_api_key is not None and gemini_api_key.strip():
        clean_key = gemini_api_key.strip()
        enc = encrypt_mfa_secret(clean_key)
        row = db.query(PlatformSetting).filter(PlatformSetting.key == "gemini_api_key").first()
        if row:
            row.value = enc
        else:
            db.add(PlatformSetting(key="gemini_api_key", value=enc))
        config.GEMINI_API_KEY = clean_key

    if gemini_model is not None and gemini_model.strip():
        clean_model = gemini_model.strip()
        row = db.query(PlatformSetting).filter(PlatformSetting.key == "gemini_model").first()
        if row:
            row.value = clean_model
        else:
            db.add(PlatformSetting(key="gemini_model", value=clean_model))
        config.GEMINI_MODEL = clean_model
        config.FREE_TIER_MODEL = clean_model

    db.commit()
    _llm_client_instance = None


# Global client instance
_llm_client_instance: Optional[LLMClient] = None


def get_llm_client(model_name: Optional[str] = None, provider: Optional[str] = None) -> LLMClient:
    """Return the global LLM client singleton, or a provider/model-specific client."""
    global _llm_client_instance
    if _llm_client_instance is None:
        default_provider = getattr(config, "LLM_PROVIDER", "gemini")
        _llm_client_instance = _build_provider_client(default_provider)

    if getattr(_llm_client_instance, "is_mock", False) or getattr(config, "LLM_PROVIDER", "gemini") == "mock":
        return _llm_client_instance

    target_provider = (provider or infer_provider_from_model(model_name)).lower()
    current_provider = getattr(_llm_client_instance, "provider", "gemini").lower()
    current_model = getattr(_llm_client_instance, "model_name", None)
    if (model_name and current_model != model_name) or (provider and current_provider != target_provider) or (target_provider != current_provider):
        return _build_provider_client(target_provider, model_name=model_name)

    return _llm_client_instance


def set_llm_client(client: LLMClient) -> None:
    """Override the global LLM client (used in tests to inject FakeLLMClient or MockLLMClient)."""
    global _llm_client_instance
    _llm_client_instance = client
