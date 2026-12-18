import pytest
from fastapi.testclient import TestClient

import app.interview as iv
from app.main import app

client = TestClient(app)
JOB = {"title": "Software Engineer", "company": "Stripe"}


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    iv._counts.clear()
    calls = []

    def fake(system, messages, schema, effort, max_tokens):
        calls.append({"system": system, "messages": messages, "schema": schema, "effort": effort})
        if schema is iv.FEEDBACK_SCHEMA:
            return {"score": 14, "headline": "Good start.", "strengths": ["Clear"], "improve": ["More numbers"], "answers": []}
        return {"say": "Hi, I'm Ava. Tell me about yourself.", "end": False}

    monkeypatch.setattr(iv, "ask_claude", fake)
    return calls


def test_start_and_follow_up(fresh):
    r = client.post("/interview/reply", json={"job": JOB, "minutes": 15, "name": "Priya"})
    assert r.status_code == 200, r.text
    assert r.json() == {"say": "Hi, I'm Ava. Tell me about yourself.", "end": False}
    first = fresh[0]
    assert "Stripe" in first["system"] and "15-minute" in first["system"]
    assert first["messages"][0]["role"] == "user" and "Priya" in first["messages"][0]["content"]
    assert first["messages"][-1]["role"] == "system" and first["effort"] == "low"

    turns = [{"role": "interviewer", "text": "Tell me about yourself."},
             {"role": "student", "text": "I built a chatbot with RAG in Python."}]
    r = client.post("/interview/reply", json={"job": JOB, "turns": turns, "minutes": 15, "elapsed_seconds": 840})
    assert r.status_code == 200
    msgs = fresh[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "system"]
    assert "nearly up" in msgs[-1]["content"]


def test_time_notes():
    assert "Time used: 5 of 20" in iv._time_note(20, 300)
    assert "nearly up" in iv._time_note(20, 18 * 60)
    assert "say goodbye now" in iv._time_note(20, 22 * 60)


def test_must_wait_for_student():
    r = client.post("/interview/reply", json={"job": JOB, "turns": [{"role": "interviewer", "text": "Hi"}]})
    assert r.status_code == 422


def test_daily_limit():
    for _ in range(iv.LIMITS["start"]):
        assert client.post("/interview/reply", json={"job": JOB}).status_code == 200
    r = client.post("/interview/reply", json={"job": JOB})
    assert r.status_code == 429 and "limit" in r.json()["detail"]


def test_feedback_score_is_kept_in_range(fresh):
    turns = [{"role": "interviewer", "text": "Tell me about yourself."}, {"role": "student", "text": "I study CS."}]
    r = client.post("/interview/feedback", json={"job": JOB, "turns": turns})
    assert r.status_code == 200 and r.json()["score"] == 10
    assert "Student: I study CS." in fresh[0]["messages"][0]["content"] and fresh[0]["effort"] == "medium"


def test_feedback_needs_an_answer():
    r = client.post("/interview/feedback", json={"job": JOB, "turns": [{"role": "interviewer", "text": "a"}, {"role": "interviewer", "text": "b"}]})
    assert r.status_code == 422


def test_without_key_says_not_set_up(monkeypatch):
    monkeypatch.undo()  # the real ask_claude
    monkeypatch.setattr(iv, "get_settings", lambda: type("S", (), {"anthropic_api_key": "", "use_supabase": False})())
    r = client.post("/interview/reply", json={"job": JOB})
    assert r.status_code == 503 and "set up" in r.json()["detail"]


def test_login_required_with_accounts(monkeypatch):
    monkeypatch.setattr(iv, "get_settings", lambda: type("S", (), {"use_supabase": True, "supabase_url": "https://x.supabase.co", "supabase_service_key": "k"})())
    r = client.post("/interview/reply", json={"job": JOB})
    assert r.status_code == 401
