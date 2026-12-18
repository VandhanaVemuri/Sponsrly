"""Ranking and paging over all matching jobs, for both stores."""

import json
import threading
from datetime import datetime, timedelta, timezone

import httpx
from fastapi.testclient import TestClient

import app.main as main
from app.config import Settings
from app.store import LocalStore, SupabaseStore

client = TestClient(main.app)


def make_jobs(n):
    return [{
        "id": f"x:{i:04}", "source": "x", "company": "Acme", "company_key": "acme", "title": f"Job {i}", "url": "",
        "description": "Requirements\n- Python, SQL and PyTorch" if i == 0 else "Requirements\n- Terraform and Scala",
        "posted_at": f"2026-01-01T00:{i // 60:02}:{i % 60:02}", "is_us": True, "active": True,
        "sponsorship_status": "unclear", "h1b_total_approvals": 5, "skills": [],
    } for i in range(n)]


def use_jobs(monkeypatch, tmp_path, jobs):
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    store = LocalStore(tmp_path)
    monkeypatch.setattr(main, "get_store", lambda: store)


def search(**body):
    return client.post("/jobs/search", json=body).json()


def test_best_match_first_even_when_oldest(monkeypatch, tmp_path, resume_text):
    use_jobs(monkeypatch, tmp_path, make_jobs(75))  # job 0 fits best and is the oldest
    r = search(resume_text=resume_text)
    assert r["jobs"][0]["id"] == "x:0000" and r["count"] == 30 and r["total"] == 75


def test_pages_cover_every_job_once(monkeypatch, tmp_path, resume_text):
    use_jobs(monkeypatch, tmp_path, make_jobs(75))
    for extra in ({}, {"resume_text": resume_text}):
        ids = [j["id"] for offset in (0, 30, 60) for j in search(offset=offset, **extra)["jobs"]]
        assert len(ids) == 75 == len(set(ids))


def test_searching_does_not_change_cached_jobs(monkeypatch, tmp_path, resume_text):
    use_jobs(monkeypatch, tmp_path, make_jobs(3))
    first = search(resume_text=resume_text)
    assert search(resume_text=resume_text) == first
    assert "match" not in search()["jobs"][0]
    assert client.get("/jobs/x:0000").json()["description"]


def test_supabase_reads_all_pages_once():
    rows, calls = make_jobs(2300), []

    def handler(request):
        calls.append(request)
        p = request.url.params
        after = p.get("id", "gt.").removeprefix("gt.")
        return httpx.Response(200, json=[r for r in rows if r["id"] > after][: int(p["limit"])])

    store = SupabaseStore(Settings(supabase_url="http://db.test", supabase_service_key="test"))
    store.client = httpx.Client(transport=httpx.MockTransport(handler))
    assert len(store.search_jobs()) == 2300
    assert store.search_jobs(q="job 2299")[0]["id"] == "x:2299"
    assert len(calls) == 3  # second search used the cached copy


def refresh(store):
    store._next_check = 0
    store.search_jobs()  # starts the check in the background
    store._refresher.join(5)


def test_supabase_picks_up_only_changes():
    rows, calls, down = make_jobs(3), [], []

    def handler(request):
        calls.append(request.url.params)
        if down:
            return httpx.Response(500)
        return httpx.Response(200, json=rows)

    store = SupabaseStore(Settings(supabase_url="http://db.test", supabase_service_key="test"))
    store.client = httpx.Client(transport=httpx.MockTransport(handler))
    ids = lambda: sorted(j["id"] for j in store.search_jobs())  # noqa: E731
    assert ids() == ["x:0000", "x:0001", "x:0002"]

    new = {**rows[0], "id": "x:0009"}
    rows = [{**rows[1], "active": False}, new]  # what changed: one closed, one new
    refresh(store)
    assert ids() == ["x:0000", "x:0002", "x:0009"]
    assert calls[-1]["fetched_at"].startswith("gte.") and "active" not in calls[-1]

    down.append(True)  # database trouble: keep showing the last jobs
    refresh(store)
    assert ids() == ["x:0000", "x:0002", "x:0009"]


