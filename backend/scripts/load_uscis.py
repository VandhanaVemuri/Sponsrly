"""Load USCIS H-1B Employer Data Hub files into the store.

1. Download the yearly files from uscis.gov ("H-1B Employer Data Hub Files").
2. Put them in backend/data/uscis/  (CSV, any year).
3. python -m scripts.load_uscis
4. Then print the top sponsors, to pick which career boards to add:
   python -m scripts.load_uscis --top 50
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.sources.uscis import aggregate, read_file, summarize  # noqa: E402
from app.store import get_store  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(get_settings().data_dir / "uscis"))
    ap.add_argument("--top", type=int, default=0, help="print the N employers with most approvals in the latest year")
    args = ap.parse_args()

    files = sorted(p for p in Path(args.dir).glob("*") if p.suffix.lower() in {".csv", ".txt", ".tsv"})
    if not files:
        sys.exit(f"No files in {args.dir}. Download them from the USCIS H-1B Employer Data Hub first.")

    rows = []
    for p in files:
        part = read_file(p)
        print(f"  {p.name}: {len(part):,} rows")
        rows.extend(part)

    years = aggregate(rows)
    n = get_store().upsert_sponsor_years(years)
    print(f"Saved {n:,} employer-year rows.")

    if args.top:
        summ = sorted(summarize(years).values(), key=lambda s: s["latest_approvals"], reverse=True)
        print(f"\nTop {args.top} sponsors (latest year):")
        for s in summ[: args.top]:
            rate = f"{s['approval_rate']:.0%}" if s["approval_rate"] is not None else "n/a"
            print(f"  {s['display_name'][:40]:<40} FY{s['latest_fiscal_year']}: {s['latest_approvals']:>6}  approval rate {rate}")


if __name__ == "__main__":
    main()
