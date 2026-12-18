"""Count green card (PERM) approvals per company.

1. Download "PERM_Disclosure_Data_FY<year>_Q4.xlsx" from
   https://www.dol.gov/agencies/eta/foreign-labor/performance (about 100 MB).
2. Put it in backend/data/perm/
3. pip install openpyxl
4. python -m scripts.load_green_cards     (takes a few minutes, uses the newest file)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.sources.perm import count_approvals  # noqa: E402


def main() -> None:
    import openpyxl  # only needed here, so the API doesn't have to install it

    data = get_settings().data_dir
    files = sorted((data / "perm").glob("*.xlsx"))
    if not files:
        sys.exit(f"No .xlsx file in {data / 'perm'}. See the steps at the top of this script.")
    sheet = openpyxl.load_workbook(files[-1], read_only=True).worksheets[0]
    result = count_approvals(sheet.iter_rows(values_only=True))
    (data / "green_cards.json").write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    print(f"{files[-1].name}: {sum(result['employers'].values()):,} approvals for {len(result['employers']):,} companies, "
          f"FY{result['fiscal_year']}")


if __name__ == "__main__":
    main()
