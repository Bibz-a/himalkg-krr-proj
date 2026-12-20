import pandas as pd
import pytest

from himalkg.cleaning import (ROLE_CLIMBER, ROLE_HIRED, ROLE_LEADER, ROLE_SUPPORT, classify_role,
                              clean_person_name, primary_title, slugify, split_countries)
from himalkg.convert import person_key_and_uri, select_subset


def test_slugify_is_ascii_and_stable():
    assert slugify("Kenton Edward Cool") == "kenton-edward-cool"
    assert slugify("Dávid Klein") == "david-klein"
    assert slugify("S Col-SE Ridge") == "s-col-se-ridge"
    assert slugify("  ") == "unknown"


@pytest.mark.parametrize("fname,lname,name,aliases", [
    ("Samuli (Mika)", "Mansikka", "Samuli Mansikka", ["Mika"]),
    ("Pema Chhiring/Pemba", "Sherpa", "Pema Chhiring Sherpa", ["Pemba"]),
    ("Kami Rita (Topke)", "Sherpa", "Kami Rita Sherpa", ["Topke"]),
    ("Dawa", float("nan"), "Dawa", []),
    (float("nan"), float("nan"), "Unknown", []),
])
def test_clean_person_name(fname, lname, name, aliases):
    assert clean_person_name(fname, lname) == (name, aliases)


def test_split_countries_handles_dual_citizenship_and_typos():
    assert split_countries("Turkey/USA") == ["Turkey", "USA"]
    assert split_countries("USA/Lativa") == ["USA", "Latvia"]
    assert split_countries(float("nan")) == []


def test_primary_title():
    assert primary_title("Climber/Cameraman (C3 only)") == "Climber"
    assert primary_title("BC Support/Cameraman") == "BC Support"


@pytest.mark.parametrize("status,hired,leader,deputy,support,expected", [
    ("H-A Worker", True, False, False, False, ROLE_HIRED),
    ("Climbing Leader", True, False, False, False, ROLE_HIRED),       # hired flag wins
    ("Leader", False, True, False, False, ROLE_LEADER),
    ("Leader", False, False, False, False, ROLE_LEADER),              # title only
    ("Deputy Leader", False, False, True, False, ROLE_LEADER),
    ("Exp Doctor", False, False, False, False, ROLE_SUPPORT),
    ("BC Manager", False, False, False, False, ROLE_SUPPORT),
    ("Support Climber", False, False, False, False, ROLE_SUPPORT),
    ("Climber/Cameraman", False, False, False, False, ROLE_CLIMBER),  # primary role is climber
    ("Climbing Guide", False, False, False, False, ROLE_CLIMBER),
    ("Climber", False, False, False, True, ROLE_SUPPORT),             # support flag wins
])
def test_classify_role(status, hired, leader, deputy, support, expected):
    assert classify_role(status, hired, leader, deputy, support) == expected


def test_person_identity_rule():
    k1, u1 = person_key_and_uri("Kenton Edward Cool", 1973, "EVER19107", 1)
    k2, u2 = person_key_and_uri("Kenton Edward Cool", 1973, "LHOT22101", 4)
    assert k1 == k2 and u1 == u2 and str(u1).endswith("/person/kenton-edward-cool-1973")
    # without a birth year two records are never merged
    k3, u3 = person_key_and_uri("Pemba Sherpa", None, "EVER19107", 5)
    k4, u4 = person_key_and_uri("Pemba Sherpa", None, "EVER19108", 5)
    assert u3 != u4


def test_subset_join_uses_year_to_avoid_expedition_id_collisions():
    exped = pd.DataFrame({"expid": ["EVER21101", "EVER21101"], "peakid": ["EVER", "EVER"], "year": [1921, 2021]})
    members = pd.DataFrame({"expid": ["EVER21101", "EVER21101"], "membid": [1, 1], "myear": [1921, 2021],
                            "fname": ["George", "Chheten Dorje"]})
    e, m = select_subset(exped, members)
    assert list(e.year) == [2021]
    assert list(m.fname) == ["Chheten Dorje"]
