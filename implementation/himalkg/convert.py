"""Convert the Himalayan Database CSV export into an RDF knowledge graph.

Input : data/peaks.csv, data/exped.csv, data/members.csv
Output: output/himalkg_data.ttl                (A-Box, asserted facts only)
        output/reports/data_quality.md         (every cleaning decision, with counts)
        output/reports/role_mapping.csv        (free-text status -> role class, for review)

Design rules
* Only asserted facts are written. Defined classes (SuccessfulExpedition, ...)
  are left to the reasoner (see reason.py).
* Missing values stay missing (open world): no guessed birth years, agencies,
  oxygen use or death heights.
* URIs: http://himalkg.org/resource/{type}/{id}, ids taken from source keys
  where they exist (peak code, expedition id) and from slugs otherwise.
"""
from __future__ import annotations

import logging
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import pandas as pd
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

from . import config as C
from .cleaning import (DEATHTYPE_TO_CAUSE, PHOST_TO_COUNTRIES, COUNTRY_TYPOS, as_bool, as_int,
                       classify_role, clean_person_name, is_blank, slugify, split_countries)

log = logging.getLogger(__name__)
HKG = C.HKG


# ---------------------------------------------------------------- loading

def load_sources() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    peaks = pd.read_csv(C.DATA_DIR / "peaks.csv")
    exped = pd.read_csv(C.DATA_DIR / "exped.csv", low_memory=False)
    members = pd.read_csv(C.DATA_DIR / "members.csv", low_memory=False)
    return peaks, exped, members


