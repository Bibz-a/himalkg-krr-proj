"""OWL 2 DL reasoning with HermiT (via owlready2) plus one SWRL rule.

Three jobs:

1. Test individuals: classify ontology/himalkg_with_individuals.owl and check
   every expected inference (the same check you repeat by hand in Protege).
2. Inconsistency scenarios: add each file in ontology/inconsistency_scenarios/
   to the test individuals and check that HermiT reports an inconsistency.
3. Full knowledge graph: classify all individuals and materialise the result
   in output/himalkg_inferred.ttl so that SPARQL stores without an OWL
   reasoner (rdflib, GraphDB with a light ruleset) can answer CQs about
   defined classes.

Why the full graph is partitioned
---------------------------------
HermiT does not finish on the complete A-Box in reasonable time (>30 min,
mostly because of nominals in the enumerations and hasValue restrictions).
The A-Box is split into one "catalogue" chunk (peaks, himals, countries,
AllDifferent) and one chunk per (peak, year) group of expeditions, each with
its memberships, the persons they refer to and the typed objects they point to.

* Sound: every chunk is a subset of the full KB and OWL is monotonic, so
  everything inferred in a chunk is entailed by the whole graph.
* Complete for our defined classes: each definition only looks at an
  individual's own facts and those of its direct neighbours (expedition ->
  memberships -> death cause / summit flags; peak -> height / host countries),
  and those neighbours are always inside the same chunk.
* Consistency: each chunk is checked. A contradiction spanning two chunks would
  need an axiom linking individuals of different expeditions, and there is none
  (persons are copied whole into every chunk that refers to them).

The SWRL rule
    SummitMembership(?m) ^ ofPerson(?m,?p) ^ membershipOf(?m,?e) ^ onPeak(?e,?k)
        -> hasSummited(?p,?k)
cannot be written as an OWL axiom (it joins a class condition with a
three-step property path). HermiT evaluates it in every chunk (persons appear
in several chunks; the conclusions are unioned) and the result is checked
against an independent evaluation of the same rule.
"""
from __future__ import annotations

import logging
import os
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from . import config as C

log = logging.getLogger(__name__)
HKG = C.HKG
HKG_NS = str(HKG)

SWRL_RULE = ("SummitMembership(?m), ofPerson(?m, ?p), membershipOf(?m, ?e), onPeak(?e, ?k) "
             "-> hasSummited(?p, ?k)")

BATCH_SIZE = 8   # expeditions per reasoning chunk

DEFINED_CLASSES = ["SuccessfulExpedition", "FatalExpedition", "WinterExpedition", "CommercialExpedition",
                   "EightThousander", "TransborderPeak", "SummitMembership", "NonSummitMembership",
                   "OxygenlessSummit", "DeceasedMembership", "StaffMembership"]

# Expected classification of the hand-annotated test individuals (only the
# defined classes; see the comments in himalkg_test_individuals.ttl).
EXPECTED_TEST = {
    "peak/EVER": {"EightThousander", "TransborderPeak"},
    "peak/MANA": {"EightThousander"},
    "peak/ANN1": {"EightThousander"},
    "peak/AMAD": set(),
    "expedition/EVER19107": {"CommercialExpedition", "SuccessfulExpedition"},
    "expedition/ANN115101": {"SuccessfulExpedition", "FatalExpedition"},
    "expedition/MANA15101": {"CommercialExpedition", "SuccessfulExpedition"},
    "expedition/MANA16401": {"CommercialExpedition", "WinterExpedition"},
    "membership/EVER19107-1": {"SummitMembership"},
    "membership/EVER19107-3": {"SummitMembership", "StaffMembership"},
    "membership/ANN115101-6": {"SummitMembership", "OxygenlessSummit", "DeceasedMembership"},
    "membership/ANN115101-13": {"SummitMembership", "StaffMembership", "DeceasedMembership"},
    "membership/MANA15101-1": {"NonSummitMembership"},
    "membership/MANA15101-2": {"SummitMembership", "OxygenlessSummit"},
    "membership/MANA16401-1": {"NonSummitMembership"},
}
EXPECTED_SWRL = {("kenton-edward-cool-1973", "EVER"), ("dorje-gyalzen-sherpa-1982", "EVER"),
                 ("samuli-mansikka-1978", "ANN1"), ("pema-chhiring-sherpa-1980", "ANN1"),
                 ("pavel-bem-1963", "MANA")}


# ---------------------------------------------------------------- owlready2 helpers

def _owlready():
    import owlready2
    return owlready2


def _file_iri(path: Path) -> str:
    """owlready2 strips a literal 'file://' prefix, so on Windows it needs
    'file://E:/...' rather than the standard 'file:///E:/...'."""
    return "file://" + path.resolve().as_posix()


