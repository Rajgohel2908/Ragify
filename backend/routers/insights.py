"""
routers/insights.py — Workspace Query Analytics & Knowledge Gaps API.
"""

import re
from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from db import get_db, QueryRecord, ChatThread, ChatMessage, QueryFeedback, set_tenant_context
from auth.dependencies import get_current_auth, AuthContext, require_tenant

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/summary", summary="Get workspace query analytics and knowledge gaps")
def get_insights_summary(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    set_tenant_context(db, require_tenant(auth))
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

    # Feedback summary & clustered gaps
    fb_rows = (
        db.query(QueryFeedback)
        .filter(QueryFeedback.tenant_id == auth.tenant_id)
        .order_by(QueryFeedback.id.desc())
        .limit(300)
        .all()
    )
    up_count = sum(1 for f in fb_rows if f.rating == "up")
    down_count = sum(1 for f in fb_rows if f.rating == "down")
    wrong_cit_count = sum(1 for f in fb_rows if f.reason == "wrong_citation")

    down_qids = {f.query_id for f in fb_rows if f.rating == "down" and f.query_id}
    gap_and_bad_qs = [q for q in queries if q.status == "insufficient_evidence" or q.id in down_qids]
    stopwords = {"what", "when", "where", "which", "does", "have", "with", "this", "that", "from", "about", "there", "many", "much", "your", "they", "into"}
    topic_buckets: dict = {}
    for q in gap_and_bad_qs:
        tokens = [
            w for w in re.findall(r"[a-z0-9]{4,}", (q.question or "").lower())
            if w not in stopwords
        ]
        key = tokens[0] if tokens else "general"
        bucket = topic_buckets.setdefault(key, {"topic": key, "count": 0, "sample_questions": []})
        bucket["count"] += 1
        if len(bucket["sample_questions"]) < 3:
            bucket["sample_questions"].append(q.question)
    clustered_gaps = sorted(topic_buckets.values(), key=lambda x: -x["count"])[:10]

    # Cost & latency savings (SQL fast-path saves 1 LLM call per computed query)
    sql_fast_path_count = sum(1 for q in queries if q.route == "structured" or q.answer_type == "computed")
    route_latencies: dict = {}
    for q in queries:
        rt = q.route or "rag"
        tot = (q.latency_ms or {}).get("total")
        if isinstance(tot, (int, float)):
            route_latencies.setdefault(rt, []).append(float(tot))
    avg_latency_by_route = {
        rt: round(sum(vals) / len(vals), 1)
        for rt, vals in route_latencies.items()
        if vals
    }

    return {
        "total_queries": total,
        "answered_count": answered,
        "gaps_count": len(gaps),
        "unverified_count": unverified,
        "answer_rate": answer_rate,
        "thread_count": thread_count,
        "top_questions": top_questions,
        "knowledge_gaps": knowledge_gaps,
        "clustered_gaps": clustered_gaps,
        "feedback_summary": {
            "up_count": up_count,
            "down_count": down_count,
            "wrong_citation_count": wrong_cit_count,
        },
        "cost_and_latency": {
            "sql_fast_path_saved_calls": sql_fast_path_count,
            "estimated_usd_saved": round(sql_fast_path_count * 0.002, 4),
            "avg_latency_ms_by_route": avg_latency_by_route,
        },
        "recent_queries": recent_queries,
    }
