from datetime import timedelta

from fisherman.collectors.base import parse_date
from fisherman.models import Job, iso, utcnow
from fisherman.pipeline.dedupe import dedupe
from fisherman.pipeline.freshness import date_from_html, is_fresh


def test_parse_date_formats():
    assert parse_date(1700000000).startswith("2023-11-14")
    assert parse_date(1700000000000).startswith("2023-11-14")
    assert parse_date("2024-05-01").startswith("2024-05-01")
    assert parse_date("Wed, 01 May 2024 10:00:00 +0000").startswith("2024-05-01")
    assert parse_date("2024-05-01T10:00:00Z").startswith("2024-05-01T10:00")
    assert parse_date("nonsense") is None and parse_date(None) is None


def test_date_from_jsonld():
    html = '<script type="application/ld+json">{"@type":"JobPosting","datePosted":"2026-12-01"}</script>'
    assert date_from_html(html).startswith("2026-12-01")
    assert date_from_html("<html>no date</html>") is None


def test_is_fresh():
    new = Job(title="a", url="https://a", source="t", posted_at=iso(utcnow() - timedelta(days=3)))
    old = Job(title="a", url="https://b", source="t", posted_at=iso(utcnow() - timedelta(days=45)))
    undated = Job(title="a", url="https://c", source="t")
    assert is_fresh(new, 30) and not is_fresh(old, 30) and is_fresh(undated, 30)


def test_dedupe_prefers_ats_and_strips_tracking():
    a = Job(title="Senior Backend Engineer", company="Acme Inc.", url="https://remoteok.com/x?utm_source=feed", source="remoteok")
    b = Job(title="Senior Backend Engineer", company="ACME", url="https://boards.greenhouse.io/acme/jobs/1", source="greenhouse")
    c = Job(title="Senior Backend Engineer", company="Acme Inc.", url="https://remoteok.com/x", source="remoteok")
    out = dedupe([a, b, c], {})
    assert len(out) == 1 and out[0].source == "greenhouse"
    assert a.id == c.id  # same URL once tracking params are removed


def test_dedupe_against_existing():
    old = Job(title="Backend Engineer", company="Beta", url="https://jobs.lever.co/beta/1", source="lever")
    new = Job(title="Backend Engineer", company="Beta", url="https://himalayas.app/beta/1", source="himalayas")
    assert dedupe([new], {old.id: old}) == []