def reason_file(path: Path, with_rule: bool = True) -> dict:
    """Load one RDF file (RDF/XML or N-Triples) in a fresh World, run HermiT
    (+ SWRL), return {'types': {iri: set(hkg class names)}, 'summited': set((p, k)),
    'consistent': bool, 'seconds': float}."""
    ow = _owlready()
    world = ow.World()
    fmt = "ntriples" if path.suffix == ".nt" else "rdfxml"
    onto = world.get_ontology(_file_iri(path)).load(format=fmt)
    ns = world.get_namespace(HKG_NS)
    if with_rule:
        with onto:
            ow.Imp().set_as_rule(SWRL_RULE, namespaces=[ns])
    t0 = time.time()
    try:
        with onto:
            ow.sync_reasoner_hermit(world, infer_property_values=with_rule, debug=0)
    except ow.OwlReadyInconsistentOntologyError:
        return {"consistent": False, "types": {}, "summited": set(), "seconds": time.time() - t0}
    types = {}
    for ind in world.individuals():
        if not ind.iri.startswith(C.RES):
            continue
        types[ind.iri] = {c.name for c in ind.INDIRECT_is_a
                          if isinstance(c, ow.ThingClass) and c.iri.startswith(HKG_NS)}
    summited = set()
    if with_rule:
        summited = {(p.iri, k.iri) for p, k in ns.hasSummited.get_relations()}
    return {"consistent": True, "types": types, "summited": summited, "seconds": time.time() - t0}


def _reason_nt_worker(path_str: str) -> dict:
    res = reason_file(Path(path_str), with_rule=True)
    res["chunk"] = Path(path_str).stem
    return res


# ---------------------------------------------------------------- partitioning

# Triples that no axiom uses: dropped from the reasoner input to save time.
# hkg:summitDate is also dropped because xsd:date is not an OWL 2 datatype.
_DROP_PREDICATES = {RDFS.label, SKOS.altLabel, HKG.summitDate, HKG.roleTitle, OWL.imports}


def _slim(g: Graph) -> Graph:
    out = Graph()
    for t in g:
        if t[1] not in _DROP_PREDICATES:
            out.add(t)
    return out


def _subject_closure(g: Graph, subject) -> list:
    """All triples about `subject`, plus the triples of its blank-node objects (rdf lists)."""
    triples, todo = [], [subject]
    while todo:
        s = todo.pop()
        for t in g.triples((s, None, None)):
            triples.append(t)
            if t[2].__class__.__name__ == "BNode":
                todo.append(t[2])
    return triples


def partition(data: Graph) -> dict[str, Graph]:
    data = _slim(data)
    chunks: dict[str, Graph] = {}

    # catalogue chunk: peaks, himals, countries and the AllDifferent axiom
    cat = Graph()
    for cls in (HKG.Peak, HKG.Himal, HKG.Country):
        for s in data.subjects(RDF.type, cls):
            for t in _subject_closure(data, s):
                cat.add(t)
    for node in data.subjects(RDF.type, OWL.AllDifferent):
        for t in _subject_closure(data, node):
            cat.add(t)
    chunks["catalogue"] = cat

    # expedition chunks grouped by (peak, year)
    by_peak_year: dict[str, list] = defaultdict(list)
    for x in data.subjects(RDF.type, HKG.Expedition):
        peak = str(data.value(x, HKG.onPeak)).rsplit("/", 1)[-1]
        year = int(data.value(x, HKG.year))
        by_peak_year[f"{peak}-{year}"].append(x)
    # HermiT's cost grows faster than linearly with chunk size, so large
    # peak-year groups (Everest 2019 has ~100 expeditions) are cut into batches.
    groups: dict[str, list] = {}
    for key, exps in by_peak_year.items():
        exps = sorted(exps, key=str)
        for i in range(0, len(exps), BATCH_SIZE):
            groups[f"{key}-{i // BATCH_SIZE + 1:02d}"] = exps[i:i + BATCH_SIZE]
    for key, exps in groups.items():
        g = Graph()
        referenced = set()
        for x in exps:
            for t in data.triples((x, None, None)):
                g.add(t)
                if isinstance(t[2], URIRef) and t[1] != RDF.type:
                    referenced.add(t[2])
            for m in data.objects(x, HKG.hasMembership):
                for t in data.triples((m, None, None)):
                    g.add(t)
                    if isinstance(t[2], URIRef) and t[1] != RDF.type:
                        referenced.add(t[2])
        persons = {o for o in referenced if (o, RDF.type, HKG.Person) in data}
        for p in persons:
            for t in data.triples((p, None, None)):
                g.add(t)
                if isinstance(t[2], URIRef) and t[1] != RDF.type:
                    referenced.add(t[2])
        for o in referenced - persons:
            if not str(o).startswith(C.RES):
                continue  # ontology individuals (seasons, death causes) come with the T-Box
            for t in data.triples((o, RDF.type, None)):
                g.add(t)
            if (o, RDF.type, HKG.Peak) in data:   # whole peak (functional heightM etc.)
                for t in data.triples((o, None, None)):
                    g.add(t)
        chunks[key] = g
    return chunks


