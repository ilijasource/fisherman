"""End-to-end run with fake sources, local storage, and no Claude."""
from datetime import timedelta

from fisherman.models import Job, Profile, TitleGroups, iso, utcnow
from fisherman.pipeline import run_daily
from fisherman.setup.location import build_location
from fisherman.storage import LocalStorage


def fake_source(ctx):
    now = utcnow()
    mk = lambda t, loc, days, **kw: Job(title=t, company=kw.pop("company", "Acme"), url=f"https://x.test/{t}/{loc}/{days}",
                                        source="fake", location_raw=loc, posted_at=iso(now - timedelta(days=days)), **kw)
    return [
        mk("Senior Backend Engineer", "Remote - EMEA", 2),                 # keep
        mk("Backend Engineer", "Belgrade, Serbia", 5, company="Beta"),     # keep (on-site in country)
        mk("Backend Engineer", "Remote - US only", 1, company="Gamma"),    # reject: location
        mk("Senior Backend Engineer", "Remote - Worldwide", 40, company="Delta"),  # reject: too old
        mk("Sales Engineer", "Remote - Worldwide", 1),                     # reject: title
        mk("Backend Engineer", "Remote", 1, company="Epsilon"),            # unclear, no AI → kept + needs_review
    ]


def test_run(tmp_path, monkeypatch):
    st = LocalStorage(tmp_path)
    st.save_profile(Profile(configured=True, seed_title="Backend Engineer",
                            selected_titles=["Backend Engineer", "Senior Backend Engineer"],
                            title_groups=TitleGroups(negative_keywords=["sales"]),
                            location=build_location("RS", extra_aliases=["Belgrade"]), email_to=""))
    monkeypatch.setattr(run_daily, "BUILTIN", {"fake": fake_source})
    monkeypatch.setattr(run_daily, "fill_missing_dates", lambda jobs, http: None)
    res = run_daily.run(st, send_email=False)
    assert res["status"] == "ok"
    jobs = st.load_jobs()
    companies = sorted(j.company for j in jobs.values())
    assert companies == ["Acme", "Beta", "Epsilon"]
    assert next(j for j in jobs.values() if j.company == "Epsilon").needs_review
    state = st.load_state()
    assert len(state["rejected"]) == 3 and state["source_health"]["fake"]["count"] == 6

    # Second run: nothing new, hidden jobs never come back.
    j = next(j for j in jobs.values() if j.company == "Beta")
    j.status = "hidden"
    st.save_jobs(jobs)
    run_daily.run(st, send_email=False)
    jobs2 = st.load_jobs()
    assert "Beta" not in {x.company for x in jobs2.values()} and len(jobs2) == 2
    run_daily.run(st, send_email=False)
    assert len(st.load_jobs()) == 2


def test_not_configured(tmp_path):
    assert run_daily.run(LocalStorage(tmp_path))["status"] == "not_configured"


def test_search_keywords():
    assert run_daily.search_keywords(["Senior Backend Engineer", "Backend Engineer", "Lead Platform Engineer"]) == \
        ["backend engineer", "platform engineer"]
