"""Flag job descriptions that rule out visa holders.

v1 is phrase rules, which are fast, free and explainable. Later, send only the
"unclear" jobs to an LLM for a second opinion.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Words that can sit in front of "sponsorship": "visa", "H-1B", "employment visa", "immigration"...
_KIND = (r"(?:(?:any|new|current|future|visa|h-?1b|f-?1(?:\s+or)?|work|employment(?:[- ]based)?|employer|company|immigration|"
         r"non-?immigrant|u\.?s\.?)\s+){0,4}")
_NOT = r"(?:unable|not|cannot|can't|won't|don't|doesn't|isn't|aren't)"
_US = r"(?:u\.?s\.?|united states)"

# Each rule: (pattern, reason shown to the student). Matching ignores case.
BLOCKING = [
    # "We can't sponsor visas for every role" is not a refusal, so "for every/all" is let through.
    (rf"\b{_NOT}\s+(?:currently\s+|be\s+)?(?:able\s+)?(?:to\s+)?(?:currently\s+)?(?:anticipate\s+)?(?:(?:offer|provid|support)(?:e|ing)?\s+)?{_KIND}"
     r"sponsor(?:ship|ing)?\b(?!\s+(?:visas?\s+)?for\s+(?:every|all)\b)", "Says it will not sponsor visas"),
    # "may not be able to employ candidates with certain visas, or support future H-1B sponsorship"
    (rf"\b{_NOT}\b[^\n]{{0,200}}?\bor\s+(?:offer|provide|support)\s+{_KIND}sponsorship\b", "Says it will not sponsor visas"),
    (rf"\bno\s+{_KIND}sponsorship\b", "Says no visa sponsorship"),
    (r"\bsponsorship(?:\s*:)?\s+(?:for\s+this\s+\w+\s+)?(?:(?:(?:is|will|can)\s*not|isn't|won't|can't|not)\s+(?:currently\s+)?(?:be\s+)?"
     r"(?:available|offered|provided|possible|supported)|(?:is\s+)?unavailable)\b", "Says sponsorship is not available"),
    (rf"\b(?:not\s+|in)eligible\s+for\s+{_KIND}sponsorship\b", "Says sponsorship is not available"),
    (rf"\bwithout\s+(?:requiring\s+|needing\s+|(?:the\s+)?need\s+(?:for|of)\s+)?(?:current\s+or\s+future\s+)?{_KIND}sponsorship\b(?!\s+for\s+an?\s+export\b)",
     "Requires work authorization without sponsorship"),
    (rf"\b(?:require|requiring|need|needing)\s+{_KIND}sponsorship\b[^.\n]{{0,60}}\b(?:not|cannot|won't|can't)\s+(?:be\s+)?(?:considered|eligible|accepted)\b",
     "Will not consider people who need sponsorship"),
    (r"\b(?:no|not\s+(?:accept|support|consider|hire))\s+(?:candidates?\s+(?:on|with)\s+)?(?:f-?1\s+|stem\s+)?(?:opt|cpt)\b(?!\s+(?:codes?|coding|in|out)\b)",
     "Does not accept OPT/CPT"),
    (rf"\b(?:must|required\s+to)\s+be\s+(?:an?\s+)?{_US}\s+citizen", "US citizens only"),
    (rf"\b{_US}\s+citizenship\b(?:(?!\bnot\b)[^\n]){{0,80}}?\brequired\b", "US citizens only"),
    (rf"\brequires?\s+{_US}\s+citizenship\b|\b{_US}\s+citizenship\s+due\s+to\b", "US citizens only"),
    (rf"\brequires?\b[^.\n]{{0,140}}\bbe\s+an?\s+{_US}\s+citizen\b", "US citizens only"),
    (rf"\b(?:restricted|limited|open\s+only)\s+to\s+{_US}\s+(?:citizens|persons)\b", "Citizens or green card holders only"),
    (rf"\b(?:must|required)\b[^\n]{{0,80}}?\b{_US}\s+person\s+status\b", "Citizens or green card holders only"),
    (rf"\b{_US}\s+citizens?\s+only\b", "US citizens only"),
    (r"\bcitizens?\s+(?:or|and)\s+(?:green\s+card|permanent\s+residents?)\s+(?:holders\s+)?only\b", "Citizens or green card holders only"),
    (r"\b(?:active|current)\s+(?:secret|top\s+secret|ts/sci|security)\s+clearance\b(?!\s+(?:is\s+)?not\s+(?:required|needed))",
     "Needs a security clearance (citizens only)"),
    (r"\b(?:ability|able)\s+to\s+obtain\s+(?:an?\s+)?(?:security\s+)?clearance\b", "Needs a security clearance (citizens only)"),
    # \b matters: without it "itar" also matches "military" and "humanitarian".
    # ITAR alone can just be a topic of the job ("knowledge of ITAR"), so look for who is allowed nearby.
    (r"\bitar\b[^\n]{0,200}?\b(?:u\.?s\.?\s+(?:persons?|citizens?)|permanent\s+residents?)\b"
     r"|\bu\.?s\.?\s+(?:persons?|citizens?)\b[^\n]{0,200}?\bitar\b"
     r"|\bexport[\s-]+control(?:s|led)?\b[^\n]{0,150}?\bu\.?s\.?\s+persons?\b", "ITAR / US persons only"),
]

FRIENDLY = [
    (r"\b(?:will|can|do|happy\s+to|able\s+to)\s+sponsor\b[^.\n]{0,60}\b(?:visas?|h-?1b|green\s+cards?|immigration|work\s+authori[sz]ation|candidates)\b",
     "Mentions sponsoring visas"),
    (rf"\b(?:will|can|do|happy\s+to|able\s+to)\s+(?:provide|offer)\s+{_KIND}sponsorship\b", "Mentions sponsoring visas"),
    (rf"\bsupportive\s+of\s+{_KIND}sponsorship\b", "Mentions sponsoring visas"),
    (r"\bvisa\s+sponsorship\s+(?:is\s+)?(?:available|provided|offered)\b", "Visa sponsorship available"),
    (r"\bh-?1b\s+(?:sponsorship|transfers?)\b", "Mentions H-1B sponsorship"),
    # Capitals only, so "opt in" doesn't count. CPT alone doesn't either: it is usually medical billing codes.
    (r"(?-i:\bOPT\b)(?!\s+(?:in|out)\b)|\bstem\s+opt\b", "Mentions OPT/CPT"),
]

_B = [(re.compile(p, re.I), r) for p, r in BLOCKING]
_F = [(re.compile(p, re.I), r) for p, r in FRIENDLY]


@dataclass
class SponsorshipCheck:
    status: str  # "blocked" | "friendly" | "unclear"
    reasons: list[str]
    evidence: list[str]


def _snippet(text: str, m: re.Match) -> str:
    s, e = max(0, m.start() - 50), min(len(text), m.end() + 50)
    return ("…" if s else "") + text[s:e].replace("\n", " ").strip() + ("…" if e < len(text) else "")


def check_sponsorship(jd: str) -> SponsorshipCheck:
    jd = jd.replace("\u2019", "'")  # job posts often use a curly apostrophe: don’t, can’t
    reasons, evidence = [], []
    for pat, reason in _B:
        m = pat.search(jd)
        if m:
            # "we are not able to sponsor... however we do sponsor H-1B transfers" is rare; keep it simple.
            if reason not in reasons:
                reasons.append(reason)
                evidence.append(_snippet(jd, m))
    if reasons:
        return SponsorshipCheck("blocked", reasons, evidence)
    for pat, reason in _F:
        m = pat.search(jd)
        if m and reason not in reasons:
            reasons.append(reason)
            evidence.append(_snippet(jd, m))
    return SponsorshipCheck("friendly" if reasons else "unclear", reasons, evidence)
