"""Where jobs and visa data live.

LocalStore  -> JSON files in backend/data/ (no setup, good for development)
SupabaseStore -> your Supabase Postgres via its REST API (production)

Both have the same methods, so the API code doesn't care which one runs.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Protocol

import httpx

from app.config import Settings, get_settings
from app.core.search import search
from app.sources.uscis import use_last_full_year


class Store(Protocol):
    def find_jobs(self, q: str = "", sponsor_only: bool = True, hide_blocked: bool = True,
                  level: str | list[str] | None = None, remote: bool | None = None,
                  ) -> tuple[list[dict], dict[str, int]]: ...  # shared jobs (don't change them), ranks by id
    def search_jobs(self, q: str = "", sponsor_only: bool = True, hide_blocked: bool = True,
                    level: str | list[str] | None = None, remote: bool | None = None) -> list[dict]: ...
    def get_job(self, job_id: str) -> dict | None: ...
    def upsert_jobs(self, jobs: list[dict]) -> int: ...
    def job_index(self) -> dict[str, dict]: ...  # id -> source, company, active, content_hash
    def close_jobs(self, ids: list[str]) -> int: ...
    def upsert_sponsor_years(self, rows: list[dict]) -> int: ...
    def sponsors(self, keys: list[str]) -> dict[str, dict]: ...


def _matches(job: dict, sponsor_only: bool, hide_blocked: bool, level: str | list[str] | None,
             remote: bool | None) -> bool:
    if hide_blocked and job.get("sponsorship_status") == "blocked":
        return False
    if sponsor_only and not job.get("h1b_total_approvals"):
        return False
    if level and job.get("level") not in ([level] if isinstance(level, str) else level):
        return False
    if remote is not None and bool(job.get("remote")) != remote:
        return False
    return True


def _posted(job: dict) -> datetime:
    """When the job was posted. Boards use different time zones, so compare real times, not text."""
    return _time(job.get("posted_at") or "")


@lru_cache(maxsize=20_000)
def _time(text: str) -> datetime:
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def posted_within(jobs: list[dict], days: int) -> list[dict]:
    """Jobs from the last N days (1 = last 24 hours). Jobs without a date are left out."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return [j for j in jobs if _posted(j) >= since]


def _find(jobs: Iterable[dict], q: str, sponsor_only: bool, hide_blocked: bool,
          level: str | list[str] | None, remote: bool | None) -> tuple[list[dict], dict[str, int]]:
    """Every matching job, closest to the search first, then newest, and the search rank of each (none without a search).

    These are the cached jobs themselves. Copying thousands for every search used up a small server's memory.
    """
    jobs = [j for j in jobs if j.get("active", True) and j.get("is_us", True)]
    ranks = search(jobs, q) if q else None
    found = [j for j in jobs
             if (ranks is None or j["id"] in ranks) and _matches(j, sponsor_only, hide_blocked, level, remote)]
    found.sort(key=_posted, reverse=True)
    if ranks:
        found.sort(key=lambda j: ranks[j["id"]])
    return found, ranks or {}


def _copies(found: list[dict], ranks: dict[str, int]) -> list[dict]:
    return [{**j, "search_rank": ranks[j["id"]]} if ranks else dict(j) for j in found]


# Python keeps a text in 1 byte per letter only if every letter is a plain Latin one. A single curly quote
# or bullet doubles it, which is 60 MB over all descriptions. Students still see the original: get_job
# reads it from the database.
_PLAIN = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                        "\u2022": "\u00b7", "\u2026": "...", "\u200b": "", "\ufeff": ""})


def compact(text: str) -> str:
    """The same text with only plain Latin letters, for searching and matching."""
    return re.sub(r"[^\x00-\xff]", " ", text.translate(_PLAIN))


INDEX_FIELDS = ("source", "company", "active", "content_hash")


