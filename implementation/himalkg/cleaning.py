"""Pure cleaning / normalisation functions used by the converter.

Kept free of rdflib and I/O so they can be unit-tested in isolation.
"""
from __future__ import annotations

import re
import unicodedata

# --------------------------------------------------------------- slugs

def slugify(text: str) -> str:
    """ASCII, lowercase, hyphen-separated slug suitable for a URI path segment."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return text or "unknown"


# --------------------------------------------------------------- names

_PAREN = re.compile(r"\(([^)]*)\)")


def _clean_part(part: str | None) -> tuple[str, list[str]]:
    """Split one name field into (main form, aliases).

    "Samuli (Mika)"        -> ("Samuli", ["Mika"])
    "Pema Chhiring/Pemba"  -> ("Pema Chhiring", ["Pemba"])
    """
    if part is None or (isinstance(part, float)) or not str(part).strip():
        return "", []
    part = str(part)
    aliases = [a.strip() for a in _PAREN.findall(part) if a.strip()]
    part = _PAREN.sub(" ", part)
    if "/" in part:
        first, *rest = part.split("/")
        aliases += [r.strip() for r in rest if r.strip()]
        part = first
    return " ".join(part.split()), aliases


def clean_person_name(fname, lname) -> tuple[str, list[str]]:
    """Return a display name and a list of alias strings."""
    f, fa = _clean_part(fname)
    l, la = _clean_part(lname)
    name = " ".join(x for x in (f, l) if x) or "Unknown"
    return name, fa + la


# --------------------------------------------------------------- countries

# Obvious typos in the source citizenship field. Each correction is logged in
# the data-quality report, so nothing is changed silently.
COUNTRY_TYPOS = {
    "Lativa": "Latvia",
    "Malaysi": "Malaysia",
}


def split_countries(value) -> list[str]:
    """'Turkey/USA' -> ['Turkey', 'USA']; blanks -> []."""
    if value is None or isinstance(value, float) or not str(value).strip():
        return []
    out = []
    for c in str(value).split("/"):
        c = " ".join(c.split())
        if c:
            out.append(COUNTRY_TYPOS.get(c, c))
    return out


# peaks.csv `phost` describes where a peak lies.
PHOST_TO_COUNTRIES = {
    "Nepal only": ["Nepal"],
    "China only": ["China"],
    "India only": ["India"],
    "Nepal & China": ["Nepal", "China"],
    "Nepal & India": ["Nepal", "India"],
    "Nepal, China & India": ["Nepal", "China", "India"],
}


# --------------------------------------------------------------- death causes

DEATHTYPE_TO_CAUSE = {
    "AMS (acute mtn sickness)": "AMS",
    "Avalanche": "Avalanche",
    "Fall": "Fall",
    "Exhaustion": "Exhaustion",
    "Illness (non-AMS)": "Illness",
    "Disappearance (unexplained)": "Disappearance",
    "Exposure / frostbite": "Exposure",
    "Crevasse": "Crevasse",
    "Icefall collapse": "IcefallCollapse",
    "Falling rock / ice": "FallingRockIce",
    "Other": "OtherCause",
}


# --------------------------------------------------------------- roles

ROLE_LEADER, ROLE_CLIMBER, ROLE_HIRED, ROLE_SUPPORT = (
    "LeaderMembership", "ClimberMembership", "HiredMembership", "SupportMembership")

# Keywords that mark a non-climbing support function in the free-text status.
_SUPPORT_WORDS = re.compile(
    r"doct|docter|medic|physician|camera|camerman|photo|film|broadcast|media|drone|"
    r"\bbc\b|\babc\b|base camp|cook|chef|kitchen|manager|\bmgr\b|staff|support|crew|"
    r"advisor|scientist|surveyor|transport|officer|reporter|journalist|liaison|non-climber",
    re.IGNORECASE)
_LEADER_WORDS = re.compile(r"leader", re.IGNORECASE)


def primary_title(status) -> str:
    """'Climber/Cameraman (C3 only)' -> 'Climber'. The first title is the primary role."""
    if status is None or isinstance(status, float):
        return ""
    s = _PAREN.sub(" ", str(status)).split("/")[0]
    return " ".join(s.split())


def classify_role(status, hired: bool, leader: bool, deputy: bool, support: bool) -> str:
    """Map the 100+ free-text statuses plus the boolean flags to one of four
    pairwise-disjoint role classes. Priority (first match wins):

    1. hired flag                                  -> HiredMembership
    2. leader / deputy flag, or 'leader' in title  -> LeaderMembership
    3. support flag, or a support keyword in the
       primary title                               -> SupportMembership
    4. otherwise                                   -> ClimberMembership

    The flags are the database's own structured fields, so they outrank the
    free text. A hired person who is also flagged leader (7 cases) is hired
    staff acting as climbing leader: modelled as HiredMembership.
    """
    if hired:
        return ROLE_HIRED
    title = primary_title(status)
    if leader or deputy or _LEADER_WORDS.search(title):
        return ROLE_LEADER
    if support or _SUPPORT_WORDS.search(title):
        return ROLE_SUPPORT
    return ROLE_CLIMBER


# --------------------------------------------------------------- misc

def as_bool(value) -> bool:
    """Robust boolean from pandas cells holding True/False/'TRUE'/'FALSE'/NaN."""
    if isinstance(value, bool):
        return value
    if value is None or (isinstance(value, float) and value != value):
        return False
    return str(value).strip().upper() in {"TRUE", "Y", "YES", "1"}


def as_int(value):
    """int or None for blanks / NaN / zero-as-missing is handled by callers."""
    try:
        if value is None or (isinstance(value, float) and value != value) or str(value).strip() == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def is_blank(value) -> bool:
    return value is None or (isinstance(value, float) and value != value) or not str(value).strip()
