from fisherman.models import Job
from fisherman.pipeline.classify_location import LocationRules
from fisherman.setup.location import build_location

RS = LocationRules(build_location("RS", extra_aliases=["Belgrade", "Novi Sad"]))


def job(loc, title="Backend Engineer", **kw):
    return Job(title=title, url=f"https://x.test/{loc}{title}", source="t", location_raw=loc, **kw)


def verdict(j):
    return RS.classify(j), j.work_type


def test_remote_worldwide():
    assert verdict(job("Remote - Worldwide")) == ("eligible", "remote")
    assert verdict(job("Anywhere (Remote)")) == ("eligible", "remote")


def test_remote_region():
    assert verdict(job("Remote - EMEA")) == ("eligible", "remote")
    assert verdict(job("Remote (Europe)")) == ("eligible", "remote")
    assert verdict(job("Remote, CET timezone")) == ("eligible", "remote")


def test_remote_neighbour_and_country():
    assert verdict(job("Remote - Croatia")) == ("eligible", "remote")
    assert verdict(job("Remote - Serbia")) == ("eligible", "remote")


def test_neighbours_can_be_switched_off():
    rules = LocationRules(build_location("RS", include_neighbours=False))
    assert rules.classify(job("Remote - Croatia")) == "rejected"


def test_remote_elsewhere_rejected():
    assert verdict(job("Remote - US only")) == ("rejected", "remote")
    assert verdict(job("Remote (Germany)")) == ("rejected", "remote")
    assert verdict(job("Remote - LATAM")) == ("rejected", "remote")


def test_onsite_and_hybrid():
    assert verdict(job("Belgrade, Serbia")) == ("eligible", "onsite")
    assert verdict(job("Novi Sad (Hybrid)")) == ("eligible", "hybrid")
    assert verdict(job("Berlin, Germany")) == ("rejected", "onsite")
    assert verdict(job("Hybrid - London, United Kingdom")) == ("rejected", "hybrid")


def test_structured_work_type_wins():
    j = job("Belgrade", work_type="remote")
    assert RS.classify(j) == "eligible" and j.work_type == "remote"


def test_unclear_goes_to_ai():
    assert RS.classify(job("Remote")) == "unclear"           # bare "Remote" from a company board
    assert RS.classify(job("Springfield")) == "unclear"       # unknown city


def test_remote_board_without_restriction_is_worldwide():
    assert RS.classify(job("Remote", remote_hint=True)) == "eligible"
