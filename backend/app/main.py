from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.routing import Route

from app.config import get_settings
from app.core.ats import run_ats
from app.core.matcher import ResumeProfile, fit_label, job_profile, match, match_profiles, resume_profile, senior_penalty
from app.core.parsers import ParsedResume, UnsupportedFile, parse_resume, split_sections
from app.core.search import also_searched
from app.core.sponsorship import check_sponsorship
from app.sources.perm import green_cards
from app.interview import router as interview_router
from app.core.visa import Visa, everify_companies, fits, visa_info
from app.store import get_store, posted_within

settings = get_settings()


# One search at a time. Each needs the whole processor anyway, and many at once ran a small server out of memory.
_searching = threading.Lock()
_reading = threading.Lock()  # held while reading all job posts to compare them with a resume
_posts_read = threading.Event()  # set when that is done
MATCH_WAIT = 2  # seconds a search waits for it before answering without match scores


def _warm_up() -> None:
    """Read every job description once at startup, so the first student doesn't wait for it."""
    try:
        jobs, _ = get_store().find_jobs(sponsor_only=False, hide_blocked=False)
        get_store().sponsors(sorted({j["company_key"] for j in jobs if j.get("company_key")}))
        _read_all(jobs, visa_info)
        _read_for_matching()
    except Exception:  # searches still work, the first one is just slower
        logging.getLogger("uvicorn.error").exception("Could not prepare jobs at startup")


def _read_all(jobs: list[dict], read: Callable) -> None:
    for j in jobs:
        while _searching.locked():  # students first
            time.sleep(0.05)
        read(j.get("description") or "")


def _read_for_matching() -> None:
    """Takes a few minutes on a small server right after it starts. Later there is nothing left to do:
    the results are kept, and the few jobs added since are read during the search."""
    with _reading:
        if not _posts_read.is_set():
            _read_all(get_store().find_jobs(sponsor_only=False, hide_blocked=False)[0], job_profile)
            _posts_read.set()


def can_match(wait: float | None = None) -> bool:
    """Whether every job post has been read, so resumes can be compared with them. Waits a little for it."""
    if not _posts_read.is_set() and not _reading.locked():  # the startup run failed or hasn't come this far
        threading.Thread(target=_read_for_matching, daemon=True).start()
    return _posts_read.wait(MATCH_WAIT if wait is None else wait)


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.mcp_server import mcp, web_app  # here, because it uses this module

    threading.Thread(target=_warm_up, daemon=True).start()
    web_app()
    async with mcp.session_manager.run():
        app.state.mcp = mcp.session_manager
        yield


class McpEndpoint:
    """The address MCP clients such as Claude connect to. See app/mcp_server.py for the tools."""

    async def __call__(self, scope, receive, send) -> None:
        await app.state.mcp.handle_request(scope, receive, send)


