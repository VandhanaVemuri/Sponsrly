"""Resume-to-job match score.

score = 0.50 * keyword coverage + 0.35 * text similarity + 0.15 * requirements

- Keyword coverage: share of the job's skills found in the resume. Required
  skills count twice as much as nice-to-have ones.
- Text similarity: word-frequency cosine between resume and job description.
  Swap in embeddings later (see `similarity()`), no other change needed.
- Requirements: degree level and years of experience.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

import numpy as np

from .skills import aliases_in, extract_skills
from .words import words_and_pairs

WEIGHTS = {"keywords": 0.50, "similarity": 0.35, "requirements": 0.15}

_PREFERRED_HEADINGS = re.compile(
    r"^\s*(preferred|nice[- ]to[- ]have|bonus|pluses|plus|desired|good to have)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)
_REQUIRED_HEADINGS = re.compile(
    r"^\s*(requirements|required|qualifications|minimum qualifications|basic qualifications|"
    r"must[- ]have|what you(?:'|’)ll need|what you bring|you have|who you are)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)


@dataclass
class SkillResult:
    skill: str
    required: bool
    status: str  # "found" | "partial" | "missing"
    note: str = ""


@dataclass
class MatchResult:
    score: int
    label: str
    keywords: int
    similarity: int
    requirements: int
    skills: list[SkillResult] = field(default_factory=list)
    summary: str = ""
    details: dict = field(default_factory=dict)


# ---------- job description ----------

def split_required_preferred(jd: str) -> tuple[str, str]:
    """Return (required_text, preferred_text). Text before any heading counts as required."""
    marks: list[tuple[int, str]] = []
    for m in _REQUIRED_HEADINGS.finditer(jd):
        marks.append((m.start(), "req"))
    for m in _PREFERRED_HEADINGS.finditer(jd):
        marks.append((m.start(), "pref"))
    if not marks:
        return jd, ""
    marks.sort()
    req_parts = [jd[: marks[0][0]]]
    pref_parts: list[str] = []
    for i, (start, kind) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(jd)
        (pref_parts if kind == "pref" else req_parts).append(jd[start:end])
    return "\n".join(req_parts), "\n".join(pref_parts)


_YEARS_RE = re.compile(
    r"(\d{1,2})\s*\+?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*years?",
    re.IGNORECASE,
)


def required_years(jd: str) -> int | None:
    for m in _YEARS_RE.finditer(jd):
        window = jd[m.end(): m.end() + 60].lower()
        if "experience" in window or "experience" in jd[max(0, m.start() - 40): m.start()].lower():
            return int(m.group(1))
    return None


_DEGREES = [("phd", 3), ("doctorate", 3), ("master", 2), ("m.s.", 2), ("ms ", 2), ("m.tech", 2),
            ("bachelor", 1), ("b.s.", 1), ("bs ", 1), ("b.e.", 1), ("b.tech", 1), ("undergraduate", 1)]


def degree_level(text: str) -> int:
    t = f" {text.lower()} "
    return max((lvl for key, lvl in _DEGREES if key in t), default=0)


# ---------- resume experience ----------

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_RANGE_RE = re.compile(
    r"(?P<m1>jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*(?P<y1>(?:19|20)\d\d)"
    r"\s*(?:-|–|—|to)\s*"
    r"(?:(?P<m2>jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*(?P<y2>(?:19|20)\d\d)|(?P<now>present|current|now))",
    re.IGNORECASE,
)


def experience_years(experience_text: str, today: date | None = None) -> float:
    """Sum non-overlapping date ranges found in the experience section."""
    today = today or date.today()
    spans: list[tuple[int, int]] = []
    for m in _RANGE_RE.finditer(experience_text or ""):
        start = int(m["y1"]) * 12 + _MONTHS[m["m1"][:3].lower()]
        if m["now"]:
            end = today.year * 12 + today.month
        else:
            end = int(m["y2"]) * 12 + _MONTHS[m["m2"][:3].lower()]
        if end >= start:
            spans.append((start, end))
    spans.sort()
    total, cur_s, cur_e = 0, None, None
    for s, e in spans:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s + 1
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s + 1
    return round(total / 12, 1)


def alternative_groups(text: str, among: list[tuple[str, str]] | None = None) -> list[set[str]]:
    """Skills written as alternatives on one line ("PyTorch or TensorFlow", "AWS/GCP/Azure")."""
    groups = []
    among = aliases_in(text) if among is None else among
    for line in text.splitlines():
        if not re.search(r"\bor\b|/|\beither\b", line, re.I):
            continue
        found = set(extract_skills(line, among))
        if len(found) >= 2:
            groups.append(found)
    return groups


# ---------- scoring ----------

@dataclass(frozen=True)
class TextVector:
    """Unit-length word/bigram vector: sorted term hashes and their weights. Compact enough to cache thousands."""
    ids: np.ndarray
    weights: np.ndarray


def vectorize(text: str) -> TextVector:
    # Term frequencies only, no IDF: with only two documents, IDF down-weights exactly the words they share.
    hashes = np.fromiter(map(hash, words_and_pairs(text)), dtype=np.int64).astype(np.uint32)
    ids, counts = np.unique(hashes, return_counts=True)
    weights = 1.0 + np.log(counts)
    if len(ids):
        weights /= np.linalg.norm(weights)
    return TextVector(ids, weights.astype(np.float32))


def vector_similarity(a: TextVector, b: TextVector) -> float:
    """0..1 word-overlap similarity (term-frequency cosine), rescaled.

    Raw values for a good match sit around 0.15-0.3, so we rescale. Upgrade path:
    replace this with embedding cosine similarity and drop the rescale.
    """
    _, ia, ib = np.intersect1d(a.ids, b.ids, assume_unique=True, return_indices=True)
    return min(1.0, float(a.weights[ia] @ b.weights[ib]) / 0.3)


def similarity(resume_text: str, jd_text: str) -> float:
    return vector_similarity(vectorize(resume_text), vectorize(jd_text))


@dataclass(frozen=True)
class JobProfile:
    """Everything the score needs from a job description."""
    required: tuple[str, ...]
    preferred: tuple[str, ...]
    alternatives: tuple[frozenset[str], ...]
    years: int | None
    degree: int
    vector: TextVector


@lru_cache(maxsize=20_000)  # keep above the number of active jobs
def job_profile(jd: str) -> JobProfile:
    """Slow part of matching. It doesn't depend on the resume, so each job is only read once."""
    req_text, pref_text = split_required_preferred(jd)
    among = aliases_in(jd)  # looked up once for the whole post, then used for its parts
    required = extract_skills(req_text, among)
    return JobProfile(
        required=tuple(required),
        preferred=tuple(s for s in extract_skills(pref_text, among) if s not in required),
        alternatives=tuple(frozenset(g) for g in alternative_groups(jd, among)),
        years=required_years(jd),
        degree=degree_level(req_text),
        vector=vectorize(jd),
    )


