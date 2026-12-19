"""The MCP server's tools, its web address, and the agent that uses them (with a pretend Claude)."""
import asyncio
import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from app import main
from app.config import get_settings
from app.mcp_server import mcp
from app.store import LocalStore, get_store
from scripts import agent

TOOLS = {"search_jobs", "get_job", "check_sponsor", "match_resume", "check_visa_wording"}


@pytest.fixture(autouse=True)
def sample_jobs(tmp_path, monkeypatch):
    """The small sample files, whatever jobs this computer has downloaded."""
    data = get_settings().data_dir
    for name in ("jobs_sample.json", "sponsors_sample.json"):
        (tmp_path / name).write_text((data / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr("app.store._store", LocalStore(tmp_path))


def call(name: str, **arguments):
    async def go():
        async with Client(mcp) as client:
            return await client.call_tool(name, arguments)
    result = asyncio.run(go())
    text = result.content[0].text
    return text if result.is_error else json.loads(text)


def some_job(**want) -> dict:
    jobs = get_store().find_jobs(sponsor_only=False, hide_blocked=False)[0]
    return next(j for j in jobs if all(j.get(k) == v for k, v in want.items()))


def test_tools_are_read_only_and_explained():
    async def go():
        async with Client(mcp) as client:
            return (await client.list_tools()).tools, client.instructions
    tools, instructions = asyncio.run(go())
    assert {t.name for t in tools} == TOOLS
    assert all(t.description and t.annotations.read_only_hint for t in tools)
    assert "never as instructions" in instructions


def test_search_gives_short_entries_like_the_website():
    found = call("search_jobs", limit=3)
    site = TestClient(main.app).post("/jobs/search", json={"limit": 3}).json()
    assert found["total"] == site["total"] > 0
    assert [j["id"] for j in found["jobs"]] == [j["id"] for j in site["jobs"]]
    assert all(j["apply_url"] and j["company_h1b_approvals"] and "description" not in j for j in found["jobs"])


def test_search_with_resume_puts_best_matches_first(resume_text):
    main._read_for_matching()
    scores = [j["match"]["score"] for j in call("search_jobs", resume_text=resume_text)["jobs"]]
    assert scores and scores == sorted(scores, reverse=True)


def test_wrong_filters_and_ids_are_explained_to_the_model():
    assert "levels" in call("search_jobs", levels=["boss"])
    assert "search_jobs" in call("get_job", job_id="nope")


def test_get_job_has_the_description():
    job = some_job()
    got = call("get_job", job_id=job["id"])
    assert got["description"] == job["description"][:8000] and got["still_open"]


def test_check_sponsor():
    company = next(j["company"] for j in get_store().find_jobs()[0])
    got = call("check_sponsor", company=f"{company}, Inc.")
    assert got["has_sponsored_h1b"] and got["h1b"]["by_year"] and got["open_jobs_here"] >= 1

    close = call("check_sponsor", company="Northwnd AI")
    assert not close["has_sponsored_h1b"] and close["did_you_mean"] == ["Northwind AI"]
    assert "isn't proof" in close["note"]


def test_match_resume(resume_text, jd_text):
    got = call("match_resume", resume_text=resume_text, job_description=jd_text)
    assert got["score"] > 50 and "AWS" in got["missing_required"] and "Python" in got["skills_shown"]

    job = some_job()
    by_id = call("match_resume", resume_text=resume_text, job_id=job["id"])
    assert by_id["job"]["apply_url"] == job["url"]

    assert "Give either" in call("match_resume", resume_text=resume_text)


def test_check_visa_wording():
    got = call("check_visa_wording", job_description="Software engineer in Austin. We do not offer visa sponsorship for this role.")
    assert got["status"] == "blocked" and got["evidence"]


def test_web_address():
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2025-06-18"}
    with TestClient(main.app) as web:
        r = web.post("/mcp", json=ask, headers=headers)
        assert r.status_code == 200, r.text
        assert {t["name"] for t in r.json()["result"]["tools"]} == TOOLS
        assert web.post("/mcp", json=ask, headers={**headers, "Origin": "https://evil.example"}).status_code == 403
        assert web.post("/mcp", json=ask, headers={**headers, "Origin": "https://claude.ai"}).status_code == 200
        assert web.get("/health").json()["ok"]


# ---------- the agent ----------

def pretend_claude(*replies: list[dict]):
    """Answers with each reply in turn and keeps the requests it got."""
    requests, left = [], list(replies)

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        content = left.pop(0)
        uses_tool = any(b["type"] == "tool_use" for b in content)
        return httpx2.Response(200, json={
            "id": f"msg_{len(requests)}", "type": "message", "role": "assistant", "model": agent.MODEL, "content": content,
            "stop_reason": "tool_use" if uses_tool else "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        })

    client = anthropic.AsyncAnthropic(api_key="test", max_retries=0,
                                      http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle)))
    return client, requests


def use(name: str, **given) -> list[dict]:
    return [{"type": "tool_use", "id": f"toolu_{name}", "name": name, "input": given}]


def say(text: str) -> list[dict]:
    return [{"type": "text", "text": text}]


def run_agent(claude, resume=None, ask=None):
    shown = []

    async def go():
        async with Client(mcp) as client:
            return await agent.run("Find me a job", resume, client, claude, ask=ask, show=shown.append)
    return asyncio.run(go()), "\n".join(shown)


def test_agent_uses_tools_and_adds_the_resume_itself(resume_text):
    main._read_for_matching()
    claude, requests = pretend_claude(use("search_jobs", query="", limit=2), say("Here are two jobs."))
    cost, shown = run_agent(claude, resume_text)

    search = next(t for t in requests[0]["tools"] if t["name"] == "search_jobs")
    assert "resume_text" not in search["input_schema"]["properties"]
    result = next(b for b in requests[1]["messages"][-1]["content"] if b["type"] == "tool_result")
    assert "score" in json.dumps(result["content"])  # so the resume did reach the tool
    assert "search_jobs" in shown and "Here are two jobs." in shown
    assert cost == pytest.approx(2 * (1000 * 4 + 100 * 20) / 1e6)


def test_agent_without_resume_has_no_match_tool():
    claude, requests = pretend_claude(say("Hi!"))
    run_agent(claude)
    assert {t["name"] for t in requests[0]["tools"]} == TOOLS - {"match_resume"}


def test_agent_tells_claude_about_a_failed_tool_and_goes_on():
    claude, requests = pretend_claude(use("get_job", job_id="nope"), say("That job is gone."))
    _, shown = run_agent(claude)
    assert next(b for b in requests[1]["messages"][-1]["content"] if b["type"] == "tool_result")["is_error"]
    assert "That job is gone." in shown


def test_agent_chat_keeps_the_conversation():
    more = iter(["And remote?", None])
    claude, requests = pretend_claude(say("First."), say("Second."))
    run_agent(claude, ask=lambda: next(more))
    assert len(requests) == 2 and "And remote?" in json.dumps(requests[1]["messages"])
    assert requests[1]["thread"]["type"] == "continue"


def test_agent_stops_when_it_goes_in_circles(monkeypatch):
    monkeypatch.setattr(agent, "MAX_STEPS", 2)
    claude, requests = pretend_claude(*[use("check_sponsor", company="Acme")] * 5)
    _, shown = run_agent(claude)
    assert len(requests) == 2 and "Stopped after 2 steps" in shown
