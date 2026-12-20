# GraphDB: publishing, SPARQL and visual graph (rubric items 8, 11, 12)

GraphDB Free (Ontotext) is a desktop download that needs a free licence form, so it is
not installed by this project. The Python server (`python -m himalkg serve`) already
offers a SPARQL endpoint and dereferenceable URIs. GraphDB is the tool the rubric names,
and the project is ready for it.

## Automatic load (recommended)

1. Install and start GraphDB Desktop. The Workbench opens on http://localhost:7200.
2. Run the pipeline once (`python -m himalkg all`), then:

   ```
   python -m himalkg graphdb
   ```

   This creates the repository `himalkg` from `graphdb/himalkg-repo-config.ttl` and uploads
   five named graphs: `ontology`, `data`, `links`, `inferred` and `void`. Re-running replaces them.
3. Run every competency question against GraphDB from code (rubric item 13 against
   item 11's endpoint):

   ```
   python -m himalkg query --endpoint http://localhost:7200/repositories/himalkg
   ```

   GraphDB evaluates the `SERVICE` clauses (Wikidata, DBpedia) itself. Results go to
   `output/reports/query_results_endpoint.md`.
4. The web app can use GraphDB as its back end instead of the in-memory graph:

   ```
   python -m himalkg serve --endpoint http://localhost:7200/repositories/himalkg
   ```

## Manual load (alternative)

*Setup > Repositories > Create new repository > GraphDB repository*: id `himalkg`,
ruleset **RDFS-Plus (Optimized)**, and tick **Disable owl:sameAs**. Without that tick,
GraphDB copies every peak's and country's triples onto its Wikidata/DBpedia IRIs and
counts double. Then *Import > User data > Upload RDF files*: `ontology/himalkg.ttl`,
`output/himalkg_data.ttl`, `output/himalkg_links.ttl`, `output/himalkg_inferred.ttl`.

## SPARQL in the Workbench (item 12)

*SPARQL* menu: paste any file from `queries/`. Every file carries its own prefixes, so it
runs unchanged. Suggested screenshots: CQ1 (deadliest peak/season), CQ4 (agencies),
CQ10 (federated: summits by continent), CQ12 (inferred fatal expeditions).

To show what reasoning added, compare:

```sparql
PREFIX hkg: <http://himalkg.org/ontology#>
SELECT (COUNT(?e) AS ?n)
FROM <http://himalkg.org/graph/data>
WHERE { ?e a hkg:FatalExpedition }          # 0 : never asserted
```

with the same query `FROM <http://himalkg.org/graph/inferred>` (88).

## Visual graph (item 8)

*Explore > Visual graph*, then search for e.g. `http://himalkg.org/resource/expedition/ANN115101`.
Expand `hasMembership`, then a membership's `diedOf` and `ofPerson`, then the person's
`citizenOf` and its `owl:sameAs` link to Wikidata. This one picture covers data, inference
and linking. Other good starting points: `peak/EVER` (routes, host countries, sameAs to
wd:Q513 and dbr:Mount_Everest), `person/kenton-edward-cool-1973`.
*Explore > Class hierarchy* shows the ontology with instance counts.

## Why the inferences are loaded rather than computed by GraphDB

GraphDB's strongest built-in profile is OWL 2 RL. RL can derive SuccessfulExpedition,
FatalExpedition, Winter/Commercial, SummitMembership and OxygenlessSummit (existential and
hasValue restrictions on the left-hand side). It cannot derive NonSummitMembership
(complement plus functionality), EightThousander (datatype facet) or TransborderPeak
(qualified min-cardinality), and it does not run SWRL. HermiT (OWL 2 DL) does all of
these, so its output is published as the `inferred` graph and the light RDFS-Plus ruleset
is kept for the store.
