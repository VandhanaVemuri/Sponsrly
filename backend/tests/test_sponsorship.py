"""Real-world job post wording the visa filter must get right."""

import pytest

from app.core.sponsorship import check_sponsorship

BLOCKED = [
    "The Company may not be able to employ candidates with certain U.S. visa categories, or support future H-1B sponsorship at this time.",
    "We are not able to offer new non-immigrant visa sponsorship or OPT hiring for this position.",
    "We do not anticipate providing sponsorship for employment visa status for this position.",
    "Must be authorized to work without the need for current or future company sponsorship.",
    "Visa sponsorship: Not available for this role.",
    "This position is restricted to US citizens or lawful permanent residents.",
    "U.S. citizenship and eligibility for a U.S. government secret clearance are required.",
    "This role requires U.S. citizenship.",
    "Must be able to submit documentation establishing U.S. Person status.",
    "We are unable to sponsor visas.",
    "We are unable to provide visa sponsorship for this role.",
    "We cannot offer visa sponsorship at this time.",
    "We do not provide immigration sponsorship.",
    "The company will not provide H-1B sponsorship.",
    "This position is not eligible for visa sponsorship.",
    "Visa sponsorship is not available for this position.",
    "Sponsorship will not be provided.",
    "Sponsorship is not currently available.",
    "No visa sponsorship.",
    "Must be authorized to work in the US without sponsorship now or in the future.",
    "Applicants must be authorized to work without requiring visa sponsorship.",
    "Candidates who require sponsorship will not be considered.",
    "Must be a U.S. citizen.",
    "U.S. citizenship is required.",
    "US citizens only.",
    "Active secret clearance required.",
    "Must have an active TS/SCI clearance.",
    "Must be able to obtain a security clearance.",
    "Role is subject to ITAR regulations; must be a U.S. person.",
    "This role is export controlled and requires U.S. person status.",
    "We don’t sponsor visas.",
    "We are unable to provide sponsorship.",
    "We do not accept OPT or CPT candidates.",
]

UNCLEAR = [
    "Knowledge of sanctions and export rules such as OFAC and ITAR.",
    "There is no citizenship requirement.",
    "U.S. citizenship is not required.",
    "We consider visa sponsorship on a case-by-case basis.",
    "Knowledge of coding systems (CPT, HCPCS, ICD-10).",
    "Must be able to receive controlled technology without sponsorship for an export license.",
    "Considered without regard to race, disability, military or veteran status.",
    "Work with humanitarian partners.",
    "No security clearance required.",
    "A security clearance is not required for this role.",
    "Our customers include utilitarian products.",
    "You will sponsor internal initiatives and lead teams.",
    "We welcome applicants regardless of citizenship or immigration status.",
    "Opt in to our newsletter.",
    "An active security clearance is not required.",
    "Review CPT codes for medical billing.",
]

FRIENDLY = [
    "We do sponsor and take over sponsorship of employment visas for this role.",
    "We are supportive of US immigration sponsorship for this role.",
    "Open to F-1 students using OPT or STEM OPT.",
    "We will sponsor H-1B visas.",
    "We are able to provide visa sponsorship.",
    "Visa sponsorship is available.",
    "We do sponsor visas! However, we aren't able to successfully sponsor visas for every role and every candidate.",
    "OPT and CPT students welcome.",
]

CASES = [(s, "blocked") for s in BLOCKED] + [(s, "unclear") for s in UNCLEAR] + [(s, "friendly") for s in FRIENDLY]


@pytest.mark.parametrize("text,expected", CASES)
def test_wording(text, expected):
    assert check_sponsorship(text).status == expected