def select_subset(exped: pd.DataFrame, members: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Eight-thousanders in Nepal, 2015-2024.

    Members are joined on (expid, year), NOT on expid alone. Expedition IDs
    encode a two-digit year, so they collide across centuries: EVER21101 is both
    the 1921 British reconnaissance (Mallory et al.) and a 2021 expedition. A
    join on expid alone pulls 48 members of the 1921/1922/1924 Everest
    expeditions into 2021/2022/2024. HermiT exposed this: functional ofPerson
    forced two people with different birth years to be the same individual.
    """
    e = exped[exped.peakid.isin(C.SUBSET_PEAKS) & exped.year.between(C.YEAR_FROM, C.YEAR_TO)].copy()
    if e.expid.duplicated().any():
        raise ValueError("expedition IDs are not unique within the subset")
    keys = e[["expid", "year"]].rename(columns={"year": "myear"})
    m = members.merge(keys, on=["expid", "myear"], how="inner")
    if m.duplicated(["expid", "membid"]).any():
        raise ValueError("duplicate (expid, membid) in the subset after the keyed join")
    return e, m


# ---------------------------------------------------------------- URI helpers

def country_uri(label: str) -> URIRef:
    return C.COUNTRY[slugify(label)]


def himal_uri(label: str) -> URIRef:
    return C.HIMAL[slugify(label)]


def agency_uri(label: str) -> URIRef:
    return C.AGENCY[slugify(label)]


def route_uri(peakid: str, route: str) -> URIRef:
    return C.ROUTE[f"{peakid}-{slugify(route)}"]


def termination_uri(label: str) -> URIRef:
    return C.TERM[slugify(label)]


def person_key_and_uri(name: str, yob, expid: str, membid) -> tuple[tuple, URIRef]:
    """Identity rule: same cleaned name + same birth year = same person.

    Without a birth year we cannot tell two namesakes apart (e.g. the many
    'Pemba Sherpa' records), so such a record becomes its own Person rather
    than being merged on name alone.
    """
    slug = slugify(name)
    if yob is not None:
        return (slug, yob), C.PERSON[f"{slug}-{yob}"]
    return (slug, None, expid, membid), C.PERSON[f"{slug}-unknown-{expid}-{membid}"]


# ---------------------------------------------------------------- report

@dataclass
class Report:
    counts: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)
    role_rows: Counter = field(default_factory=Counter)

    def add(self, key: str, n: int = 1) -> None:
        self.counts[key] += n


# ---------------------------------------------------------------- converter

class Converter:
    def __init__(self) -> None:
        self.g = Graph()
        C.bind_prefixes(self.g)
        self.report = Report()
        self.countries: dict[URIRef, str] = {}
        self.persons: dict[tuple, dict] = {}

    # -- small helpers -------------------------------------------------
    def add(self, s, p, o) -> None:
        self.g.add((s, p, o))

    def lit(self, value, dtype=None) -> Literal:
        return Literal(value, datatype=dtype)

    def ensure_country(self, label: str) -> URIRef:
        uri = country_uri(label)
        if uri not in self.countries:
            self.countries[uri] = label
            self.add(uri, RDF.type, HKG.Country)
            self.add(uri, RDF.type, OWL.NamedIndividual)
            self.add(uri, RDFS.label, Literal(label))
        return uri

    # -- peaks (all 480, so EightThousander / TransborderPeak classify a real catalogue)
    def convert_peaks(self, peaks: pd.DataFrame) -> None:
        himals = set()
        for r in peaks.itertuples(index=False):
            p = C.PEAK[r.peakid]
            self.add(p, RDF.type, HKG.Peak)
            self.add(p, RDF.type, OWL.NamedIndividual)
            self.add(p, RDFS.label, Literal(r.pkname))
            self.add(p, HKG.peakCode, Literal(r.peakid))
            if not is_blank(r.pkname2):
                for alt in str(r.pkname2).split(","):
                    if alt.strip():
                        self.add(p, SKOS.altLabel, Literal(alt.strip()))
            h = as_int(r.heightm)
            if h:
                self.add(p, HKG.heightM, Literal(h, datatype=XSD.integer))
            fy = as_int(r.pyear)
            if fy:
                self.add(p, HKG.firstAscentYear, Literal(fy, datatype=XSD.integer))
            if not is_blank(r.himal):
                hu = himal_uri(r.himal)
                if hu not in himals:
                    himals.add(hu)
                    self.add(hu, RDF.type, HKG.Himal)
                    self.add(hu, RDF.type, OWL.NamedIndividual)
                    self.add(hu, RDFS.label, Literal(r.himal))
                self.add(p, HKG.inHimal, hu)
            hosts = PHOST_TO_COUNTRIES.get(r.phost)
            if hosts is None:
                self.report.notes.append(f"peak {r.peakid}: unknown phost value {r.phost!r}; no host country")
                continue
            for c in hosts:
                self.add(p, HKG.hasHostCountry, self.ensure_country(c))
        self.report.add("peaks", len(peaks))
        self.report.add("himals", len(himals))

    # -- expeditions ----------------------------------------------------
    def convert_expeditions(self, e: pd.DataFrame) -> None:
        agencies, routes, terms = set(), set(), set()
        for r in e.itertuples(index=False):
            x = C.EXP[r.expid]
            peak = C.PEAK[r.peakid]
            self.add(x, RDF.type, HKG.Expedition)
            self.add(x, RDF.type, OWL.NamedIndividual)
            self.add(x, HKG.expId, Literal(r.expid))
            self.add(x, HKG.year, Literal(int(r.year), datatype=XSD.integer))
            self.add(x, HKG.onPeak, peak)
            self.add(x, HKG.inSeason, HKG[r.season])
            agency_label = None if is_blank(r.agency) else " ".join(str(r.agency).split())
            self.add(x, RDFS.label, Literal(
                f"{r.expid}: {r.peakid} {r.season} {int(r.year)}" + (f" ({agency_label})" if agency_label else "")))

            if r.host in ("Nepal", "China", "India"):
                self.add(x, HKG.climbedFrom, self.ensure_country(r.host))
            else:
                self.report.add("expedition host 'Unknown' (climbedFrom omitted)")

            if agency_label:
                a = agency_uri(agency_label)
                if a not in agencies:
                    agencies.add(a)
                    self.add(a, RDF.type, HKG.Agency)
                    self.add(a, RDF.type, OWL.NamedIndividual)
                    self.add(a, RDFS.label, Literal(agency_label))
                self.add(x, HKG.organisedBy, a)
            else:
                self.report.add("expedition agency blank (organisedBy omitted)")

            for col in ("route1", "route2", "route3", "route4"):
                rv = getattr(r, col)
                if is_blank(rv):
                    continue
                ru = route_uri(r.peakid, rv)
                if ru not in routes:
                    routes.add(ru)
                    self.add(ru, RDF.type, HKG.Route)
                    self.add(ru, RDF.type, OWL.NamedIndividual)
                    self.add(ru, HKG.routeName, Literal(str(rv)))
                    self.add(ru, RDFS.label, Literal(f"{rv} ({r.peakid})"))
                    self.add(ru, HKG.routeOn, peak)
                self.add(x, HKG.followsRoute, ru)

            self.add(x, HKG.onCommercialRoute, Literal(as_bool(r.comrte)))
            td = as_int(r.totdays)
            if td is not None:
                self.add(x, HKG.totalDays, Literal(td, datatype=XSD.integer))
            hp = as_int(r.highpoint)
            if hp:  # 0 means unknown in the source
                self.add(x, HKG.highpointM, Literal(hp, datatype=XSD.integer))
            else:
                self.report.add("expedition highpoint 0/blank (highpointM omitted)")

            if not is_blank(r.termreason):
                t = termination_uri(r.termreason)
                if t not in terms:
                    terms.add(t)
                    self.add(t, RDF.type, HKG.TerminationReason)
                    self.add(t, RDF.type, OWL.NamedIndividual)
                    self.add(t, RDFS.label, Literal(r.termreason))
                self.add(x, HKG.terminatedBy, t)

        self.report.add("expeditions", len(e))
        self.report.add("agencies", len(agencies))
        self.report.add("routes", len(routes))
        self.report.add("termination reasons", len(terms))

    # -- memberships and persons -------------------------------------------
    def convert_members(self, m: pd.DataFrame) -> None:
        for r in m.itertuples(index=False):
            mu = C.MEM[f"{r.expid}-{int(r.membid)}"]
            x = C.EXP[r.expid]

            # ---- person
            name, aliases = clean_person_name(r.fname, r.lname)
            yob = as_int(r.yob)
            if yob == 0:
                yob = None
            if yob is None:
                self.report.add("member birth year blank (person not merged across expeditions)")
            key, pu = person_key_and_uri(name, yob, r.expid, int(r.membid))
            person = self.persons.setdefault(key, {
                "uri": pu, "name": name, "yob": yob, "aliases": set(), "sex": Counter(), "citizen": set()})
            person["aliases"].update(aliases)
            if not is_blank(r.sex):
                person["sex"][str(r.sex)] += 1
            person["citizen"].update(split_countries(r.citizen))
            if not is_blank(r.citizen):
                for raw in str(r.citizen).split("/"):
                    if raw.strip() in COUNTRY_TYPOS:
                        self.report.add(f"citizenship typo corrected: {raw.strip()} -> {COUNTRY_TYPOS[raw.strip()]}")

            # ---- membership
            role = classify_role(r.status, as_bool(r.hired), as_bool(r.leader),
                                 as_bool(r.deputy), as_bool(r.support))
            self.report.role_rows[(str(r.status), as_bool(r.hired), as_bool(r.leader) or as_bool(r.deputy),
                                   as_bool(r.support), role)] += 1
            self.add(mu, RDF.type, HKG[role])
            self.add(mu, RDF.type, OWL.NamedIndividual)
            self.add(mu, RDFS.label, Literal(f"{name} on {r.expid}"))
            self.add(mu, HKG.ofPerson, pu)
            # Both directions are asserted so the raw graph is navigable in a
            # store without reasoning; owl:inverseOf makes them equivalent anyway.
            self.add(mu, HKG.membershipOf, x)
            self.add(x, HKG.hasMembership, mu)
            if not is_blank(r.status):
                self.add(mu, HKG.roleTitle, Literal(str(r.status)))

            # summit: disproved claims are not successes (database convention)
            summited = as_bool(r.msuccess) and not as_bool(r.mclaimed)
            if as_bool(r.msuccess) and as_bool(r.mclaimed):
                self.report.add("member summit claim disproved (summited=false)")
            self.add(mu, HKG.summited, Literal(summited))
            if summited and not is_blank(r.msmtdate1):
                self.add(mu, HKG.summitDate, Literal(str(r.msmtdate1), datatype=XSD.date))

            # oxygen: only assert what the source states; contradictions are left out
            used, none = as_bool(r.mo2used), as_bool(r.mo2none)
            if used and none:
                self.report.add("member oxygen flags contradictory (usedOxygen omitted)")
            elif used:
                self.add(mu, HKG.usedOxygen, Literal(True))
            elif none:
                self.add(mu, HKG.usedOxygen, Literal(False))
            else:
                self.report.add("member oxygen use unknown (usedOxygen omitted)")

            # death
            if as_bool(r.death):
                cause = DEATHTYPE_TO_CAUSE.get(r.deathtype)
                if cause is None:
                    self.report.notes.append(f"{mu}: unknown deathtype {r.deathtype!r}, using OtherCause")
                    cause = "OtherCause"
                self.add(mu, HKG.diedOf, HKG[cause])
                dh = as_int(r.deathhgtm)
                if dh:
                    self.add(mu, HKG.deathHeightM, Literal(dh, datatype=XSD.integer))
                else:
                    self.report.add("death height 0/blank (deathHeightM omitted)")

        self.report.add("memberships", len(m))

    def emit_persons(self) -> None:
        conflicts = 0
        for p in self.persons.values():
            u = p["uri"]
            self.add(u, RDF.type, HKG.Person)
            self.add(u, RDF.type, OWL.NamedIndividual)
            self.add(u, HKG.name, Literal(p["name"]))
            self.add(u, RDFS.label, Literal(f"{p['name']} ({p['yob']})" if p["yob"] else p["name"]))
            for a in sorted(p["aliases"]):
                self.add(u, SKOS.altLabel, Literal(a))
            if p["yob"]:
                self.add(u, HKG.birthYear, Literal(p["yob"], datatype=XSD.integer))
            if p["sex"]:
                if len(p["sex"]) > 1:
                    conflicts += 1
                # sex is functional: keep the majority value
                self.add(u, HKG.sex, Literal(p["sex"].most_common(1)[0][0]))
            for c in sorted(p["citizen"]):
                self.add(u, HKG.citizenOf, self.ensure_country(c))
        self.report.add("persons", len(self.persons))
        if conflicts:
            self.report.add("persons with conflicting sex across records (majority kept)", conflicts)

    def emit_all_different_countries(self) -> None:
        """OWL has no unique-name assumption. TransborderPeak (min 2 hasHostCountry)
        is only provable if the reasoner knows the countries are distinct."""
        node = BNode()
        self.add(node, RDF.type, OWL.AllDifferent)
        lst = BNode()
        Collection(self.g, lst, sorted(self.countries))
        self.add(node, OWL.distinctMembers, lst)
        self.report.add("countries", len(self.countries))

    # -- driver --------------------------------------------------------
    def run(self) -> Graph:
        peaks, exped, members = load_sources()
        e, m = select_subset(exped, members)
        self.report.add("source rows exped.csv", len(exped))
        self.report.add("source rows members.csv", len(members))
        leaked = int(members.expid.isin(e.expid).sum()) - len(m)
        self.report.add("member rows excluded: expid collides with a 1900s expedition", leaked)
        self.convert_peaks(peaks)
        self.convert_expeditions(e)
        self.convert_members(m)
        self.emit_persons()
        self.emit_all_different_countries()
        self.add(URIRef(C.BASE + "resource/dataset"), RDF.type, OWL.Ontology)
        self.add(URIRef(C.BASE + "resource/dataset"), OWL.imports, URIRef(C.BASE + "ontology"))
        return self.g


# ---------------------------------------------------------------- reports

def write_reports(conv: Converter) -> None:
    C.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    rep = conv.report
    lines = ["# Data-quality and conversion report", "",
             f"Subset: {', '.join(C.SUBSET_PEAKS)}; years {C.YEAR_FROM}-{C.YEAR_TO}.", "",
             "| Item | Count |", "|---|---:|"]
    lines += [f"| {k} | {v:,} |" for k, v in sorted(rep.counts.items())]
    lines += ["", f"Triples written: {len(conv.g):,}", ""]
    role_totals = Counter()
    for (status, hired, leader, support, role), n in rep.role_rows.items():
        role_totals[role] += n
    lines += ["## Role classes", "", "| Role class | Memberships |", "|---|---:|"]
    lines += [f"| {k} | {v:,} |" for k, v in sorted(role_totals.items())]
    lines += ["", f"Distinct free-text status values mapped: {len({k[0] for k in rep.role_rows}):,} "
              "(full table: role_mapping.csv)"]
    if rep.notes:
        lines += ["", "## Notes", ""] + [f"* {n}" for n in rep.notes]
    (C.REPORTS_DIR / "data_quality.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = [dict(status=s, hired=h, leader_flag=l, support_flag=sp, role_class=r, memberships=n)
            for (s, h, l, sp, r), n in rep.role_rows.items()]
    pd.DataFrame(rows).sort_values("memberships", ascending=False).to_csv(
        C.REPORTS_DIR / "role_mapping.csv", index=False)


def main() -> Graph:
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    conv = Converter()
    g = conv.run()
    g.serialize(C.DATA_TTL, format="turtle")
    write_reports(conv)
    log.info("wrote %s (%d triples)", C.DATA_TTL, len(g))
    for k in ("peaks", "expeditions", "memberships", "persons", "agencies", "routes", "countries"):
        log.info("  %-12s %6d", k, conv.report.counts[k])
    return g
