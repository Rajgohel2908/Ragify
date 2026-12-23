"""
routers/public_chat.py — Public Chat API and Hosted Assistant Chat for Ragify.

Endpoints:
- POST /v1/session       — Exchange locus_pk_ with Origin check for short-lived session token
- POST /v1/chat          — Scoped RAG chat (JSON or SSE stream) with session token or locus_sk_
- GET  /v1/limits        — Rate limit status check
- POST /v1/hosted/{slug}/chat — Hosted chat endpoint for public assistants (IP rate limited)
"""

import json
import re
import secrets
import hashlib
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Header, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

import config
from db import get_db, Assistant, AssistantSpace, ApiKey, ChatSession, QueryRecord, QueryFeedback, RetrievalResult, Chunk, Source, Tenant, set_tenant_context
from auth.keys import validate_api_key, hash_key
from auth.scope import Scope
from auth.atomic_limiter import check_rate_limit, get_rate_limit_status, check_daily_rate_limit
from generation.answer import execute_query, execute_query_stream
from generation.llm import build_assistant_llm_client

router = APIRouter(prefix="/v1", tags=["public-chat"])


class SessionExchangeRequest(BaseModel):
    publishable_key: Optional[str] = None


class ChatMessage(BaseModel):
    role: str
    content: str


class ClientPersonalization(BaseModel):
    assistant_name: Optional[str] = Field(default=None, max_length=80)
    tone: Optional[str] = Field(default=None, pattern="^(professional|friendly|concise|custom)$")
    language: Optional[str] = Field(default=None, max_length=40)
    instructions: Optional[str] = Field(default=None, max_length=600)


class ChatRequest(BaseModel):
    assistant_slug: Optional[str] = None
    message: str
    history: Optional[List[ChatMessage]] = Field(default_factory=list)
    stream: Optional[bool] = False
    personalization: Optional[ClientPersonalization] = None


class HostedChatRequest(BaseModel):
    message: str
    fingerprint: Optional[str] = None
    history: Optional[List[ChatMessage]] = Field(default_factory=list)
    stream: Optional[bool] = False


class FeedbackRequest(BaseModel):
    query_id: Optional[int] = None
    assistant_slug: Optional[str] = None
    rating: str = Field(..., pattern="^(up|down)$")
    reason: Optional[str] = None
    comment: Optional[str] = Field(default=None, max_length=1000)


TONE_INSTRUCTIONS = {
    "professional": "Use a clear, polite, professional tone.",
    "friendly": "Use a warm, approachable, helpful tone.",
    "concise": "Keep answers brief, direct, and easy to scan.",
}


def _format_assistant_guidelines(raw_system_prompt: Optional[str]) -> Optional[str]:
    if not raw_system_prompt:
        return None
    try:
        parsed = json.loads(raw_system_prompt)
        if isinstance(parsed, dict):
            tone_key = parsed.get("tone", "professional")
            parts = [TONE_INSTRUCTIONS.get(tone_key, TONE_INSTRUCTIONS["professional"])]
            info = (parsed.get("business_info") or "").strip()
            if info:
                parts.append(f"Business context / guidelines: {info}")
            return "\n".join(parts)
    except Exception:
        pass
    return raw_system_prompt


_GREETING_RE = re.compile(
    r"^(?:hi+|hello+|hey+|hola|namaste|good\s+(?:morning|afternoon|evening)|gm|ge)"
    r"(?:\s+(?:there|assistant|bot|ai|buddy|bro))?[!.,?]*$",
    re.IGNORECASE,
)
_HOW_ARE_YOU_RE = re.compile(
    r"^(?:how\s+(?:are\s+you|r\s+u|is\s+it\s+going)|how'?s\s+it\s+going|what'?s\s+up|whats\s+up|sup)[!.,?]*$",
    re.IGNORECASE,
)
_THANKS_RE = re.compile(
    r"^(?:thanks(?:\s+a\s+lot)?|thank\s+you(?:\s+so\s+much)?|thx|ty|ok|okay|cool|great|awesome|got\s+it|nice)[!.,?]*$",
    re.IGNORECASE,
)
_BYE_RE = re.compile(
    r"^(?:bye+|goodbye|see\s+you(?:\s+soon)?|cya|take\s+care)[!.,?]*$",
    re.IGNORECASE,
)


