from datetime import datetime, timezone

from fisherman.collectors.discovery import ats_from_url
from fisherman.gate import should_run
from fisherman.models import Profile
from fisherman.setup.location import build_location
from fisherman.setup.strategy import build_xray_queries, discovery_queries, google_url, keyword_pick

PROFILE = {"configured": True, "timezone": "Europe/Belgrade", "run_hour_local": 6}


def test_gate():
    at = lambda h: datetime(2026, 12, 14, h, 10, tzinfo=timezone.utc)  # Belgrade = UTC+1 in winter
    assert not should_run(at(4), PROFILE, {})                  # 05:10 local
    assert should_run(at(5), PROFILE, {})                      # 06:10 local
    assert not should_run(at(9), PROFILE, {"last_run": "2026-12-14T05:10:00+00:00"})  # already ran today
    assert should_run(at(9), PROFILE, {"last_run": "2026-12-13T05:10:00+00:00"})
    assert not should_run(at(9), {"configured": False}, {})


def test_ats_from_url():
    assert ats_from_url("https://boards.greenhouse.io/examplecorp/jobs/123") == ("greenhouse", "examplecorp")
    assert ats_from_url("https://job-boards.eu.greenhouse.io/examplecorp/jobs/1") == ("greenhouse", "examplecorp")
    assert ats_from_url("https://jobs.lever.co/example-co/abc-123") == ("lever", "example-co")
    assert ats_from_url("https://jobs.ashbyhq.com/example/uuid") == ("ashby", "example")
    assert ats_from_url("https://apply.workable.com/example/j/ABC/") == ("workable", "example")
    assert ats_from_url("https://jobs.smartrecruiters.com/ExampleCo/123-backend") == ("smartrecruiters", "ExampleCo")
    assert ats_from_url("https://examplecorp.teamtailor.com/jobs/4512-backend-engineer") == ("teamtailor", "examplecorp")
    assert ats_from_url("https://examplecorp.teamtailor.com") == ("teamtailor", "examplecorp")
    assert ats_from_url("https://app.teamtailor.com/companies/123") is None
    assert ats_from_url("https://example-gmbh.jobs.personio.de/job/1234567?language=en") == ("personio", "example-gmbh")
    assert ats_from_url("https://example.jobs.personio.com/") == ("personio", "example")
    assert ats_from_url("https://www.linkedin.com/jobs/view/1") is None


def _profile():
    return Profile(configured=True, selected_titles=["Backend Engineer", "Senior Backend Engineer", "Backend Developer",
                                                     "Platform Engineer", "Lead Backend Engineer"],
                   location=build_location("RS"))


def test_xray_queries():
    qs = build_xray_queries(_profile())
    assert any("site:jobs.lever.co" in q.query and '"Backend Engineer"' in q.query for q in qs)
    assert any('"Serbia"' in q.query or "Serbia" in q.query for q in qs)
    assert all(len(q.query.split()) <= 40 for q in qs)
    assert "tbs=qdr%3Am" in google_url("x") or "tbs=qdr:m" in google_url("x")


def test_discovery_queries_cover_each_ats():
    ats = {a for a, _ in discovery_queries(_profile())}
    assert ats == {"greenhouse", "lever", "ashby", "workable", "smartrecruiters", "teamtailor", "personio"}


def test_keyword_pick_offline():
    picks = keyword_pick(_profile())
    assert "wwr-programming" in picks and "python-org" in picks   # roles include "backend"
    assert "wwr-design" not in picks
