"""Validate the knowledge graph.

1. Cross-check: counts computed independently from the CSV files with pandas
   must equal the counts the graph (data + inferences) returns via SPARQL. This
   checks the converter and the reasoner against the source.
2. Integrity: closed-world SPARQL checks that OWL's open-world semantics cannot
   express (e.g. "every membership has exactly one role class").
3. Reasoning adds value: defined-class members exist only after reasoning.

Writes output/reports/validation_report.md; returns True if every check passes.
"""
from __future__ import annotations

import logging

import pandas as pd

from . import config as C
from .query import load_graph

log = logging.getLogger(__name__)

PFX = C.sparql_prefix_block() + "\n"


def expected_counts() -> dict[str, int]:
    """Ground truth straight from the CSVs, deliberately not reusing convert.py."""
    peaks = pd.read_csv(C.DATA_DIR / "peaks.csv")
    ex = pd.read_csv(C.DATA_DIR / "exped.csv", low_memory=False)
    me = pd.read_csv(C.DATA_DIR / "members.csv", low_memory=False)
    e = ex[ex.peakid.isin(C.SUBSET_PEAKS) & ex.year.between(C.YEAR_FROM, C.YEAR_TO)]
    m = me.merge(e[["expid", "year"]], left_on=["expid", "myear"], right_on=["expid", "year"])
    summit = m.msuccess & ~m.mclaimed
    oxygenless = summit & m.mo2none & ~m.mo2used
    return {
        "Expedition": len(e),
        "Membership": len(m),
        "SummitMembership": int(summit.sum()),
        "NonSummitMembership": int((~summit).sum()),
        "DeceasedMembership": int(m.death.sum()),
        "OxygenlessSummit": int(oxygenless.sum()),
        "HiredMembership": int(m.hired.sum()),
        "SuccessfulExpedition": int(m[summit].expid.nunique()),
        "FatalExpedition": int(m[m.death].expid.nunique()),
        "WinterExpedition": int((e.season == "Winter").sum()),
        "CommercialExpedition": int(e.comrte.sum()),
        "Peak": len(peaks),
        "EightThousander": int((peaks.heightm >= 8000).sum()),
        "TransborderPeak": int(peaks.phost.isin(["Nepal & China", "Nepal & India", "Nepal, China & India"]).sum()),
    }


def count_class(g, cls: str) -> int:
    q = PFX + f"SELECT (COUNT(DISTINCT ?x) AS ?n) WHERE {{ ?x a hkg:{cls} }}"
    return int(next(iter(g.query(q)))[0])


ROLES = "hkg:LeaderMembership, hkg:ClimberMembership, hkg:HiredMembership, hkg:SupportMembership"


def exactly_one(subject_class: str, prop: str) -> list[str]:
    """'every X has exactly one P' as two cheap queries: missing, and more than one.
    (A GROUP BY sub-select joined to an outer pattern is re-evaluated per row by
    rdflib, which makes the aggregate formulation quadratic.)"""
    return [f"SELECT (COUNT(DISTINCT ?x) AS ?n) WHERE {{ ?x a {subject_class} FILTER NOT EXISTS {{ ?x {prop} ?v }} }}",
            f"SELECT (COUNT(DISTINCT ?x) AS ?n) WHERE {{ ?x a {subject_class} ; {prop} ?v1 , ?v2 FILTER(?v1 != ?v2) }}"]


