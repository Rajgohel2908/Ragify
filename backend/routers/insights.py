"""
routers/insights.py — Workspace Query Analytics & Knowledge Gaps API.
"""

from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from db import get_db, QueryRecord, ChatThread, ChatMessage
from auth.dependencies import get_current_auth, AuthContext

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/summary", summary="Get workspace query analytics and knowledge gaps")
def get_insights_summary(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    queries = (
        db.query(QueryRecord)
        .filter(QueryRecord.tenant_id == auth.tenant_id)
        .order_by(QueryRecord.id.desc())
        .limit(500)
        .all()
    )

    total = len(queries)
    answered = sum(1 for q in queries if q.status == "answered")
    gaps = [q for q in queries if q.status == "insufficient_evidence"]
    unverified = sum(1 for q in queries if q.status == "unverified")

    answer_rate = round((answered / total) * 100, 1) if total > 0 else 0.0

    # Top questions (case-insensitive normalization)
    question_counts: Counter = Counter()
    display_map = {}
    for q in queries:
        norm = " ".join((q.question or "").strip().lower().split())
        if not norm:
            continue
        question_counts[norm] += 1
        if norm not in display_map:
            display_map[norm] = q.question.strip()

    top_questions = [
        {"question": display_map[norm], "count": cnt}
        for norm, cnt in question_counts.most_common(8)
    ]

    knowledge_gaps = [
        {
            "id": q.id,
            "question": q.question,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in gaps[:15]
    ]

    recent_queries = [
        {
            "id": q.id,
            "question": q.question,
            "status": q.status,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in queries[:15]
    ]

    thread_count = db.query(ChatThread).filter(ChatThread.tenant_id == auth.tenant_id).count()

    return {
        "total_queries": total,
        "answered_count": answered,
        "gaps_count": len(gaps),
        "unverified_count": unverified,
        "answer_rate": answer_rate,
        "thread_count": thread_count,
        "top_questions": top_questions,
        "knowledge_gaps": knowledge_gaps,
        "recent_queries": recent_queries,
    }
