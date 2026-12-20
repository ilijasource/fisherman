"""Deal-breaker flags, salary floor, sleeping sources/companies, feedback and run history."""
from datetime import timedelta

from fisherman.models import Job, Profile, TitleGroups, WatchCompany, iso, utcnow
from fisherman.pipeline import dealbreakers, feedback, run_daily, scheduling
from fisherman.pipeline.salary import parse_salary, salary_flag, set_salary
from fisherman.setup.location import build_location
from fisherman.storage import LocalStorage


def prof(cc="RS", **kw):
    kw.setdefault("languages", dealbreakers.default_languages(cc))
    return Profile(location=build_location(cc), **kw)


def kinds(text, profile, **job_kw):
    j = Job(title="Backend Engineer", url=f"https://x.test/{hash(text)}", source="t", description=text,
            work_type=job_kw.pop("work_type", "remote"), **job_kw)
    return [f.kind for f in dealbreakers.scan(j, profile)]


# ------------------------------------------------------------------ permit
def test_eu_permit_flagged_for_serbia_not_germany():
    text = "Requirements • 5+ years of Python • You must be authorized to work in the EU."
    assert kinds(text, prof("RS")) == ["permit"]
    assert kinds(text, prof("DE")) == []


def test_permit_named_countries_and_citizenship():
    assert kinds("Applicants must be U.S. citizens.", prof("RS")) == ["permit"]
    assert kinds("Applicants must be U.S. citizens.", prof("US")) == []
    assert kinds("Candidates must be eligible to work in Serbia.", prof("RS")) == []
    assert kinds("You must have the right to work in the United Kingdom.", prof("DE")) == ["permit"]
    # a person with an extra work permit is covered there
    assert kinds("You must have the right to work in the United Kingdom.", prof("RS", work_rights=["RS", "GB"])) == []


def test_sponsorship_and_benign_wording():
    assert kinds("We are unable to offer visa sponsorship.", prof("RS")) == ["permit"]
    # on-site / hybrid jobs we keep are in your own country already
    assert kinds("We are unable to offer visa sponsorship.", prof("RS"), work_type="onsite") == []
    assert kinds("You must have the right to work in the country you live in.", prof("RS")) == []


# ------------------------------------------------------------------ language
def test_language_requirements():
    rs = prof("RS")
    assert kinds("Fluent German required • Python", rs) == ["language"]
    assert kinds("German is a plus.", rs) == []
    assert kinds("Ideally, you speak German.", rs) == []
    assert kinds("Polish is a plus, but fluent German is required.", rs) == ["language"]
    assert kinds("Experience with the German market is a must.", rs) == []
    assert kinds("English (C1) and Dutch (B2) required", rs) == ["language"]
    assert kinds("Fluent German required", prof("DE")) == []


def test_ad_written_in_another_language():
    ad = ("Wir suchen eine erfahrene Backend Entwicklerin für unser Team in Berlin. Du arbeitest mit Python und Go "
          "und bist für die Weiterentwicklung unserer Plattform verantwortlich. Wir bieten dir ein tolles Team, "
          "flexible Arbeitszeiten und die Möglichkeit, remote zu arbeiten. Das bringst du mit: mehrere Jahre "
          "Erfahrung mit der Entwicklung von APIs, Kenntnisse in Postgres und Kubernetes, und Freude an der Arbeit.")
    j = Job(title="Backend Entwickler", url="https://x.test/de", source="t", description=ad)
    flags = dealbreakers.scan(j, prof("RS"))
    assert [f.text for f in flags] == ["The ad is written in German"]
    assert dealbreakers.scan(j, prof("DE")) == []


# ------------------------------------------------------------------ clearance / relocation
def test_clearance_and_relocation():
    rs = prof("RS")
    assert kinds("Active Secret clearance required.", rs) == ["clearance"]
    assert kinds("Active Secret clearance required.", prof("RS", has_clearance=True)) == []
    assert kinds("You must be willing to relocate to Amsterdam within 3 months.", rs) == ["relocation"]
    assert kinds("You must be willing to relocate to Amsterdam.", prof("RS", open_to_relocation=True)) == []
    assert kinds("Relocation support available.", rs) == []
    assert kinds("Willingness to relocate is a plus.", rs) == []


# ------------------------------------------------------------------ salary
def test_parse_salary_text():
    assert parse_salary("€60k – €75k") == (60000, 75000, "EUR", "year")
    assert parse_salary("$70,000–90,000/yr") == (70000, 90000, "USD", "year")
    assert parse_salary("4.000 EUR/month") == (4000, None, "EUR", "month")
    assert parse_salary("60-75k EUR") == (60000, 75000, "EUR", "year")
    assert parse_salary("Competitive") is None


def test_salary_floor_same_currency_only():
    p = prof("DE", salary_floor=60000, salary_currency="EUR")
    monthly = Job(title="x", url="https://x.test/1", source="t", salary="3.500 - 4.200 EUR / month")
    flags = dealbreakers.scan(monthly, p)
    assert monthly.salary_max == 4200 and monthly.salary_period == "month"
    assert [f.kind for f in flags] == ["salary"] and "€50,400" in flags[0].text
    usd = Job(title="x", url="https://x.test/2", source="t")
    set_salary(usd, 30000, 40000, "USD", "annual")
    assert salary_flag(usd, p) is None                       # other currency: never compared
    ok = Job(title="x", url="https://x.test/3", source="t", salary="€70k – €90k")
    assert dealbreakers.scan(ok, p) == []
    assert dealbreakers.scan(monthly, prof("DE")) == []      # floor off


