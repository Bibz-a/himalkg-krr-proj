# HimalKG: what was built, how, and why

This file explains the implementation of the AI311 KRR project *Himalayan Expeditions
Knowledge Graph* (proposal by Maimoona Saboor and Labiba Ahmad). It covers each objective in
the project brief, the design decisions behind it, the results, and where the work departs
from the proposal and why. How to run everything is in [README.md](README.md).

All numbers below come from the reports that the pipeline generates in `output/reports/`.
Re-running `python -m himalkg all` regenerates them.

---

## 0. In one paragraph

The Himalayan Database CSVs (`exped.csv`, `members.csv`, `peaks.csv`) were narrowed to the
eight eight-thousanders inside Nepal for 2015–2024, as the proposal planned. A hand-written
OWL 2 DL ontology (26 classes, 15 object properties, 17 datatype properties) models them.
A Python converter (rdflib) turns them into **230,879 RDF triples** with meaningful URIs.
The graph is linked to **Wikidata and DBpedia** (751 link triples: 142 peaks, all 113
countries, 154 climbers, 14 himals). **HermiT** classifies the whole graph, together with a
**SWRL** rule, and adds 48,872 inferred triples. The graph was then checked in three ways:
against the source CSVs, with 13 integrity queries, and with 13 competency-question queries,
three of them federated with Wikidata or DBpedia. A Flask application serves it as linked
data (content negotiation on every URI), as a read-only **SPARQL endpoint**, and as an
end-user "risk explorer". Everything is covered by 29 pytest tests.

---

## 1. Dataset (objective 1)

* **Source:** Himalayan Database, Kaggle CSV export (`../data/`). It is non-RDF, as the brief
  requires. `refer.csv` (literature references) is not used because no competency question
  needs it.
* **Subset:** peaks EVER, LHOT, MAKA, CHOY, KANG, DHA1, MANA, ANN1 and years 2015–2024
  (`himalkg/config.py`). All **480 peaks** are kept: expeditions point to them and they give
  the peak classes something to classify.
* **Cleaning** (`himalkg/cleaning.py`, each rule unit-tested):
  * Person names: parenthetical and slash aliases are moved to `skos:altLabel`.
  * Citizenship: a cell can hold several countries; typos fixed (`Lativa`→Latvia,
    `Malaysi`→Malaysia).
  * Peak host codes are mapped to the list of host countries.
  * Death types are mapped to the 11 members of the `DeathCause` enumeration.
  * Each membership gets exactly one role class from a priority rule (hired > leader >
    support > climber). It reads the flags first and the 102 distinct free-text status values
    second; the full mapping is in `output/reports/role_mapping.csv`.
* **Missing or unclear values are omitted, not invented.** This is the open-world way to
  represent "unknown":
  * Oxygen use unknown (1,346 rows) or contradictory (2): no `usedOxygen` triple.
  * Highpoint 0 (81): no `highpointM`.
  * Blank agency (33): no `organisedBy`.
  * Every such case is counted in `output/reports/data_quality.md`.

### A data bug found during the work: expedition-ID collision

The first full HermiT run reported the graph as **inconsistent**. The cause was in the data,
not the ontology:

* The database reuses expedition IDs across centuries: `EVER21101` is both a 1921 and a 2021
  expedition (also EVER22101, EVER24101, KANG10101).
* `members.csv` has to be joined on **(expid, year)**, not on expid alone.
* The naive join attached 48 members of 1920s expeditions to modern ones. That gave some
  memberships two expeditions, which violates the functional property `membershipOf`.

After the fix there are **16,155 memberships, 118 deaths and 88 fatal expeditions** (the
naive join gave 16,203 / 131 / 91). The fatal count now matches the 88 in the proposal.
This is a clear case of the reasoner catching a data error that ordinary checks had missed.

---

## 2. Competency questions (objective 2)

They live in `queries/*.rq`. Each file starts with a comment that states the question and the
part of the ontology it depends on.

