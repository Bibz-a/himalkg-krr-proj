"""Interlink HimalKG with Wikidata and DBpedia (5-star linked data).

Two phases:

1. refresh (python -m himalkg link --refresh): query Wikidata, match, and write
   the reviewable mapping tables in mappings/:
       peaks.csv       peak code  -> Wikidata QID   (8 hand-verified + automatic)
       countries.csv   label      -> Wikidata QID   (automatic + manual overrides)
       persons.csv     person URI -> Wikidata QID   (strict name + birth-year match)
   himals.csv and *_manual.csv are written by hand and never overwritten.

2. build (default): read mappings/*.csv and write output/himalkg_links.ttl and
   output/void.ttl. This phase is offline and deterministic.

DBpedia resources are derived from each Wikidata item's English Wikipedia
sitelink (a DBpedia resource IRI is the English Wikipedia page title).

Link semantics
* owl:sameAs only for genuine identity (peak, country, person).
* skos:closeMatch / skos:broadMatch for himals: the database's himal groupings
  do not coincide exactly with Wikidata's mountain-range items, so asserting
  identity would be wrong.
"""
from __future__ import annotations

import logging
import re
import time
import unicodedata
from collections import defaultdict
from urllib.parse import unquote

import pandas as pd
import requests
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD, DCTERMS, Namespace

from . import config as C
from .cleaning import slugify

log = logging.getLogger(__name__)
VOID = Namespace("http://rdfs.org/ns/void#")
MOUNTAINEER = "Q9149093"   # Wikidata occupation "mountaineer" (verified)


# ---------------------------------------------------------------- Wikidata access

def wikidata_sparql(query: str, retries: int = 4) -> list[dict]:
    headers = {"User-Agent": C.USER_AGENT, "Accept": "application/sparql-results+json"}
    for attempt in range(retries):
        try:
            r = requests.post(C.WIKIDATA_SPARQL, data={"query": query}, headers=headers, timeout=180)
            if r.status_code == 200:
                return r.json()["results"]["bindings"]
            log.warning("Wikidata HTTP %s, retrying", r.status_code)
        except requests.RequestException as exc:
            log.warning("Wikidata request failed (%s), retrying", exc)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("Wikidata SPARQL endpoint unavailable")


def qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1]


def dbpedia_from_article(article: str | None) -> str:
    """'https://en.wikipedia.org/wiki/Mount_Everest' -> 'Mount_Everest'."""
    if not article:
        return ""
    return unquote(article.rsplit("/wiki/", 1)[-1])


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii").lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _collect(rows: list[dict], extra: tuple[str, ...] = ()) -> dict[str, dict]:
    """Group SPARQL rows by item: {qid: {labels:set, article:str, <extra>:set}}."""
    items: dict[str, dict] = defaultdict(lambda: {"labels": set(), "article": "", **{e: set() for e in extra}})
    for b in rows:
        it = items[qid(b["item"]["value"])]
        for key in ("label", "alt"):
            if key in b:
                it["labels"].add(b[key]["value"])
        if "article" in b:
            it["article"] = b["article"]["value"]
        for e in extra:
            if e in b:
                it[e].add(b[e]["value"])
    return items


# ---------------------------------------------------------------- peaks

PEAK_QUERY = """
SELECT ?item ?label ?alt ?elev ?article WHERE {{
  ?item wdt:P17 wd:{country} ; wdt:P2044 ?elev .
  FILTER(?elev >= {min_elev})
  ?item rdfs:label ?label FILTER(lang(?label) = "en")
  OPTIONAL {{ ?item skos:altLabel ?alt FILTER(lang(?alt) = "en") }}
  OPTIONAL {{ ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}
}}"""

PEAK_ELEV_TOLERANCE = 100   # metres: published heights differ between sources
PEAK_TIE_MARGIN = 50        # best candidate must beat the runner-up by this much


