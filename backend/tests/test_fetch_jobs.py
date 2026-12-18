import json

import httpx
import pytest

from app.config import Settings
from app.store import LocalStore, SupabaseStore
from scripts import fetch_jobs

ROWS = [{"company": "Acme", "ats": "greenhouse", "token": "acme"}, {"company": "Beta", "ats": "ashby", "token": "beta"}]


def gh(id, title="Engineer", place="Boston, MA"):
    return {"id": id, "title": title, "location": {"name": place}, "absolute_url": "http://a", "content": "Python",
            "first_published": "2026-12-01T00:00:00Z"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A local store and two fake company boards. Set boards[...] to a status code to make a board fail."""
    monkeypatch.setattr(fetch_jobs, "RETRY_AFTER", 0)
    store = LocalStore(tmp_path)
    boards = {"acme": {"jobs": [gh(1), gh(2)]},
              "beta": {"jobs": [{"id": "b1", "title": "Analyst", "location": "New York, NY", "descriptionPlain": "SQL"}]}}

    def handler(request):
        b = boards[request.url.path.removesuffix("/jobs").rsplit("/", 1)[-1]]
        return httpx.Response(b) if isinstance(b, int) else httpx.Response(200, json=b)

    client = httpx.Client(transport=httpx.MockTransport(handler))

    def run():
        s = fetch_jobs.update(store, ROWS, client)
        return s["new"], s["updated"], s["closed"], s["failed"]

    run.store, run.boards = store, boards
    run.open = lambda: {j["id"] for j in store.search_jobs(sponsor_only=False)}
    return run


def test_second_run_saves_nothing(world):
    assert world() == (3, 0, 0, 0)
    before = world.store.jobs_path.stat().st_mtime_ns
    assert world() == (0, 0, 0, 0)
    assert world.store.jobs_path.stat().st_mtime_ns == before


def test_new_edited_closed_and_reopened(world):
    world()
    world.boards["acme"] = {"jobs": [gh(1, "Senior Engineer"), gh(3), gh(4, place="London, UK")]}
    assert world() == (1, 1, 1, 0)  # 3 is new, 1 was edited, 2 closed, London is ignored
    assert world.open() == {"greenhouse:acme:1", "greenhouse:acme:3", "ashby:beta:b1"}
    assert world.store.get_job("greenhouse:acme:1")["level"] == "senior"
    world.boards["acme"] = {"jobs": [gh(1, "Senior Engineer"), gh(2), gh(3)]}
    assert world() == (0, 1, 0, 0)  # 2 is back
    assert "greenhouse:acme:2" in world.open()


@pytest.mark.parametrize("broken", [500, 404, {"jobs": []}])
def test_broken_board_keeps_its_jobs(world, broken):
    world()
    world.boards["acme"] = broken
    world.boards["beta"]["jobs"].append({"id": "b2", "title": "Analyst II", "location": "Austin, TX"})
    assert world() == (1, 0, 0, 1)  # the other company is still updated
    assert len(world.open()) == 4


def test_jobs_are_read_again_when_rules_or_h1b_numbers_change(world, monkeypatch):
    world()
    world.store.sponsors_path.write_text(json.dumps({"acme": {"total_approvals": 9, "latest_approvals": 4}}))
    assert world() == (0, 2, 0, 0)
    monkeypatch.setattr(fetch_jobs, "RULES", "new rules")
    assert world() == (0, 3, 0, 0)


def test_supabase_saves_in_parts():
    sent = []

    def handler(request):
        sent.append((request.method, dict(request.url.params), json.loads(request.content)))
        return httpx.Response(204)

    store = SupabaseStore(Settings(supabase_url="http://db.test", supabase_service_key="test"))
    store.client = httpx.Client(transport=httpx.MockTransport(handler))
    assert store.upsert_jobs([{"id": str(i)} for i in range(1200)]) == 1200
    assert store.close_jobs([f"x:{i}" for i in range(150)]) == 150
    posts, patches = [s for s in sent if s[0] == "POST"], [s for s in sent if s[0] == "PATCH"]
    assert [len(p[2]) for p in posts] == [500, 500, 200] and all(j["fetched_at"] for p in posts for j in p[2])
    assert len(patches) == 2 and all(p[2]["active"] is False and p[2]["fetched_at"] for p in patches)
    assert patches[0][1]["id"].startswith('in.("x:0","x:1"')
