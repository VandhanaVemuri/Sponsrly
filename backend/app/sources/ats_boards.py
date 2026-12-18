"""Pull jobs from companies' public career boards (Greenhouse, Lever, Ashby).

All three expose public, read-only JSON for jobs a company has published.
Applying still happens on the company's own page (we only link to it).
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

import httpx

TIMEOUT = httpx.Timeout(20.0)
HEADERS = {"User-Agent": "sponsrly-job-fetcher/0.1 (student project)"}


@dataclass
class Job:
    source: str            # greenhouse | lever | ashby
    source_id: str
    company: str
    title: str
    location: str
    url: str               # page the student applies on
    description: str       # plain text
    posted_at: str | None = None
    remote: bool = False
    department: str = ""
    salary: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.source}:{self.company.lower().replace(' ', '-')}:{self.source_id}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        return d


_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[ \t]+")


def html_to_text(raw: str) -> str:
    if not raw:
        return ""
    s = html.unescape(raw)  # Greenhouse double-escapes its HTML
    s = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", s)
    s = re.sub(r"(?i)<\s*li[^>]*>", "\n• ", s)
    s = _TAG.sub("", s)
    s = html.unescape(s)
    s = _WS.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


def _iso_from_ms(ms: int | None) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


# ---------- parsers (pure functions, easy to test) ----------

def parse_greenhouse(company: str, payload: dict) -> list[Job]:
    jobs = []
    for j in payload.get("jobs", []):
        loc = (j.get("location") or {}).get("name", "")
        jobs.append(Job(
            source="greenhouse", source_id=str(j.get("id")), company=company,
            title=j.get("title", "").strip(), location=loc,
            url=j.get("absolute_url", ""), description=html_to_text(j.get("content", "")),
            posted_at=j.get("first_published") or j.get("updated_at"),
            remote="remote" in loc.lower(),
            department=", ".join(d.get("name", "") for d in j.get("departments", []) if d.get("name")),
        ))
    return jobs


def parse_lever(company: str, payload: list) -> list[Job]:
    jobs = []
    for j in payload or []:
        cats = j.get("categories") or {}
        parts = [j.get("descriptionPlain", "")]
        for block in j.get("lists", []) or []:
            parts.append(block.get("text", ""))
            parts.append(html_to_text(block.get("content", "")))
        parts.append(j.get("additionalPlain", ""))
        sal = j.get("salaryRange") or {}
        salary = ""
        if sal.get("min") and sal.get("max"):
            salary = f"${sal['min']:,}–${sal['max']:,}"
        loc = cats.get("location", "") or ", ".join(cats.get("allLocations", []) or [])
        jobs.append(Job(
            source="lever", source_id=j.get("id", ""), company=company,
            title=j.get("text", "").strip(), location=loc,
            url=j.get("applyUrl") or j.get("hostedUrl", ""),
            description="\n".join(p for p in parts if p).strip(),
            posted_at=_iso_from_ms(j.get("createdAt")),
            remote=(j.get("workplaceType") == "remote") or "remote" in loc.lower(),
            department=cats.get("team", "") or "", salary=salary,
        ))
    return jobs


def parse_ashby(company: str, payload: dict) -> list[Job]:
    jobs = []
    for j in payload.get("jobs", []):
        if j.get("isListed") is False:
            continue
        comp = j.get("compensation") or {}
        jobs.append(Job(
            source="ashby", source_id=j.get("id", ""), company=company,
            title=j.get("title", "").strip(), location=j.get("location", "") or "",
            url=j.get("applyUrl") or j.get("jobUrl", ""),
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            posted_at=j.get("publishedAt"),
            remote=bool(j.get("isRemote")) or j.get("workplaceType") == "Remote",
            department=j.get("department", "") or "",
            salary=comp.get("compensationTierSummary", "") or "",
        ))
    return jobs


# ---------- fetchers ----------

def fetch_board(client: httpx.Client, ats: str, token: str, company: str) -> list[Job]:
    ats = ats.lower()
    if ats == "greenhouse":
        r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", params={"content": "true"})
        r.raise_for_status()
        return parse_greenhouse(company, r.json())
    if ats == "lever":
        r = client.get(f"https://api.lever.co/v0/postings/{token}", params={"mode": "json"})
        r.raise_for_status()
        return parse_lever(company, r.json())
    if ats == "ashby":
        r = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{token}",
                       params={"includeCompensation": "true"})
        r.raise_for_status()
        return parse_ashby(company, r.json())
    raise ValueError(f"Unknown ATS: {ats}")


def make_client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, headers=HEADERS, follow_redirects=True)


# ---------- filters ----------

_US_STATES = (
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND "
    "OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC"
).split()
_US_RE = re.compile(r"\b(united states|usa|us)\b|\bu\.s\.", re.I)
_STATE_RE = re.compile(r"(?:^|[,\-(]\s*)(" + "|".join(_US_STATES) + r")\b")
_US_PLACES = re.compile(r"\b(" + "|".join((
    "alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois "
    "indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri "
    "montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah vermont virginia washington "
    "wisconsin wyoming nyc sf seattle austin boston chicago denver atlanta phoenix tempe sunnyvale dallas houston "
    "miami pittsburgh philadelphia bellevue minneapolis"
).split() + [
    "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "rhode island",
    "south carolina", "south dakota", "west virginia", "san francisco", "bay area", "los angeles", "san jose",
    "san mateo", "san diego", "mountain view", "palo alto", "menlo park", "redwood city", "foster city", "santa clara",
    "santa monica", "salt lake city", "d\\.c",
]) + r")\b", re.I)
# Needed because some codes are also US states: "Toronto, CA", "Bangalore, IN", "Berlin, DE".
_ABROAD = re.compile(
    r"\b(canada|ontario|toronto|vancouver|montreal|british columbia|quebec|alberta|uk|united kingdom|england|london|ireland|dublin|"
    r"india|bangalore|bengaluru|hyderabad|pune|mumbai|delhi|gurgaon|gurugram|chennai|noida|germany|berlin|munich|hamburg|"
    r"mexico city|colombia|brazil|argentina|chile|israel|tel aviv|singapore|japan|tokyo|australia|sydney|melbourne|tbilisi|"
    r"emea|apac|latam|europe)\b", re.I)
_NO_PLACE = re.compile(r"\b(remote|hybrid|anywhere|flexible|multiple locations|various|north america|or|and)\b|[^a-z]", re.I)


def is_us_location(loc: str) -> bool:
    """True when any of the listed places is in the US ("London; New York" counts)."""
    if not loc:
        return False
    if _US_RE.search(loc):
        return True
    for part in re.split(r"[;|]|\bor\b", loc):
        if _ABROAD.search(part):
            continue
        if _STATE_RE.search(part) or _US_PLACES.search(part):
            return True
    # "Remote" on its own is ambiguous; accept it. "Remote, Poland" is not.
    return "remote" in loc.lower() and not _NO_PLACE.sub("", loc)


_INTERN = re.compile(
    r"\b(intern(ship)?s?|extern(ship)?s?|co-?ops?|student worker|working student|summer associate)\b", re.I)
# Jobs that run an internship program, not internships.
_RUNS_INTERNS = re.compile(r"\bintern(ship)?s? (program )?(manager|recruiter|coordinator|lead)\b", re.I)
_NEW_GRAD = re.compile(
    r"\b(new grad(uate)?s?|(recent|university|college) grad(uate)?s?|20\d\d (grad(uate)?s?|start)|entry[- ]level|junior|jr\.?|early career(?! (recruit|talent|program)))\b", re.I)
_SENIOR = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|manager|director|head of|vp|vice president|chief|architect|distinguished|"
    r"group product manager)\b", re.I)
# Titles with "manager" or "staff" that don't mean managing people or years of experience.
_NOT_SENIOR = re.compile(
    r"(?<!group )\b(product|program|project|account|success|marketing|community|campaign|partner|relationship|case|office)"
    r"( operations)? manager\b|\bmembers? of (the )?technical staff\b", re.I)
_JUNIOR = re.compile(r"\b(graduate|associate|university)\b", re.I)


def seniority(title: str) -> str:
    if _INTERN.search(title) and not _RUNS_INTERNS.search(title):
        return "internship"
    if _NEW_GRAD.search(title):
        return "entry"
    if _SENIOR.search(_NOT_SENIOR.sub("", title)):
        return "senior"
    if _JUNIOR.search(title):
        return "entry"
    return "mid"