# ------------------------------------------------------------------ scheduling
def _runs(name, days, kept_on=()):
    now = utcnow()
    return [{"at": iso(now - timedelta(days=d)), "sources": {name: {"kept": 1 if d in kept_on else 0}}}
            for d in sorted(days, reverse=True)]


def test_source_sleeps_after_quiet_month_and_runs_weekly():
    p = Profile()
    now = utcnow()
    quiet = _runs("jobicy", range(1, 40))
    assert scheduling.source_sleeping("jobicy", quiet, p, now)
    assert not scheduling.source_due("jobicy", quiet, p, now)            # ran yesterday
    weekly = [r for r in quiet if r["at"] < iso(now - timedelta(days=7))]
    weekly += [{"at": iso(now - timedelta(days=d)), "sources": {}} for d in range(1, 7)]
    weekly.sort(key=lambda r: r["at"])
    assert scheduling.source_due("jobicy", weekly, p, now)               # a week since its last run
    # wakes up after a match
    assert not scheduling.source_sleeping("jobicy", _runs("jobicy", range(1, 40), kept_on={3}), p, now)
    # always_daily overrides
    assert scheduling.source_due("jobicy", quiet, Profile(always_daily=["jobicy"]), now)
    # not enough history / new source
    assert not scheduling.source_sleeping("jobicy", _runs("jobicy", range(1, 10)), p, now)


def test_company_sleeps_after_60_quiet_days():
    now = utcnow()
    p = Profile()
    old = WatchCompany(ats="lever", slug="northwind", added=iso(now - timedelta(days=90)),
                       last_polled=iso(now - timedelta(days=1)))
    assert scheduling.company_sleeping(old, p, now) and not scheduling.company_due(old, p, now)
    old.last_polled = iso(now - timedelta(days=8))
    assert scheduling.company_due(old, p, now)
    old.last_match_at = iso(now - timedelta(days=5))
    assert not scheduling.company_sleeping(old, p, now)
    new = WatchCompany(ats="lever", slug="fresh", added=iso(now - timedelta(days=10)))
    assert not scheduling.company_sleeping(new, p, now)
    old.last_match_at = None
    assert not scheduling.company_sleeping(old, Profile(always_daily=["lever:northwind"]), now)


# ------------------------------------------------------------------ feedback
def test_release_suggestion_and_keep():
    p = Profile(selected_titles=["Backend Engineer", "Platform Engineer"])
    state: dict = {}
    for i in range(3):
        feedback.record_release(state, Job(title="Platform Engineer", url=f"https://x.test/{i}", source="t",
                                           title_match="Platform Engineer"))
    tips = feedback.suggestions(p, state, {})
    assert [t["title"] for t in tips] == ["Platform Engineer"] and tips[0]["released"] == 3
    saved = Job(title="Platform Engineer", url="https://x.test/s", source="t", title_match="Platform Engineer",
                status="saved")
    assert feedback.suggestions(p, state, {saved.id: saved}) == []
    feedback.keep(p, tips[0]["key"])
    assert feedback.suggestions(p, state, {}) == []
    feedback.untick(p, "Platform Engineer")
    assert p.selected_titles == ["Backend Engineer"]


# ------------------------------------------------------------------ run history (end to end)
def test_run_history_and_flags(tmp_path, monkeypatch):
    now = utcnow()

    def quiet_board(ctx):
        return [Job(title="Sales Manager", url="https://q.test/1", source="quiet_board", location_raw="Remote",
                    posted_at=iso(now))]

    def good_board(ctx):
        return [Job(title="Backend Engineer", company="Northwind", url="https://g.test/1", source="good_board",
                    location_raw="Remote - EMEA", posted_at=iso(now - timedelta(days=1)),
                    description="Python and Go • You must be authorized to work in the EU."),
                Job(title="Backend Engineer", company="Contoso", url="https://g.test/2", source="good_board",
                    location_raw="Remote - Worldwide", posted_at=iso(now - timedelta(days=2)), description="APIs")]

    st = LocalStorage(tmp_path)
    st.save_profile(Profile(configured=True, seed_title="Backend Engineer", selected_titles=["Backend Engineer"],
                            title_groups=TitleGroups(), location=build_location("RS")))
    monkeypatch.setattr(run_daily, "BUILTIN", {"quiet_board": quiet_board, "good_board": good_board})
    monkeypatch.setattr(run_daily, "fill_missing_dates", lambda jobs, http: None)
    res = run_daily.run(st, send_email=False)
    assert res["stats"]["new_matches"] == 2 and res["stats"]["flagged"] == 1
    state = st.load_state()
    rec = state["runs"][-1]
    assert rec["sources"]["good_board"] == {"collected": 2, "title": 2, "kept": 2, "undated": 0, "error": ""}
    assert rec["sources"]["quiet_board"]["title"] == 0 and rec["dropped"]["title"] == 1
    assert rec["flags"] == {"permit": 1}
    flagged = next(j for j in st.load_jobs().values() if j.company == "Northwind")
    assert flagged.flags[0].kind == "permit" and "EU" in flagged.flags[0].text

    # A month of quiet runs puts quiet_board to sleep: it is skipped until a week has passed.
    old = [{"at": iso(now - timedelta(days=d)), "sources": {"quiet_board": {"kept": 0}, "good_board": {"kept": 1}}}
           for d in range(40, 0, -1)]
    state["runs"] = old
    st.save_state(state)
    run_daily.run(st, send_email=False)
    rec = st.load_state()["runs"][-1]
    assert rec["sleeping"] == ["quiet_board"] and "quiet_board" not in rec["sources"]