def _build_key_personalized_guidelines(
    assistant: Optional[Assistant],
    key_rec: Optional[ApiKey],
    req_personalization: Optional[ClientPersonalization],
) -> tuple[Optional[str], str]:
    """
    Combine assistant guidelines, API-key persona defaults, and (if enabled)
    per-request client personalization. Never weakens grounding/citations.
    Returns (guidelines_text, display_assistant_name).
    """
    parts: List[str] = []
    if assistant:
        base = _format_assistant_guidelines(assistant.system_prompt)
        if base:
            parts.append(base)

    persona = (getattr(key_rec, "persona_config", None) or {}) if key_rec else {}
    display_name = (
        (persona.get("assistant_name") or "").strip()
        or (assistant.name if assistant else "")
        or "Ragify Assistant"
    )

    if isinstance(persona, dict) and persona:
        p_tone = persona.get("tone")
        if p_tone in TONE_INSTRUCTIONS:
            parts.append(TONE_INSTRUCTIONS[p_tone])
        p_lang = (persona.get("response_language") or "").strip()
        if p_lang and p_lang.lower() != "auto":
            parts.append(f"Preferred response language: {p_lang}.")
        p_inst = (persona.get("custom_instructions") or "").strip()
        if p_inst:
            parts.append(f"Brand / response instructions: {p_inst}")

    if req_personalization and isinstance(persona, dict) and persona.get("allow_client_overrides"):
        if req_personalization.assistant_name and req_personalization.assistant_name.strip():
            display_name = req_personalization.assistant_name.strip()
        if req_personalization.tone and req_personalization.tone in TONE_INSTRUCTIONS:
            parts.append(f"Client requested tone: {TONE_INSTRUCTIONS[req_personalization.tone]}")
        if req_personalization.language and req_personalization.language.strip().lower() != "auto":
            parts.append(f"Respond in language: {req_personalization.language.strip()}.")
        if req_personalization.instructions and req_personalization.instructions.strip():
            parts.append(f"Client style preference: {req_personalization.instructions.strip()}")

    parts.append("Diagrams are disabled for this endpoint; do not output Mermaid code blocks.")
    combined = "\n".join(parts).strip() if parts else None
    return combined, display_name


def detect_conversational_intent(
    message: str,
    assistant_name: str = "Assistant",
    allow_diagrams: bool = True,
) -> Optional[str]:
    """
    Detect pure greetings, thanks, or farewells so they receive a natural, friendly
    reply instead of failing the document-retrieval evidence gate.
    Never matches messages containing actual questions (e.g. 'hi, what is inheritance?').
    """
    clean = (message or "").strip()
    if not clean or len(clean) > 60:
        return None

    if _GREETING_RE.match(clean):
        if allow_diagrams:
            return (
                f"Hello! I'm **{assistant_name}**. "
                "Ask me anything about the documents in my knowledge space — I can summarize topics, "
                "list key points, or even draw diagrams to explain concepts clearly!"
            )
        return (
            f"Hello! I'm **{assistant_name}**. "
            "Ask me anything about the documents in my knowledge space — I can summarize topics "
            "and answer questions strictly from verified sources."
        )
    if _HOW_ARE_YOU_RE.match(clean):
        return (
            f"I'm doing great, thanks for asking! I'm **{assistant_name}** and ready to help. "
            "What topic from your documents would you like to explore?"
        )
    if _THANKS_RE.match(clean):
        return "You're welcome! Let me know if you have any more questions or want a deeper breakdown."
    if _BYE_RE.match(clean):
        return "Goodbye! Feel free to come back anytime you have more questions."
    return None