class LocalStore:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.jobs_path = data_dir / "jobs.json"
        self.sponsors_path = data_dir / "sponsors.json"
        self.years_path = data_dir / "h1b_employer_years.json"
        self._cache: dict[Path, tuple[int, object]] = {}

    def _load(self, path: Path, sample: str, default):
        for p in (path, self.dir / sample):
            if p.exists():
                changed = p.stat().st_mtime_ns  # re-read only when the file changes
                if p not in self._cache or self._cache[p][0] != changed:
                    self._cache[p] = (changed, json.loads(p.read_text()))
                return self._cache[p][1]
        return default

    def _jobs(self) -> dict[str, dict]:
        return {j["id"]: j for j in self._load(self.jobs_path, "jobs_sample.json", [])}

    def search_jobs(self, q="", sponsor_only=True, hide_blocked=True, level=None, remote=None):
        return _copies(*self.find_jobs(q, sponsor_only, hide_blocked, level, remote))

    def find_jobs(self, q="", sponsor_only=True, hide_blocked=True, level=None, remote=None):
        return _find(self._jobs().values(), q, sponsor_only, hide_blocked, level, remote)

    def get_job(self, job_id):
        job = self._jobs().get(job_id)
        return dict(job) if job else None

    def _save_jobs(self, jobs: dict[str, dict]) -> None:
        # Write a new file, then swap it in, so a running site never reads a half-written one.
        tmp = self.jobs_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(list(jobs.values()), indent=1))
        for attempt in range(20):
            try:
                os.replace(tmp, self.jobs_path)
                return
            except PermissionError:  # Windows: the site is reading the file right now
                if attempt == 19:
                    raise
                time.sleep(0.25)

    def job_index(self):
        current = self._jobs() if self.jobs_path.exists() else {}
        return {i: {f: j.get(f) for f in INDEX_FIELDS} for i, j in current.items()}

    def upsert_jobs(self, jobs):
        if not jobs:
            return 0
        current = self._jobs() if self.jobs_path.exists() else {}
        now = datetime.now(timezone.utc).isoformat()
        for j in jobs:
            current[j["id"]] = {**current.get(j["id"], {}), **j, "fetched_at": now}
        self._save_jobs(current)
        return len(jobs)

    def close_jobs(self, ids):
        if not ids:
            return 0
        current = self._jobs()
        for i in ids:
            current[i]["active"] = False
        self._save_jobs(current)
        return len(ids)

    def upsert_sponsor_years(self, rows):
        from app.sources.uscis import summarize
        self.years_path.write_text(json.dumps(rows))
        self.sponsors_path.write_text(json.dumps(summarize(rows)))
        return len(rows)

    def sponsors(self, keys):
        allsp = self._load(self.sponsors_path, "sponsors_sample.json", {})
        return {k: use_last_full_year(allsp[k]) for k in keys if k in allsp}


