# Protégé: visualisation, graph validation and reasoning (rubric items 5, 6, 9)

These steps need the Protégé desktop app (5.6+, free from protege.stanford.edu). Nothing
in the Python pipeline depends on them; they reproduce the same results by hand, which
the rubric asks for.

## Files to open

| File | Use |
|---|---|
| `ontology/himalkg.owl` (or `.ttl`) | T-Box only: the "ontology without individuals" deliverable |
| `ontology/himalkg_with_individuals.owl` | T-Box + 7 persons, 4 expeditions, 7 memberships, 4 peaks and their countries, routes, agencies: the "with individuals" deliverable |
| `ontology/himalkg_test_individuals.ttl` | the same individuals on their own; imports the T-Box (resolved locally through `catalog-v001.xml`) |
| `ontology/himalkg_swrl.owl` | T-Box + the SWRL rule, for the SWRLTab |
| `ontology/inconsistency_scenarios/*.ttl` | one broken fact each, for the consistency demo |

## 1. Ontology visualisation (item 5)

1. *File > Open* `ontology/himalkg.owl`.
2. *Window > Tabs > OntoGraf*. Drag `owl:Thing`, choose "expand all". Arrange with the
   tree or radial layout and screenshot the class hierarchy.
3. For the property view, open the same file in **WebVOWL** (service.tib.eu/webvowl,
   *Ontology > Upload*). It draws classes, object properties with their domain/range,
   and datatype properties; screenshot that for the report.
4. The app's `/ontology` page lists every class with its definition in Manchester-like
   syntax; `/explore` draws any individual's neighbourhood.

## 2. Reasoning on the test individuals (items 6 and 9)

1. Open `ontology/himalkg_with_individuals.owl`.
2. *Reasoner > HermiT*, then *Reasoner > Start reasoner*. It should finish in a few
   seconds with no inconsistency warning.
3. *Individuals by class* tab. Inferred types appear with a yellow background.
   Check them against the table in `output/reports/test_individuals_reasoning.md`,
   which the Python run produces from exactly the same file. Expected highlights:
   * `peak/EVER`: EightThousander, TransborderPeak (2 host countries, declared AllDifferent)
   * `peak/AMAD` (Ama Dablam, 6814 m): **not** EightThousander (control case)
   * `expedition/ANN115101`: SuccessfulExpedition, FatalExpedition
   * `expedition/MANA16401`: WinterExpedition, CommercialExpedition, and **not** Successful
   * `membership/MANA15101-1`: NonSummitMembership, proved through the complement because
     `summited` is functional and has the value false
   * `membership/MANA15101-2`, `ANN115101-6`: OxygenlessSummit
   * `membership/EVER19107-3`, `ANN115101-13`: StaffMembership (union of Hired, Support)
4. Click "?" next to an inferred type to see HermiT's explanation, e.g. why
   ANN115101 is a FatalExpedition: hasMembership ANN115101-6, diedOf Fall, Fall is a
   DeathCause, hence DeceasedMembership, hence FatalExpedition. Screenshot the explanation.
5. Optional: the *DL Query* tab, e.g. `Expedition and hasMembership some OxygenlessSummit`.

## 3. Consistency checking (item 9, bonus)

1. With `himalkg_with_individuals.owl` open, add the one or two facts of a scenario
   file by hand in the *Individuals* tab (each file states them in plain Turtle and
   explains them in its comment). Alternatively, open the scenario file too and use
   *Refactor > Merge ontologies* to merge it into the individuals ontology.
2. *Reasoner > Synchronize*. Protégé reports the ontology as inconsistent; *Explain*
   shows the justification. The four scenarios:
   * `01_disjoint_roles`: a membership typed both Hired and Leader (disjoint classes).
   * `02_functional_onPeak`: an expedition on two peaks. Functional onPeak merges EVER and MANA,
     then functional heightM gets two values, which is impossible (a two-step proof).
   * `03_summited_both`: `summited` true and false on one membership.
   * `04_season_outside_enum`: a fifth season, different from the four enumerated ones.
3. Undo the change afterwards (or reopen the file).

## 4. SWRL (bonus)

1. Open `ontology/himalkg_swrl.owl` plus the individuals (or add the rule to the
   individuals file via *Window > Tabs > SWRLTab*):
   `SummitMembership(?m) ^ ofPerson(?m, ?p) ^ membershipOf(?m, ?e) ^ onPeak(?e, ?k) -> hasSummited(?p, ?k)`
2. Run HermiT (it supports DL-safe SWRL rules). In the *Individuals* tab, each summiting
   person gets inferred `hasSummited` values: Kenton Cool and Dorje Gyalzen Sherpa: EVER;
   Samuli Mansikka and Pema Chhiring Sherpa: ANN1; Pavel Bem: MANA. The rule needs
   `membershipOf`, which the test file never asserts: HermiT gets it from
   `owl:inverseOf hasMembership`.

## Known Protégé caveat

`hkg:summitDate` deliberately has no `rdfs:range`: `xsd:date` is not in the OWL 2
datatype map and HermiT refuses ontologies that use it. The test individuals do not
carry summit dates; the published data graph does (as `xsd:date`), for SPARQL.