app = FastAPI(title="sponsrly API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(interview_router)
app.router.routes.append(Route("/mcp", endpoint=McpEndpoint()))


def _read_resume(file: UploadFile) -> ParsedResume:
    data = file.file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")
    try:
        return parse_resume(file.filename or "resume", data)
    except UnsupportedFile as e:
        raise HTTPException(415, str(e))
    except Exception:
        raise HTTPException(422, "Could not read this file. Try exporting it again as a PDF.")


def _match_dict(resume: ParsedResume, jd: str) -> dict:
    m = match(resume.text, jd, resume.sections)
    return {
        "score": m.score, "label": m.label, "summary": m.summary,
        "breakdown": {"keywords": m.keywords, "similarity": m.similarity, "requirements": m.requirements},
        "skills": [s.__dict__ for s in m.skills],
        "details": m.details,
    }


@app.get("/health")
async def health():  # async, so it answers even when every worker thread is busy
    return {"ok": True, "store": "supabase" if settings.use_supabase else "local"}


@app.post("/analyze")
def analyze(resume: UploadFile = File(...), job_description: str = Form(..., min_length=50)):
    """Upload a resume + paste a job description -> match score, ATS check, visa check."""
    parsed = _read_resume(resume)
    sp = check_sponsorship(job_description)
    return {
        "match": _match_dict(parsed, job_description),
        "ats": run_ats(parsed, job_description),
        "sponsorship": sp.__dict__,
        "resume": {"sections": parsed.section_names, "pages": parsed.pages, "words": len(parsed.text.split())},
        "resume_text": parsed.text,  # the frontend keeps this so job lists can show match scores
    }


@app.post("/ats")
def ats_only(resume: UploadFile = File(...), job_description: str | None = Form(None)):
    parsed = _read_resume(resume)
    return run_ats(parsed, job_description)


class JobSearch(BaseModel):
    q: str = ""
    sponsor_only: bool = True
    hide_blocked: bool = True
    visa: Visa | None = None  # when set, used instead of sponsor_only and hide_blocked
    level: str | list[str] | None = None  # one level, or any of several
    remote: bool | None = None
    limit: int = Field(30, ge=1, le=100)
    offset: int = Field(0, ge=0)
    resume_text: str | None = Field(None, max_length=60_000)
    posted_within_days: int | None = Field(None, ge=1, le=365)
    exclude_ids: list[str] = Field(default_factory=list, max_length=5000)  # e.g. jobs already applied to


def attach_sponsors(jobs: list[dict]) -> list[dict]:
    keys = sorted({j.get("company_key", "") for j in jobs if j.get("company_key")})
    sp = get_store().sponsors(keys)
    for j in jobs:
        j["h1b"] = sp.get(j.get("company_key", ""))
        j["green_card"] = green_cards(j.get("company_key", ""))
    return jobs


@app.post("/jobs/search")
def search_jobs(body: JobSearch):
    match_pending = bool(body.resume_text) and not can_match()
    if match_pending:
        body.resume_text = None  # show the jobs now; the page asks again for the scores
    with _searching:
        page, total, understood = _search(body)
    attach_sponsors(page)
    for j in page:
        j["visa_accepts"] = sorted(visa_info(j.get("description") or "").accepts)
        j.pop("description", None)  # keep list responses small
    return {"jobs": page, "count": len(page), "total": total, "also_searched": understood,
            "match_pending": match_pending}


def _search(body: JobSearch) -> tuple[list[dict], int, list[str]]:
    """One page of jobs (copies, safe to change), how many there are in all, and the full names behind short forms."""
    store = get_store()
    jobs, ranks = store.find_jobs(
        q=body.q, sponsor_only=body.sponsor_only and not body.visa, hide_blocked=body.hide_blocked and not body.visa,
        level=body.level, remote=body.remote,
    )
    if body.visa:
        # Look at all jobs, not just the ones found: any post can tell us the company uses E-Verify.
        everify = everify_companies(store.find_jobs(sponsor_only=False, hide_blocked=False)[0]) if body.visa == "stem_opt" else set()
        jobs = [j for j in jobs if fits(j, body.visa, everify)]
    if body.posted_within_days:
        jobs = posted_within(jobs, body.posted_within_days)
    if body.exclude_ids:
        hidden = set(body.exclude_ids)
        jobs = [j for j in jobs if j["id"] not in hidden]

    resume, scores = None, {}
    if body.resume_text:
        # Rank every matching job, then cut the page: the best match is often not among the newest.
        resume = resume_profile(body.resume_text, split_sections(body.resume_text))
        scores = {j["id"]: score_job(resume, j)["score"] for j in jobs}
        jobs.sort(key=lambda j: (ranks.get(j["id"], 0), -scores[j["id"]]))

    page = [dict(j) for j in jobs[body.offset: body.offset + body.limit]]
    for j in page:
        if ranks:
            j["search_rank"] = ranks[j["id"]]
        if resume:
            j["match"] = score_job(resume, j)
    return page, len(jobs), also_searched(body.q, {j["company"] for j in jobs})


def score_job(resume: ResumeProfile, job: dict) -> dict:
    m = match_profiles(resume, job_profile(job.get("description") or ""))
    penalty = min(m.score, senior_penalty(job.get("level"), resume.years))
    score = m.score - penalty
    return {"score": score, "label": fit_label(score), "senior_penalty": penalty,
            "missing": [s.skill for s in m.skills if s.required and s.status == "missing"][:4]}


@app.get("/jobs/{job_id:path}")
def get_job(job_id: str):
    job = get_store().get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return attach_sponsors([job])[0]
