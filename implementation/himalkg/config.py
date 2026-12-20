"""Central configuration: paths, namespaces and the dataset subset."""
from __future__ import annotations

import os
from pathlib import Path

from rdflib import Namespace
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD, FOAF, DCTERMS

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parents[1]                      # implementation/
DATA_DIR = Path(os.environ.get("HIMALKG_DATA", ROOT.parent / "data"))
ONTOLOGY_DIR = ROOT / "ontology"
MAPPINGS_DIR = ROOT / "mappings"
QUERIES_DIR = ROOT / "queries"
OUTPUT_DIR = ROOT / "output"
REPORTS_DIR = OUTPUT_DIR / "reports"

ONTOLOGY_TTL = ONTOLOGY_DIR / "himalkg.ttl"
TEST_INDIVIDUALS_TTL = ONTOLOGY_DIR / "himalkg_test_individuals.ttl"
DATA_TTL = OUTPUT_DIR / "himalkg_data.ttl"          # converted A-Box
LINKS_TTL = OUTPUT_DIR / "himalkg_links.ttl"        # owl:sameAs / skos:closeMatch to Wikidata, DBpedia
INFERRED_TTL = OUTPUT_DIR / "himalkg_inferred.ttl"  # triples materialised by the reasoner

# ---------------------------------------------------------------- subset
# The eight eight-thousanders whose summits are in (or on the border of) Nepal.
SUBSET_PEAKS = ["EVER", "LHOT", "MAKA", "CHOY", "KANG", "DHA1", "MANA", "ANN1"]
YEAR_FROM, YEAR_TO = 2015, 2024

# ---------------------------------------------------------------- namespaces
BASE = "http://himalkg.org/"
HKG = Namespace(BASE + "ontology#")
RES = BASE + "resource/"
PEAK = Namespace(RES + "peak/")
EXP = Namespace(RES + "expedition/")
MEM = Namespace(RES + "membership/")
PERSON = Namespace(RES + "person/")
COUNTRY = Namespace(RES + "country/")
HIMAL = Namespace(RES + "himal/")
ROUTE = Namespace(RES + "route/")
AGENCY = Namespace(RES + "agency/")
TERM = Namespace(RES + "termination/")

WD = Namespace("http://www.wikidata.org/entity/")
WDT = Namespace("http://www.wikidata.org/prop/direct/")
DBR = Namespace("http://dbpedia.org/resource/")
DBO = Namespace("http://dbpedia.org/ontology/")
SCHEMA = Namespace("https://schema.org/")

PREFIXES = {
    "hkg": HKG, "peak": PEAK, "exp": EXP, "mem": MEM, "person": PERSON,
    "country": COUNTRY, "himal": HIMAL, "route": ROUTE, "agency": AGENCY, "term": TERM,
    "wd": WD, "wdt": WDT, "dbr": DBR, "dbo": DBO, "schema": SCHEMA,
    "owl": OWL, "rdf": RDF, "rdfs": RDFS, "skos": SKOS, "xsd": XSD, "foaf": FOAF, "dcterms": DCTERMS,
}

# Public SPARQL endpoints used for linking and federation.
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
DBPEDIA_SPARQL = "https://dbpedia.org/sparql"
# Generic client name: Wikidata asks bots for a descriptive User-Agent.
USER_AGENT = "HimalKG/1.0 (university knowledge-graph coursework; python)"


def bind_prefixes(graph) -> None:
    for prefix, ns in PREFIXES.items():
        graph.bind(prefix, ns, override=True)


def sparql_prefix_block() -> str:
    return "\n".join(f"PREFIX {p}: <{ns}>" for p, ns in PREFIXES.items())
