"""Publish the graph in GraphDB through its REST API.

    python -m himalkg graphdb [--url http://localhost:7200] [--repo himalkg]

* creates the repository (config also saved as graphdb/himalkg-repo-config.ttl
  for creating it by hand in the Workbench: Setup > Repositories > Create > Import)
* uploads each file into its own named graph, so asserted data, links and
  reasoner output stay distinguishable:
      <http://himalkg.org/graph/ontology>   ontology/himalkg.ttl
      <http://himalkg.org/graph/data>       output/himalkg_data.ttl
      <http://himalkg.org/graph/links>      output/himalkg_links.ttl
      <http://himalkg.org/graph/inferred>   output/himalkg_inferred.ttl
      <http://himalkg.org/graph/void>       output/void.ttl
  GraphDB's default graph is the union of all graphs, so queries/*.rq run unchanged.

Repository settings
* ruleset "rdfsplus-optimized": cheap RDFS + owl:inverseOf/SymmetricProperty
  inference. The OWL 2 DL inferences (defined classes, SWRL) come from HermiT
  and are loaded as materialised triples; GraphDB's OWL 2 RL profile could not
  derive the complement (NonSummitMembership) or the datatype facet
  (EightThousander) anyway.
* disable-sameAs = true: otherwise GraphDB would copy every country's and
  peak's triples onto its Wikidata/DBpedia IRIs and double query results.

The SPARQL endpoint is then http://localhost:7200/repositories/himalkg.
"""
from __future__ import annotations

import logging
from urllib.parse import quote

import requests

from . import config as C

log = logging.getLogger(__name__)

REPO_CONFIG = """@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix rep: <http://www.openrdf.org/config/repository#> .
@prefix sr: <http://www.openrdf.org/config/repository/sail#> .
@prefix sail: <http://www.openrdf.org/config/sail#> .
@prefix graphdb: <http://www.ontotext.com/config/graphdb#> .

[] a rep:Repository ;
   rep:repositoryID "{repo}" ;
   rdfs:label "HimalKG - Himalayan Expeditions Knowledge Graph" ;
   rep:repositoryImpl [
      rep:repositoryType "graphdb:SailRepository" ;
      sr:sailImpl [
         sail:sailType "graphdb:Sail" ;
         graphdb:ruleset "rdfsplus-optimized" ;
         graphdb:disable-sameAs "true" ;
         graphdb:enable-context-index "true" ;
         graphdb:base-URL "http://himalkg.org/resource/"
      ]
   ] .
"""

GRAPHS = [
    ("ontology", C.ONTOLOGY_TTL),
    ("data", C.DATA_TTL),
    ("links", C.LINKS_TTL),
    ("inferred", C.INFERRED_TTL),
    ("void", C.OUTPUT_DIR / "void.ttl"),
]


def write_config(repo: str) -> str:
    text = REPO_CONFIG.replace("{repo}", repo)
    out = C.ROOT / "graphdb"
    out.mkdir(exist_ok=True)
    (out / "himalkg-repo-config.ttl").write_text(text, encoding="utf-8")
    return text


def main(url: str = "http://localhost:7200", repo: str = "himalkg") -> None:
    config_text = write_config(repo)
    try:
        r = requests.get(f"{url}/rest/repositories", headers={"Accept": "application/json"}, timeout=10)
        r.raise_for_status()
    except requests.RequestException as exc:
        raise SystemExit(f"GraphDB is not reachable at {url} ({exc}). Start GraphDB Desktop first; "
                         f"the repository config was written to graphdb/himalkg-repo-config.ttl.")
    existing = {x["id"] for x in r.json()}
    if repo in existing:
        log.info("repository %s exists; its graphs will be replaced", repo)
    else:
        r = requests.post(f"{url}/rest/repositories",
                          files={"config": ("config.ttl", config_text.encode("utf-8"), "text/turtle")}, timeout=60)
        if r.status_code not in (200, 201, 204):
            raise SystemExit(f"could not create repository: HTTP {r.status_code} {r.text[:300]}")
        log.info("created repository %s", repo)

    endpoint = f"{url}/repositories/{repo}"
    for name, path in GRAPHS:
        if not path.exists():
            raise SystemExit(f"{path} is missing - run `python -m himalkg all` first")
        ctx = quote(f"<http://himalkg.org/graph/{name}>", safe="")
        # PUT replaces the named graph, so re-running is idempotent
        with open(path, "rb") as fh:
            r = requests.put(f"{endpoint}/statements?context={ctx}", data=fh,
                             headers={"Content-Type": "text/turtle"}, timeout=600)
        if r.status_code not in (200, 204):
            raise SystemExit(f"upload of {path.name} failed: HTTP {r.status_code} {r.text[:300]}")
        log.info("uploaded %-26s -> graph <http://himalkg.org/graph/%s>", path.name, name)

    r = requests.post(endpoint, data={"query": "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }"},
                      headers={"Accept": "application/sparql-results+json"}, timeout=120)
    n = r.json()["results"]["bindings"][0]["n"]["value"]
    log.info("repository %s now holds %s statements (explicit + GraphDB-inferred)", repo, n)
    log.info("SPARQL endpoint: %s", endpoint)
    log.info("run the CQs against it:  python -m himalkg query --endpoint %s", endpoint)
