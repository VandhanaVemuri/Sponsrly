import threading

from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)
SEARCH = {"sponsor_only": False, "hide_blocked": False, "resume_text": "Python developer. SQL, React."}


def test_jobs_come_first_and_scores_when_posts_are_read(monkeypatch):
    ready = threading.Event()
    monkeypatch.setattr(main, "_posts_read", ready)
    monkeypatch.setattr(main, "_reading", threading.Lock())
    monkeypatch.setattr(main, "MATCH_WAIT", 0.01)

    with main._reading:  # still reading the posts
        early = client.post("/jobs/search", json=SEARCH).json()
    assert early["match_pending"] and early["jobs"]
    assert all("match" not in j for j in early["jobs"])

    ready.set()
    later = client.post("/jobs/search", json=SEARCH).json()
    assert not later["match_pending"]
    assert later["total"] == early["total"]
    assert all("match" in j for j in later["jobs"])


def test_search_without_resume_is_never_pending():
    assert not client.post("/jobs/search", json={}).json()["match_pending"]