def test_searches_do_not_wait_for_the_refresh():
    rows, answer, calls = make_jobs(2), threading.Event(), []

    def handler(request):
        calls.append(request)
        if len(calls) > 1:
            answer.wait(5)  # a very slow database
        return httpx.Response(200, json=rows)

    store = SupabaseStore(Settings(supabase_url="http://db.test", supabase_service_key="test"))
    store.client = httpx.Client(transport=httpx.MockTransport(handler))
    assert len(store.search_jobs()) == 2
    rows = make_jobs(3)
    store._next_check = 0
    assert [len(store.search_jobs()) for _ in range(3)] == [2, 2, 2]  # the current list, right away
    assert store._refresher.is_alive()
    answer.set()
    store._refresher.join(5)
    assert len(store.search_jobs()) == 3
    assert len(calls) == 2  # one check, not one per search


def test_senior_jobs_lowered_only_with_little_experience(monkeypatch, tmp_path):
    jobs = make_jobs(2)
    for j, level in zip(jobs, ("senior", "mid")):
        j["description"], j["level"] = "Requirements\n- Python and SQL", level
    use_jobs(monkeypatch, tmp_path, jobs)
    resume = "Experience\nEngineer, {} - Dec 2024\n- Built Python and SQL tools"
    new = {j["level"]: j["match"] for j in search(resume_text=resume.format("Jul 2024"))["jobs"]}
    assert new["mid"]["senior_penalty"] == 0
    assert new["senior"]["score"] == new["mid"]["score"] - new["senior"]["senior_penalty"] < new["mid"]["score"]
    experienced = {j["level"]: j["match"]["score"] for j in search(resume_text=resume.format("Jan 2018"))["jobs"]}
    assert experienced["senior"] == experienced["mid"]


def test_exclude_ids(monkeypatch, tmp_path):
    use_jobs(monkeypatch, tmp_path, make_jobs(3))
    r = search(exclude_ids=["x:0001"])
    assert r["total"] == 2 and "x:0001" not in [j["id"] for j in r["jobs"]]


def test_posted_within_days(monkeypatch, tmp_path):
    jobs = make_jobs(5)
    now = datetime.now(timezone.utc)
    india = timezone(timedelta(hours=5, minutes=30))
    for j, t in zip(jobs, (now - timedelta(hours=2), (now - timedelta(hours=23)).astimezone(india), now - timedelta(days=3),
                           now - timedelta(days=20), None)):
        j["posted_at"] = t and t.isoformat()
    use_jobs(monkeypatch, tmp_path, jobs)
    totals = {d: search(posted_within_days=d)["total"] for d in (1, 7, 30)}
    assert totals == {1: 2, 7: 3, 30: 4}
    assert [j["id"][-1] for j in search()["jobs"]] == ["0", "1", "2", "3", "4"]  # newest first, no date last


def test_supabase_sponsors_are_remembered():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=[{"employer_key": "acme", "total_approvals": 5}])

    store = SupabaseStore(Settings(supabase_url="http://db.test", supabase_service_key="test"))
    store.client = httpx.Client(transport=httpx.MockTransport(handler))
    for _ in range(2):
        assert list(store.sponsors(["acme", "unknown"])) == ["acme"]
    assert store.sponsors([]) == {} and len(calls) == 1


def test_one_or_several_levels(monkeypatch, tmp_path):
    jobs = make_jobs(3)
    for j, level in zip(jobs, ("internship", "entry", "senior")):
        j["level"] = level
    use_jobs(monkeypatch, tmp_path, jobs)
    totals = [search(level=v)["total"] for v in ("internship", ["internship"], ["internship", "entry"], [], None)]
    assert totals == [1, 1, 2, 3, 3]
