import io

from docx import Document
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _docx(text: str) -> bytes:
    d = Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_health():
    assert client.get("/health").json()["ok"] is True


def test_analyze_docx(resume_text, jd_text):
    r = client.post("/analyze", files={"resume": ("resume.docx", _docx(resume_text))},
                    data={"job_description": jd_text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert 0 <= body["match"]["score"] <= 100
    assert body["ats"]["checks"]
    assert body["sponsorship"]["status"] in {"blocked", "friendly", "unclear"}


def test_analyze_rejects_images():
    r = client.post("/analyze", files={"resume": ("me.png", b"\x89PNG")},
                    data={"job_description": "x" * 60})
    assert r.status_code == 415


def test_search_hides_blocked_and_scores(resume_text, monkeypatch):
    monkeypatch.setattr("app.main.MATCH_WAIT", 120)  # the local job file can be large
    r = client.post("/jobs/search", json={"resume_text": resume_text})
    jobs = r.json()["jobs"]
    assert jobs and all(j["sponsorship_status"] != "blocked" for j in jobs)
    assert all("match" in j and "description" not in j for j in jobs)
    assert jobs == sorted(jobs, key=lambda j: j["match"]["score"], reverse=True)
    assert jobs[0]["h1b"]["total_approvals"] > 0


def test_get_job_with_sponsor():
    first = client.post("/jobs/search", json={}).json()["jobs"][0]
    r = client.get(f"/jobs/{first['id']}")
    assert r.status_code == 200 and r.json()["h1b"]["by_year"]
