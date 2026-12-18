"""Which jobs fit a student's visa situation.

cpt       work during the degree: internships that don't turn F-1 students away
opt       work after the degree: no sponsorship needed yet, so jobs that only refuse H-1B still fit
stem_opt  the 24-month extension: like OPT, but the employer must use E-Verify
h1b       the company has sponsored H-1B before and this job doesn't say no to sponsorship
green_card  same, for a company with approved green card applications (PERM) in the last full year

Few job posts mention CPT or OPT, so most results mean "nothing in the post rules you out".
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from app.sources.perm import green_cards

Visa = Literal["cpt", "opt", "stem_opt", "h1b", "green_card"]

# Reasons from sponsorship.py that rule out F-1 students whatever their work permit.
_NEVER = {
    "US citizens only", "Citizens or green card holders only", "ITAR / US persons only",
    "Needs a security clearance (citizens only)", "Does not accept OPT/CPT",
    # These ask about sponsorship "now or in the future", which an F-1 student will need.
    "Requires work authorization without sponsorship", "Will not consider people who need sponsorship",
}

_CPT = re.compile(r"\bCPT\b(?!\s*(?:/\s*HCPCS|codes?|coding))")  # CPT is also a medical billing code
_OPT = re.compile(r"\bOPT\b(?!\s+(?:in|out)\b)|\boptional practical training\b", re.I | re.ASCII)
_OPT_CAPS = re.compile(r"\bOPT\b")
_STEM = re.compile(r"\bSTEM\b")
_ACCEPTS = re.compile(r"\baccept(?:s|ed)?\b|\bwelcomes?\b|\bstudents\s+(?:using|on|with|eligible)\b", re.I)
_NO = re.compile(r"\b(?:not|no|unable|cannot)\b|n't\b", re.I)
_EVERIFY = re.compile(r"\be-?verify\b", re.I)
_FUTURE = re.compile(r"\bfuture\b[^.\n]{0,60}\bsponsor|\bsponsor\w*\b[^.\n]{0,60}\bfuture\b|\bcertain\s+U\.?S\.?\s+visa\s+categories\b", re.I)


@dataclass(frozen=True)
class VisaInfo:
    accepts: frozenset[str]  # what the post says yes to
    refuses_f1: bool         # "no OPT hiring", or no sponsorship now or in the future
    everify: bool


@lru_cache(maxsize=50_000)
def visa_info(description: str) -> VisaInfo:
    accepts: set[str] = set()
    refuses = everify = False
    for s in re.split(r"\n+|(?<=[a-z)])[.;](?=\s)", description.replace("\u2019", "'")):
        if _EVERIFY.search(s) and not _NO.search(s) and not re.search(r"\bcertain\s+(?:locations|states)\b", s, re.I):
            everify = True
        cpt, opt = bool(_CPT.search(s)), bool(_OPT_CAPS.search(s) and _OPT.search(s))
        if cpt or opt:
            if _NO.search(s):
                refuses = True
            elif _ACCEPTS.search(s):
                accepts |= {k for k, hit in (("cpt", cpt), ("opt", opt), ("stem_opt", bool(_STEM.search(s)))) if hit}
        elif _FUTURE.search(s) and (_NO.search(s) or re.search(r"\bwithout\b", s, re.I)):
            refuses = True
    return VisaInfo(frozenset(accepts), refuses and not accepts, everify)


def everify_companies(jobs: Iterable[dict]) -> set[str]:
    """Companies that say in any of their posts that they use E-Verify. Others may use it without saying so."""
    return {j["company"] for j in jobs if visa_info(j.get("description") or "").everify}


def fits(job: dict, visa: Visa, everify: set[str]) -> bool:
    reasons = set(job.get("sponsorship_reasons") or [])
    if visa in ("h1b", "green_card"):
        sponsors = job.get("h1b_total_approvals") if visa == "h1b" else green_cards(job.get("company_key", ""))
        return job.get("sponsorship_status") != "blocked" and bool(sponsors)
    info = visa_info(job.get("description") or "")
    if visa in info.accepts:
        return True
    if info.refuses_f1 or reasons & _NEVER:
        return False
    if visa == "cpt":
        return job.get("level") == "internship"
    return visa == "opt" or job["company"] in everify
