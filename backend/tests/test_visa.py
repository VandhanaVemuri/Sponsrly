"""Visa options in the job search. The sentences are from real job posts."""

import pytest
from test_search import make_jobs, search, use_jobs

from app.core.sponsorship import check_sponsorship
from app.core.visa import visa_info

NO_SPONSOR = "You must be independently authorized to work in the U.S. We are unable to sponsor an employment visa for this role."
ALL = {"cpt", "opt", "stem_opt", "h1b"}


def job(i, description="Build great software.", **extra):
    sp = check_sponsorship(description)
    return {**make_jobs(1)[0], "id": f"x:{i}", "company": f"C{i}", "description": description, "level": "internship",
            "sponsorship_status": sp.status, "sponsorship_reasons": sp.reasons, **extra}


@pytest.mark.parametrize("description, expected", [
    ("Build great software.", {"cpt", "opt", "h1b"}),
    ("We use E-Verify to confirm work authorization.", ALL),
    ("Acme participates in the E-Verify program in certain locations, as required by law.", {"cpt", "opt", "h1b"}),
    (NO_SPONSOR, {"cpt", "opt"}),
    ("Work authorization is required (CPT/OPT is accepted); visa sponsorship is unavailable", {"cpt", "opt"}),
    ("Work authorization is required, including F-1 students using CPT, OPT or STEM", ALL),
    ("We do not provide sponsorship for employment visa status (e.g., H-1B, OPT, or TN status).", set()),
    ("We are not able to offer new visa sponsorship or OPT hiring for this position.", set()),
    ("Authorization to work in the United States without current or future visa sponsorship.", set()),
    ("We may not be able to employ candidates with authorization related to certain U.S. visa categories, "
     "or support future H-1B sponsorship at this time.", set()),
    ("Applicants must be a U.S. citizen.", set()),
])
def test_fits(monkeypatch, tmp_path, description, expected):
    use_jobs(monkeypatch, tmp_path, [job(1, description)])
    assert {v for v in ALL if search(visa=v)["total"]} == expected


def test_cpt_is_for_internships(monkeypatch, tmp_path):
    use_jobs(monkeypatch, tmp_path, [job(1), job(2, level="entry")])
    assert [j["id"] for j in search(visa="cpt")["jobs"]] == ["x:1"]
    assert search(visa="opt")["total"] == 2


def test_everify_in_one_post_counts_for_the_company(monkeypatch, tmp_path):
    use_jobs(monkeypatch, tmp_path, [job(1, "We use E-Verify.", company="Acme", title="Chef"), job(2, company="Acme", title="Pilot"), job(3)])
    assert search(visa="stem_opt")["total"] == 2
    assert [j["id"] for j in search(visa="stem_opt", q="pilot")["jobs"]] == ["x:2"]


def test_h1b_needs_a_sponsor(monkeypatch, tmp_path):
    use_jobs(monkeypatch, tmp_path, [job(1), job(2, h1b_total_approvals=0)])
    assert [j["id"] for j in search(visa="h1b")["jobs"]] == ["x:1"]


def test_medical_billing_is_not_cpt():
    assert not visa_info("Knows claims data (e.g., CPT/HCPCS, ICD-10). Accepts CPT codes.").accepts


def test_green_card(monkeypatch, tmp_path):
    from app.sources import perm
    monkeypatch.setattr(perm, "_load", lambda _: {"fiscal_year": 2026, "employers": {"acme": 7}})
    use_jobs(monkeypatch, tmp_path, [job(1), job(2, company_key="other"), job(3, NO_SPONSOR)])
    found = search(visa="green_card")["jobs"]
    assert [j["id"] for j in found] == ["x:1"]
    assert found[0]["green_card"] == {"approvals": 7, "fiscal_year": 2026}


def test_count_green_card_approvals():
    from datetime import datetime

    from app.sources.perm import count_approvals
    rows = [("CASE_STATUS", "DECISION_DATE", "EMP_BUSINESS_NAME"),
            ("Certified", datetime(2025, 10, 1), "OpenAI OpCo, LLC"),
            ("Certified - Expired", datetime(2026, 9, 30), "OPENAI OPCO, LLC"),
            ("Denied", datetime(2026, 1, 1), "OpenAI OpCo, LLC"),
            ("Withdrawn", datetime(2026, 1, 1), "Other Inc"),
            ("Certified", datetime(2026, 1, 1), "Point72, L.P."),
            ("Certified", datetime(2026, 1, 1), 360)]
    assert count_approvals(rows) == {"fiscal_year": 2026, "employers": {"360": 1, "openai": 2, "point72": 1}}
