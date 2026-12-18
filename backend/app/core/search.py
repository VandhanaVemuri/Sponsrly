"""Job search that understands short forms: "SDE role" finds software engineers, "RF" finds radio jobs.

Every word is matched as a whole word, so "RF" no longer finds "performance". Results are ranked:
    TITLE    the title, company or place says it
    RELATED  a close role, or a skill the job asks for
    MENTION  only the description says it (used when there are few other results)

To teach it a new short form, add a line to TERMS.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

TITLE, RELATED, MENTION = 0, 1, 2
FEW = 20  # with fewer results than this, look wider: skills of known roles, then descriptions
TOO_MANY = 100  # a word in this many descriptions is usually small print ("Google"), so it tells us nothing

# (names for the same thing, close but different). All names in the first list find each other.
# Put the full name first: students who type a short form are shown what it stands for.
TERMS: list[tuple[list[str], list[str]]] = [
    # Software
    (["software engineer", "software development engineer", "software developer", "SDE", "SWE", "programmer", "coder"],
     ["backend engineer", "frontend engineer", "full stack engineer", "backend developer", "frontend developer", "full stack developer",
      "mobile engineer", "platform engineer", "forward deployed engineer", "SDET"]),
    (["frontend", "FE", "front end developer", "front end engineer"], ["UI engineer", "web engineer", "full stack"]),
    (["backend", "BE", "back end developer", "back end engineer"], ["full stack", "server engineer"]),
    (["full stack", "FS", "full stack developer", "full stack engineer"], ["frontend", "backend"]),
    (["forward deployed engineer", "FDE", "forward deployed software engineer"], ["solutions engineer"]),
    (["mobile engineer", "mobile developer", "app developer"], ["iOS", "android"]),
    (["DevOps", "devops engineer"], ["site reliability", "SRE", "platform engineer", "infrastructure engineer", "cloud engineer"]),
    (["site reliability engineer", "SRE", "site reliability", "reliability engineer"], ["devops", "production engineer", "infrastructure engineer"]),
    (["cloud engineer", "cloud"], ["infrastructure engineer", "devops", "AWS", "GCP", "Azure"]),
    (["quality assurance", "QA", "QA engineer", "tester", "SDET", "software tester", "test engineer"],
     ["quality engineer", "test automation", "validation engineer"]),
    (["cybersecurity", "infosec", "information security", "security engineer", "security analyst"], ["security", "SOC analyst"]),
    (["database administrator", "DBA"], ["database engineer", "database"]),
    (["information technology", "IT", "IT support", "help desk"], ["system administrator", "support engineer"]),
    # Data and AI
    (["machine learning", "ML"], ["deep learning", "AI", "applied scientist", "research scientist"]),
    (["machine learning engineer", "MLE", "ML engineer"], ["AI engineer", "applied scientist", "machine learning"]),
    (["artificial intelligence", "AI"], ["machine learning", "LLM", "generative AI"]),
    (["LLM", "large language model", "generative AI", "genai"], ["NLP", "AI engineer"]),
    (["natural language processing", "NLP"], ["LLM", "conversational AI"]),
    (["computer vision", "CV"], ["perception", "image processing"]),
    (["data scientist", "data science", "DS"], ["applied scientist", "machine learning scientist", "decision scientist"]),
    (["data analyst", "data analytics", "DA"], ["business intelligence", "analytics engineer", "product analyst", "business analyst"]),
    (["data engineer", "DE"], ["analytics engineer", "ETL", "data platform"]),
    (["business intelligence", "BI"], ["analytics engineer", "data analyst"]),
    (["business analyst", "BA"], ["data analyst", "operations analyst", "systems analyst"]),
    (["quantitative", "quant", "quantitative researcher", "quantitative analyst"], ["trader", "algorithmic trading"]),
    # Hardware
    (["radio frequency", "RF", "RF engineer", "RFIC"],
     ["wireless", "antenna", "microwave", "radar", "mmwave", "analog", "signal integrity"]),
    (["hardware engineer", "hardware", "HW"], ["electrical engineer", "PCB", "PCBA", "board design", "FPGA", "ASIC", "silicon"]),
    (["electrical engineer", "EE", "electronics engineer", "electrical"], ["hardware engineer", "power electronics", "PCB", "PCBA", "analog", "high voltage", "low voltage"]),
    (["embedded", "embedded engineer", "embedded software engineer", "embedded systems", "firmware", "firmware engineer"], ["device driver", "RTOS", "kernel"]),
    (["chip design", "VLSI", "ASIC", "IC design"], ["RTL", "design verification", "physical design", "silicon", "FPGA"]),
    (["FPGA"], ["RTL", "ASIC", "hardware engineer"]),
    (["design verification", "DV", "DV engineer"], ["ASIC", "RTL", "silicon validation"]),
    (["mechanical engineer", "ME", "mechanical"], ["mechanical design", "thermal", "manufacturing engineer"]),
    (["robotics", "robotics engineer"], ["motion planning", "controls engineer", "autonomy"]),
    (["signal processing", "DSP"], ["audio", "radar"]),
    (["network engineer", "networking"], ["network", "wireless"]),
    # Product, design, business
    (["product manager", "PM", "product management"], ["program manager", "project manager", "product owner", "APM"]),
    (["technical program manager", "TPM"], ["program manager", "project manager"]),
    (["project manager", "project management"], ["program manager"]),
    (["program manager", "program management"], ["project manager"]),
    (["engineering manager", "EM"], ["software engineering manager", "engineering lead"]),
    (["user experience", "UX", "UI", "user interface", "UI UX", "UX designer", "UI designer"], ["product designer", "interaction designer", "design systems"]),
    (["solutions engineer", "sales engineer", "SE", "solution engineer"], ["solutions architect", "solution consultant", "forward deployed engineer"]),
    (["solutions architect", "SA", "solution architect"], ["solutions engineer", "solution consultant"]),
    (["account executive", "AE"], ["account manager", "sales"]),
    (["sales development representative", "SDR", "business development representative", "BDR"], ["account development representative"]),
    (["customer success manager", "CSM", "customer success"], ["account manager"]),
    (["human resources", "HR"], ["people operations", "people partner", "recruiter", "talent"]),
    (["recruiter", "recruiting", "talent acquisition"], ["sourcer"]),
    (["accountant", "accounting"], ["tax", "audit", "controller"]),
    (["finance", "financial analyst", "FP&A"], ["accounting", "treasury"]),
    (["go to market", "GTM"], []),
    (["supply chain"], ["logistics", "procurement", "sourcing"]),
    # Level (also matched by the job's own level)
    (["intern", "internship", "co-op", "coop"], []),
    (["new grad", "entry level", "fresher", "new graduate", "recent graduate", "university graduate", "early career"], ["junior"]),
    (["junior", "jr"], ["new grad", "entry level"]),
    (["senior", "sr"], []),
    # Skills that look like other words
    (["golang", "go"], []),
    (["java"], []),
    (["javascript", "js"], ["typescript", "react", "node js"]),
    (["c++", "cpp"], []),
    (["C#", ".NET", "dotnet"], []),
    # Skills we don't tag on jobs, so most are found in the description
    *(([s], []) for s in ("Rust", "Ruby", "PHP", "Swift", "Kotlin", "MATLAB", "Verilog", "SolidWorks", "AutoCAD", "PLC")),
]
LEVELS = {"intern": "internship", "new grad": "entry"}

# Understood when a student types them, but not looked up in titles, where they mostly mean
# something else: ME = Maine, DE = Delaware, SE = southeast, "go" to market, "be".
TYPED_ONLY = {"me", "de", "se", "sa", "da", "ba", "ds", "be", "fe", "fs", "em", "go"}

# Said around a search, but not part of it: "SDE role", "jobs in data science".
NOISE = set("role job position opening opportunity vacancy career hiring related like type work looking a an the in at for of with and or i want me show".split())

_ASKING = re.compile(r"\b(show|find|get|give|search) (me|for)\b")  # "me" alone means mechanical engineer
_JOIN = [(re.compile(rf"\b{a} {b}\b"), a + b) for a, b in (
    ("front", "end"), ("back", "end"), ("full", "stack"), ("dev", "ops"), ("cyber", "security"), ("mm", "wave"))]


def normalize(text: str) -> str:
    """Lowercase words with one space between them; plurals and "engineering" reduced to one form."""
    words = []
    for w in re.findall(r"[a-z0-9&+#]+", re.sub(r"(?<!\w)\.net\b", "dotnet", text.lower())):
        if w == "&":
            continue
        if w == "engineering":
            w = "engineer"
        elif len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]
        words.append(w)
    s = " ".join(words)
    for pattern, joined in _JOIN:
        s = pattern.sub(joined, s)
    return s


@dataclass(frozen=True)
class Term:
    """One thing the student asked for."""
    text: str
    same: tuple[str, ...]          # any of these in the title is a direct hit
    near: tuple[str, ...] = ()     # close roles
    level: str | None = None
    known: bool = False            # from TERMS (or a company name), so never guessed at by prefix
    written: tuple[str, ...] = ()  # how to find it in a description


_KNOWN: dict[str, Term] = {}
for _same, _near in TERMS:
    _s = tuple(dict.fromkeys(normalize(x) for x in _same))
    _term = Term(_s[0], tuple(x for x in _s if x not in TYPED_ONLY),
                 tuple(dict.fromkeys(normalize(x) for x in _near)), LEVELS.get(_s[0]), True,
                 tuple(x for x in _same if normalize(x) not in TYPED_ONLY))
    for _x in _s:
        _KNOWN.setdefault(_x, _term)
_LONGEST = max(len(k.split()) for k in _KNOWN)


def _split(q: str, companies: Iterable[str]) -> list[tuple[str, Term]]:
    """(what was typed, what it means), taking the longest known name first."""
    names = {normalize(c): c for c in companies}
    words = _ASKING.sub(" ", normalize(q)).split()
    terms: list[tuple[str, Term]] = []
    i = 0
    while i < len(words):
        for n in range(min(_LONGEST, len(words) - i), 0, -1):
            part = " ".join(words[i: i + n])
            if part in names:
                terms.append((part, Term(part, (part,), known=True, written=(names[part],))))
            elif part in _KNOWN:
                terms.append((part, _KNOWN[part]))
            else:
                continue
            i += n
            break
        else:
            if words[i] not in NOISE:
                terms.append((words[i], Term(words[i], (words[i],), written=(words[i],))))
            i += 1
    return terms


def parse(q: str, companies: Iterable[str] = ()) -> list[Term]:
    return list(dict.fromkeys(term for _, term in _split(q, companies)))


def also_searched(q: str, companies: Iterable[str] = ()) -> list[str]:
    """Full names behind the short forms in a search, to show the student: "SDE" -> software engineer."""
    return list(dict.fromkeys(
        t.written[0] for typed, t in _split(q, companies)
        if not set(typed.split()) & set(t.text.split())))


@lru_cache(maxsize=20_000)
def _texts(title: str, company: str, location: str, skills: tuple[str, ...]) -> tuple[str, str, str]:
    title = f" {normalize(title)} "
    skill = " | ".join(normalize("golang" if s == "Go" else s) for s in skills)
    return title, f"{title}| {normalize(company)} | {normalize(location)} ", f" {skill} "


def _term_rank(term: Term, job: dict, title: str, place: str, skills: str, wide: bool) -> int | None:
    if term.level and job.get("level") == term.level:
        return TITLE
    # Known roles are looked up in the title only, so "AI" doesn't return every job at Scale AI.
    where = title if term.known and term.text in _KNOWN else place
    if any(f" {x} " in where for x in term.same):
        return TITLE
    if any(f" {x} " in title for x in term.near):
        return RELATED
    # Many sales jobs list "Machine Learning" as a skill, so for roles that counts only when we look wider.
    if (wide or not term.near) and any(f" {x} " in skills for x in term.same):
        return RELATED
    if any(" " in x and all(f" {w} " in title for w in x.split()) for x in term.same):
        return RELATED  # "Software Automation Engineer" for "software engineer"
    if not term.known and len(term.text) >= 4 and (f" {term.text}" in place or f" {term.text}" in skills):
        return RELATED  # start of a word: "robot" finds "robotics"
    if term.text == "remote" and job.get("remote"):
        return TITLE
    return None


def _mentions(term: Term, text: str, low: str) -> bool:
    for name in term.written:
        short = name.isupper() and len(name) <= 5  # "RF" yes, "rf" inside other text no
        hay, needle = (text, name) if short else (low, name.lower())
        if needle in hay and re.search(rf"(?<![A-Za-z0-9&]){re.escape(needle)}(?![A-Za-z0-9&])", hay):
            return True
    return False


def search(jobs: list[dict], q: str) -> dict[str, int] | None:
    """Job id -> rank for every job that matches. None when the search has no real words (show all jobs)."""
    terms = parse(q, {j.get("company", "") for j in jobs})
    if not terms:
        return None
    texts = [_texts(j.get("title", ""), j.get("company", ""), j.get("location") or "", tuple(j.get("skills") or ()))
             for j in jobs]
    for wide in (False, True):
        ranks = [[_term_rank(t, j, *x, wide) for t in terms] for j, x in zip(jobs, texts)]
        found = {j["id"]: max(r) for j, r in zip(jobs, ranks) if None not in r}
        if len(found) >= FEW:
            return found

    mentions: dict[str, int] = {}
    for j, r in zip(jobs, ranks):
        if None in r:
            text = j.get("description") or ""
            low = text.lower()
            if all(x is not None or _mentions(t, text, low) for t, x in zip(terms, r)):
                mentions[j["id"]] = MENTION
    if len(mentions) > TOO_MANY and not all(t.known for t in terms):
        return found
    return {**found, **mentions}
