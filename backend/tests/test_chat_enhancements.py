"""
tests/test_chat_enhancements.py — Unit tests for:
1. Conversational greeting / small-talk fast-path (and ensuring real questions are NOT bypassed)
2. Multi-turn query contextualization & <conversation_history> prompt injection
3. Short definitional query evidence gate ("what is inheritance")
4. Markdown + Mermaid diagram formatting instructions in prompt
"""

import pytest
from routers.public_chat import detect_conversational_intent
from generation.answer import contextualize_search_query, build_rag_prompt, strip_leading_greeting
from retrieval.pipeline import evaluate_evidence_gate


def test_greeting_detection_matches_pure_greetings_only():
    assert detect_conversational_intent("hi", "StudyBot") is not None
    assert detect_conversational_intent("Hello!", "StudyBot") is not None
    assert detect_conversational_intent("Good morning", "StudyBot") is not None
    assert detect_conversational_intent("thanks a lot", "StudyBot") is not None
    assert detect_conversational_intent("bye", "StudyBot") is not None

    # Must NEVER intercept real questions
    assert detect_conversational_intent("hi, what is inheritance?", "StudyBot") is None
    assert detect_conversational_intent("what is inheritance", "StudyBot") is None
    assert detect_conversational_intent("tell me about inheritance", "StudyBot") is None


def test_contextualize_search_query_carries_previous_topic():
    history = [
        {"role": "user", "content": "tell me about inheritance"},
        {"role": "assistant", "content": "Inheritance allows a class to acquire properties..."},
    ]
    rewritten = contextualize_search_query("explain it with a diagram", history)
    assert "inheritance" in rewritten.lower()
    assert "diagram" in rewritten.lower()

    # Unrelated full question should not be polluted unnecessarily
    standalone = contextualize_search_query("what are the differences between polymorphism and encapsulation in OOP", history)
    assert standalone == "what are the differences between polymorphism and encapsulation in OOP"


def test_build_rag_prompt_includes_history_and_diagram_rules():
    history = [
        {"role": "user", "content": "What is inheritance?"},
        {"role": "assistant", "content": "Inheritance lets a subclass reuse parent class members [10]."},
    ]
    chunks = [
        {
            "chunk_id": 10,
            "source_id": 1,
            "content": "Inheritance is an OOP mechanism where a child class inherits attributes from a parent class.",
            "metadata": {"source_name": "OOP_Notes.pdf", "page_number": 4},
        }
    ]
    prompt = build_rag_prompt("draw a diagram for it", chunks, history=history)
    assert "<conversation_history>" in prompt
    assert "User: What is inheritance?" in prompt
    assert "```mermaid" in prompt


def test_evidence_gate_exact_term_guard_for_short_definitional_query():
    # Simulates "what is inheritance" where dense cosine is 0.25 (< 0.30) and BM25 is 0.38 (< 0.50),
    # but "inheritance" is an exact matched_term in the chunk.
    candidates = [
        {
            "chunk_id": 10,
            "score": 0.03,
            "signals": {
                "dense_score": 0.25,
                "lexical_score": 0.38,
                "matched_terms": ["inheritance"],
            },
        }
    ]
    res = evaluate_evidence_gate("hybrid", candidates, min_score=0.30, min_bm25=0.50, min_rerank=0.50)
    assert res["passed"] is True
    assert res["signal"] == "exact_term_and_dense"

    # Without any exact matched term and low dense score, it must still fail
    no_match_candidates = [
        {
            "chunk_id": 11,
            "score": 0.01,
            "signals": {
                "dense_score": 0.18,
                "lexical_score": 0.0,
                "matched_terms": [],
            },
        }
    ]
    res_fail = evaluate_evidence_gate("hybrid", no_match_candidates, min_score=0.30, min_bm25=0.50, min_rerank=0.50)
    assert res_fail["passed"] is False


def test_strip_leading_greeting_removes_hello_boilerplate():
    assert (
        strip_leading_greeting("Hello! Based on the provided context, inheritance is...")
        == "Based on the provided context, inheritance is..."
    )
    assert (
        strip_leading_greeting("Hello! I'd be happy to help you with that. Here are the details:")
        == "Here are the details:"
    )
    assert (
        strip_leading_greeting("Inheritance allows a class to reuse properties [7192].")
        == "Inheritance allows a class to reuse properties [7192]."
    )