| # | Question | Depends on |
|---|---|---|
| CQ1 | Which peak and season is deadliest (deaths per membership)? | asserted data |
| CQ2 | What are the causes and heights of deaths per peak? | `DeathCause` enumeration |
| CQ3 | Who summited without bottled oxygen? | inferred `OxygenlessSummit` |
| CQ4 | Which agencies run the most expeditions, and how successful and fatal are they? | inferred `SuccessfulExpedition`, `FatalExpedition` |
| CQ5 | Who summited ≥ 2 different eight-thousanders? | SWRL `hasSummited` + inferred `EightThousander` |
| CQ6 | How many summits did hired staff make per peak and year? | role classes |
| CQ7 | Why do unsuccessful expeditions turn back? | inferred `SuccessfulExpedition` + closed-world `FILTER NOT EXISTS` |
| CQ8 | Which winter expeditions succeeded? | inferred `WinterExpedition` |
| CQ9 | Which transborder peaks were climbed from China, and how successfully? | inferred `TransborderPeak` (cardinality) |
| CQ10 | Summits by continent of citizenship | **federated**, Wikidata P30 |
| CQ11 | Do our peak heights match Wikidata? | **federated**, Wikidata P2044 (best rank) |
| CQ12 | Which expeditions are inferred to be fatal? | reasoning only (never asserted) |
| CQ13 | Does DBpedia agree with our first-ascent years? | **federated**, DBpedia |

---

## 3. Ontology (objectives 3–4)

The source is `ontology/himalkg.ttl`, written by hand in Turtle so it can be read and diffed.
`python -m himalkg build-owl` generates the RDF/XML copies for Protégé, and checks that each
copy is isomorphic to the Turtle source after a round trip.

### Files required by the brief

| Brief | File |
|---|---|
| Ontology without individuals | `ontology/himalkg.ttl` / `himalkg.owl` |
| ≥ 10 hand-annotated individuals, separate file | `ontology/himalkg_test_individuals.ttl` / `.owl`: 4 peaks, 7 countries, 3 himals, 3 routes, agencies, 7 persons, 4 expeditions, 7 memberships, all copied from **real records** (e.g. EVER19107, ANN115101) |
| Ontology with individuals | `ontology/himalkg_with_individuals.ttl` / `.owl` |
| Ontology + SWRL rule | `ontology/himalkg_swrl.owl` |

The individuals file asserts **only facts** (peak, season, summited, oxygen, death cause,
...), never a defined class. The point is to let the reasoner derive those classes.

### Requirement checklist

`tests/test_ontology.py` checks every row of this table automatically.

| Requirement | How it is met |
|---|---|
| ≥ 20 classes | 26 named classes; top-level classes pairwise disjoint |
| Enumeration | `Season ≡ {Spring, Summer, Autumn, Winter}`; `DeathCause ≡ {11 causes}`; plus `owl:AllDifferent`, because OWL has no unique-name assumption |
| Cardinality | `Expedition ⊑ =1 onPeak.Peak, =1 inSeason.Season`; `Membership ⊑ =1 ofPerson, =1 membershipOf`; `TransborderPeak ≡ Peak ⊓ ≥2 hasHostCountry.Country` |
| Range restriction (value / datatype) | `EightThousander ≡ Peak ⊓ heightM some xsd:integer[≥ 8000]`; `WinterExpedition ≡ inSeason value Winter`; `DeceasedMembership ≡ ∃diedOf.DeathCause` |
| Union | `StaffMembership ≡ HiredMembership ⊔ SupportMembership` |
| Intersection | `SuccessfulExpedition ≡ Expedition ⊓ ∃hasMembership.SummitMembership`; `OxygenlessSummit ≡ SummitMembership ⊓ usedOxygen value false` |
| Complement | `NonSummitMembership ≡ Membership ⊓ ¬SummitMembership` |
| ≥ 7 object properties | 15 |
| Functional | `onPeak`, `inSeason`, `routeOn`, `inHimal`, `climbedFrom`, `terminatedBy`, `membershipOf`, `ofPerson`, `diedOf` |
| Inverse functional | `hasMembership` (owl:inverseOf the functional `membershipOf`) |
| ≥ 3 with range | every object property has domain and range |
| ≥ 7 datatype properties | 17 (`year`, `heightM`, `summited`, `usedOxygen`, `deathHeightM`, `birthYear`, ...) |
| Consistency | HermiT: test individuals consistent; full graph consistent (all 214 chunks) |
| Reuse | Classes are aligned with schema.org (`Event`, `Organization`, `Country`), FOAF (`Person`, `name`) and DBpedia (`dbo:Mountain`) |

### Modelling decisions worth explaining

* **Membership as a reified relationship.** A person's participation carries its own data
  (role, summited, oxygen, death). So `Membership` is a class between `Person` and
  `Expedition`, as in the proposal's conceptual model, rather than a direct property.
  `membershipOf` (functional) and its inverse `hasMembership` (inverse functional) were added
  so that the reasoner can walk in both directions.
* **`climbedFrom` was added** (the side a transborder peak is climbed from). CQ9 needs it.
* **`summitDate` has no `rdfs:range xsd:date`.** `xsd:date` is not in the OWL 2 datatype
  map, so HermiT rejects it. The literals stay typed `xsd:date` in the data for SPARQL, and
  the property is simply left out of the reasoner's input.
