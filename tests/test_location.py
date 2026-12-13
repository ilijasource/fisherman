from fisherman.setup.location import build_location, find_country


def test_find_country():
    assert find_country("Serbia") == "RS"
    assert find_country("srbija") == "RS"
    assert find_country("DE") == "DE"
    assert find_country("united king") == "GB"
    assert find_country("") is None


def test_serbia_profile():
    loc = build_location("RS")
    assert loc.region == "Europe"
    assert set(loc.neighbours) == {"BA", "BG", "HR", "HU", "ME", "MK", "RO", "XK"}
    assert "EMEA" in loc.region_phrases and "EU" not in loc.region_phrases  # Serbia is not in the EU
    assert "Serbia" in loc.country_aliases


def test_eu_member_gets_eu_phrases():
    assert "EU" in build_location("DE").region_phrases


def test_island_has_no_neighbours():
    assert build_location("IS").neighbours == []