def match_peaks(peaks: pd.DataFrame, items: dict[str, dict]) -> pd.DataFrame:
    by_name: dict[str, set[str]] = defaultdict(set)
    for q, it in items.items():
        for lab in it["labels"]:
            by_name[norm(lab)].add(q)
            # 'Mount X' / 'X Peak' / 'X Himal' variants
            n = norm(lab)
            for pat in (r"^mount ", r" peak$", r" himal$", r" mountain$"):
                if re.search(pat, n):
                    by_name[re.sub(pat, "", n).strip()].add(q)
    rows = []
    for r in peaks.itertuples(index=False):
        names = {norm(r.pkname)}
        if isinstance(r.pkname2, str):
            names |= {norm(x) for x in r.pkname2.split(",") if x.strip()}
        cands = set().union(*(by_name.get(n, set()) for n in names))
        scored = []
        for q in cands:
            diffs = [abs(float(e) - r.heightm) for e in items[q]["elev"]]
            if diffs and min(diffs) <= PEAK_ELEV_TOLERANCE:
                scored.append((min(diffs), q))
        scored.sort()
        if not scored:
            continue
        if len(scored) > 1 and scored[1][0] - scored[0][0] < PEAK_TIE_MARGIN:
            log.info("peak %s ambiguous: %s", r.peakid, scored[:3])
            continue
        d, q = scored[0]
        rows.append(dict(peakid=r.peakid, pkname=r.pkname, wikidata=q,
                         dbpedia=dbpedia_from_article(items[q]["article"]),
                         method=f"auto: name match, |height diff| = {d:.0f} m"))
    return pd.DataFrame(rows)


def refresh_peaks() -> None:
    peaks = pd.read_csv(C.DATA_DIR / "peaks.csv")
    rows = []
    for country, min_elev in (("Q837", 5000), ("Q668", 5000), ("Q148", 7000)):  # Nepal, India, China
        rows += wikidata_sparql(PEAK_QUERY.format(country=country, min_elev=min_elev))
        time.sleep(2)
    items = _collect(rows, extra=("elev",))
    auto = match_peaks(peaks, items)

    manual = pd.read_csv(C.MAPPINGS_DIR / "peaks_manual.csv", dtype=str)
    # Fill DBpedia titles of the manual links from Wikidata sitelinks.
    manual_q = " ".join(f"wd:{q}" for q in manual.wikidata)
    art = {qid(b["item"]["value"]): b["article"]["value"] for b in wikidata_sparql(
        f"SELECT ?item ?article WHERE {{ VALUES ?item {{ {manual_q} }} "
        f"?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}")}
    agree = 0
    for r in manual.itertuples(index=False):
        a = auto[auto.peakid == r.peakid]
        if len(a) and a.iloc[0].wikidata == r.wikidata:
            agree += 1
        elif len(a):
            log.warning("auto match for %s (%s) disagrees with manual %s", r.peakid, a.iloc[0].wikidata, r.wikidata)
    log.info("automatic peak matcher agrees with %d/%d hand-verified links", agree, len(manual))
    manual_rows = pd.DataFrame(dict(peakid=manual.peakid, pkname=manual.pkname, wikidata=manual.wikidata,
                                    dbpedia=[dbpedia_from_article(art.get(q)) for q in manual.wikidata],
                                    method="manual (hand-verified)"))
    out = pd.concat([manual_rows, auto[~auto.peakid.isin(manual.peakid)]], ignore_index=True)
    out.sort_values("peakid").to_csv(C.MAPPINGS_DIR / "peaks.csv", index=False)
    log.info("peaks linked: %d of %d (%d manual, %d automatic)", len(out), len(peaks), len(manual_rows),
             len(out) - len(manual_rows))


# ---------------------------------------------------------------- countries

COUNTRY_QUERY = """
SELECT ?item ?label ?alt ?article ?cls WHERE {
  VALUES ?cls { wd:Q6256 wd:Q3624078 wd:Q3024240 wd:Q15634554 wd:Q1763527 }
  ?item wdt:P31 ?cls .
  ?item rdfs:label ?label FILTER(lang(?label) = "en")
  OPTIONAL { ?item skos:altLabel ?alt FILTER(lang(?alt) = "en") }
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
}"""
SOVEREIGN = "http://www.wikidata.org/entity/Q3624078"


