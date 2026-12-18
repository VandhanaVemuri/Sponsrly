import pytest

from app.core import search as s


def job(title, **kw):
    return {"id": title, "title": title, "company": "Acme", "location": "Austin, TX", "skills": [], "description": "", **kw}


def find(q, *jobs):
    return s.search(list(jobs), q)


@pytest.mark.parametrize("q", ["SDE", "sde role", "SWE jobs", "software engineer", "Software Developer", "looking for software engineering roles"])
def test_software_engineer_names_find_each_other(q):
    titles = ["Software Engineer II", "Senior Software Development Engineer", "Intern, Software Engineering", "Software Developer"]
    found = find(q, *map(job, titles), job("Backend Engineer"), job("Account Executive"))
    assert [found.get(t) for t in titles] == [s.TITLE] * 4
    assert found["Backend Engineer"] == s.RELATED and "Account Executive" not in found


def test_rf_matches_whole_words_only():
    found = find("RF", job("RF System Engineer"), job("Senior Radar Engineer"), job("Performance Engineer"),
                 job("Hardware Engineer", description="Design RF boards"), job("Surf Coach", description="high performance"))
    assert found == {"RF System Engineer": s.TITLE, "Senior Radar Engineer": s.RELATED, "Hardware Engineer": s.MENTION}


def test_short_forms_that_look_like_other_words():
    assert list(find("ME", job("Account Executive - Portland, ME"), job("Mechanical Engineer"))) == ["Mechanical Engineer"]
    assert list(find("go", job("Go-to-Market Lead"), job("Engineer", skills=["Go"]))) == ["Engineer"]
    assert list(find("java", job("Java Engineer"), job("Web Engineer", skills=["JavaScript"]))) == ["Java Engineer"]


def test_company_level_and_place():
    jobs = [job("Recruiter", company="Scale AI"), job("AI Engineer"), job("Software Engineer, Summer", level="internship"),
            job("Software Engineer", location="Seattle, WA")]
    assert list(find("scale ai", *jobs)) == ["Recruiter"]
    assert "Recruiter" not in find("AI", *jobs)
    assert list(find("sde intern", *jobs)) == ["Software Engineer, Summer"]
    assert list(find("SDE in Seattle", *jobs)) == ["Software Engineer"]


def test_skills_of_roles_count_only_when_few_results():
    sales = job("Account Executive", skills=["Machine Learning"])
    assert find("ML", sales) == {"Account Executive": s.RELATED}
    assert "Account Executive" not in find("ML", sales, *(job(f"ML Engineer {i}") for i in range(s.FEW)))
    assert "Account Executive" in find("python", job("Account Executive", skills=["Python"]), *(job(f"Python Dev {i}") for i in range(s.FEW)))


def test_small_print_words_are_ignored_but_skills_are_not():
    jobs = [job(f"Job {i}", description="We use Google Meet and C#.") for i in range(s.TOO_MANY + 1)]
    assert find("google", *jobs) == {}
    assert len(find("C#", *jobs)) == len(jobs)


def test_no_real_words_shows_everything():
    assert find("jobs", job("A")) is None and find("  ", job("A")) is None
    assert find("zzzz", job("A")) == {}


def test_also_searched():
    cases = {"SDE role": ["software engineer"], "RF": ["radio frequency"], "ME": ["mechanical engineer"], "fresher": ["new grad"],
             "hardware": [], "software engineer": [], "Front-End Developer": [], "stripe": []}
    assert {q: s.also_searched(q) for q in cases} == cases
    assert s.also_searched("Scale AI", ["Scale AI"]) == []