* **Open world, honestly applied.** `OxygenlessSummit` needs `usedOxygen false` to be
  *stated*. A summit with unknown oxygen use is not classified either way, so the 485 is a
  lower bound. In the same way OWL can never conclude "unsuccessful". CQ7 makes that step
  explicitly in SPARQL with `FILTER NOT EXISTS`, and its comment says so.
* **Himals are linked with SKOS, not `owl:sameAs`.** A Himalayan Database "himal" is a
  sub-range that rarely matches one Wikidata item exactly. `skos:closeMatch` and
  `skos:broadMatch` say what is actually known.

---

## 4. Conversion to RDF (objective 5)

`himalkg/convert.py` writes `output/himalkg_data.ttl`.

* **Meaningful, stable URIs:** `http://himalkg.org/resource/{type}/{id}`, for example
  `peak/EVER`, `expedition/EVER19107`, `membership/EVER19107-3`,
  `person/kenton-edward-cool-1973`, `country/nepal`. They come from the database keys, so
  re-running the converter produces the same URIs.
* **Person identity:** the database has no person ID, so a person is name + birth year.
  The same climber on several expeditions becomes one node (7,262 persons, 16,155
  memberships). If the birth year is blank, the person is *not* merged (271 rows): a wrong
  merge would create false facts, while a missed merge only loses a link.
* Both directions of the inverse pair are asserted, so plain SPARQL works without a reasoner.

---

## 5. Publishing: SPARQL endpoint and linked data (objective 6)

`python -m himalkg serve` (`himalkg/server.py`) provides:

* **`/sparql`**, a SPARQL 1.1 endpoint over GET and POST. Results come as JSON, XML, CSV or
  TSV; CONSTRUCT and DESCRIBE return Turtle or JSON-LD. Updates are refused with 403.
  A query form is included.
* **Dereferenceable URIs**: `/resource/peak/EVER` returns an HTML page in a browser and
  Turtle, JSON-LD or N-Triples when asked with an `Accept` header (or `?format=`). This is
  the 4-star "use URIs that resolve" step.
* `/ontology` (the T-Box shown in Manchester-like syntax) and `/void` (a VoID dataset
  description with linksets to Wikidata and DBpedia).

**GraphDB:** `python -m himalkg graphdb` creates a repository from
`graphdb/himalkg-repo-config.ttl` (RDFS-Plus ruleset). It loads ontology, data, links,
inferences and VoID into five separate named graphs, so a query can tell asserted from
inferred facts. Every query and every app page also runs against GraphDB:
`query --endpoint URL` and `serve --endpoint URL`. See `docs/graphdb_guide.md`.

---

## 6. Linking: Wikidata and DBpedia, 5-star data (objective 7)

`himalkg/link.py`. Links are only made when they can be justified. Each mapping table in
`mappings/` records *how* each link was made, so it can be reviewed.

| Entity | Method | Linked |
|---|---|---|
| Peaks | Wikidata query (mountains in NP, IN, CN); match on name **and** elevation ±100 m; rejected when the runner-up is within 50 m; 8 eight-thousanders verified by hand | 142 / 480 (auto agreed with the manual QID 7 of 8 times) |
| Countries | Wikidata country query, with manual overrides for historical or ambiguous names (Russia, Poland, UK, USA, Macedonia, ...) | 113 / 113 |
| Persons | Wikidata mountaineers (Q9149093); first and last name tokens + birth year must match, and the match must be unique | 154 / 7,262 |
| Himals | hand-checked, `skos:closeMatch` / `broadMatch` | 14 / 20 |
| DBpedia | taken from the English Wikipedia sitelink of each linked Wikidata item | follows the above |

The person linker deliberately trades recall for precision. It misses some famous climbers
whose database name differs from their Wikidata label: "Nirmal Purja Pun Magar" vs
"Nirmal Purja" fails the last-name check. A false `owl:sameAs` would merge two people's
facts, which is worse than a missing link. Heights of linked peaks agree with Wikidata with a
median difference of 0 m.

`python -m himalkg link` rebuilds the links offline from the reviewed CSVs.
`link --refresh` re-queries Wikidata, with a descriptive User-Agent, retries and rate-limit
handling.

---

## 7. Validation with SPARQL and reasoning (objective 8)

### 7.1 Reasoning (`python -m himalkg reason`)

