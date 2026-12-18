from datetime import date

from app.core.ats import run_ats
from app.core.companies import normalize_company
from app.core.matcher import experience_years, match, required_years, split_required_preferred
from app.core.parsers import ParsedResume, split_sections
from app.core.skills import extract_skills
from app.core.sponsorship import check_sponsorship


def test_extract_skills_synonyms_and_false_positives():
    s = extract_skills("Built REST APIs with Node.js, k8s and sklearn. Took a rest day.")
    assert {"REST APIs", "Node.js", "Kubernetes", "scikit-learn"} <= set(s)
    assert "Go" not in extract_skills("We go to great lengths")


def test_split_required_preferred(jd_text):
    req, pref = split_required_preferred(jd_text)
    assert "Docker" in req and "Kubernetes" in pref and "Kubernetes" not in req


def test_years():
    assert required_years("3+ years of experience with Python") == 3
    assert required_years("Founded 10 years ago, we build tools") is None
    assert experience_years("Intern — Jan 2025 – Jun 2025\nDev — May 2025 – Dec 2025", date(2026, 1, 1)) == 1.0


def test_match_scores_and_flags_missing(resume_text, jd_text):
    sections = split_sections(resume_text)
    m = match(resume_text, jd_text, sections)
    by = {s.skill: s for s in m.skills}
    assert by["Python"].status == "found"
    assert by["AWS"].status == "missing" and by["AWS"].required
    assert by["Docker"].status == "partial"  # only in the skills list
    assert by["Kubernetes"].required is False
    assert 40 <= m.score <= 95
    assert "AWS" in m.summary


def test_ats_checks(resume_text, jd_text):
    r = ParsedResume(text=resume_text, sections=split_sections(resume_text))
    out = run_ats(r, jd_text)
    ids = {c["id"]: c for c in out["checks"]}
    assert ids["sections"]["status"] == "pass"
    assert ids["contact"]["status"] == "pass"
    assert ids["verbs"]["status"] == "warn"  # "Worked on", "Helped"
    assert 0 <= out["score"] <= 100


def test_ats_flags_missing_sections():
    r = ParsedResume(text="Just a name\nand a few words " * 3, sections={})
    ids = {c["id"]: c["status"] for c in run_ats(r)["checks"]}
    assert ids["readable"] == "fail" and ids["sections"] == "fail" and ids["contact"] == "fail"


def test_sponsorship():
    assert check_sponsorship("We are unable to sponsor visas for this role.").status == "blocked"
    assert check_sponsorship("Applicants must be a U.S. citizen.").status == "blocked"
    assert check_sponsorship("Must be authorized to work without the need for current or future visa sponsorship").status == "blocked"
    assert check_sponsorship("We welcome OPT and STEM OPT candidates and sponsor H-1B transfers").status == "friendly"
    assert check_sponsorship("Build great software with us.").status == "unclear"


def test_normalize_company():
    assert normalize_company("Google LLC") == normalize_company("Google") == "google"
    assert normalize_company("Meta Platforms, Inc.") == "meta"
    assert normalize_company("Amazon.com Services LLC") == "amazon"
    assert normalize_company("The Boeing Company") == "boeing"
    assert normalize_company("Cisco Systems, Inc.") == "cisco"
    assert normalize_company("Maplebear Inc D/B/A Instacart") == normalize_company("Instacart")
    assert normalize_company("Lucid USA Inc") == normalize_company("Lucid Motors") != normalize_company("Lucid Software Inc")


def test_alternatives_not_counted_missing():
    jd = "Requirements\n- Experience with PyTorch or TensorFlow\n- AWS/GCP\n- Python"
    m = match("Python, PyTorch, GCP projects", jd, {})
    names = {s.skill for s in m.skills}
    assert "TensorFlow" not in names and "AWS" not in names and "PyTorch" in names
    m2 = match("Python only", jd, {})
    assert {"PyTorch", "TensorFlow"} <= {s.skill for s in m2.skills if s.status == "missing"}


def test_compact_text_keeps_its_meaning():
    from app.store import compact
    assert compact("We don\u2019t sponsor \u2014 sorry \U0001f600\n\u2022 C++") == "We don't sponsor - sorry  \n\u00b7 C++"


def test_words_and_pairs():
    from app.core.words import words_and_pairs
    assert words_and_pairs("The Python and SQL a b developer") == ["python", "sql", "developer", "python sql", "sql developer"]
