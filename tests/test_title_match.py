from fisherman.pipeline.title_match import TitleRules, core_of, level_of

RULES = TitleRules(
    ["Backend Engineer", "Backend Developer", "Senior Backend Engineer", "Lead Backend Engineer"],
    ["sales", "support", "frontend"],
)


def test_levels():
    assert level_of("Sr. Backend Engineer") == 3
    assert level_of("Backend Engineer") is None
    assert level_of("Staff Software Engineer") == 4
    assert level_of("Head of Engineering") == 6
    assert core_of("Senior Back-End Engineer (Remote)") == "backend engineer"
    assert core_of("Head of Engineering") == "engineering"


def test_matches():
    assert RULES.check("Senior Backend Engineer - Payments")[0] == "match"
    assert RULES.check("Back-end Developer (m/w/d)")[0] == "match"
    assert RULES.check("Staff Backend Engineer")[0] == "match"      # lead/staff level was picked
    assert RULES.check("Backend Engineer II")[0] == "match"


def test_rejects():
    assert RULES.check("Principal Backend Engineer")[0] == "reject"  # level not picked
    assert RULES.check("Backend Engineering Intern")[0] == "reject"
    assert RULES.check("Sales Engineer")[0] == "reject"
    assert RULES.check("Frontend Engineer")[0] == "reject"
    assert RULES.check("Product Designer")[0] == "reject"


def test_borderline_goes_to_ai():
    r = TitleRules(["Product Manager"], [])
    assert r.check("Product Manager, Growth")[0] == "match"
    assert r.check("Product Marketing Manager")[0] == "borderline"