# ---------------------------------------------------------------- jobs

def run_test_individuals() -> tuple[list[str], bool]:
    res = reason_file(C.ONTOLOGY_DIR / "himalkg_with_individuals.owl")
    lines = ["# Reasoning over the hand-annotated test individuals", "",
             "Reasoner: HermiT (owlready2). Input: `ontology/himalkg_with_individuals.owl`.",
             f"Consistent: **{res['consistent']}**; reasoning time {res['seconds']:.1f} s.", "",
             "| Individual | Expected (defined classes) | Inferred (defined classes) | OK |", "|---|---|---|---|"]
    ok_all = res["consistent"]
    for local, expected in EXPECTED_TEST.items():
        inferred = res["types"].get(C.RES + local, set()) & set(DEFINED_CLASSES)
        ok = inferred == expected
        ok_all &= ok
        lines.append(f"| {local} | {', '.join(sorted(expected)) or '(none)'} | "
                     f"{', '.join(sorted(inferred)) or '(none)'} | {'yes' if ok else '**NO**'} |")
    got = {(p.rsplit('/', 1)[-1], k.rsplit('/', 1)[-1]) for p, k in res["summited"]}
    swrl_ok = got == EXPECTED_SWRL
    ok_all &= swrl_ok
    lines += ["", "## SWRL rule", "", f"`{SWRL_RULE}`", "",
              "| Person | hasSummited |", "|---|---|"]
    lines += [f"| {p} | {k} |" for p, k in sorted(got)]
    lines += ["", f"Matches expectation: **{'yes' if swrl_ok else 'NO'}**"]
    return lines, ok_all


def run_inconsistency_scenarios() -> tuple[list[str], bool]:
    base = Graph().parse(C.ONTOLOGY_DIR / "himalkg_with_individuals.owl", format="xml")
    lines = ["", "# Consistency checking: deliberately broken scenarios", "",
             "Each scenario adds one or two triples to the consistent test individuals.", "",
             "| Scenario | What it violates | HermiT verdict | OK |", "|---|---|---|---|"]
    ok_all = True
    with tempfile.TemporaryDirectory() as tmp:
        for f in sorted((C.ONTOLOGY_DIR / "inconsistency_scenarios").glob("*.ttl")):
            g = Graph()
            for t in base:
                g.add(t)
            g.parse(f, format="turtle")
            out = Path(tmp) / (f.stem + ".owl")
            g.serialize(out, format="xml")
            res = reason_file(out, with_rule=False)
            first_comment = next((ln[2:].strip() for ln in f.read_text(encoding="utf-8").splitlines()
                                  if ln.startswith("# Scenario")), f.stem)
            ok = not res["consistent"]
            ok_all &= ok
            lines.append(f"| {f.name} | {first_comment} | "
                         f"{'inconsistent' if not res['consistent'] else 'consistent'} | {'yes' if ok else '**NO**'} |")
    return lines, ok_all