def refresh_countries(labels: list[str]) -> None:
    items = _collect(wikidata_sparql(COUNTRY_QUERY), extra=("cls",))
    manual = pd.read_csv(C.MAPPINGS_DIR / "countries_manual.csv", dtype=str)
    manual_map = dict(zip(manual.label, manual.wikidata))
    by_name: dict[str, set[str]] = defaultdict(set)
    for q, it in items.items():
        for lab in it["labels"]:
            by_name[norm(lab)].add(q)
    need_articles = []
    rows, unmatched = [], []
    for lab in sorted(labels):
        if lab in manual_map:
            q, method = manual_map[lab], "manual"
            if q not in items:
                need_articles.append(q)
        else:
            cands = by_name.get(norm(lab), set())
            if len(cands) > 1:  # prefer current sovereign states
                sov = {c for c in cands if SOVEREIGN in items[c]["cls"]}
                cands = sov or cands
            if len(cands) != 1:
                unmatched.append((lab, sorted(cands)))
                continue
            q, method = next(iter(cands)), "auto: exact label/alias match"
        rows.append(dict(label=lab, wikidata=q, method=method))
    if need_articles:
        vals = " ".join(f"wd:{q}" for q in need_articles)
        for b in wikidata_sparql(f"SELECT ?item ?article WHERE {{ VALUES ?item {{ {vals} }} "
                                 f"?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}"):
            items[qid(b["item"]["value"])]["article"] = b["article"]["value"]
    for r in rows:
        r["dbpedia"] = dbpedia_from_article(items[r["wikidata"]]["article"]) if r["wikidata"] in items else ""
    pd.DataFrame(rows).to_csv(C.MAPPINGS_DIR / "countries.csv", index=False)
    log.info("countries linked: %d of %d", len(rows), len(labels))
    for lab, cands in unmatched:
        log.warning("country %r not linked (candidates: %s) - add it to countries_manual.csv", lab, cands)


# ---------------------------------------------------------------- persons

PERSON_QUERY = f"""
SELECT ?item ?label ?alt ?birth ?article WHERE {{
  ?item wdt:P106 wd:{MOUNTAINEER} ; wdt:P569 ?b .
  BIND(YEAR(?b) AS ?birth)
  ?item rdfs:label ?label FILTER(lang(?label) = "en")
  OPTIONAL {{ ?item skos:altLabel ?alt FILTER(lang(?alt) = "en") }}
  OPTIONAL {{ ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }}
}}"""


def name_tokens(name: str) -> list[str]:
    """Tokens for comparison. A trailing clan name 'Sherpa' is dropped because
    Wikidata often omits it ('Kami Rita' vs 'Kami Rita Sherpa')."""
    t = norm(name).split()
    if len(t) > 1 and t[-1] == "sherpa":
        t = t[:-1]
    return t


def names_compatible(ours: str, theirs: str) -> bool:
    """Same first and last token, and one token set contains the other.
    'Kenton Edward Cool' ~ 'Kenton Cool'; 'Kenton Cool' !~ 'Kenton Smith'."""
    a, b = name_tokens(ours), name_tokens(theirs)
    if len(a) < 2 or len(b) < 2:
        return False
    if a[0] != b[0] or a[-1] != b[-1]:
        return False
    return set(a) <= set(b) or set(b) <= set(a)


def match_persons(persons: list[tuple[str, str, int]], items: dict[str, dict]) -> pd.DataFrame:
    """persons: (uri, name, birth_year). Accept only a unique candidate with the same birth year."""
    by_key: dict[tuple[str, int], set[str]] = defaultdict(set)
    for q, it in items.items():
        for y in it["birth"]:
            for lab in it["labels"]:
                t = name_tokens(lab)
                if len(t) >= 2:
                    by_key[(t[0] + " " + t[-1], int(float(y)))].add(q)
    rows = []
    for uri, name, yob in persons:
        t = name_tokens(name)
        if len(t) < 2 or yob is None:
            continue
        cands = {q for q in by_key.get((t[0] + " " + t[-1], yob), set())
                 if any(names_compatible(name, lab) for lab in items[q]["labels"])}
        if len(cands) == 1:
            q = next(iter(cands))
            rows.append(dict(person=uri, name=name, birth_year=yob, wikidata=q,
                             wikidata_label=sorted(items[q]["labels"])[0],
                             dbpedia=dbpedia_from_article(items[q]["article"]),
                             method="auto: first+last name and birth year"))
        elif len(cands) > 1:
            log.info("person %s ambiguous: %s", name, sorted(cands))
    return pd.DataFrame(rows)


def refresh_persons() -> None:
    g = Graph().parse(C.DATA_TTL, format="turtle")
    persons = [(str(s), str(n), int(y)) for s, n, y in g.query(
        "PREFIX hkg: <http://himalkg.org/ontology#> SELECT ?s ?n ?y WHERE { ?s a hkg:Person ; hkg:name ?n ; hkg:birthYear ?y }")]
    items = _collect(wikidata_sparql(PERSON_QUERY), extra=("birth",))
    df = match_persons(persons, items)
    shared = df[df.wikidata.duplicated(keep=False)]
    if len(shared):
        log.warning("%d HimalKG persons share a Wikidata item (name variants of one person): %s",
                    len(shared), shared[["name", "wikidata"]].values.tolist())
    df.to_csv(C.MAPPINGS_DIR / "persons.csv", index=False)
    log.info("persons linked: %d of %d with a birth year (%d Wikidata mountaineers checked)",
             len(df), len(persons), len(items))


