from app.sources.ats_boards import html_to_text, is_us_location, parse_ashby, parse_greenhouse, parse_lever, seniority
from app.sources.uscis import aggregate, read_file, summarize


def test_parse_greenhouse_unescapes_html():
    payload = {"jobs": [{
        "id": 42, "title": "ML Engineer", "location": {"name": "New York, NY"},
        "absolute_url": "https://boards.greenhouse.io/acme/jobs/42",
        "content": "&lt;p&gt;Build &lt;strong&gt;models&lt;/strong&gt;&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;",
        "updated_at": "2026-12-01T00:00:00-05:00", "departments": [{"name": "AI"}],
    }]}
    [j] = parse_greenhouse("Acme", payload)
    assert j.url.endswith("/42") and "Build models" in j.description and "• Python" in j.description
    assert j.id == "greenhouse:acme:42"


def test_parse_lever_prefers_apply_url():
    payload = [{"id": "abc", "text": "Data Engineer", "categories": {"location": "Remote - US", "team": "Data"},
                "hostedUrl": "https://jobs.lever.co/acme/abc", "applyUrl": "https://jobs.lever.co/acme/abc/apply",
                "descriptionPlain": "Pipelines", "lists": [{"text": "Requirements", "content": "<li>SQL</li>"}],
                "createdAt": 1765000000000, "workplaceType": "remote"}]
    [j] = parse_lever("Acme", payload)
    assert j.url.endswith("/apply") and j.remote and "SQL" in j.description


def test_parse_ashby():
    payload = {"jobs": [{"id": "x1", "title": "FDE", "location": "San Francisco", "isListed": True,
                         "jobUrl": "https://jobs.ashbyhq.com/acme/x1", "applyUrl": "https://jobs.ashbyhq.com/acme/x1/application",
                         "descriptionPlain": "Work with customers", "isRemote": False,
                         "compensation": {"compensationTierSummary": "$150K – $180K"}},
                        {"id": "x2", "title": "Hidden", "isListed": False}]}
    jobs = parse_ashby("Acme", payload)
    assert len(jobs) == 1 and jobs[0].salary.startswith("$150K")


def test_location_and_level():
    assert is_us_location("Seattle, WA") and is_us_location("Remote - US") and is_us_location("United States")
    assert not is_us_location("London, UK") and not is_us_location("Toronto, Canada")
    assert seniority("Senior ML Engineer") == "senior"
    assert seniority("Software Engineer, New Grad") == "entry"
    assert seniority("Machine Learning Intern") == "internship"


def test_html_to_text_empty():
    assert html_to_text("") == ""


def test_uscis_reader_handles_old_and_new_formats(tmp_path):
    old = tmp_path / "fy2019.csv"
    old.write_text(
        "Fiscal Year,Employer,Initial Approvals,Initial Denials,Continuing Approvals,Continuing Denials,State,City\n"
        '2019,GOOGLE LLC,"1,200",10,800,5,CA,MOUNTAIN VIEW\n'
        "2019,Google Inc.,5,0,0,0,CA,MOUNTAIN VIEW\n"
    )
    new = tmp_path / "fy2025.csv"
    new.write_bytes(
        ("Fiscal Year\tEmployer (Petitioner) Name\tNew Employment Approval\tNew Employment Denial\t"
         "Continuation Approval\tContinuation Denial\tPetitioner State\n"
         "2025\tGoogle LLC\t900\t20\t1500\t10\tCA\n").encode("utf-16")
    )
    rows = read_file(old) + read_file(new)
    years = aggregate(rows)
    g = [y for y in years if y["employer_key"] == "google"]
    assert {y["fiscal_year"]: y["approvals"] for y in g} == {2019: 2005, 2025: 2400}
    s = summarize(years)["google"]
    assert s["latest_fiscal_year"] == 2025 and s["latest_approvals"] == 2400
    assert 0.98 < s["approval_rate"] < 1.0


def test_us_locations():
    from app.sources.ats_boards import is_us_location
    for loc in ("Remote", "Remote - US", "US-Remote", "U.S. Remote", "San Francisco, CA", "New York City Office", "Remote - TX",
                "CA - San Francisco; WA - Seattle", "London; New York", "SF, NYC, Seattle, Remote", "Washington, D.C.",
                "Massachusetts - Boston", "Remote, North America", "Atlanta, Georgia"):
        assert is_us_location(loc), loc
    for loc in ("", "Remote, Poland", "Remote Spain", "Sydney, Australia", "Ontario - Remote", "Toronto, CA", "Bangalore, IN",
                "Berlin, DE", "BR-Brazil-Remote", "Remote-Taipei", "Vienna, Austria", "Remote - Multiple Locations in Japan"):
        assert not is_us_location(loc), loc


def test_seniority_titles():
    cases = {
        "internship": ["Software Engineering Intern, Backend", "Electrical Engineering Co-Op", "Legal AI Extern, Winter 2027",
                       "Contract Student Worker - Data Scientist", "2027 PhD Summer Associate", "Technical Product Manager Intern"],
        "entry": ["Product Manager: New Grad Accelerator", "Software Engineer, New Grad", "Design Verification Engineer - 2027 Grads",
                  "Associate Program Manager", "Junior Quantitative Researcher",
                  "Sales Development Representative - Summer 2027 Graduates"],
        "mid": ["Product Manager, Growth", "Technical Program Manager", "Internship Program Manager", "Member of Technical Staff", "Software Engineer"],
        "senior": ["Senior Product Manager", "Staff Product Manager", "Group Product Manager", "Engineering Manager", "Solutions Architect",
                   "Market Risk, Vice President", "Senior Associate, Strategic Finance", "Manager, Product Operations",
                   "Head of Early Career Recruiting"],
    }
    for level, titles in cases.items():
        for t in titles:
            assert seniority(t) == level, t


def test_partial_year_is_not_the_headline():
    def rows(**years):
        return [{"employer_key": "acme", "display_name": "Acme", "fiscal_year": int(y[1:]), "approvals": n, "denials": 0} for y, n in years.items()]

    s = summarize(rows(y2021=200, y2022=377, y2023=64))["acme"]
    assert (s["latest_fiscal_year"], s["latest_approvals"], s["latest_partial"]) == (2022, 377, False)
    assert s["total_approvals"] == 641 and [y["partial"] for y in s["by_year"]] == [False, False, True]
    only = summarize(rows(y2023=5))["acme"]  # nothing else on record: show it, marked as partial
    assert (only["latest_fiscal_year"], only["latest_partial"]) == (2023, True)
    newer = summarize(rows(y2022=3, y2023=1, y2024=9))["acme"]
    assert newer["latest_fiscal_year"] == 2024
