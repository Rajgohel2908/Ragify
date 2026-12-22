"""
routers/workspace_chat.py — Persistent Gemini/ChatGPT-style Workspace Chat API.

Endpoints:
- GET    /workspace-chat/threads               — List saved threads for current user/tenant
- POST   /workspace-chat/threads               — Create a new chat thread
- GET    /workspace-chat/threads/{thread_id}   — Get thread metadata and full message history
- PATCH  /workspace-chat/threads/{thread_id}   — Rename thread or update document/space scope
- DELETE /workspace-chat/threads/{thread_id}   — Delete thread and all its messages
- POST   /workspace-chat/threads/{thread_id}/messages — Send message, run scoped RAG with memory, persist both turns
"""

import json
import secrets
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func

import config
from db import Base, get_db, set_tenant_context, Assistant, AssistantSpace, ChatThread, ChatMessage, SharedChat, Source, SpaceSource, safe_json
from auth.dependencies import get_current_auth, AuthContext
from auth.scope import Scope
from generation.answer import execute_query, execute_query_stream
from generation.llm import resolve_workspace_chat_llm
from routers.public_chat import detect_conversational_intent, _format_assistant_guidelines
from generation.traces import record_query_trace

router = APIRouter(prefix="/workspace-chat", tags=["workspace-chat"])


class ThreadCreateRequest(BaseModel):
    title: Optional[str] = "New Chat"
    scope_mode: str = "all"  # all | space | sources
    space_id: Optional[int] = None
    source_ids: List[int] = Field(default_factory=list)
    assistant_id: Optional[int] = None


class ThreadUpdateRequest(BaseModel):
    title: Optional[str] = None
    scope_mode: Optional[str] = None
    space_id: Optional[int] = None
    source_ids: Optional[List[int]] = None
    assistant_id: Optional[int] = None
    clear_assistant: bool = False


class SendMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    stream: Optional[bool] = False


def _auto_title(text: str) -> str:
    clean = " ".join((text or "").strip().split())
    if len(clean) <= 52:
        return clean or "New Chat"
    return clean[:49].rstrip() + "..."


def _get_owned_thread(db: Session, thread_id: int, auth: AuthContext) -> ChatThread:
    q = db.query(ChatThread).filter(
        ChatThread.id == thread_id,
        ChatThread.tenant_id == auth.tenant_id,
    )
    if auth.user_id is not None:
        q = q.filter(ChatThread.user_id == auth.user_id)
    thread = q.first()
    if not thread:
        raise HTTPException(status_code=404, detail="Chat thread not found")
    return thread


def _resolve_thread_assistant(db: Session, tenant_id: int, assistant_id: Optional[int]) -> Optional[Assistant]:
    if not assistant_id:
        return None
    return (
        db.query(Assistant)
        .filter(Assistant.tenant_id == tenant_id, Assistant.id == assistant_id)
        .first()
    )


def _resolve_scope_sources(
    db: Session,
    tenant_id: int,
    thread: ChatThread,
    assistant: Optional[Assistant] = None,
) -> tuple[List[int], Optional[Scope]]:
    mode = thread.scope_mode or "all"
    if mode == "space" and thread.space_id:
        src_rows = (
            db.query(SpaceSource.source_id)
            .filter(SpaceSource.tenant_id == tenant_id, SpaceSource.space_id == thread.space_id)
            .all()
        )
        source_ids = [r[0] for r in src_rows]
        return source_ids, Scope(tenant_id=tenant_id, space_ids=[thread.space_id])

    if mode == "sources" and thread.source_ids:
        valid_rows = (
            db.query(Source.id)
            .filter(Source.tenant_id == tenant_id, Source.id.in_(list(thread.source_ids)))
            .all()
        )
        source_ids = [r[0] for r in valid_rows]
        return source_ids, Scope(tenant_id=tenant_id)

    if assistant is not None:
        asst_space_rows = (
            db.query(AssistantSpace.space_id)
            .filter(AssistantSpace.tenant_id == tenant_id, AssistantSpace.assistant_id == assistant.id)
            .all()
        )
        asst_space_ids = [r[0] for r in asst_space_rows]
        if asst_space_ids:
            src_rows = (
                db.query(SpaceSource.source_id)
                .filter(SpaceSource.tenant_id == tenant_id, SpaceSource.space_id.in_(asst_space_ids))
                .distinct()
                .all()
            )
            return [r[0] for r in src_rows], Scope(tenant_id=tenant_id, space_ids=asst_space_ids)

    # Default: all workspace sources
    all_rows = db.query(Source.id).filter(Source.tenant_id == tenant_id).all()
    return [r[0] for r in all_rows], Scope(tenant_id=tenant_id)


