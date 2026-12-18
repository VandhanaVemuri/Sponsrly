"""Pull jobs from every company in data/companies.csv and save what changed.

Runs every hour with GitHub Actions (.github/workflows/fetch-jobs.yml), or by hand:
    python -m scripts.fetch_jobs
    python -m scripts.fetch_jobs --only stripe       # one company
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.core.companies import normalize_company  # noqa: E402
from app.core.skills import extract_skills  # noqa: E402
from app.core.sponsorship import check_sponsorship  # noqa: E402
from app.sources.ats_boards import Job, fetch_board, is_us_location, make_client, seniority  # noqa: E402
from app.store import Store, get_store  # noqa: E402

WORKERS = 6  # boards downloaded at the same time; keep it low to be polite
RETRY_AFTER = 3  # seconds

# Part of every job's hash: when we change how jobs are read, all of them are read again.
RULES = hashlib.sha256("".join(
    (ROOT / p).read_text(encoding="utf-8")
    for p in ("app/core/companies.py", "app/core/skills.py", "app/core/sponsorship.py", "app/sources/ats_boards.py")
).encode()).hexdigest()


def content_hash(job: Job, sponsor: dict) -> str:
    data = [RULES, job.to_dict(), sponsor.get("total_approvals"), sponsor.get("latest_approvals")]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:32]


def enrich(job: Job, sponsor: dict) -> dict:
    d = job.to_dict()
    sp = check_sponsorship(job.description)
    d.update({
        "company_key": normalize_company(job.company),
        "is_us": is_us_location(job.location),
        "level": seniority(job.title),
        "skills": sorted(extract_skills(f"{job.title}\n{job.description}")),
        "sponsorship_status": sp.status,
        "sponsorship_reasons": sp.reasons,
        "h1b_total_approvals": sponsor.get("total_approvals") or 0,
        "h1b_latest_approvals": sponsor.get("latest_approvals") or 0,
        "active": True,
        "content_hash": content_hash(job, sponsor),
    })
    return d


def download(client: httpx.Client, row: dict) -> list[Job] | Exception:
    """One company's jobs. Tries twice; returns the error so one bad board doesn't stop the run."""
    for attempt in (1, 2):
        try:
            return fetch_board(client, row["ats"], row["token"], row["company"])
        except Exception as e:
            if attempt == 2:
                return e
            time.sleep(RETRY_AFTER)
    raise AssertionError("unreachable")


def update(store: Store, rows: list[dict], client: httpx.Client) -> dict[str, int]:
    """Compare every board with what is saved, then save only new, changed and closed jobs."""
    sponsors = store.sponsors([normalize_company(r["company"]) for r in rows])
    saved = store.job_index()
    changed: list[dict] = []
    closed: list[str] = []
    stats = {"new": 0, "updated": 0, "closed": 0, "open": 0, "failed": 0}

    with ThreadPoolExecutor(WORKERS) as pool:
        for r, jobs in zip(rows, pool.map(lambda r: download(client, r), rows)):
            name = f"{r['company']} ({r['ats']}/{r['token']})"
            if isinstance(jobs, Exception):
                print(f"  ! {name}: {jobs}")
                stats["failed"] += 1
                continue
            sponsor = sponsors.get(normalize_company(r["company"])) or {}
            here = {j.id: j for j in jobs if is_us_location(j.location)}  # the site only shows US jobs
            open_before = {i for i, s in saved.items()
                           if s["active"] and s["source"] == r["ats"].lower() and s["company"] == r["company"]}
            if not jobs and open_before:
                print(f"  ! {name}: the board came back empty, keeping its {len(open_before)} saved jobs")
                stats["failed"] += 1
                continue
            new = [j for i, j in here.items() if i not in saved]
            edited = [j for i, j in here.items() if i in saved
                      and not (saved[i]["active"] and saved[i]["content_hash"] == content_hash(j, sponsor))]
            gone = sorted(open_before - here.keys())
            changed += [enrich(j, sponsor) for j in new + edited]
            closed += gone
            stats["open"] += len(here)
            stats["new"] += len(new)
            stats["updated"] += len(edited)
            stats["closed"] += len(gone)
            if new or edited or gone:
                print(f"  {r['company']:<28} {len(new):>4} new, {len(edited):>4} updated, {len(gone):>4} closed")

    store.upsert_jobs(changed)
    store.close_jobs(closed)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--companies", default=str(get_settings().data_dir / "companies.csv"))
    ap.add_argument("--only", help="token of a single board to fetch")
    args = ap.parse_args()

    with open(args.companies, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("token") and not r["company"].startswith("#")]
    if args.only:
        rows = [r for r in rows if r["token"] == args.only]

    started = time.monotonic()
    with make_client() as client:
        s = update(get_store(), rows, client)
    print(f"Done in {time.monotonic() - started:.0f}s: {s['open']} open US jobs. "
          f"{s['new']} new, {s['updated']} updated, {s['closed']} closed. {s['failed']} of {len(rows)} boards failed.")
    return 1 if s["failed"] * 4 > len(rows) else 0  # many failures: let GitHub report the run as failed


if __name__ == "__main__":
    sys.exit(main())