def _get_auth_header(request: Request, body_key: Optional[str] = None) -> str:
    """Extract token or key from Authorization header or body."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[len("Bearer "):].strip()
    key_header = request.headers.get("X-Locus-Api-Key", "")
    if key_header:
        return key_header.strip()
    if body_key:
        return body_key.strip()
    return ""


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("X-Forwarded-For") or request.headers.get("x-forwarded-for")
    if xff:
        first = xff.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown_ip"


def _resolve_session_or_key(
    request: Request,
    db: Session,
    check_limit: bool = True,
) -> Tuple[int, Optional[int], Optional[int]]:
    """
    Resolve client authentication from Bearer token or secret key.
    Returns (tenant_id, api_key_id, chat_session_id).
    """
    token_str = _get_auth_header(request)
    if not token_str:
        raise HTTPException(
            status_code=401,
            detail="Missing authentication credentials. Provide a session token or secret key (ragify_sk_)."
        )

    # 1. If it's a secret key (ragify_sk_ / legacy locus_sk_)
    if token_str.startswith(("ragify_sk_", "locus_sk_")):
        key_record = validate_api_key(db, token_str, expected_kind="sk")
        if check_limit:
            check_rate_limit(db, f"api_key:{key_record.id}", key_record.rate_limit_rpm)
        return key_record.tenant_id, key_record.id, None

    # 2. Block publishable key on /v1/chat
    if token_str.startswith(("ragify_pk_", "locus_pk_")):
        raise HTTPException(
            status_code=403,
            detail="Publishable API keys (ragify_pk_) cannot call /v1/chat directly. Exchange for a session token at POST /v1/session first."
        )

    # 3. Otherwise, treat as chat session token
    t_hash = hash_key(token_str)
    session_rec = db.query(ChatSession).filter(ChatSession.token_hash == t_hash).first()
    if not session_rec:
        raise HTTPException(status_code=401, detail="Invalid or expired chat session token")

    now = datetime.now(timezone.utc)
    exp = session_rec.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=401, detail="Chat session token has expired")

    tenant = db.query(Tenant).filter(Tenant.id == session_rec.tenant_id).first()
    if not tenant or getattr(tenant, "status", "active") != "active":
        raise HTTPException(status_code=403, detail="Workspace is suspended")

    if check_limit:
        check_rate_limit(db, f"chat_session:{session_rec.id}", config.LOCUS_DEFAULT_RPM)
    return session_rec.tenant_id, session_rec.api_key_id, session_rec.id


# ── 1. POST /v1/session ──────────────────────────────────────────────────────────

@router.post("/session", summary="Exchange publishable API key for a short-lived chat session token")
def create_chat_session(
    request: Request,
    body: Optional[SessionExchangeRequest] = None,
    db: Session = Depends(get_db),
):
    """
    Exchange locus_pk_ for a short-lived session token (1 hour).
    Validates Origin against the publishable key's allowed_origins.
    """
    raw_pk = _get_auth_header(request, body.publishable_key if body else None)
    if not raw_pk or not raw_pk.startswith(("ragify_pk_", "locus_pk_")):
        raise HTTPException(status_code=401, detail="Valid publishable key (ragify_pk_) required")

    origin = request.headers.get("Origin") or request.headers.get("Referer")
    key_record = validate_api_key(db, raw_pk, expected_kind="pk", origin=origin)

    # Check key rate limit
    limit_info = check_rate_limit(db, f"api_key:{key_record.id}", key_record.rate_limit_rpm)

    # Generate session token
    raw_token = f"ragify_cs_{secrets.token_urlsafe(32)}"
    t_hash = hash_key(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=config.LOCUS_CHAT_SESSION_LIFETIME_SECS)

    session_rec = ChatSession(
        tenant_id=key_record.tenant_id,
        api_key_id=key_record.id,
        token_hash=t_hash,
        origin=origin,
        expires_at=expires_at,
        created_at=datetime.now(timezone.utc),
    )
    db.add(session_rec)
    db.commit()

    return {
        "session_token": raw_token,
        "expires_at": expires_at.isoformat(),
        "remaining_rpm": limit_info["remaining"],
    }


# ── 2. POST /v1/chat ─────────────────────────────────────────────────────────────

@router.post("/chat", summary="Public scoped RAG chat endpoint")
def chat_endpoint(
    req: ChatRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Public chat API: requires chat session token or secret key (ragify_sk_).
    Enforces per-API-key Knowledge Space scoping + personalization (no diagrams, no chat sharing).
    """
    tenant_id, api_key_id, session_id = _resolve_session_or_key(request, db)
    set_tenant_context(db, tenant_id)

    key_rec = (
        db.query(ApiKey).filter(ApiKey.id == api_key_id, ApiKey.tenant_id == tenant_id).first()
        if api_key_id is not None
        else None
    )

    # 1. Resolve Assistant (explicit slug -> key default_assistant_id -> key-only space mode)
    assistant: Optional[Assistant] = None
    if req.assistant_slug:
        assistant = (
            db.query(Assistant)
            .filter(Assistant.tenant_id == tenant_id, Assistant.slug == req.assistant_slug)
            .first()
        )
        if not assistant:
            raise HTTPException(status_code=404, detail=f"Assistant '{req.assistant_slug}' not found")
    elif key_rec and getattr(key_rec, "default_assistant_id", None):
        assistant = (
            db.query(Assistant)
            .filter(Assistant.tenant_id == tenant_id, Assistant.id == key_rec.default_assistant_id)
            .first()
        )

    # If assistant is not public, session token (from publishable key) cannot access it
    if assistant and not assistant.is_public and session_id is not None:
        raise HTTPException(
            status_code=403,
            detail="Assistant is private and cannot be accessed via publishable client session"
        )

    # 2. Enforce assistant daily RPD limit and LLM Tier Guard
    if assistant and assistant.rate_limit_rpd:
        check_daily_rate_limit(db, f"assistant:{assistant.id}:rpd", assistant.rate_limit_rpd)

    target_model = assistant.model if assistant else config.GEMINI_MODEL
    assistant_llm = build_assistant_llm_client(assistant)
    if config.LLM_TIER == "unpaid" and target_model != config.FREE_TIER_MODEL:
        target_model = config.FREE_TIER_MODEL
        response.headers["X-Locus-Model-Downgraded"] = "true"

    # 3. Resolve Spaces (intersect assistant spaces with api_key.allowed_space_ids when set)
    asst_space_ids: List[int] = []
    if assistant:
        space_links = (
            db.query(AssistantSpace.space_id)
            .filter(AssistantSpace.tenant_id == tenant_id, AssistantSpace.assistant_id == assistant.id)
            .all()
        )
        asst_space_ids = [s[0] for s in space_links]

    key_space_ids = [int(x) for x in (getattr(key_rec, "allowed_space_ids", None) or [])] if key_rec else []
    if key_space_ids:
        if assistant and asst_space_ids:
            allowed_set = set(key_space_ids)
            space_ids = [sid for sid in asst_space_ids if sid in allowed_set]
        else:
            space_ids = key_space_ids
    elif assistant:
        space_ids = asst_space_ids
    else:
        raise HTTPException(
            status_code=400,
            detail="Provide assistant_slug or configure Knowledge Spaces / a default assistant on this API key."
        )

    # Bind Scope to resolved spaces
    scope = Scope(tenant_id=tenant_id, space_ids=space_ids)

    # Resolve sources bound to resolved spaces, excluding private/user_scoped semantic tables
    source_ids = []
    if space_ids:
        from db import SpaceSource, SemanticTable
        raw_sids = [r[0] for r in db.query(SpaceSource.source_id).filter(SpaceSource.space_id.in_(space_ids), SpaceSource.tenant_id == tenant_id).all()]
        blocked_sids = {
            r[0]
            for r in db.query(SemanticTable.source_id).filter(
                SemanticTable.tenant_id == tenant_id,
                SemanticTable.source_id.isnot(None),
                SemanticTable.access_class != "public",
            ).all()
        }
        source_ids = [sid for sid in raw_sids if sid not in blocked_sids]

    guidelines_text, display_name = _build_key_personalized_guidelines(
        assistant, key_rec, req.personalization
    )
    top_k_val = assistant.retrieval_k if assistant else 5
    min_score_val = assistant.min_score if assistant else 0.20
    strategy_val = assistant.strategy if assistant else "hybrid"
    asst_meta = (
        {"id": assistant.id, "slug": assistant.slug, "name": display_name}
        if assistant
        else {"id": None, "slug": None, "name": display_name}
    )

    # 3b. Conversational Greeting / Small-Talk Fast-Path (diagrams disabled)
    greeting_reply = detect_conversational_intent(
        req.message, display_name, allow_diagrams=False
    )
    if greeting_reply is not None:
        from generation.traces import record_query_trace
        trace_id = record_query_trace(
            db=db,
            tenant_id=tenant_id,
            raw_query=req.message,
            history=[m.model_dump() for m in (req.history or [])],
            route="greeting_fastpath",
            route_reason="conversational_intent_greeting",
            cache_decision={"hit": False, "score": None, "key": None, "tier": "bypassed", "reason": "greeting_fastpath"},
            gate_decision="not_applicable",
            model_name=target_model,
            raw_llm_output=greeting_reply,
            final_status="answered",
            latency_ms={"total": 1.0},
        )
        if req.stream:
            def sse_greeting():
                yield f"data: {json.dumps({'delta': greeting_reply})}\n\n"
                yield f"data: {json.dumps({'trace_id': trace_id, 'citations': [], 'status': 'answered', 'model_used': target_model, 'shareable': False, 'diagrams_enabled': False})}\n\n"
                yield "data: [DONE]\n\n"
            return StreamingResponse(sse_greeting(), media_type="text/event-stream")
        return {
            "trace_id": trace_id,
            "answer": greeting_reply,
            "citations": [],
            "status": "answered",
            "assistant": asst_meta,
            "model_used": target_model,
            "shareable": False,
            "diagrams_enabled": False,
            "latency_ms": {"total": 1.0},
        }

    # 4. Execute Scoped Query (diagrams & sharing disabled for API-key client chat)
    history_payload = [m.model_dump() for m in (req.history or [])]
    if req.stream:
        def sse_generator():
            final_res = {}
            for evt in execute_query_stream(
                db=db,
                question=req.message,
                source_ids=source_ids,
                top_k=top_k_val,
                min_score=min_score_val,
                strategy=strategy_val,
                scope=scope,
                assistant_guidelines=guidelines_text,
                history=history_payload,
                model_name=target_model,
                llm_client=assistant_llm,
                allow_diagrams=False,
            ):
                if evt["type"] == "delta":
                    yield f"data: {json.dumps({'delta': evt['delta']})}\n\n"
                elif evt["type"] == "done":
                    final_res = evt["result"]
            try:
                primary_space_id = space_ids[0] if space_ids else None
                q_rec = db.query(QueryRecord).filter(QueryRecord.id == final_res.get("query_id")).first()
                if q_rec:
                    q_rec.space_id = primary_space_id
                    q_rec.assistant_id = assistant.id if assistant else None
                    q_rec.api_key_id = api_key_id
                    db.commit()
            except Exception:
                db.rollback()
            yield f"data: {json.dumps({'query_id': final_res.get('query_id'), 'trace_id': final_res.get('trace_id'), 'citations': final_res.get('citations', []), 'claim_grounding': final_res.get('claim_grounding', []), 'status': final_res.get('status', 'answered'), 'model_used': target_model, 'shareable': False, 'diagrams_enabled': False})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse_generator(), media_type="text/event-stream")

    result = execute_query(
        db=db,
        question=req.message,
        source_ids=source_ids,
        top_k=top_k_val,
        min_score=min_score_val,
        strategy=strategy_val,
        scope=scope,
        assistant_guidelines=guidelines_text,
        history=history_payload,
        model_name=target_model,
        llm_client=assistant_llm,
        allow_diagrams=False,
    )

    # 5. Log to queries with tenant_id, space_id, assistant_id, api_key_id
    try:
        primary_space_id = space_ids[0] if space_ids else None
        q_record = (
            db.query(QueryRecord)
            .filter(QueryRecord.id == result.get("query_id"))
            .first()
        )
        if q_record:
            q_record.space_id = primary_space_id
            q_record.assistant_id = assistant.id if assistant else None
            q_record.api_key_id = api_key_id
            db.commit()
    except Exception:
        db.rollback()

    return {
        "query_id": result.get("query_id"),
        "trace_id": result.get("trace_id"),
        "answer": (
            result.get("answer")
            or result.get("provider_error_message")
            or result.get("error_detail")
            or result.get("insufficient_evidence_reason")
        ),
        "insufficient_evidence_reason": result.get("insufficient_evidence_reason"),
        "provider_error": bool(result.get("provider_error") or result.get("status") == "llm_error"),
        "provider_error_message": result.get("provider_error_message") or result.get("error_detail"),
        "citations": result.get("citations", []),
        "claim_grounding": result.get("claim_grounding", []),
        "status": result.get("status"),
        "assistant": asst_meta,
        "model_used": target_model,
        "shareable": False,
        "diagrams_enabled": False,
        "latency_ms": result.get("latency_ms", {}),
    }