def run_full_graph(workers: int | None = None) -> tuple[list[str], Graph]:
    tbox = Graph().parse(C.ONTOLOGY_TTL, format="turtle")
    data = Graph().parse(C.DATA_TTL, format="turtle")
    t0 = time.time()
    chunks = partition(data)
    log.info("partitioned A-Box into %d chunks in %.1f s", len(chunks), time.time() - t0)

    cache = C.OUTPUT_DIR / ".reasoner_chunks"
    cache.mkdir(parents=True, exist_ok=True)
    for old in cache.glob("*.nt"):
        old.unlink()
    paths = []
    for key, g in chunks.items():
        full = Graph()
        for t in tbox:
            full.add(t)
        for t in g:
            full.add(t)
        p = cache / f"{key}.nt"
        full.serialize(p, format="nt", encoding="utf-8")
        paths.append(str(p))

    workers = workers or max(1, min(4, (os.cpu_count() or 2) - 1))
    log.info("running HermiT on %d chunks with %d worker processes ...", len(paths), workers)
    t1 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(_reason_nt_worker, paths))
    wall = time.time() - t1

    bad = [r["chunk"] for r in results if not r["consistent"]]
    if bad:
        raise RuntimeError(f"HermiT found the knowledge graph inconsistent in chunk(s): {bad}")

    # merge: all hkg types per individual, then keep only the ones not asserted
    inferred = Graph()
    C.bind_prefixes(inferred)
    all_types: dict[str, set] = defaultdict(set)
    for r in results:
        for iri, cls in r["types"].items():
            all_types[iri] |= cls
    class_counts = Counter()
    for iri, classes in all_types.items():
        s = URIRef(iri)
        for name in classes:
            class_counts[name] += 1
            if (s, RDF.type, HKG[name]) not in data:
                inferred.add((s, RDF.type, HKG[name]))

    # SWRL conclusions computed by HermiT in every chunk ...
    summited = set()
    for r in results:
        summited |= {(URIRef(p), URIRef(k)) for p, k in r["summited"]}
    for p, k in summited:
        inferred.add((p, HKG.hasSummited, k))
    # ... cross-checked against an independent evaluation of the same rule
    check = apply_swrl_rule(data, inferred)
    if check != summited:
        raise RuntimeError(f"SWRL cross-check failed: {len(summited ^ check)} differing facts, "
                           f"e.g. {sorted(summited ^ check)[:3]}")
    check_lines = ["## SWRL cross-check", "",
                   f"HermiT executed the rule in every chunk and derived {len(summited):,} hasSummited facts. "
                   f"An independent evaluation of the same rule (a conjunctive query over HermiT's classification, "
                   f"see `apply_swrl_rule`) derived {len(check):,}: **identical**."]
    log.info("SWRL: %d hasSummited facts from HermiT, identical to independent evaluation", len(summited))
    inferred.serialize(C.INFERRED_TTL, format="turtle")

    lines = ["", "# Reasoning over the full knowledge graph", "",
             f"Chunks: {len(chunks)} (1 catalogue + {len(chunks) - 1} batches of at most {BATCH_SIZE} expeditions); "
             f"{workers} parallel HermiT processes; wall time {wall:.0f} s "
             f"(sum of per-chunk reasoning time {sum(r['seconds'] for r in results):.0f} s; "
             f"largest chunk {max(r['seconds'] for r in results):.0f} s).",
             "All chunks consistent: **yes**.", "",
             f"Inferred triples written to `output/himalkg_inferred.ttl`: {len(inferred):,} "
             f"(of which hasSummited: {len(summited):,}).", "",
             "| Defined class | Individuals |", "|---|---:|"]
    lines += [f"| {c} | {class_counts[c]:,} |" for c in DEFINED_CLASSES]
    lines += ["", f"Distinct persons with >= 1 inferred hasSummited: {len({p for p, _ in summited}):,}", ""]
    lines += check_lines
    return lines, inferred


def apply_swrl_rule(data: Graph, inferred_types: Graph) -> set:
    """Independent evaluation of the SWRL rule, used to cross-check HermiT.

    The rule is DL-safe: its variables bind only to named individuals, so its
    conclusions are exactly the solutions of this conjunctive query over the
    named individuals and their (inferred) types.
    """
    summit_members = {s for s in inferred_types.subjects(RDF.type, HKG.SummitMembership)} | \
                     {s for s in data.subjects(RDF.type, HKG.SummitMembership)}
    out = set()
    for m in summit_members:
        p = data.value(m, HKG.ofPerson)
        e = data.value(m, HKG.membershipOf)
        k = data.value(e, HKG.onPeak) if e is not None else None
        if p is not None and k is not None:
            out.add((p, k))
    return out


def write_swrl_ontology() -> None:
    """T-Box + SWRL rule as RDF/XML, so the rule can be opened in Protege's SWRLTab."""
    ow = _owlready()
    world = ow.World()
    onto = world.get_ontology(_file_iri(C.ONTOLOGY_DIR / "himalkg.owl")).load()
    with onto:
        ow.Imp().set_as_rule(SWRL_RULE, namespaces=[world.get_namespace(HKG_NS)])
    onto.save(file=str(C.ONTOLOGY_DIR / "himalkg_swrl.owl"), format="rdfxml")


def main(workers: int | None = None) -> bool:
    C.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    lines, ok_test = run_test_individuals()
    log.info("test individuals: %s", "all expected inferences found" if ok_test else "MISMATCH")
    more, ok_inc = run_inconsistency_scenarios()
    lines += more
    log.info("inconsistency scenarios: %s", "all detected" if ok_inc else "MISSED ONE")
    (C.REPORTS_DIR / "test_individuals_reasoning.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_swrl_ontology()

    full, inferred = run_full_graph(workers)
    report = lines + full
    (C.REPORTS_DIR / "reasoning_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    log.info("wrote %s (%d triples)", C.INFERRED_TTL, len(inferred))
    if not (ok_test and ok_inc):
        raise RuntimeError("reasoning checks failed, see output/reports/reasoning_report.md")
    return True
