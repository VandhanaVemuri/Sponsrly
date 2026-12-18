"""Read USCIS H-1B Employer Data Hub files.

Download the yearly files from the "H-1B Employer Data Hub Files" page on uscis.gov
and put them in backend/data/uscis/. Column names have changed over the years
(e.g. "Initial Approval" vs "New Employment Approval"), and some files are UTF-16 and
tab-separated, so this reader looks at what each file contains instead of assuming.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from pathlib import Path

from app.core.companies import normalize_company


def _decode(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def _num(v: str | None) -> int:
    if not v:
        return 0
    v = v.replace(",", "").strip()
    try:
        return int(float(v))
    except ValueError:
        return 0


def read_file(path: Path) -> list[dict]:
    text = _decode(path.read_bytes())
    sample = text[:5000]
    delim = "\t" if sample.count("\t") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    cols = [c for c in (reader.fieldnames or []) if c]
    low = {c: c.lower() for c in cols}
    emp_col = next((c for c in cols if "employer" in low[c] or "petitioner name" in low[c]), None)
    fy_col = next((c for c in cols if "fiscal" in low[c]), None)
    state_col = next((c for c in cols if "state" in low[c]), None)
    city_col = next((c for c in cols if "city" in low[c]), None)
    appr_cols = [c for c in cols if "approval" in low[c]]
    den_cols = [c for c in cols if "denial" in low[c]]
    if not emp_col or not appr_cols:
        raise ValueError(f"{path.name}: could not find employer/approval columns in {cols}")
    rows = []
    for r in reader:
        name = (r.get(emp_col) or "").strip()
        if not name:
            continue
        rows.append({
            "employer": name,
            "fiscal_year": _num(r.get(fy_col)) if fy_col else None,
            "state": (r.get(state_col) or "").strip() if state_col else "",
            "city": (r.get(city_col) or "").strip() if city_col else "",
            "approvals": sum(_num(r.get(c)) for c in appr_cols),
            "denials": sum(_num(r.get(c)) for c in den_cols),
        })
    return rows


def aggregate(rows: list[dict]) -> list[dict]:
    """One row per (normalized employer, fiscal year)."""
    agg: dict[tuple[str, int | None], dict] = {}
    names: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        key_name = normalize_company(r["employer"])
        if not key_name:
            continue
        k = (key_name, r["fiscal_year"])
        a = agg.setdefault(k, {"employer_key": key_name, "fiscal_year": r["fiscal_year"], "approvals": 0, "denials": 0})
        a["approvals"] += r["approvals"]
        a["denials"] += r["denials"]
        names[key_name][r["employer"]] += r["approvals"] + 1
    out = []
    for a in agg.values():
        # display name = the legal name with the most filings
        a["display_name"] = max(names[a["employer_key"]].items(), key=lambda kv: kv[1])[0].title()
        out.append(a)
    out.sort(key=lambda x: (x["employer_key"], x["fiscal_year"] or 0))
    return out


# USCIS published these files before the year was complete. The 2023 file has 177,000 approvals; 2022 has 466,000.
# Remove a year from here after loading its full file.
PARTIAL_YEARS = {2023}


def use_last_full_year(sponsor: dict) -> dict:
    """Headline numbers from the last complete year, so a partial file doesn't make a company look like it stopped."""
    years = [{**y, "partial": y["fy"] in PARTIAL_YEARS} for y in sponsor.get("by_year") or []]
    if not years:
        return sponsor
    latest = max(years, key=lambda y: (not y["partial"], y["fy"] or 0))
    return {**sponsor, "by_year": years, "latest_fiscal_year": latest["fy"], "latest_approvals": latest["approvals"],
            "latest_partial": latest["partial"]}


def summarize(year_rows: list[dict]) -> dict[str, dict]:
    """Per employer: last full year's approvals, approval rate over all years, yearly series."""
    by: dict[str, list[dict]] = defaultdict(list)
    for r in year_rows:
        by[r["employer_key"]].append(r)
    out = {}
    for key, rs in by.items():
        rs.sort(key=lambda x: x["fiscal_year"] or 0)
        appr = sum(r["approvals"] for r in rs)
        den = sum(r["denials"] for r in rs)
        latest = rs[-1]
        out[key] = use_last_full_year({
            "employer_key": key,
            "display_name": latest["display_name"],
            "latest_fiscal_year": latest["fiscal_year"],
            "latest_approvals": latest["approvals"],
            "approval_rate": round(appr / (appr + den), 3) if appr + den else None,
            "total_approvals": appr,
            "by_year": [{"fy": r["fiscal_year"], "approvals": r["approvals"], "denials": r["denials"]} for r in rs[-6:]],
        })
    return out