class SupabaseStore:
    """Talks to Supabase's PostgREST API with the service key (server-side only)."""

    PAGE = 1000  # Supabase returns at most 1000 rows per request by default
    REFRESH_EVERY = 10 * 60  # seconds between checks for changed jobs
    SPONSORS_TTL = 6 * 3600  # seconds; H-1B numbers change a few times a year
    OVERLAP = timedelta(minutes=15)  # look back a little further, in case a save was still in progress

    def __init__(self, settings: Settings):
        self.base = settings.supabase_url.rstrip("/") + "/rest/v1"
        self.headers = {
            "apikey": settings.supabase_service_key,
            "Authorization": f"Bearer {settings.supabase_service_key}",
            "Content-Type": "application/json",
        }
        self.client = httpx.Client(timeout=30, headers=self.headers)
        self._jobs: dict[str, dict] = {}
        self._checked: datetime | None = None  # when we last asked for changes
        self._next_check = 0.0
        self._lock = threading.Lock()
        self._refresher: threading.Thread | None = None
        self._sponsors: dict[str, tuple[float, dict | None]] = {}  # key -> when read, row (None = no record)

    def _read_jobs(self, params: dict) -> list[dict]:
        """All matching rows. Continues after the last id, so rows changing meanwhile can't cause gaps."""
        rows: list[dict] = []
        while True:
            after = {"id": f"gt.{rows[-1]['id']}"} if rows else {}
            r = self.client.get(f"{self.base}/jobs", params={**params, **after, "order": "id", "limit": str(self.PAGE)})
            r.raise_for_status()
            page = r.json()
            for row in page:
                if row.get("description"):
                    row["description"] = compact(row["description"])
            rows.extend(page)
            if len(page) < self.PAGE:
                return rows

    def _active_jobs(self) -> list[dict]:
        """Open US jobs, kept in memory. Only the very first call waits for the download. Later
        checks for changes run in the background, and searches use the current list meanwhile."""
        with self._lock:
            if self._checked is None:
                self._load_all()
            elif time.monotonic() >= self._next_check and not (self._refresher and self._refresher.is_alive()):
                self._refresher = threading.Thread(target=self._load_changes, daemon=True)
                self._refresher.start()
            return list(self._jobs.values())

    def _load_all(self) -> None:
        started = datetime.now(timezone.utc)
        rows = self._read_jobs({"select": "*", "active": "eq.true", "is_us": "eq.true"})
        self._jobs = {j["id"]: j for j in rows}
        self._checked = started
        self._next_check = time.monotonic() + self.REFRESH_EVERY

    def _load_changes(self) -> None:
        started = datetime.now(timezone.utc)
        try:
            since = (self._checked - self.OVERLAP).isoformat()
            jobs = dict(self._jobs)
            for j in self._read_jobs({"select": "*", "fetched_at": f"gte.{since}"}):
                if j["active"] and j["is_us"]:
                    jobs[j["id"]] = j
                else:
                    jobs.pop(j["id"], None)
            self._jobs = jobs  # swapped in one step, so a search never sees a half-updated list
            self._checked = started
        except Exception:
            logging.getLogger("uvicorn.error").exception("Could not refresh jobs; showing the last ones")
        finally:
            self._next_check = time.monotonic() + self.REFRESH_EVERY

    def search_jobs(self, q="", sponsor_only=True, hide_blocked=True, level=None, remote=None):
        return _copies(*self.find_jobs(q, sponsor_only, hide_blocked, level, remote))

    def find_jobs(self, q="", sponsor_only=True, hide_blocked=True, level=None, remote=None):
        return _find(self._active_jobs(), q, sponsor_only, hide_blocked, level, remote)

    def get_job(self, job_id):
        r = self.client.get(f"{self.base}/jobs", params={"id": f"eq.{job_id}", "select": "*"})
        r.raise_for_status()
        rows = r.json()
        return rows[0] if rows else None

    def _upsert(self, table: str, rows: list[dict], conflict: str) -> int:
        n = 0
        for i in range(0, len(rows), 500):
            chunk = rows[i: i + 500]
            r = self.client.post(
                f"{self.base}/{table}", params={"on_conflict": conflict}, content=json.dumps(chunk),
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
            )
            r.raise_for_status()
            n += len(chunk)
        return n

    def job_index(self):
        rows = self._read_jobs({"select": ",".join(("id",) + INDEX_FIELDS)})
        return {r["id"]: r for r in rows}

    def upsert_jobs(self, jobs):
        # fetched_at is set right before saving: the site uses it to find changed jobs.
        n = 0
        for i in range(0, len(jobs), 500):
            now = datetime.now(timezone.utc).isoformat()
            n += self._upsert("jobs", [{**j, "fetched_at": now} for j in jobs[i: i + 500]], "id")
        return n

    def close_jobs(self, ids):
        for i in range(0, len(ids), 100):  # ids go in the web address, which has a length limit
            inlist = ",".join(f'"{x}"' for x in ids[i: i + 100])
            r = self.client.patch(
                f"{self.base}/jobs", params={"id": f"in.({inlist})"},
                content=json.dumps({"active": False, "fetched_at": datetime.now(timezone.utc).isoformat()}),
                headers={"Prefer": "return=minimal"},
            )
            r.raise_for_status()
        return len(ids)

    def upsert_sponsor_years(self, rows):
        return self._upsert("h1b_employer_years", rows, "employer_key,fiscal_year")

    def sponsors(self, keys):
        now = time.monotonic()
        known = {k: v for k, v in self._sponsors.items() if now - v[0] < self.SPONSORS_TTL}
        missing = [k for k in keys if k not in known]
        for i in range(0, len(missing), 100):
            chunk = missing[i: i + 100]
            inlist = ",".join(f'"{k}"' for k in chunk)
            r = self.client.get(f"{self.base}/h1b_sponsors", params={"employer_key": f"in.({inlist})", "select": "*"})
            r.raise_for_status()
            rows = {row["employer_key"]: use_last_full_year(row) for row in r.json()}
            known.update({k: (now, rows.get(k)) for k in chunk})
        self._sponsors = known
        return {k: known[k][1] for k in keys if known[k][1]}


_store: Store | None = None


def get_store() -> Store:
    global _store
    if _store is None:
        s = get_settings()
        _store = SupabaseStore(s) if s.use_supabase else LocalStore(s.data_dir)
    return _store
