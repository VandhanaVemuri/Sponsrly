"""Company-name normalization, so "Google LLC" in USCIS data matches "Google" on a job board."""

from __future__ import annotations

import re
import unicodedata

SUFFIXES = {
    "inc", "incorporated", "llc", "l l c", "ltd", "limited", "corp", "corporation", "co", "company",
    "plc", "lp", "llp", "pllc", "pc", "na", "n a", "gmbh", "ag", "sa", "bv", "pvt", "private",
    "holdings", "holding", "group", "the", "usa", "us", "america", "of america", "north america",
    "technologies", "technology", "tech", "labs", "software", "systems", "services", "solutions",
}

# Known renames / brand vs legal names. Extend as you find misses.
ALIASES = {
    "meta platforms": "meta",
    "facebook": "meta",
    "alphabet": "google",
    "amazon com services": "amazon",
    "amazon web services": "amazon",
    "amazon com": "amazon",
    "microsoft corporation": "microsoft",
    "international business machines": "ibm",
    "jpmorgan chase": "jpmorgan",
    "jp morgan chase": "jpmorgan",
    "tata consultancy": "tcs",
    "cognizant technology solutions": "cognizant",
    # Legal names checked against the USCIS files (same tax ID digits and city).
    "1debit": "chime",
    "atieva": "lucid motors",
    "lucid usa": "lucid motors",  # not "Lucid Software", a different company
    "chime financial": "chime",
    "elasticsearch": "elastic",
    "eshares": "carta",
    "faire wholesale": "faire",
    "functional software": "sentry",
    "imc americas": "imc",
    "jump operations": "jump trading",
    "maplebear": "instacart",
    "mulberry management": "oscar health",
    "oscar management": "oscar health",
    "openai opco": "openai",
    "point72 asset management": "point72",
    "point72 l p": "point72",
    "ramp business": "ramp",
    "robinhood markets": "robinhood",
    "samsara networks": "samsara",
    "social finance": "sofi",
    "square inc": "block",
    "twitch interactive": "twitch",
}


def normalize_company(name: str) -> str:
    if not name:
        return ""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\.com\b", " com", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    for long, short in ALIASES.items():
        if s == long or s.startswith(long + " "):
            return short
    tokens = s.split()
    # strip suffix words from the end (keep at least one token)
    while len(tokens) > 1 and tokens[-1] in SUFFIXES:
        tokens.pop()
    while len(tokens) > 1 and tokens[0] == "the":
        tokens.pop(0)
    s = " ".join(tokens)
    return ALIASES.get(s, s)
