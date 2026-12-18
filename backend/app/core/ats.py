"""Rule-based ATS check. No AI: every result can be explained to the user."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parsers import ParsedResume
from .skills import extract_skills

WEAK_VERBS = ("worked on", "helped", "responsible for", "assisted", "involved in", "participated in", "tasked with")
STRONG_VERB_HINT = (
    "built", "designed", "developed", "led", "created", "implemented", "launched", "improved",
    "reduced", "increased", "automated", "deployed", "trained", "analyzed", "optimized", "architected",
)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(\+?\d[\d\s().-]{8,}\d)")
_LINKEDIN = re.compile(r"linkedin\.com/in/", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[•●▪◦\-*–]|\d+\.)\s+(.+)$")
_NUMBER = re.compile(r"\d|%|\$")
_DATE_FORMATS = {
    "Mon YYYY": re.compile(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(?:19|20)\d\d\b", re.I),
    "MM/YYYY": re.compile(r"\b(?:0?[1-9]|1[0-2])/(?:19|20)\d\d\b"),
    "YYYY only": re.compile(r"(?<![/\w])(?:19|20)\d\d\s*(?:-|–|to)\s*(?:(?:19|20)\d\d|present)\b", re.I),
}


@dataclass
class Check:
    id: str
    status: str  # "pass" | "warn" | "fail"
    message: str
    fix: str = ""


def bullets(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        m = _BULLET.match(line)
        if m and len(m.group(1).split()) >= 4:
            out.append(m.group(1).strip())
    return out


def run_ats(resume: ParsedResume, jd: str | None = None) -> dict:
    checks: list[Check] = []
    text = resume.text

    # 1. Text can be read at all
    words = len(text.split())
    if words < 80:
        checks.append(Check("readable", "fail", "Very little text could be read from this file",
                            "It may be a scanned image. Export it again as a text-based PDF."))
    else:
        checks.append(Check("readable", "pass", "Text-based file, readable by ATS"))

    # 2. Sections
    must = {"education", "experience", "skills"}
    have = set(resume.sections)
    has_work = bool(have & {"experience", "projects"})
    missing = sorted(must - have - ({"experience"} if has_work else set()))
    if missing:
        checks.append(Check("sections", "fail", f"Missing standard section headings: {', '.join(missing)}",
                            "Use plain headings like Education, Experience, Projects, Skills."))
    else:
        checks.append(Check("sections", "pass", "Standard section headings found"))

    # 3. Contact info
    contact = {"email": bool(_EMAIL.search(text)), "phone": bool(_PHONE.search(text)),
               "LinkedIn": bool(_LINKEDIN.search(text))}
    lacking = [k for k, v in contact.items() if not v]
    if not contact["email"]:
        checks.append(Check("contact", "fail", "No email address found", "Put your email in the header as plain text."))
    elif lacking:
        checks.append(Check("contact", "warn", f"Contact info missing: {', '.join(lacking)}",
                            "Add them as plain text in the header, not in an image or icon."))
    else:
        checks.append(Check("contact", "pass", "Contact info parsed (email, phone, LinkedIn)"))

    # 4. Layout
    if resume.has_tables or resume.multi_column_suspected:
        checks.append(Check("layout", "warn", "Tables or columns detected",
                            "Some ATS read columns out of order. A single-column layout is safest."))
    else:
        checks.append(Check("layout", "pass", "Single column, no tables"))
    if resume.has_images:
        checks.append(Check("images", "warn", "Images or icons found",
                            "ATS ignore images. Make sure nothing important is only in a picture."))

    # 5. Length
    if resume.pages > 2:
        checks.append(Check("length", "warn", f"{resume.pages} pages", "For students and new grads, aim for 1 page."))
    elif words > 900:
        checks.append(Check("length", "warn", f"About {words} words, on the long side", "Aim for 450–750 words."))
    else:
        checks.append(Check("length", "pass", f"{resume.pages} page(s), good length"))

    # 6. Dates
    used = []
    rest = text
    for name, pat in _DATE_FORMATS.items():  # remove each format once found, so "Aug 2026 – Present"
        if pat.search(rest):                 # isn't also counted as "YYYY only"
            used.append(name)
            rest = pat.sub(" ", rest)
    if len(used) > 1:
        checks.append(Check("dates", "warn", f"Mixed date formats ({', '.join(used)})", "Pick one, e.g. Jan 2025 – May 2026."))
    elif used:
        checks.append(Check("dates", "pass", f"Consistent date format ({used[0]})"))

    # 7. Bullets: numbers and verbs
    bl = bullets(text)
    if bl:
        with_numbers = sum(1 for b in bl if _NUMBER.search(b))
        weak = [b for b in bl if b.lower().startswith(WEAK_VERBS)]
        if with_numbers / len(bl) < 0.4:
            checks.append(Check("metrics", "warn", f"Only {with_numbers} of {len(bl)} bullets include numbers or results",
                                "Add real numbers where you have them: users, %, time saved, dataset size."))
        else:
            checks.append(Check("metrics", "pass", f"{with_numbers} of {len(bl)} bullets show numbers or results"))
        if weak:
            checks.append(Check("verbs", "warn", f"{len(weak)} bullets start with weak verbs",
                                "Start with what you did: Built, Designed, Trained, Automated…"))
        else:
            checks.append(Check("verbs", "pass", "Bullets start with action verbs"))
    else:
        checks.append(Check("bullets", "warn", "No bullet points found",
                            "Use bullets under each role and project so ATS and recruiters can scan them."))

    # 8. Keywords from the job description
    if jd:
        jd_sk = set(extract_skills(jd))
        cv_sk = set(extract_skills(text))
        miss = sorted(jd_sk - cv_sk)
        if not jd_sk:
            pass
        elif len(miss) / len(jd_sk) > 0.4:
            checks.append(Check("keywords", "fail", f"Missing {len(miss)} of {len(jd_sk)} job keywords",
                                "Only add skills you actually have. See the skills list for details."))
        elif miss:
            checks.append(Check("keywords", "warn", f"Missing {len(miss)} of {len(jd_sk)} job keywords"))
        else:
            checks.append(Check("keywords", "pass", "All job keywords appear in your resume"))

    points = {"pass": 1.0, "warn": 0.5, "fail": 0.0}
    score = round(100 * sum(points[c.status] for c in checks) / len(checks))
    return {
        "score": score,
        "passed": sum(c.status == "pass" for c in checks),
        "warnings": sum(c.status == "warn" for c in checks),
        "issues": sum(c.status == "fail" for c in checks),
        "checks": [c.__dict__ for c in checks],
    }
