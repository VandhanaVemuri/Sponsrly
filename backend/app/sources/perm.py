"""Green card (PERM) approvals per company, from the US Department of Labor.

PERM is the first step when a company sponsors a worker for a green card. The yearly file is large
and has contact details of people, so scripts/load_green_cards.py keeps only one number per company
in data/green_cards.json, and the API reads that.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.core.companies import normalize_company


def count_approvals(rows) -> dict:
    """rows: the sheet's rows, header first. Counts approved applications per company."""
    rows = iter(rows)
    header = list(next(rows))
    name, status, decided = (header.index(c) for c in ("EMP_BUSINESS_NAME", "CASE_STATUS", "DECISION_DATE"))
    employers: Counter[str] = Counter()
    last = None
    for r in rows:
        # "Certified - Expired" was approved too: an approval has to be used within 180 days.
        key = normalize_company(str(r[name] or ""))
        if key and str(r[status]).startswith("Certified"):
            employers[key] += 1
            last = max(last or r[decided], r[decided])
    if not last:
        raise ValueError("No approved applications found in this file")
    return {"fiscal_year": last.year + (last.month >= 10), "employers": dict(sorted(employers.items()))}


@lru_cache
def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"fiscal_year": None, "employers": {}}


def green_cards(company_key: str) -> dict | None:
    data = _load(get_settings().data_dir / "green_cards.json")
    n = data["employers"].get(company_key)
    return {"approvals": n, "fiscal_year": data["fiscal_year"]} if n else None
