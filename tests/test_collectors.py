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


TEAMTAILOR_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:tt="https://teamtailor.com/locations">
  <channel>
    <title>Acme jobs</title>
    <item>
      <title>Backend Engineer</title>
      <description>&lt;p&gt;Build &lt;b&gt;APIs&lt;/b&gt;&lt;/p&gt;</description>
      <pubDate>Mon, 30 Nov 2026 09:00:00 +0100</pubDate>
      <link>https://acme.teamtailor.com/jobs/101-backend-engineer</link>
      <guid>abc-101</guid>
      <remoteStatus>fully</remoteStatus>
      <tt:locations>
        <tt:location><tt:name>Belgrade office</tt:name><tt:city>Belgrade</tt:city><tt:country>Serbia</tt:country></tt:location>
      </tt:locations>
    </item>
    <item>
      <title>Python Developer</title>
      <pubDate>Tue, 01 Dec 2026 09:00:00 +0100</pubDate>
      <link>https://acme.teamtailor.com/jobs/102-python-developer</link>
      <remoteStatus>hybrid</remoteStatus>
      <tt:locations><tt:location><tt:city>Novi Sad</tt:city><tt:country>Serbia</tt:country></tt:location></tt:locations>
    </item>
    <item>
      <title>Go Engineer</title>
      <link>https://acme.teamtailor.com/jobs/103-go-engineer</link>
    </item>
  </channel>
</rss>"""


def test_teamtailor():
    jobs = ats.parse_teamtailor(TEAMTAILOR_RSS, WatchCompany(ats="teamtailor", slug="acme", name="Acme"))
    assert [j.title for j in jobs] == ["Backend Engineer", "Python Developer", "Go Engineer"]
    a, b, c = jobs
    assert a.work_type == "remote" and a.remote_hint is True and "Belgrade" in a.location_raw and "Serbia" in a.location_raw
    assert a.url.endswith("/jobs/101-backend-engineer") and a.description == "Build APIs" and a.posted_at.startswith("2026-11-30")
    assert b.work_type == "hybrid" and "Novi Sad, Serbia" in b.location_raw
    assert c.work_type == "unknown" and c.posted_at is None and c.source == "teamtailor"


PERSONIO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<workzag-jobs>
  <position>
    <id>1234567</id>
    <subcompany>Acme GmbH</subcompany>
    <office>Berlin</office>
    <additionalOffices><office>Remote</office></additionalOffices>
    <department>Engineering</department>
    <recruitingCategory>Engineering</recruitingCategory>
    <name>Senior Backend Engineer (m/f/d)</name>
    <jobDescriptions>
      <jobDescription><name>Your tasks</name><value><![CDATA[<ul><li>Build APIs</li></ul>]]></value></jobDescription>
    </jobDescriptions>
    <employmentType>permanent</employmentType>
    <seniority>experienced</seniority>
    <schedule>full-time</schedule>
    <createdAt>2026-12-01T08:00:00+00:00</createdAt>
  </position>
  <position>
    <id>7654321</id>
    <office>Munich</office>
    <name>Python Developer</name>
    <createdAt>2026-11-20T08:00:00+00:00</createdAt>
  </position>
</workzag-jobs>"""


def test_personio():
    co = WatchCompany(ats="personio", slug="acme", name="Acme")
    a, b = ats.parse_personio(PERSONIO_XML, co)
    assert a.title == "Senior Backend Engineer (m/f/d)" and a.company == "Acme GmbH"
    assert a.location_raw == "Berlin, Remote" and a.work_type == "remote"
    assert a.url == "https://acme.jobs.personio.de/job/1234567?language=en"
    assert "Your tasks: Build APIs" in a.description and a.posted_at.startswith("2026-12-01")
    assert "Engineering" in a.tags and "full-time" in a.tags
    assert b.company == "Acme" and b.work_type == "unknown" and b.location_raw == "Munich"
    c = ats.parse_personio(PERSONIO_XML, co, host="jobs.personio.com")[1]
    assert c.url.startswith("https://acme.jobs.personio.com/job/7654321")


def test_new_ats_are_polled_and_searched():
    from fisherman.setup.strategy import POLLABLE_ATS
    assert {"teamtailor", "personio"} <= set(ats.POLLERS) and {"teamtailor", "personio"} <= set(POLLABLE_ATS)


def test_teamtailor_and_personio_pollers_with_fake_servers():
    import httpx
    from fisherman.collectors.base import Context
    from fisherman.models import Profile

    item = "<item><title>Backend Engineer {n}</title><link>https://acme.teamtailor.com/jobs/{n}</link></item>"
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.host == "acme.teamtailor.com":
            offset = int(request.url.params["offset"])
            n = 100 if offset == 0 else 7          # page 1 full, page 2 short -> stop
            items = "".join(item.format(n=offset + i) for i in range(n))
            return httpx.Response(200, text=f"<rss><channel>{items}</channel></rss>")
        if request.url.host == "acme.jobs.personio.de":
            return httpx.Response(404)
        if request.url.host == "acme.jobs.personio.com":
            return httpx.Response(200, text=PERSONIO_XML)
        return httpx.Response(404)

    ctx = Context(profile=Profile(), http=httpx.Client(transport=httpx.MockTransport(handler)), keywords=[],
                  watchlist={"tt": WatchCompany(ats="teamtailor", slug="acme"),
                             "pe": WatchCompany(ats="personio", slug="acme")})
    jobs = ats.watchlist(ctx)
    assert ctx.watchlist["tt"].last_jobs == 107 and ctx.watchlist["tt"].errors == 0
    assert ctx.watchlist["pe"].last_jobs == 2 and ctx.watchlist["pe"].errors == 0
    assert any(j.url.startswith("https://acme.jobs.personio.com/job/") for j in jobs)
    assert sum("teamtailor" in c for c in calls) == 2


def test_structured_salary_from_sources():
    from fisherman.collectors import discovery
    co = WatchCompany(ats="lever", slug="northwind", name="Northwind")
    lev = ats.parse_lever([{"text": "Backend Engineer", "hostedUrl": "https://jobs.lever.co/northwind/1",
                            "createdAt": 1765000000000, "categories": {"location": "Berlin"},
                            "salaryRange": {"min": 70000, "max": 90000, "currency": "EUR",
                                            "interval": "per-year-salary"}}], co)[0]
    assert (lev.salary_min, lev.salary_max, lev.salary_currency, lev.salary_period) == (70000, 90000, "EUR", "year")
    ash = ats.parse_ashby({"jobs": [{"title": "Backend Engineer", "jobUrl": "https://jobs.ashbyhq.com/n/1",
                                     "compensation": {"compensationTierSummary": "€5K – €6K / month",
                                                      "summaryComponents": [{"compensationType": "Salary",
                                                                             "interval": "1 MONTH", "currencyCode": "EUR",
                                                                             "minValue": 5000, "maxValue": 6000}]}}]},
                          co)[0]
    assert (ash.salary_max, ash.salary_period, ash.salary) == (6000, "month", "€5K – €6K / month")
    adz = discovery.parse_adzuna({"results": [
        {"title": "Backend Engineer", "redirect_url": "https://adzuna.test/1", "salary_min": 50000, "salary_max": 60000,
         "salary_is_predicted": "0"},
        {"title": "Backend Engineer", "redirect_url": "https://adzuna.test/2", "salary_min": 50000,
         "salary_is_predicted": "1"}]}, "GB")
    assert adz[0].salary_currency == "GBP" and adz[1].salary_min is None
