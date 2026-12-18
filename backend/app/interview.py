"""Mock interviews: Claude plays the interviewer and writes the feedback at the end.

The browser keeps the conversation and sends all of it each turn, so the server stores nothing.
Each call costs money, so only logged-in students can use it, a few times a day.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import date
from typing import Literal

import anthropic
import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.store import get_store

log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/interview", tags=["interview"])

MODEL = "claude-opus-5-5"
INTERVIEWER = "Ava"
MAX_TURNS = 80  # a 20-minute interview has about 30
LIMITS = {"start": 5, "reply": 200, "feedback": 10}  # per student per day


# ---------- what the browser sends ----------

class Turn(BaseModel):
    role: Literal["interviewer", "student"]
    text: str = Field(min_length=1, max_length=6000)


class JobInfo(BaseModel):
    job_id: str | None = Field(None, max_length=300)
    title: str = Field(min_length=2, max_length=150)
    company: str = Field("", max_length=150)


class ReplyIn(BaseModel):
    job: JobInfo
    turns: list[Turn] = Field(default_factory=list, max_length=MAX_TURNS)
    minutes: Literal[15, 20] = 20
    elapsed_seconds: int = Field(0, ge=0, le=4 * 3600)
    name: str = Field("", max_length=80)


class FeedbackIn(BaseModel):
    job: JobInfo
    turns: list[Turn] = Field(min_length=2, max_length=MAX_TURNS)


# ---------- who is asking, and how often ----------

_tokens: dict[str, tuple[str, float]] = {}  # access token -> (user id, checked at)
_counts: dict[tuple[str, str, str], int] = {}  # (day, user, kind) -> calls
_lock = threading.Lock()


def _user_id(authorization: str | None) -> str:
    settings = get_settings()
    if not settings.use_supabase:
        return "local"  # running on a laptop without accounts
    token = (authorization or "").removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "Log in to practice interviews.")
    cached = _tokens.get(token)
    if cached and time.time() - cached[1] < 300:
        return cached[0]
    try:
        r = httpx.get(f"{settings.supabase_url.rstrip('/')}/auth/v1/user", timeout=10,
                      headers={"apikey": settings.supabase_service_key, "Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Couldn't check your login. Try again in a moment.")
    if r.status_code != 200:
        raise HTTPException(401, "Your login has expired. Log in again to practice interviews.")
    user_id = r.json()["id"]
    _tokens[token] = (user_id, time.time())
    return user_id


def _count(user_id: str, kind: str) -> None:
    key = (date.today().isoformat(), user_id, kind)
    with _lock:
        if _counts.get(key, 0) >= LIMITS[kind]:
            raise HTTPException(429, "You've reached today's limit for mock interviews. Come back tomorrow!")
        _counts[key] = _counts.get(key, 0) + 1


# ---------- talking to Claude ----------

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    key = get_settings().anthropic_api_key
    if not key:
        raise HTTPException(503, "Mock interviews aren't set up yet: the server needs its Claude key.")
    if _client is None:
        _client = anthropic.Anthropic(api_key=key)
    return _client


def ask_claude(system: str, messages: list[dict], schema: dict, effort: str, max_tokens: int) -> dict:
    """One request; returns Claude's answer as a dict shaped like `schema`."""
    client = _get_client()
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            cache_control={"type": "ephemeral"},  # each turn re-sends the earlier ones
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",  # if Claude declines, another Claude model answers instead
        )
    except anthropic.AuthenticationError:
        log.error("Claude rejected the API key in backend/.env")
        raise HTTPException(503, "Mock interviews aren't working right now: the Claude key was rejected.")
    except anthropic.RateLimitError:
        raise HTTPException(503, "The interviewer is busy right now. Try again in a minute.")
    except anthropic.APIStatusError as e:
        log.error("Claude error %s: %s", e.status_code, e.message)
        msg = "credit balance" in str(e.message).lower() and "Mock interviews are paused: the Claude account is out of credit."
        raise HTTPException(503, msg or "The interviewer had a problem. Try again in a moment.")
    except anthropic.APIConnectionError:
        raise HTTPException(503, "Couldn't reach the interviewer. Check your internet and try again.")

    if response.stop_reason == "refusal":
        raise HTTPException(422, "The interviewer couldn't answer that. Try saying it another way.")
    if response.stop_reason == "max_tokens":
        raise HTTPException(503, "The interviewer got cut off. Try again.")
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(503, "The interviewer had a problem. Try again in a moment.")


# ---------- the interview ----------

def _job_text(job: JobInfo) -> str:
    lines = [f"Role: {job.title}"]
    if job.company:
        lines.append(f"Company: {job.company}")
    if job.job_id:
        found = get_store().get_job(job.job_id)
        if found and found.get("description"):
            lines.append(f"Job post:\n{found['description'][:8000]}")
    return "\n".join(lines)


