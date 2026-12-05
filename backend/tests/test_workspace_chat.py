"""
tests/test_workspace_chat.py — Unit tests for persistent workspace chat,
citation excerpts, and auto-title generation.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db import Base, Tenant, User, Source, Space, SpaceSource, ChatThread, ChatMessage
from auth.dependencies import AuthContext
from routers.workspace_chat import (
    create_thread,
    list_threads,
    get_thread,
    update_thread,
    delete_thread,
    send_thread_message,
    ThreadCreateRequest,
    ThreadUpdateRequest,
    SendMessageRequest,
    _auto_title,
)
from generation.answer import parse_and_validate_citations


def _make_sqlite_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    t = Tenant(id=1, name="Test Org", slug="test-org")
    u = User(id=1, email="raj@example.com", display_name="Raj", password_hash="hash")
    db.add_all([t, u])
    db.commit()
    return db


def test_auto_title_truncation():
    assert _auto_title("What is inheritance?") == "What is inheritance?"
    long_q = "Can you please explain all types of inheritance in Java with detailed code examples and diagrams?"
    titled = _auto_title(long_q)
    assert len(titled) <= 52
    assert titled.endswith("...")


def test_citation_includes_excerpt_and_neighbor_context():
    chunks = [
        {
            "chunk_id": 77,
            "score": 0.88,
            "content": "Inheritance lets a child class acquire properties from a parent class.",
            "prev_context": "Object-Oriented Programming introduces four pillars.",
            "next_context": "Polymorphism allows one interface with multiple forms.",
            "metadata": {"source_name": "unit3.pdf", "page_number": 2},
        }
    ]
    parsed = parse_and_validate_citations("Inheritance reuses parent attributes [77].", chunks)
    assert len(parsed["valid_citations"]) == 1
    cite = parsed["valid_citations"][0]
    assert cite["chunk_id"] == 77
    assert "acquire properties" in cite["excerpt"]
    assert "four pillars" in cite["prev_context"]
    assert "Polymorphism" in cite["next_context"]


def test_workspace_chat_thread_lifecycle_and_history_persistence():
    db = _make_sqlite_session()
    src = Source(id=1, tenant_id=1, source_type="file", name="notes.pdf")
    db.add(src)
    db.commit()

    auth = SimpleNamespace(tenant_id=1, user_id=1, role="owner", auth_method="session")

    # 1. Create thread
    t_res = create_thread(ThreadCreateRequest(scope_mode="all"), auth=auth, db=db)
    tid = t_res["id"]
    assert t_res["title"] == "New Chat"

    # 2. Send greeting -> fast-path persists both messages & auto-titles
    greet_res = send_thread_message(tid, SendMessageRequest(message="hi"), auth=auth, db=db)
    assert greet_res["thread_title"] == "hi"
    assert "RAGIFY Workspace AI" in greet_res["assistant_message"]["content"]

    # 3. Send real question -> mocked execute_query receives prior history
    fake_answer = {
        "answer": "Inheritance allows subclassing [5].",
        "citations": [{"chunk_id": 5, "source_name": "notes.pdf", "excerpt": "Inheritance allows subclassing."}],
        "status": "answered",
    }
    with patch("routers.workspace_chat.execute_query", return_value=fake_answer) as mock_eq:
        q_res = send_thread_message(
            tid,
            SendMessageRequest(message="what is inheritance?"),
            auth=auth,
            db=db,
        )
        assert q_res["assistant_message"]["status"] == "answered"
        assert mock_eq.call_args.kwargs["history"][0]["content"] == "hi"

    # 4. Reload thread -> all 4 messages persisted for resuming later
    loaded = get_thread(tid, auth=auth, db=db)
    assert len(loaded["messages"]) == 4

    # 5. Rename & delete
    upd = update_thread(tid, ThreadUpdateRequest(title="Java Inheritance Study"), auth=auth, db=db)
    assert upd["title"] == "Java Inheritance Study"
    assert len(list_threads(auth=auth, db=db)) == 1

    delete_thread(tid, auth=auth, db=db)
    assert len(list_threads(auth=auth, db=db)) == 0