1. **Test individuals:** for every individual, HermiT infers exactly the expected defined
   classes. The table is in `output/reports/reasoning_report.md`. Examples:
   * EVER19107 becomes `SuccessfulExpedition` + `CommercialExpedition`.
   * ANN115101 becomes `FatalExpedition` + `SuccessfulExpedition`.
   * Everest becomes `EightThousander` + `TransborderPeak`.
2. **Inconsistency scenarios:** four deliberately broken files in
   `ontology/inconsistency_scenarios/`. HermiT reports all four as inconsistent:
   * a membership in two disjoint role classes;
   * an expedition on two different peaks (functional property + `AllDifferent`);
   * `summited` both true and false;
   * a season outside the closed enumeration.
3. **Full graph:** a single HermiT run over 280k triples had not finished after 30 minutes.
   The graph is therefore **partitioned** into a catalogue chunk (ontology, peaks, countries,
   himals) and 213 chunks of up to 8 expeditions, each with all of its memberships and
   persons. The chunks run on 4 processes; wall time is 745 s.
   * **Why this is sound and complete for this ontology:** every defined class depends only
     on an individual's own property values and its direct neighbours, and each chunk
     contains those neighbours.
   * OWL is monotonic, so nothing inferred inside a chunk can be withdrawn by the rest of
     the graph. Every chunk was consistent.
   * Results: SuccessfulExpedition 976, FatalExpedition 88, WinterExpedition 20,
     CommercialExpedition 992, EightThousander 16, TransborderPeak 168,
     SummitMembership 9,903, NonSummitMembership 6,252, OxygenlessSummit 485,
     DeceasedMembership 118, StaffMembership 6,671.
4. **SWRL** (bonus):
   `SummitMembership(?m) ∧ ofPerson(?m,?p) ∧ membershipOf(?m,?e) ∧ onPeak(?e,?k) → hasSummited(?p,?k)`.
   * HermiT runs it natively in every chunk and derives 7,028 `hasSummited` facts for 4,659
     persons.
   * The same rule, evaluated independently in Python, gives exactly the same set.
   * OWL alone cannot express it: it creates a role between two individuals connected
     through a three-step path.

### 7.2 SPARQL validation (`python -m himalkg validate`)

* **Graph vs CSV:** 14 class counts are recomputed from the raw CSVs with pandas,
  independently of the converter. All 14 match: 1,443 expeditions, 16,155 memberships,
  9,903 summits, 118 deaths, 485 oxygenless summits, 976 successful, 88 fatal, 16
  eight-thousanders, ...
* **Integrity:** 12 closed-world checks that OWL cannot enforce under the open-world
  assumption. Examples: "every membership has exactly one role class", "hasMembership and
  membershipOf are exact inverses", "every death has a cause from the enumeration". Each one
  has **0 violations**.
* **Findings** (genuine data observations, reported rather than "fixed"):
  * EVER19185 and EVER23150 have no member records.
  * EVER19185 and EVER21110 are recorded as terminated by "success" but no member summited.
* **What reasoning adds:** every defined class has **0 asserted and > 0 inferred** members.
  CQ3, CQ4, CQ5, CQ8, CQ9 and CQ12 would return nothing without the reasoner.

### 7.3 Federated queries

CQ10, CQ11 and CQ13 use `SERVICE <https://query.wikidata.org/sparql>` and
`SERVICE <https://dbpedia.org/sparql>`, so they run unchanged on GraphDB. rdflib's own
`SERVICE` implementation sends the remote pattern *unbound*: Wikidata then times out (502)
and rate-limits the default user agent (429).

`himalkg/query.py` therefore implements a **bound join**:

1. Evaluate the local part of the query.
2. Send one POST per `SERVICE` with the local join values as `VALUES`.
3. Splice the answers back into the query as inline data.

It returns the same answers with one small remote request per service.

Selected results (all in `output/reports/query_results.md`):

* CQ1: Makalu has the highest death rate per membership (1.27 %).
* CQ3: Nirmal Purja Pun Magar made the most oxygenless summits in the subset (11).
* CQ4: Seven Summit Treks ran the most expeditions (219), 65 % of them successful.
* CQ5: 1,373 people summited two or more eight-thousanders.
* CQ8: one successful winter expedition (Manaslu, MANA22401).
* CQ10: summits by continent of citizenship: Asia 7,551, Europe 1,674, North America 745.
  Russia and Turkey count under "Eurasia" (241), because Wikidata lists them on two
  continents.
* CQ11: all eight heights agree with Wikidata within 1 m.
  * The query uses only best-rank statements. Wikidata also keeps historic survey values,
    which at first showed up as false disagreements.
