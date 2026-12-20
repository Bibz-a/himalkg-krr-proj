# HimalKG: Himalayan Expeditions Knowledge Graph (implementation)

The implementation of the AI311 project proposal: the Himalayan Database (Kaggle CSV)
modelled as an OWL ontology, converted to RDF, reasoned over with HermiT, linked to
Wikidata and DBpedia, queried with (federated) SPARQL, and served as linked data with a
SPARQL endpoint and a risk-explorer web app.

**What was built and why: [EXPLANATION.md](EXPLANATION.md).**

## Setup

Requires Python 3.11+ and Java 8+ on `PATH` (HermiT runs on the JVM; owlready2 ships the jar).
The CSV files are read from `../data/` (override with the `HIMALKG_DATA` environment variable).

```powershell
cd implementation
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```powershell
python -m himalkg all        # convert, link, build-owl, reason, validate, query  (~15 min, mostly HermiT)
python -m himalkg serve      # http://127.0.0.1:5000  (app, /sparql endpoint, /resource/... URIs)
```

Individual steps:

| Command | Does | Writes |
|---|---|---|
| `python -m himalkg convert` | CSV to RDF (A-Box) | `output/himalkg_data.ttl`, `output/reports/data_quality.md`, `role_mapping.csv` |
| `python -m himalkg link` | builds links from the reviewed `mappings/*.csv` (offline) | `output/himalkg_links.ttl`, `output/void.ttl` |
| `python -m himalkg link --refresh` | re-queries Wikidata and rewrites the mapping tables | `mappings/peaks.csv`, `countries.csv`, `persons.csv` |
| `python -m himalkg build-owl` | RDF/XML copies of the ontology for Protégé / owlready2 | `ontology/*.owl`, `catalog-v001.xml` |
| `python -m himalkg reason` | HermiT on the test individuals, the inconsistency scenarios and the full graph; SWRL | `output/himalkg_inferred.ttl`, `output/reports/reasoning_report.md`, `ontology/himalkg_swrl.owl` |
| `python -m himalkg validate` | graph vs CSV cross-check, integrity checks | `output/reports/validation_report.md` |
| `python -m himalkg query [--only cq10] [--endpoint URL] [--no-federated]` | runs `queries/*.rq` | `output/query_results/*.csv`, `output/reports/query_results.md` |
| `python -m himalkg graphdb` | creates a GraphDB repository and uploads the graph | see `docs/graphdb_guide.md` |
| `python -m pytest tests` | unit + ontology/reasoning tests | |

## Layout

```
implementation/
├── EXPLANATION.md               what was done, decisions, results
├── ontology/                    hand-written ontology (Turtle is the source; .owl is generated)
│   ├── himalkg.ttl / .owl                 T-Box (without individuals)
│   ├── himalkg_test_individuals.ttl       hand-annotated real individuals (separate file)
│   ├── himalkg_with_individuals.owl/.ttl  T-Box + individuals in one file
│   ├── himalkg_swrl.owl                   T-Box + SWRL rule (for Protégé SWRLTab)
│   └── inconsistency_scenarios/           4 deliberately broken facts
├── himalkg/                     Python package (pipeline, server, templates)
├── mappings/                    reviewed link tables (manual + automatic, with method column)
├── queries/                     13 competency-question SPARQL files
├── output/                      generated graph files and reports
├── docs/                        Protégé and GraphDB step-by-step guides
├── graphdb/                     GraphDB repository configuration
└── tests/                       pytest suite
```
