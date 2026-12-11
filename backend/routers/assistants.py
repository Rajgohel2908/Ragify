"""
routers/assistants.py — Assistant management endpoints for Ragify Console.
"""

import json
import re
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from db import get_db, Assistant, AssistantSpace, Space
from auth.dependencies import get_current_auth, AuthContext

router = APIRouter(prefix="/assistants", tags=["assistants"])

VALID_TONES = ("professional", "friendly", "concise")
_TAG_STRIP_RE = re.compile(r"</?(?:chunk|system|assistant_style_and_business_info|rules|context)\b[^>]*>", re.IGNORECASE)


def _encode_guidelines(tone: Optional[str], business_info: Optional[str]) -> str:
    clean_tone = tone if tone in VALID_TONES else "professional"
    clean_info = _TAG_STRIP_RE.sub("", (business_info or "")).strip()[:500]
    return json.dumps({"tone": clean_tone, "business_info": clean_info})


def _decode_guidelines(raw: Optional[str]) -> Tuple[str, str]:
    if not raw:
        return "professional", ""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            t = parsed.get("tone", "professional")
            return (t if t in VALID_TONES else "professional"), str(parsed.get("business_info") or "")
    except Exception:
        pass
    return "professional", ""


class LLMConfigInput(BaseModel):
    provider: str = "gemini"  # gemini | openai | anthropic | ollama
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    clear_api_key: bool = False


def _serialize_llm_config(a: Assistant) -> Dict[str, Any]:
    utc = a.user_token_config if isinstance(a.user_token_config, dict) else {}
    llm = utc.get("llm") if isinstance(utc.get("llm"), dict) else {}
    provider = (llm.get("provider") or "gemini").lower()
    has_key = bool(llm.get("api_key_encrypted"))
    return {
        "provider": provider,
        "base_url": llm.get("base_url") or "",
        "has_api_key": has_key,
        "api_key_hint": llm.get("api_key_hint") or "",
    }


def _apply_llm_config(existing_utc: Optional[Dict[str, Any]], llm_input: Optional[LLMConfigInput]) -> Dict[str, Any]:
    utc = dict(existing_utc or {})
    if llm_input is None:
        return utc
    prev_llm = dict(utc.get("llm") or {}) if isinstance(utc.get("llm"), dict) else {}
    provider = (llm_input.provider or "gemini").strip().lower()
    if provider not in ("gemini", "openai", "anthropic", "ollama"):
        raise HTTPException(status_code=400, detail=f"Unsupported LLM provider '{provider}'.")

    base_url = (llm_input.base_url or "").strip()
    enc_key = prev_llm.get("api_key_encrypted")
    hint = prev_llm.get("api_key_hint")

    if llm_input.clear_api_key:
        enc_key = None
        hint = None
    elif llm_input.api_key and llm_input.api_key.strip():
        from auth.mfa import encrypt_mfa_secret
        raw = llm_input.api_key.strip()
        enc_key = encrypt_mfa_secret(raw)
        hint = f"••••{raw[-4:]}" if len(raw) >= 4 else "Saved"

    if provider in ("openai", "anthropic") and not enc_key:
        raise HTTPException(
            status_code=400,
            detail=f"An API key is required when using provider '{provider}'.",
        )
    if provider == "ollama" and not base_url:
        raise HTTPException(
            status_code=400,
            detail="Base URL is required when using provider 'ollama'.",
        )

    new_llm: Dict[str, Any] = {"provider": provider}
    if base_url:
        new_llm["base_url"] = base_url
    if enc_key:
        new_llm["api_key_encrypted"] = enc_key
        new_llm["api_key_hint"] = hint

    utc["llm"] = new_llm
    return utc


class AssistantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    tone: str = "professional"
    business_info: Optional[str] = Field(default="", max_length=500)
    model: str = "gemini-3.5-flash-lite"
    retrieval_k: int = 5
    min_score: float = 0.3
    strategy: str = "hybrid"
    answer_type: str = "grounded"
    is_public: bool = False
    allowed_origins: List[str] = Field(default_factory=list)
    rate_limit_rpm: int = 60
    space_ids: List[int] = Field(default_factory=list)
    user_token_config: Optional[Dict[str, Any]] = None
    llm_config: Optional[LLMConfigInput] = None


class AssistantUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    tone: Optional[str] = None
    business_info: Optional[str] = Field(default=None, max_length=500)
    model: Optional[str] = None
    retrieval_k: Optional[int] = None
    min_score: Optional[float] = None
    strategy: Optional[str] = None
    is_public: Optional[bool] = None
    allowed_origins: Optional[List[str]] = None
    rate_limit_rpm: Optional[int] = None
    space_ids: Optional[List[int]] = None
    user_token_config: Optional[Dict[str, Any]] = None
    llm_config: Optional[LLMConfigInput] = None