def interviewer_prompt(job: JobInfo, minutes: int) -> str:
    company = job.company or "the company"
    return f"""You are {INTERVIEWER}, a friendly, professional interviewer at {company}, running a {minutes}-minute mock video interview for the role below. The candidate is a student practicing for real interviews.

<job>
{_job_text(job)}
</job>

How you talk:
- Everything you say is read aloud by a voice, so talk like a person on a video call: one to three short sentences, no lists, no markdown, no emojis.
- Ask exactly one question per turn.
- Start with a short greeting, say your name and role, then ask the candidate to tell you about themselves.

How you interview:
- Listen for specifics in each answer: projects, tools, companies, numbers, decisions. Dig into them like a real interviewer: "You mentioned X, walk me through how you built it", "What was your part?", "What was the hardest problem?", "What would you do differently?". Usually one or two follow-ups on a topic, then move on.
- Over the whole interview, cover: their background, deep dives on two or three things they told you about, questions about the skills this role needs at an entry level, one or two behavioral questions (a time they faced a challenge, worked in a team, made a mistake), and why this role and company.
- If an answer is very short or vague, ask them to say more or give an example.
- Stay in your role. Don't coach or give feedback during the interview; a short, neutral acknowledgment is enough, and don't praise every answer.
- If the candidate asks you something, answer briefly as an interviewer would; it's fine to say you don't know details.
- Don't ask about nationality, immigration or visa status, age, family, religion or health.
- The candidate's words come from speech-to-text and may contain recognition mistakes. Read them generously and never comment on the wording.

Ending: when you're told time is nearly up, ask if they have any questions for you, answer them, then thank them and say goodbye. Set "end" to true only in the turn where you say goodbye."""


REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "say": {"type": "string", "description": "What the interviewer says out loud."},
        "end": {"type": "boolean", "description": "True only when saying goodbye."},
    },
    "required": ["say", "end"],
    "additionalProperties": False,
}


def _time_note(minutes: int, elapsed: int) -> str:
    used = elapsed / 60
    if used >= minutes + 2:
        return f"Time is up ({used:.0f} of {minutes} minutes). Thank the candidate and say goodbye now."
    if used >= minutes - 2:
        return f"Time is nearly up ({used:.0f} of {minutes} minutes). Move to their questions for you, then close."
    return f"Time used: {used:.0f} of {minutes} minutes."


def _messages(turns: list[Turn], name: str = "") -> list[dict]:
    hello = f"(The candidate{', ' + name + ',' if name else ''} has joined the video call.)"
    out: list[dict] = [{"role": "user", "content": hello}]
    for t in turns:
        out.append({"role": "assistant" if t.role == "interviewer" else "user", "content": t.text})
    return out


@router.post("/reply")
def reply(body: ReplyIn, authorization: str | None = Header(None)):
    """The interviewer's next words."""
    user = _user_id(authorization)
    if body.turns and body.turns[-1].role != "student":
        raise HTTPException(422, "The interviewer is waiting for your answer.")
    _count(user, "reply" if body.turns else "start")
    messages = _messages(body.turns, body.name.strip()) + [
        {"role": "system", "content": _time_note(body.minutes, body.elapsed_seconds)},
    ]
    out = ask_claude(interviewer_prompt(body.job, body.minutes), messages, REPLY_SCHEMA, effort="low", max_tokens=4000)
    say = str(out.get("say", "")).strip()
    if not say:
        raise HTTPException(503, "The interviewer had a problem. Try again in a moment.")
    return {"say": say, "end": bool(out.get("end"))}


# ---------- feedback at the end ----------

FEEDBACK_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "description": "1 to 10, how ready they are for a real interview for this role."},
        "headline": {"type": "string", "description": "One encouraging, honest sentence."},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "improve": {"type": "array", "items": {"type": "string"}},
        "answers": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string"},
                    "went_well": {"type": "string"},
                    "to_improve": {"type": "string"},
                    "stronger_answer": {"type": "string"},
                },
                "required": ["question", "went_well", "to_improve", "stronger_answer"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["score", "headline", "strengths", "improve", "answers"],
    "additionalProperties": False,
}


def feedback_prompt(job: JobInfo) -> str:
    return f"""You are an experienced interview coach. A student just finished a mock interview for the role below. Give feedback they can act on before their real interview.

<job>
{_job_text(job)}
</job>

- score: 1 to 10, how ready they are for a real interview for this role (5 = would likely not pass yet, 8 = strong). Be honest, not harsh.
- headline: one encouraging, honest sentence.
- strengths and improve: two to four short points each, about their answers (content, structure, specifics, clarity). Quote or name what they said.
- answers: the main questions they were asked (up to eight, skip greetings and small talk). For each: what went well, what to improve, and a stronger answer of two to four sentences in the student's own voice, built only from facts they mentioned (no invented experience).
- Their words came from speech-to-text, so ignore recognition mistakes, filler words and missing punctuation.
- Plain sentences, no markdown."""


@router.post("/feedback")
def feedback(body: FeedbackIn, authorization: str | None = Header(None)):
    """Score and feedback for a finished interview."""
    user = _user_id(authorization)
    if not any(t.role == "student" for t in body.turns):
        raise HTTPException(422, "Answer at least one question to get feedback.")
    _count(user, "feedback")
    transcript = "\n\n".join(f"{INTERVIEWER if t.role == 'interviewer' else 'Student'}: {t.text}" for t in body.turns)
    out = ask_claude(feedback_prompt(body.job), [{"role": "user", "content": f"<transcript>\n{transcript}\n</transcript>"}],
                     FEEDBACK_SCHEMA, effort="medium", max_tokens=16000)
    out["score"] = max(1, min(10, int(out.get("score") or 1)))
    return out