# (description, queries; the violations of all queries are summed)
INTEGRITY = [
    ("every expedition has exactly one peak", exactly_one("hkg:Expedition", "hkg:onPeak")),
    ("every expedition has exactly one season", exactly_one("hkg:Expedition", "hkg:inSeason")),
    ("every membership has exactly one person", exactly_one("hkg:Membership", "hkg:ofPerson")),
    ("every membership belongs to exactly one expedition", exactly_one("hkg:Membership", "hkg:membershipOf")),
    ("every membership has exactly one role class",
     [f"SELECT (COUNT(*) AS ?n) WHERE {{ ?m a hkg:Membership FILTER NOT EXISTS {{ ?m a ?r FILTER(?r IN ({ROLES})) }} }}",
      f"SELECT (COUNT(DISTINCT ?m) AS ?n) WHERE {{ ?m a hkg:Membership , ?r1 , ?r2 "
      f"FILTER(?r1 IN ({ROLES}) && ?r2 IN ({ROLES}) && ?r1 != ?r2) }}"]),
    ("every membership states whether the person summited", exactly_one("hkg:Membership", "hkg:summited")),
    ("no membership is both summit and non-summit",
     ["SELECT (COUNT(*) AS ?n) WHERE { ?m a hkg:SummitMembership , hkg:NonSummitMembership }"]),
    ("hasMembership and membershipOf are exact inverses",
     ["SELECT (COUNT(*) AS ?n) WHERE { ?e hkg:hasMembership ?m FILTER NOT EXISTS { ?m hkg:membershipOf ?e } }",
      "SELECT (COUNT(*) AS ?n) WHERE { ?m hkg:membershipOf ?e FILTER NOT EXISTS { ?e hkg:hasMembership ?m } }"]),
    ("every person has a name", ["SELECT (COUNT(*) AS ?n) WHERE { ?p a hkg:Person FILTER NOT EXISTS { ?p hkg:name ?x } }"]),
    ("every death has a death cause from the enumeration",
     ["SELECT (COUNT(*) AS ?n) WHERE { ?m hkg:diedOf ?c FILTER NOT EXISTS { ?c a hkg:DeathCause } }"]),
    ("every peak has at least one host country",
     ["SELECT (COUNT(*) AS ?n) WHERE { ?k a hkg:Peak FILTER NOT EXISTS { ?k hkg:hasHostCountry ?c } }"]),
    ("all subset peaks are linked to Wikidata",
     ["SELECT (COUNT(DISTINCT ?k) AS ?n) WHERE { ?e hkg:onPeak ?k FILTER NOT EXISTS { ?k owl:sameAs ?wd "
      "FILTER(STRSTARTS(STR(?wd), 'http://www.wikidata.org/entity/')) } }"]),
    ("all countries are linked to Wikidata",
     ["SELECT (COUNT(*) AS ?n) WHERE { ?c a hkg:Country FILTER NOT EXISTS { ?c owl:sameAs ?wd "
      "FILTER(STRSTARTS(STR(?wd), 'http://www.wikidata.org/entity/')) } }"]),
]


# Reported, not failed: facts about the source data that the graph faithfully reflects.
FINDINGS = [
    ("expeditions with no member records in members.csv",
     "SELECT ?x WHERE { ?x a hkg:Expedition FILTER NOT EXISTS { ?x hkg:hasMembership ?m } } ORDER BY ?x"),
    ("expeditions whose termination reason says success but which have no summit membership",
     "SELECT ?x WHERE { ?x hkg:terminatedBy <http://himalkg.org/resource/termination/success-main-peak> "
     "FILTER NOT EXISTS { ?x a hkg:SuccessfulExpedition } } ORDER BY ?x"),
]
# hasSummited (SWRL) is verified in reason.py against an independent evaluation of the rule.


def main() -> bool:
    expected = expected_counts()
    g_full = load_graph(include_inferred=True)
    lines = ["# Validation report", "",
             "## 1. Graph versus source CSVs", "",
             "Expected counts are recomputed from the CSVs with pandas (independently of the converter).",
             "Graph counts come from SPARQL over data + inferences.", "",
             "| Class | Expected (CSV) | Graph | OK |", "|---|---:|---:|---|"]
    ok_all = True
    for cls, exp in expected.items():
        got = count_class(g_full, cls)
        ok = got == exp
        ok_all &= ok
        lines.append(f"| {cls} | {exp:,} | {got:,} | {'yes' if ok else '**NO**'} |")

    lines += ["", "## 2. Integrity checks (closed-world, SPARQL)", "", "| Check | Violations | OK |", "|---|---:|---|"]
    for desc, queries in INTEGRITY:
        n = sum(int(next(iter(g_full.query(PFX + q)))[0]) for q in queries)
        ok_all &= n == 0
        lines.append(f"| {desc} | {n} | {'yes' if n == 0 else '**NO**'} |")

    lines += ["", "## 3. Data findings (reported, not errors)", ""]
    for desc, q in FINDINGS:
        ids = [str(r[0]).rsplit("/", 1)[-1] for r in g_full.query(PFX + q)]
        lines.append(f"* {desc}: {len(ids)}" + (f" ({', '.join(ids)})" if ids else ""))
    lines += ["", "These are gaps in the source, not conversion errors. Under the open-world assumption the",
              "reasoner rightly does not classify such an expedition as successful: nothing in the graph supports it.",
              "", "## 4. What reasoning adds", "",
              "Members of defined classes in the asserted data alone vs after HermiT:", "",
              "| Defined class | Asserted only | With inferences |", "|---|---:|---:|"]
    g_asserted = load_graph(include_inferred=False)
    for cls in ("SuccessfulExpedition", "FatalExpedition", "WinterExpedition", "CommercialExpedition",
                "EightThousander", "TransborderPeak", "SummitMembership", "NonSummitMembership",
                "OxygenlessSummit", "DeceasedMembership", "StaffMembership"):
        a, b = count_class(g_asserted, cls), count_class(g_full, cls)
        ok_all &= (a == 0 and b > 0)
        lines.append(f"| {cls} | {a:,} | {b:,} |")

    lines += ["", f"**Overall: {'ALL CHECKS PASSED' if ok_all else 'SOME CHECKS FAILED'}**"]
    C.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (C.REPORTS_DIR / "validation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return ok_all