@router.get("", summary="List assistants for current tenant")
def list_assistants(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    assistants = db.query(Assistant).filter(Assistant.tenant_id == auth.tenant_id).order_by(Assistant.created_at.desc()).all()
    out = []
    for a in assistants:
        spaces = (
            db.query(Space)
            .join(AssistantSpace, AssistantSpace.space_id == Space.id)
            .filter(AssistantSpace.assistant_id == a.id)
            .all()
        )
        out.append({
            "id": a.id,
            "name": a.name,
            "slug": a.slug,
            "description": a.description,
            "model": a.model,
            "llm_config": _serialize_llm_config(a),
            "is_public": a.is_public,
            "rate_limit_rpm": a.rate_limit_rpm,
            "spaces": [{"id": s.id, "name": s.name, "slug": s.slug} for s in spaces],
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })
    return out


@router.post("", summary="Create a new assistant")
def create_assistant(
    req: AssistantCreate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to create assistants")

    clean_slug = req.slug.strip().lower()
    existing = db.query(Assistant).filter(Assistant.tenant_id == auth.tenant_id, Assistant.slug == clean_slug).first()
    if existing:
        raise HTTPException(status_code=400, detail="Assistant with this slug already exists")

    utc = _apply_llm_config(req.user_token_config, req.llm_config)

    a = Assistant(
        tenant_id=auth.tenant_id,
        name=req.name.strip(),
        slug=clean_slug,
        description=req.description,
        system_prompt=_encode_guidelines(req.tone, req.business_info),
        model=req.model,
        retrieval_k=req.retrieval_k,
        min_score=req.min_score,
        strategy=req.strategy,
        answer_type=req.answer_type,
        is_public=req.is_public,
        allowed_origins=req.allowed_origins,
        user_token_config=utc,
        rate_limit_rpm=req.rate_limit_rpm,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(a)
    db.commit()
    db.refresh(a)

    # Attach spaces
    for sid in req.space_ids:
        sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == sid).first()
        if sp:
            asp = AssistantSpace(
                tenant_id=auth.tenant_id,
                assistant_id=a.id,
                space_id=sp.id,
                created_at=datetime.now(timezone.utc),
            )
            db.add(asp)
    db.commit()

    return {"id": a.id, "name": a.name, "slug": a.slug, "is_public": a.is_public}


@router.get("/{assistant_id}", summary="Get assistant details")
def get_assistant(
    assistant_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    a = db.query(Assistant).filter(Assistant.tenant_id == auth.tenant_id, Assistant.id == assistant_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assistant not found")

    spaces = (
        db.query(Space)
        .join(AssistantSpace, AssistantSpace.space_id == Space.id)
        .filter(AssistantSpace.assistant_id == a.id)
        .all()
    )

    tone_val, business_info_val = _decode_guidelines(a.system_prompt)
    return {
        "id": a.id,
        "name": a.name,
        "slug": a.slug,
        "description": a.description,
        "tone": tone_val,
        "business_info": business_info_val,
        "model": a.model,
        "llm_config": _serialize_llm_config(a),
        "retrieval_k": a.retrieval_k,
        "min_score": a.min_score,
        "strategy": a.strategy,
        "answer_type": a.answer_type,
        "is_public": a.is_public,
        "allowed_origins": a.allowed_origins,
        "rate_limit_rpm": a.rate_limit_rpm,
        "spaces": [{"id": s.id, "name": s.name, "slug": s.slug} for s in spaces],
    }


@router.patch("/{assistant_id}", summary="Update assistant")
def update_assistant(
    assistant_id: int,
    req: AssistantUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions to update assistants")

    a = db.query(Assistant).filter(Assistant.tenant_id == auth.tenant_id, Assistant.id == assistant_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assistant not found")

    if req.name is not None:
        a.name = req.name.strip()
    if req.description is not None:
        a.description = req.description
    if req.tone is not None or req.business_info is not None:
        cur_tone, cur_info = _decode_guidelines(a.system_prompt)
        a.system_prompt = _encode_guidelines(
            req.tone if req.tone is not None else cur_tone,
            req.business_info if req.business_info is not None else cur_info,
        )
    if req.model is not None:
        a.model = req.model
    if req.retrieval_k is not None:
        a.retrieval_k = req.retrieval_k
    if req.min_score is not None:
        a.min_score = req.min_score
    if req.strategy is not None:
        a.strategy = req.strategy
    if req.is_public is not None:
        a.is_public = req.is_public
    if req.allowed_origins is not None:
        a.allowed_origins = req.allowed_origins
    if req.rate_limit_rpm is not None:
        a.rate_limit_rpm = req.rate_limit_rpm
    if req.llm_config is not None:
        a.user_token_config = _apply_llm_config(a.user_token_config, req.llm_config)

    if req.space_ids is not None:
        # Replace space links
        db.query(AssistantSpace).filter(AssistantSpace.assistant_id == a.id).delete()
        for sid in req.space_ids:
            sp = db.query(Space).filter(Space.tenant_id == auth.tenant_id, Space.id == sid).first()
            if sp:
                db.add(AssistantSpace(
                    tenant_id=auth.tenant_id,
                    assistant_id=a.id,
                    space_id=sp.id,
                    created_at=datetime.now(timezone.utc),
                ))

    a.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(a)
    return {"id": a.id, "name": a.name, "slug": a.slug, "is_public": a.is_public}


@router.delete("/{assistant_id}", summary="Delete assistant")
def delete_assistant(
    assistant_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if auth.role not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Insufficient permissions")

    a = db.query(Assistant).filter(Assistant.tenant_id == auth.tenant_id, Assistant.id == assistant_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assistant not found")

    db.delete(a)
    db.commit()
    return {"message": "Assistant deleted successfully"}