@dataclass(frozen=True)
class ResumeProfile:
    """Everything the score needs from a resume. Not cached, so resumes aren't kept in memory."""
    skills: dict[str, int]
    skills_section: dict[str, int]
    years: float
    degree: int
    vector: TextVector


def resume_profile(text: str, sections: dict[str, str] | None = None) -> ResumeProfile:
    sections = sections or {}
    return ResumeProfile(
        skills=extract_skills(text),
        skills_section=extract_skills(sections.get("skills", "")),
        years=experience_years(sections.get("experience", text)),
        degree=degree_level(sections.get("education", text)),
        vector=vectorize(text),
    )


def fit_label(score: int) -> str:
    return "Strong fit" if score >= 80 else "Good fit" if score >= 65 else "Possible fit" if score >= 50 else "Long shot"


SENIOR_YEARS = 5  # experience at which senior jobs are no longer lowered
SENIOR_PENALTY = 20  # points taken off with no experience


def senior_penalty(level: str | None, years: float) -> int:
    """Points to take off a senior job: 20 with no experience, 10 at 2.5 years, 0 from 5 years."""
    if level != "senior":
        return 0
    return round(SENIOR_PENALTY * max(0.0, 1 - years / SENIOR_YEARS))


def match(resume_text: str, jd: str, resume_sections: dict[str, str] | None = None) -> MatchResult:
    return match_profiles(resume_profile(resume_text, resume_sections), job_profile(jd))


def match_profiles(resume: ResumeProfile, job: JobProfile) -> MatchResult:
    """Score one resume against one job. To rank many jobs, build the ResumeProfile once."""
    req_skills, pref_skills = job.required, job.preferred
    resume_skills, skills_section = resume.skills, resume.skills_section

    # "PyTorch or TensorFlow": if the resume has one, don't count the others as missing.
    have = set(resume_skills)
    covered_alts = set()
    for group in job.alternatives:
        if group & have:
            covered_alts |= group - have

    results: list[SkillResult] = []
    got = total = 0.0
    for skill, required in [(s, True) for s in req_skills] + [(s, False) for s in pref_skills]:
        if skill in covered_alts:
            continue
        weight = 2.0 if required else 1.0
        total += weight
        count = resume_skills.get(skill, 0)
        if count >= 2 or (count == 1 and skill not in skills_section):
            status, note, credit = "found", "", 1.0
        elif count == 1:
            status, note, credit = "partial", "only listed in skills, not shown in experience or projects", 0.6
        else:
            status, note, credit = "missing", "", 0.0
        got += weight * credit
        results.append(SkillResult(skill, required, status, note))

    keywords = got / total if total else 0.0
    sim = vector_similarity(resume.vector, job.vector)

    # requirements
    req_score, req_notes = 1.0, []
    need_years, have_years = job.years, resume.years
    if need_years:
        ratio = min(1.0, have_years / need_years) if need_years else 1.0
        req_score = ratio
        req_notes.append(f"asks for {need_years}+ years, resume shows about {have_years}")
    need_deg, have_deg = job.degree, resume.degree
    if need_deg:
        deg_ok = 1.0 if have_deg >= need_deg else 0.5
        req_score = (req_score + deg_ok) / 2 if need_years else deg_ok
        req_notes.append("degree requirement met" if deg_ok == 1.0 else "degree level below what is asked")

    score = WEIGHTS["keywords"] * keywords + WEIGHTS["similarity"] * sim + WEIGHTS["requirements"] * req_score
    pct = round(score * 100)
    label = fit_label(pct)

    missing_req = [r.skill for r in results if r.required and r.status == "missing"]
    strong = [r.skill for r in results if r.status == "found"][:4]
    parts = []
    if strong:
        parts.append(f"Strong on {', '.join(strong)}.")
    if missing_req:
        parts.append(f"Missing required: {', '.join(missing_req)}.")
    summary = " ".join(parts) or "Not enough skills were found in the job description to compare."

    return MatchResult(
        score=pct, label=label,
        keywords=round(keywords * 100), similarity=round(sim * 100), requirements=round(req_score * 100),
        skills=results, summary=summary,
        details={"required_years": need_years, "resume_years": have_years, "notes": req_notes},
    )