* CQ13: DBpedia disagrees on one peak: Annapurna I Middle has first ascent 1980 in the
  database and 1987 in DBpedia.

---

## 8. Visualization (objective 9)

* **Web app** (`serve`):
  * dashboard of risk by peak and season, death causes and summits per year;
  * agency comparison with season and size filters;
  * climber search;
  * a page per resource with its `sameAs` links;
  * a **graph explorer** (vis-network): double-click a node to expand it; hover a node to
    label its edges.
  * Charts follow one validated single-hue palette. Each has a hover tooltip and a "show as
    table" toggle, so no value depends on colour alone.
* **Protégé** (OntoGraf / OWLViz) and **GraphDB Visual Graph**: step-by-step instructions in
  `docs/protege_guide.md` and `docs/graphdb_guide.md`.

---

## 9. End-user application (bonus)

The "Himalayan expeditions risk explorer" (section 8) answers the question that motivates
the proposal: how risky is each peak and season, and which outfitters do well. Every number
on it is a live SPARQL query, and the success and fatality figures come from classes that
the reasoner inferred. The app runs against the local rdflib graph or, with `--endpoint`,
against GraphDB.

Performance note: rdflib re-evaluates sub-selects once per outer solution, so one aggregate
query with several OPTIONAL counts took minutes. The agencies page instead runs four flat
`GROUP BY` queries and joins them in Python (about 1.5 s). A real triple store does not need
this.

---

## 10. Tests

`python -m pytest tests` gives **29 passed**:

* the cleaning rules;
* the query planner for federation;
* the generated links;
* every ontology requirement in section 3;
* HermiT on the test individuals and on the inconsistency scenarios.

---

## 11. Rubric mapping

| Rubric item | Where |
|---|---|
| Ontology in Protégé, visualization and reasoning | `ontology/*.owl`, `himalkg_swrl.owl`; `docs/protege_guide.md` |
| Graph generation in Python | `himalkg/convert.py`, `link.py` |
| Reasoning in Python | `himalkg/reason.py` (owlready2 + HermiT + SWRL) |
| Publishing with GraphDB, SPARQL there | `himalkg/graphdb.py`, `docs/graphdb_guide.md`, `query --endpoint` |
| SPARQL via code | `himalkg/query.py` (rdflib locally, SPARQLWrapper for endpoints) |
| Federated queries | CQ10, CQ11, CQ13 |
| Linking (5 stars) | `output/himalkg_links.ttl`, `output/void.ttl`, `mappings/` |
| Application demo | `python -m himalkg serve` |
| Bonus: reasoning scenarios, SWRL | `ontology/inconsistency_scenarios/`, SWRL rule (section 7.1) |

---

## 12. Limitations, and what was not verified

* **GraphDB and Protégé are not installed on the development machine.**
  * The GraphDB loader (`himalkg/graphdb.py`) uses GraphDB's documented REST API, and its
    repository config parses as valid Turtle.
  * The loader was **not run against a live GraphDB**, and the Protégé steps were not
    clicked through.
  * Both guides describe the expected results (for example 88 fatal expeditions in the
    inferred graph and 0 in the data graph), so the steps can be checked when they are run.
* Partitioned reasoning relies on the property described in section 7.1. A future axiom that
  looks further than direct neighbours (for example a transitive property or a long property
  chain) would need larger chunks or a different strategy.
* Person linking has low recall (154 of 7,262) by design. Peak linking covers 142 of 480
  peaks: many minor peaks have no Wikidata item with an elevation.
* The open-world classes are lower bounds where source data is missing (oxygen use for 1,346
  memberships).

---

## 13. Reflection

* **The reasoner was most useful as a debugging tool.** The expedition-ID collision went
  unnoticed through conversion and counting. The reasoner found it, because a functional
  property turned the bad join into a contradiction.
* **Open-world semantics shaped the design.** Omitting unknown values instead of writing
  defaults kept the reasoner's conclusions trustworthy. Closed-world questions (failure,
  "exactly one") moved explicitly into SPARQL validation, and the boundary is documented.
* **Linking took care.** Name matching alone produced wrong links: Wikidata returned a choir
  director when a class ID I had assumed meant "mountaineer" was checked, and historical
  states for "Poland" and "Russia". Every QID used is now looked up, not assumed. Adding
  elevation, birth-year and uniqueness checks, and keeping a reviewable mapping table, made
  the links defensible.
* **Scale needed engineering.** Monolithic DL reasoning and naive federated evaluation both
  failed at 280k triples. Partitioned reasoning, with a correctness argument, and bound-join
  federation made both practical without changing the ontology or the queries.