# ---------------------------------------------------------------- build links graph

def build_links() -> Graph:
    g = Graph()
    C.bind_prefixes(g)
    counts = defaultdict(int)

    def same(s: URIRef, q: str, dbp: str, target: str) -> None:
        g.add((s, OWL.sameAs, C.WD[q]))
        counts[(target, "wikidata")] += 1
        if isinstance(dbp, str) and dbp:
            g.add((s, OWL.sameAs, URIRef(str(C.DBR) + dbp.replace(" ", "_"))))
            counts[(target, "dbpedia")] += 1

    for r in pd.read_csv(C.MAPPINGS_DIR / "peaks.csv", dtype=str).fillna("").itertuples(index=False):
        same(C.PEAK[r.peakid], r.wikidata, r.dbpedia, "peaks")
    for r in pd.read_csv(C.MAPPINGS_DIR / "countries.csv", dtype=str).fillna("").itertuples(index=False):
        same(C.COUNTRY[slugify(r.label)], r.wikidata, r.dbpedia, "countries")
    persons_csv = C.MAPPINGS_DIR / "persons.csv"
    if persons_csv.exists():
        for r in pd.read_csv(persons_csv, dtype=str).fillna("").itertuples(index=False):
            same(URIRef(r.person), r.wikidata, r.dbpedia, "persons")
    rel = {"closeMatch": SKOS.closeMatch, "broadMatch": SKOS.broadMatch, "exactMatch": SKOS.exactMatch}
    for r in pd.read_csv(C.MAPPINGS_DIR / "himals.csv", dtype=str).fillna("").itertuples(index=False):
        if r.wikidata:
            g.add((C.HIMAL[slugify(r.himal)], rel[r.relation], C.WD[r.wikidata]))
            counts[("himals", r.relation)] += 1
    return g, counts


def build_void(n_links: int, counts: dict) -> Graph:
    """VoID description of the dataset and its linksets."""
    g = Graph()
    C.bind_prefixes(g)
    g.bind("void", VOID)
    ds = URIRef(C.BASE + "resource/dataset")
    g.add((ds, RDF.type, VOID.Dataset))
    g.add((ds, DCTERMS.title, Literal("HimalKG: Himalayan Expeditions Knowledge Graph", lang="en")))
    g.add((ds, DCTERMS.source, URIRef("https://www.kaggle.com/datasets/siddharth0935/himalayan-expeditions")))
    g.add((ds, DCTERMS.license, URIRef("http://creativecommons.org/publicdomain/zero/1.0/")))
    g.add((ds, VOID.vocabulary, URIRef(str(C.HKG))))
    g.add((ds, VOID.uriSpace, Literal(C.RES)))
    g.add((ds, VOID.sparqlEndpoint, URIRef("http://localhost:5000/sparql")))
    for target, uri in (("wikidata", "http://www.wikidata.org/"), ("dbpedia", "http://dbpedia.org/")):
        ls = URIRef(C.BASE + f"resource/linkset/{target}")
        g.add((ls, RDF.type, VOID.Linkset))
        g.add((ls, VOID.subjectsTarget, ds))
        g.add((ls, VOID.objectsTarget, URIRef(uri)))
        g.add((ls, VOID.linkPredicate, OWL.sameAs))
        g.add((ls, VOID.triples, Literal(sum(v for (t, k), v in counts.items() if k == target), datatype=XSD.integer)))
        g.add((ds, VOID.subset, ls))
    return g


def main(refresh: bool = False) -> Graph:
    C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if refresh:
        refresh_peaks()
        data = Graph().parse(C.DATA_TTL, format="turtle")
        labels = sorted({str(o) for s in data.subjects(RDF.type, C.HKG.Country) for o in data.objects(s, RDFS.label)})
        refresh_countries(labels)
        refresh_persons()
    g, counts = build_links()
    g.serialize(C.LINKS_TTL, format="turtle")
    build_void(len(g), counts).serialize(C.OUTPUT_DIR / "void.ttl", format="turtle")
    for (target, kind), n in sorted(counts.items()):
        log.info("  %-10s -> %-11s %5d links", target, kind, n)
    log.info("wrote %s (%d triples) and void.ttl", C.LINKS_TTL, len(g))
    return g