# ── 3. GET /v1/limits ────────────────────────────────────────────────────────────

@router.get("/limits", summary="Check rate limit status for current key or session")
def get_rate_limits(
    request: Request,
    db: Session = Depends(get_db),
):
    """Return rate limit quota and remaining requests without consuming quota."""
    tenant_id, api_key_id, session_id = _resolve_session_or_key(request, db, check_limit=False)
    if session_id is not None:
        key_or_session = f"chat_session:{session_id}"
        limit_rpm = config.LOCUS_DEFAULT_RPM
    else:
        key_or_session = f"api_key:{api_key_id}"
        key_rec = db.query(ApiKey).filter(ApiKey.id == api_key_id).first()
        limit_rpm = key_rec.rate_limit_rpm if key_rec else config.LOCUS_DEFAULT_RPM
    limit_info = get_rate_limit_status(db, key_or_session, limit_rpm)
    return {
        "limit_rpm": limit_info["limit"],
        "remaining_rpm": limit_info["remaining"],
        "reset_seconds": limit_info["reset"],
    }


# ── 4. POST /v1/hosted/{slug}/chat ───────────────────────────────────────────────

@router.post("/hosted/{slug}/chat", summary="Hosted assistant chat page endpoint")
def hosted_chat_endpoint(
    slug: str,
    req: HostedChatRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Hosted chat endpoint for public assistants:
    - Origin check bypassed/wildcard
    - Rate limited by client IP and fingerprint
    - Public assistants only
    """
    # 1. Resolve Assistant (unscoped by tenant, but must be public)
    assistant = (
        db.query(Assistant)
        .filter(Assistant.slug == slug, Assistant.is_public == True)
        .first()
    )
    if not assistant:
        raise HTTPException(status_code=404, detail="Assistant not found or is private")

    tenant = db.query(Tenant).filter(Tenant.id == assistant.tenant_id).first()
    if not tenant or getattr(tenant, "status", "active") != "active":
        raise HTTPException(status_code=403, detail="Workspace is suspended")

    # 2. Rate limit by client IP (proxy-aware, ignoring attacker-controlled fingerprint) + daily RPD
    client_ip = _extract_client_ip(request)
    bucket = f"hosted:{assistant.id}:{client_ip}"
    check_rate_limit(db, bucket, config.LOCUS_HOSTED_RPM)
    if assistant.rate_limit_rpd:
        check_daily_rate_limit(db, f"assistant:{assistant.id}:rpd", assistant.rate_limit_rpd)

    # Set tenant context
    set_tenant_context(db, assistant.tenant_id)

    # 3. LLM Tier Guard
    target_model = assistant.model
    assistant_llm = build_assistant_llm_client(assistant)
    if config.LLM_TIER == "unpaid" and target_model != config.FREE_TIER_MODEL:
        target_model = config.FREE_TIER_MODEL
        response.headers["X-Locus-Model-Downgraded"] = "true"

    # 4. Resolve Spaces for Assistant
    space_links = (
        db.query(AssistantSpace.space_id)
        .filter(AssistantSpace.assistant_id == assistant.id)
        .all()
    )
    space_ids = [s[0] for s in space_links]
    scope = Scope(tenant_id=assistant.tenant_id, space_ids=space_ids)

    # 4b. Conversational Greeting / Small-Talk Fast-Path
    greeting_reply = detect_conversational_intent(req.message, assistant.name)
    if greeting_reply is not None:
        from generation.traces import record_query_trace
        trace_id = record_query_trace(
            db=db,
            tenant_id=assistant.tenant_id,
            raw_query=req.message,
            history=[m.model_dump() for m in (req.history or [])],
            route="greeting_fastpath",
            route_reason="conversational_intent_greeting",
            cache_decision={"hit": False, "score": None, "key": None, "tier": "bypassed", "reason": "greeting_fastpath"},
            gate_decision="not_applicable",
            model_name=target_model,
            raw_llm_output=greeting_reply,
            final_status="answered",
            latency_ms={"total": 1.0},
        )
        return {
            "trace_id": trace_id,
            "answer": greeting_reply,
            "citations": [],
            "status": "answered",
            "assistant": {
                "name": assistant.name,
                "slug": assistant.slug,
                "description": assistant.description,
            },
            "model_used": target_model,
        }

    # 5. Execute Scoped Query (exclude private/user_scoped semantic tables for anonymous hosted chat)
    from db import SemanticTable
    blocked_sids = {
        r[0]
        for r in db.query(SemanticTable.source_id).filter(
            SemanticTable.tenant_id == assistant.tenant_id,
            SemanticTable.source_id.isnot(None),
            SemanticTable.access_class != "public",
        ).all()
    }
    allowed_source_ids = [sid for sid in scope.resolve_allowed_source_ids(db) if sid not in blocked_sids]
    history_payload = [m.model_dump() for m in (req.history or [])]
    if req.stream:
        def sse_hosted():
            final_res = {}
            for evt in execute_query_stream(
                db=db,
                question=req.message,
                source_ids=allowed_source_ids,
                top_k=assistant.retrieval_k,
                min_score=assistant.min_score,
                strategy=assistant.strategy,
                scope=scope,
                assistant_guidelines=_format_assistant_guidelines(assistant.system_prompt),
                history=history_payload,
                model_name=target_model,
                llm_client=assistant_llm,
            ):
                if evt["type"] == "delta":
                    yield f"data: {json.dumps({'delta': evt['delta']})}\n\n"
                elif evt["type"] == "done":
                    final_res = evt["result"]
            yield f"data: {json.dumps({'query_id': final_res.get('query_id'), 'trace_id': final_res.get('trace_id'), 'citations': final_res.get('citations', []), 'claim_grounding': final_res.get('claim_grounding', []), 'status': final_res.get('status', 'answered'), 'assistant': {'name': assistant.name, 'slug': assistant.slug, 'description': assistant.description}, 'model_used': target_model})}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse_hosted(), media_type="text/event-stream")

    result = execute_query(
        db=db,
        question=req.message,
        source_ids=allowed_source_ids,
        top_k=assistant.retrieval_k,
        min_score=assistant.min_score,
        strategy=assistant.strategy,
        scope=scope,
        assistant_guidelines=_format_assistant_guidelines(assistant.system_prompt),
        history=history_payload,
        model_name=target_model,
        llm_client=assistant_llm,
    )

    return {
        "query_id": result.get("query_id"),
        "trace_id": result.get("trace_id"),
        "answer": (
            result.get("answer")
            or result.get("provider_error_message")
            or result.get("error_detail")
            or result.get("insufficient_evidence_reason")
        ),
        "insufficient_evidence_reason": result.get("insufficient_evidence_reason"),
        "provider_error": bool(result.get("provider_error") or result.get("status") == "llm_error"),
        "provider_error_message": result.get("provider_error_message") or result.get("error_detail"),
        "citations": result.get("citations", []),
        "claim_grounding": result.get("claim_grounding", []),
        "status": result.get("status"),
        "assistant": {
            "name": assistant.name,
            "slug": assistant.slug,
            "description": assistant.description,
        },
        "model_used": target_model,
    }


@router.post("/feedback", summary="Submit thumbs up/down or wrong-citation feedback")
def submit_public_feedback(
    req: FeedbackRequest,
    db: Session = Depends(get_db),
):
    # The tenant comes only from a public assistant; there is no default workspace.
    asst = None
    if req.assistant_slug:
        asst = db.query(Assistant).filter(Assistant.slug == req.assistant_slug, Assistant.is_public == True).first()
    if asst is None:
        raise HTTPException(status_code=404, detail="Assistant not found.")
    tenant_id = asst.tenant_id
    assistant_id = asst.id
    set_tenant_context(db, tenant_id)
    if req.query_id is not None:
        # Tenant-scoped lookup (guard + explicit predicate): another workspace's query id
        # is indistinguishable from a missing one.
        q = (
            db.query(QueryRecord)
            .filter(QueryRecord.id == req.query_id, QueryRecord.tenant_id == tenant_id)
            .first()
        )
        if q is None:
            raise HTTPException(status_code=404, detail="Query not found.")

    fb = QueryFeedback(
        tenant_id=tenant_id,
        query_id=req.query_id,
        assistant_id=assistant_id,
        rating=req.rating,
        reason=req.reason,
        comment=req.comment,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "status": "recorded"}


@router.get("/hosted/{slug}/explain/{query_id}", summary="Public simplified explanation for a hosted query")
def explain_hosted_query(
    slug: str,
    query_id: int,
    db: Session = Depends(get_db),
):
    assistant = db.query(Assistant).filter(Assistant.slug == slug, Assistant.is_public == True).first()
    if not assistant:
        raise HTTPException(status_code=404, detail="Assistant not found or is private")

    tenant = db.query(Tenant).filter(Tenant.id == assistant.tenant_id).first()
    if not tenant or getattr(tenant, "status", "active") != "active":
        raise HTTPException(status_code=403, detail="Workspace is suspended")
    set_tenant_context(db, assistant.tenant_id)
    q = db.query(QueryRecord).filter(QueryRecord.id == query_id, QueryRecord.tenant_id == assistant.tenant_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Query not found")

    rows = (
        db.query(RetrievalResult, Chunk, Source)
        .join(Chunk, Chunk.id == RetrievalResult.chunk_id)
        .join(Source, Source.id == Chunk.source_id)
        .filter(RetrievalResult.query_id == q.id, RetrievalResult.cited == True)
        .order_by(RetrievalResult.rank.asc())
        .all()
    )
    evidence = []
    for rr, ch, src in rows:
        meta = ch.metadata_ or {}
        evidence.append({
            "chunk_id": ch.id,
            "source_name": src.name,
            "page_number": meta.get("page_number"),
            "row_index": meta.get("row_index"),
            "score": round(float(rr.score or 0.0), 4),
            "excerpt": (ch.content or "")[:240],
        })
    return {
        "query_id": q.id,
        "route": q.route,
        "answer_type": q.answer_type,
        "status": q.status,
        "claim_grounding": (q.route_info or {}).get("claim_grounding", []),
        "evidence": evidence,
    }
