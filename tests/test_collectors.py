"""Parsers are tested against payloads shaped like each source's documented API."""
from fisherman.collectors import ats, discovery, remote_boards
from fisherman.models import WatchCompany

ACME = WatchCompany(ats="greenhouse", slug="acme", name="Acme")


def test_himalayas():
    jobs = remote_boards.parse_himalayas({"jobs": [{
        "title": "Senior Backend Engineer", "companyName": "Acme", "applicationLink": "https://himalayas.app/acme/1",
        "locationRestrictions": ["Germany", "Serbia"], "pubDate": 1765000000, "description": "<p>Go &amp; Postgres</p>",
        "minSalary": 80000, "maxSalary": 100000, "currency": "EUR", "salaryPeriod": "annual"}]})
    j = jobs[0]
    assert j.location_raw == "Remote - Germany, Serbia" and j.remote_hint and j.posted_at
    assert j.description == "Go & Postgres" and "80,000" in j.salary


def test_remotive_jobicy_remoteok():
    r = remote_boards.parse_remotive({"jobs": [{"title": "Backend Developer", "company_name": "B", "url": "https://remotive.com/1",
                                                "candidate_required_location": "Europe", "publication_date": "2026-12-01T10:00:00"}]})
    assert r[0].location_raw == "Remote - Europe"
    j = remote_boards.parse_jobicy({"jobs": [{"jobTitle": "Backend Engineer", "companyName": "C", "url": "https://jobicy.com/1",
                                             "jobGeo": "Anywhere", "pubDate": "2026-12-01 10:00:00"}]})
    assert j[0].location_raw == "Remote - Anywhere" and j[0].posted_at
    ok = remote_boards.parse_remoteok([{"legal": "notice"}, {"position": "Backend Engineer", "company": "D",
                                       "url": "https://remoteok.com/1", "epoch": 1765000000, "location": ""}])
    assert len(ok) == 1 and ok[0].location_raw == "Remote - Worldwide"


def test_arbeitnow():
    jobs = remote_boards.parse_arbeitnow({"data": [
        {"title": "Backend Engineer", "company_name": "E", "url": "https://arbeitnow.com/1", "remote": False,
         "location": "Berlin", "created_at": 1765000000},
        {"title": "Backend Engineer 2", "company_name": "E", "url": "https://arbeitnow.com/2", "remote": True,
         "location": "Berlin", "created_at": 1765000000}]})
    assert jobs[0].location_raw == "Berlin" and jobs[1].location_raw == "Remote - Berlin"


def test_rss_wwr():
    rss = """<?xml version="1.0"?><rss version="2.0"><channel><title>WWR</title>
      <item><title>Acme: Senior Backend Engineer</title><link>https://weworkremotely.com/remote-jobs/acme-1</link>
      <pubDate>Mon, 01 Dec 2026 10:00:00 +0000</pubDate><region>Anywhere in the World</region>
      <description>&lt;p&gt;Build APIs&lt;/p&gt;</description></item></channel></rss>"""
    j = remote_boards.parse_rss(rss, "weworkremotely", remote=True)[0]
    assert (j.company, j.title) == ("Acme", "Senior Backend Engineer")
    assert j.posted_at.startswith("2026-12-01") and j.description == "Build APIs"


def test_greenhouse():
    jobs = ats.parse_greenhouse({"jobs": [{"title": "Backend Engineer", "absolute_url": "https://boards.greenhouse.io/acme/jobs/1",
                                           "location": {"name": "Remote - EMEA"}, "updated_at": "2026-12-02T10:00:00-05:00",
                                           "first_published": "2026-11-30T10:00:00-05:00",
                                           "content": "&lt;p&gt;Hello&lt;/p&gt;"}]}, ACME)
    assert jobs[0].posted_at.startswith("2026-11-30") and jobs[0].description == "Hello" and jobs[0].company == "Acme"


def test_lever_ashby_workable_smartrecruiters():
    lv = ats.parse_lever([{"text": "Backend Engineer", "hostedUrl": "https://jobs.lever.co/acme/1", "createdAt": 1765000000000,
                           "workplaceType": "hybrid", "categories": {"location": "Belgrade", "team": "Platform"}}], ACME)
    assert lv[0].work_type == "hybrid" and "Belgrade" in lv[0].location_raw
    ab = ats.parse_ashby({"jobs": [{"title": "Backend Engineer", "jobUrl": "https://jobs.ashbyhq.com/acme/1",
                                    "location": "Remote", "isRemote": True, "publishedAt": "2026-12-01T00:00:00Z"}]}, ACME)
    assert ab[0].work_type == "remote"
    wk = ats.parse_workable({"name": "Acme", "jobs": [{"title": "Backend Engineer", "url": "https://apply.workable.com/acme/j/1",
                                                      "country": "Serbia", "city": "Belgrade", "telecommuting": False,
                                                      "published_on": "2026-12-01"}]}, ACME)
    assert wk[0].location_raw == "Belgrade, Serbia" and wk[0].work_type == "unknown"
    sr = ats.parse_smartrecruiters({"content": [{"id": "9", "name": "Backend Engineer", "releasedDate": "2026-12-01T00:00:00Z",
                                                 "location": {"city": "Novi Sad", "country": "rs", "remote": True},
                                                 "company": {"name": "Acme"}}]}, ACME)
    assert sr[0].work_type == "remote" and sr[0].url.endswith("/acme/9")


def test_hn_comments():
    hits = [
        {"objectID": "1", "parent_id": 100, "story_id": 100, "created_at": "2026-12-01T10:00:00Z",
         "comment_text": "Acme | Senior Backend Engineer | Remote (EU) | Full-time<p>We build things"},
        {"objectID": "2", "parent_id": 1, "story_id": 100, "comment_text": "reply, not a job"},
    ]
    jobs = discovery.parse_hn_comments(hits)
    assert len(jobs) == 1 and jobs[0].title == "Senior Backend Engineer" and jobs[0].company == "Acme"
    assert "Remote (EU)" in jobs[0].location_raw


def test_adzuna():
    jobs = discovery.parse_adzuna({"results": [{"title": "<strong>Backend</strong> Engineer", "company": {"display_name": "F"},
                                                "location": {"display_name": "London, UK"}, "redirect_url": "https://adzuna/1",
                                                "created": "2026-12-01T00:00:00Z"}]})
    assert jobs[0].title == "Backend Engineer"