@router.get("/threads", summary="List persistent workspace chat threads")
def list_threads(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    q = db.query(ChatThread).filter(ChatThread.tenant_id == auth.tenant_id)
    if auth.user_id is not None:
        q = q.filter(ChatThread.user_id == auth.user_id)
    threads = q.order_by(ChatThread.updated_at.desc(), ChatThread.id.desc()).limit(100).all()

    thread_ids = [t.id for t in threads]
    counts: Dict[int, int] = {}
    if thread_ids:
        counts = dict(
            db.query(ChatMessage.thread_id, func.count(ChatMessage.id))
            .filter(ChatMessage.thread_id.in_(thread_ids))
            .group_by(ChatMessage.thread_id)
            .all()
        )

    out = []
    for t in threads:
        out.append({
            "id": t.id,
            "title": t.title,
            "scope_mode": t.scope_mode,
            "space_id": t.space_id,
            "source_ids": t.source_ids or [],
            "assistant_id": getattr(t, "assistant_id", None),
            "message_count": counts.get(t.id, 0),
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        })
    return out


@router.post("/threads", summary="Create a new persistent workspace chat thread")
def create_thread(
    req: ThreadCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    mode = req.scope_mode if req.scope_mode in ("all", "space", "sources") else "all"
    asst = _resolve_thread_assistant(db, auth.tenant_id, req.assistant_id)
    if req.assistant_id is not None and asst is None:
        raise HTTPException(status_code=404, detail="Assistant not found")
    thread = ChatThread(
        tenant_id=auth.tenant_id,
        user_id=auth.user_id,
        title=(req.title or "New Chat").strip()[:120] or "New Chat",
        scope_mode=mode,
        space_id=req.space_id if mode == "space" else None,
        source_ids=req.source_ids if mode == "sources" else [],
        assistant_id=asst.id if asst else None,
        created_at=now,
        updated_at=now,
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return {
        "id": thread.id,
        "title": thread.title,
        "scope_mode": thread.scope_mode,
        "space_id": thread.space_id,
        "source_ids": thread.source_ids or [],
        "assistant_id": getattr(thread, "assistant_id", None),
        "message_count": 0,
        "created_at": thread.created_at.isoformat(),
        "updated_at": thread.updated_at.isoformat(),
    }


@router.get("/threads/{thread_id}", summary="Get thread details and message history")
def get_thread(
    thread_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    thread = _get_owned_thread(db, thread_id, auth)
    asst = _resolve_thread_assistant(db, auth.tenant_id, getattr(thread, "assistant_id", None))
    _, _, llm_info = resolve_workspace_chat_llm(
        user=getattr(auth, "user", None),
        tenant=getattr(auth, "tenant", None),
        assistant=asst,
    )
    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    return {
        "id": thread.id,
        "title": thread.title,
        "scope_mode": thread.scope_mode,
        "space_id": thread.space_id,
        "source_ids": thread.source_ids or [],
        "assistant_id": getattr(thread, "assistant_id", None),
        "llm_info": llm_info,
        "created_at": thread.created_at.isoformat() if thread.created_at else None,
        "updated_at": thread.updated_at.isoformat() if thread.updated_at else None,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "citations": m.citations or [],
                "status": m.status,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }


@router.patch("/threads/{thread_id}", summary="Rename or re-scope an existing chat thread")
def update_thread(
    thread_id: int,
    req: ThreadUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    thread = _get_owned_thread(db, thread_id, auth)
    if req.title is not None and req.title.strip():
        thread.title = req.title.strip()[:120]
    if req.scope_mode is not None and req.scope_mode in ("all", "space", "sources"):
        thread.scope_mode = req.scope_mode
        if req.scope_mode == "all":
            thread.space_id = None
            thread.source_ids = []
    if req.space_id is not None:
        thread.space_id = req.space_id
    if req.source_ids is not None:
        thread.source_ids = req.source_ids
    if req.clear_assistant:
        thread.assistant_id = None
    elif req.assistant_id is not None:
        asst = _resolve_thread_assistant(db, auth.tenant_id, req.assistant_id)
        if asst is None:
            raise HTTPException(status_code=404, detail="Assistant not found")
        thread.assistant_id = asst.id

    thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(thread)
    asst_cur = _resolve_thread_assistant(db, auth.tenant_id, getattr(thread, "assistant_id", None))
    _, _, llm_info = resolve_workspace_chat_llm(
        user=getattr(auth, "user", None),
        tenant=getattr(auth, "tenant", None),
        assistant=asst_cur,
    )
    return {
        "id": thread.id,
        "title": thread.title,
        "scope_mode": thread.scope_mode,
        "space_id": thread.space_id,
        "source_ids": thread.source_ids or [],
        "assistant_id": getattr(thread, "assistant_id", None),
        "llm_info": llm_info,
        "updated_at": thread.updated_at.isoformat(),
    }


@router.delete("/threads/{thread_id}", summary="Delete a chat thread and its messages")
def delete_thread(
    thread_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    thread = _get_owned_thread(db, thread_id, auth)
    db.delete(thread)
    db.commit()
    return {"message": "Thread deleted"}


@router.post("/threads/{thread_id}/messages", summary="Send a message in a persistent workspace chat thread")
def send_thread_message(
    thread_id: int,
    req: SendMessageRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    thread = _get_owned_thread(db, thread_id, auth)
    now = datetime.now(timezone.utc)
    user_text = req.message.strip()

    # 1. Load last 8 prior messages BEFORE inserting current turn so history stays clean
    prior_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.id.desc())
        .limit(8)
        .all()
    )
    prior_rows.reverse()
    history_turns = [
        {"role": m.role, "content": m.content}
        for m in prior_rows
    ]

    # 2. Save user message
    user_msg = ChatMessage(
        thread_id=thread.id,
        role="user",
        content=user_text,
        citations=[],
        status="sent",
        created_at=now,
    )
    db.add(user_msg)

    # Auto-title thread on first user message
    if (not prior_rows) or thread.title == "New Chat":
        thread.title = _auto_title(user_text)

    # 3. Greeting fast-path
    assistant = _resolve_thread_assistant(db, auth.tenant_id, getattr(thread, "assistant_id", None))
    assistant_name = assistant.name if assistant else "RAGIFY Workspace AI"
    greeting_reply = detect_conversational_intent(user_text, assistant_name)
    if greeting_reply is not None:
        assistant_msg = ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content=greeting_reply,
            citations=[],
            status="answered",
            created_at=datetime.now(timezone.utc),
        )
        db.add(assistant_msg)
        thread.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user_msg)
        db.refresh(assistant_msg)
        trace_id = record_query_trace(
            db=db,
            tenant_id=auth.tenant_id,
            raw_query=user_text,
            history=history_turns,
            route="greeting_fastpath",
            route_reason="conversational_intent_greeting",
            cache_decision={"hit": False, "score": None, "key": None, "tier": "bypassed", "reason": "greeting_fastpath"},
            gate_decision="not_applicable",
            raw_llm_output=greeting_reply,
            final_status="answered",
            latency_ms={"total": 1.0},
        )
        return {
            "trace_id": trace_id,
            "thread_title": thread.title,
            "user_message": {
                "id": user_msg.id,
                "role": "user",
                "content": user_msg.content,
                "created_at": user_msg.created_at.isoformat(),
            },
            "assistant_message": {
                "id": assistant_msg.id,
                "role": "assistant",
                "content": assistant_msg.content,
                "citations": [],
                "status": "answered",
                "trace_id": trace_id,
                "created_at": assistant_msg.created_at.isoformat(),
            },
        }

    # 4. Resolve document/space scope & active assistant/LLM settings
    source_ids, scope = _resolve_scope_sources(db, auth.tenant_id, thread, assistant=assistant)
    asst_guidelines = _format_assistant_guidelines(assistant.system_prompt) if assistant else None
    auth_user = getattr(auth, "user", None)
    auth_tenant = getattr(auth, "tenant", None)
    llm_client, model_name, llm_info = resolve_workspace_chat_llm(
        user=auth_user,
        tenant=auth_tenant,
        assistant=assistant,
    )
    eff_top_k = max(int(assistant.retrieval_k), 5) if assistant and assistant.retrieval_k else max(int(config.TOP_K), 15)
    eff_min_score = assistant.min_score if assistant else None
    eff_strategy = (
        assistant.strategy
        if (assistant and assistant.strategy in ("dense", "lexical", "hybrid_rerank"))
        else "auto"
    )
    t_settings = getattr(auth_tenant, "settings", None) or {}
    t_chat_cfg = t_settings.get("chat_defaults") if isinstance(t_settings, dict) else {}
    allow_diagrams = bool(
        getattr(assistant, "allow_diagrams", t_chat_cfg.get("allow_diagrams", True) if isinstance(t_chat_cfg, dict) else True)
    )

    if not source_ids:
        empty_reply = (
            "There are no documents in your current chat scope yet. "
            "Upload a file in **Files & Sources** or switch the scope selector above to **All Workspace Documents**."
        )
        assistant_msg = ChatMessage(
            thread_id=thread.id,
            role="assistant",
            content=empty_reply,
            citations=[],
            status="insufficient_evidence",
            created_at=datetime.now(timezone.utc),
        )
        db.add(assistant_msg)
        thread.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user_msg)
        db.refresh(assistant_msg)
        trace_id = record_query_trace(
            db=db,
            tenant_id=auth.tenant_id,
            raw_query=user_text,
            history=history_turns,
            route="empty_scope",
            route_reason="no_sources_in_scope",
            cache_decision={"hit": False, "score": None, "key": None, "tier": "bypassed", "reason": "empty_scope"},
            gate_decision="insufficient_evidence",
            final_status="insufficient_evidence",
            latency_ms={"total": 1.0},
        )
        return {
            "trace_id": trace_id,
            "thread_title": thread.title,
            "user_message": {
                "id": user_msg.id,
                "role": "user",
                "content": user_msg.content,
                "created_at": user_msg.created_at.isoformat(),
            },
            "assistant_message": {
                "id": assistant_msg.id,
                "role": "assistant",
                "content": assistant_msg.content,
                "citations": [],
                "status": "insufficient_evidence",
                "trace_id": trace_id,
                "created_at": assistant_msg.created_at.isoformat(),
            },
        }

    # 5. Execute scoped RAG + structured routing with conversation memory
    if req.stream:
        def sse_workspace():
            final_res = {}
            for evt in execute_query_stream(
                db=db,
                question=user_text,
                source_ids=source_ids,
                top_k=eff_top_k,
                min_score=eff_min_score,
                strategy=eff_strategy,
                scope=scope,
                assistant_guidelines=asst_guidelines,
                history=history_turns,
                model_name=model_name,
                llm_client=llm_client,
                allow_diagrams=allow_diagrams,
            ):
                if evt["type"] == "delta":
                    yield f"data: {json.dumps({'delta': evt['delta']})}\n\n"
                elif evt["type"] == "done":
                    final_res = evt["result"]

            ans_status = final_res.get("status", "answered")
            ans_text = final_res.get("answer")
            if not ans_text:
                ev_obj = final_res.get("evidence") or {}
                ev_detail = ev_obj.get("message") if ev_obj.get("decision") == "insufficient_evidence" else None
                if ans_status == "insufficient_evidence":
                    detail = final_res.get("insufficient_evidence_reason") or ev_detail
                    ans_text = detail or (
                        "I couldn't find enough grounded evidence in the selected documents to answer that accurately."
                    )
                elif ans_status in ("unverified", "verification_failed"):
                    ans_text = (
                        "I found related excerpts in the selected documents, but could not verify the generated summary "
                        "strictly against verbatim citations. Try asking a more specific question."
                    )
                else:
                    ans_text = (
                        final_res.get("error_detail")
                        or "I encountered an error generating an answer. Please try again."
                    )
            citations = safe_json(final_res.get("citations") or [])
            assistant_msg = ChatMessage(
                thread_id=thread.id,
                role="assistant",
                content=ans_text,
                citations=citations,
                status=ans_status,
                created_at=datetime.now(timezone.utc),
            )
            db.add(assistant_msg)
            thread.updated_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(user_msg)
            db.refresh(assistant_msg)
            payload = {
                "trace_id": final_res.get("trace_id"),
                "thread_title": thread.title,
                "user_message": {
                    "id": user_msg.id,
                    "role": "user",
                    "content": user_msg.content,
                    "created_at": user_msg.created_at.isoformat(),
                },
                "assistant_message": {
                    "id": assistant_msg.id,
                    "role": "assistant",
                    "content": assistant_msg.content,
                    "citations": citations,
                    "claim_grounding": final_res.get("claim_grounding", []),
                    "query_id": final_res.get("query_id"),
                    "trace_id": final_res.get("trace_id"),
                    "status": ans_status,
                    "created_at": assistant_msg.created_at.isoformat(),
                },
            }
            yield f"data: {json.dumps(payload)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse_workspace(), media_type="text/event-stream")

    result = execute_query(
        db=db,
        question=user_text,
        source_ids=source_ids,
        top_k=eff_top_k,
        min_score=eff_min_score,
        strategy=eff_strategy,
        scope=scope,
        assistant_guidelines=asst_guidelines,
        history=history_turns,
        model_name=model_name,
        llm_client=llm_client,
        allow_diagrams=allow_diagrams,
    )

    ans_status = result.get("status", "answered")
    ans_text = result.get("answer")
    if not ans_text:
        ev_obj = result.get("evidence") or {}
        ev_detail = ev_obj.get("message") if ev_obj.get("decision") == "insufficient_evidence" else None
        if ans_status == "insufficient_evidence":
            detail = result.get("insufficient_evidence_reason") or ev_detail
            ans_text = detail or (
                "I couldn't find enough grounded evidence in the selected documents to answer that accurately. "
                "Try rephrasing your question, switching to **All Workspace Documents**, or uploading a file covering this topic."
            )
        elif ans_status in ("unverified", "verification_failed"):
            ans_text = (
                "I found related excerpts in the selected documents, but could not verify the generated summary "
                "strictly against verbatim citations. Try asking a more specific question."
            )
        else:
            ans_text = (
                result.get("error_detail")
                or "I encountered an error generating an answer. Please try again."
            )

    citations = safe_json(result.get("citations") or [])

    assistant_msg = ChatMessage(
        thread_id=thread.id,
        role="assistant",
        content=ans_text,
        citations=citations,
        status=ans_status,
        created_at=datetime.now(timezone.utc),
    )
    db.add(assistant_msg)
    thread.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return {
        "trace_id": result.get("trace_id"),
        "thread_title": thread.title,
        "user_message": {
            "id": user_msg.id,
            "role": "user",
            "content": user_msg.content,
            "created_at": user_msg.created_at.isoformat(),
        },
        "assistant_message": {
            "id": assistant_msg.id,
            "role": "assistant",
            "content": assistant_msg.content,
            "citations": assistant_msg.citations or [],
            "status": assistant_msg.status,
            "trace_id": result.get("trace_id"),
            "created_at": assistant_msg.created_at.isoformat(),
        },
    }


@router.post("/threads/{thread_id}/share", summary="Create or refresh a public shareable link for a chat thread")
def share_thread(
    thread_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    set_tenant_context(db, auth.tenant_id)
    thread = _get_owned_thread(db, thread_id, auth)
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.thread_id == thread.id)
        .order_by(ChatMessage.id.asc())
        .all()
    )
    snapshot = [
        {
            "role": m.role,
            "content": m.content,
            "citations": m.citations or [],
            "status": m.status,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in msgs
    ]

    existing = (
        db.query(SharedChat)
        .filter(
            SharedChat.tenant_id == auth.tenant_id,
            SharedChat.thread_id == thread.id,
            SharedChat.revoked_at.is_(None),
        )
        .first()
    )
    if existing:
        existing.title = thread.title
        existing.snapshot_messages = safe_json(snapshot)
        db.commit()
        db.refresh(existing)
        share_row = existing
    else:
        share_row = SharedChat(
            token=secrets.token_urlsafe(24),
            tenant_id=auth.tenant_id,
            thread_id=thread.id,
            title=thread.title,
            snapshot_messages=safe_json(snapshot),
            created_by=auth.user.id if auth.user else None,
            created_at=datetime.utcnow(),
        )
        db.add(share_row)
        db.commit()
        db.refresh(share_row)

    return {
        "token": share_row.token,
        "share_path": f"/s/{share_row.token}",
        "title": share_row.title,
        "message_count": len(snapshot),
    }


@router.delete("/threads/{thread_id}/share", summary="Revoke shareable link for a chat thread")
def unshare_thread(
    thread_id: int,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    set_tenant_context(db, auth.tenant_id)
    thread = _get_owned_thread(db, thread_id, auth)
    now = datetime.utcnow()
    revoked = (
        db.query(SharedChat)
        .filter(
            SharedChat.tenant_id == auth.tenant_id,
            SharedChat.thread_id == thread.id,
            SharedChat.revoked_at.is_(None),
        )
        .update({"revoked_at": now})
    )
    db.commit()
    return {"revoked": revoked, "thread_id": thread.id}


@router.get("/shared/{token}", summary="Public read-only view of a shared chat thread")
def get_shared_thread(
    token: str,
    db: Session = Depends(get_db),
):
    row = (
        db.query(SharedChat)
        .filter(SharedChat.token == token, SharedChat.revoked_at.is_(None))
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Shared chat link not found or has been revoked.")

    return {
        "title": row.title,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "messages": row.snapshot_messages or [],
    }
