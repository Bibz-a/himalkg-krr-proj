# Reasoning over the hand-annotated test individuals

Reasoner: HermiT (owlready2). Input: `ontology/himalkg_with_individuals.owl`.
Consistent: **True**; reasoning time 2.9 s.

| Individual | Expected (defined classes) | Inferred (defined classes) | OK |
|---|---|---|---|
| peak/EVER | EightThousander, TransborderPeak | EightThousander, TransborderPeak | yes |
| peak/MANA | EightThousander | EightThousander | yes |
| peak/ANN1 | EightThousander | EightThousander | yes |
| peak/AMAD | (none) | (none) | yes |
| expedition/EVER19107 | CommercialExpedition, SuccessfulExpedition | CommercialExpedition, SuccessfulExpedition | yes |
| expedition/ANN115101 | FatalExpedition, SuccessfulExpedition | FatalExpedition, SuccessfulExpedition | yes |
| expedition/MANA15101 | CommercialExpedition, SuccessfulExpedition | CommercialExpedition, SuccessfulExpedition | yes |
| expedition/MANA16401 | CommercialExpedition, WinterExpedition | CommercialExpedition, WinterExpedition | yes |
| membership/EVER19107-1 | SummitMembership | SummitMembership | yes |
| membership/EVER19107-3 | StaffMembership, SummitMembership | StaffMembership, SummitMembership | yes |
| membership/ANN115101-6 | DeceasedMembership, OxygenlessSummit, SummitMembership | DeceasedMembership, OxygenlessSummit, SummitMembership | yes |
| membership/ANN115101-13 | DeceasedMembership, StaffMembership, SummitMembership | DeceasedMembership, StaffMembership, SummitMembership | yes |
| membership/MANA15101-1 | NonSummitMembership | NonSummitMembership | yes |
| membership/MANA15101-2 | OxygenlessSummit, SummitMembership | OxygenlessSummit, SummitMembership | yes |
| membership/MANA16401-1 | NonSummitMembership | NonSummitMembership | yes |

## SWRL rule

`SummitMembership(?m), ofPerson(?m, ?p), membershipOf(?m, ?e), onPeak(?e, ?k) -> hasSummited(?p, ?k)`

| Person | hasSummited |
|---|---|
| dorje-gyalzen-sherpa-1982 | EVER |
| kenton-edward-cool-1973 | EVER |
| pavel-bem-1963 | MANA |
| pema-chhiring-sherpa-1980 | ANN1 |
| samuli-mansikka-1978 | ANN1 |

Matches expectation: **yes**

# Consistency checking: deliberately broken scenarios

Each scenario adds one or two triples to the consistent test individuals.

| Scenario | What it violates | HermiT verdict | OK |
|---|---|---|---|
| 01_disjoint_roles.ttl | Scenario 1 - disjoint role classes. | inconsistent | yes |
| 02_functional_onPeak.ttl | Scenario 2 - a functional property chained with another functional property. | inconsistent | yes |
| 03_summited_both.ttl | Scenario 3 - functional datatype property / complement. | inconsistent | yes |
| 04_season_outside_enum.ttl | Scenario 4 - closed enumeration. | inconsistent | yes |

# Reasoning over the full knowledge graph

Chunks: 214 (1 catalogue + 213 batches of at most 8 expeditions); 4 parallel HermiT processes; wall time 745 s (sum of per-chunk reasoning time 2890 s; largest chunk 58 s).
All chunks consistent: **yes**.

Inferred triples written to `output/himalkg_inferred.ttl`: 48,872 (of which hasSummited: 7,028).

| Defined class | Individuals |
|---|---:|
| SuccessfulExpedition | 976 |
| FatalExpedition | 88 |
| WinterExpedition | 20 |
| CommercialExpedition | 992 |
| EightThousander | 16 |
| TransborderPeak | 168 |
| SummitMembership | 9,903 |
| NonSummitMembership | 6,252 |
| OxygenlessSummit | 485 |
| DeceasedMembership | 118 |
| StaffMembership | 6,671 |

Distinct persons with >= 1 inferred hasSummited: 4,659

## SWRL cross-check

HermiT executed the rule in every chunk and derived 7,028 hasSummited facts. An independent evaluation of the same rule (a conjunctive query over HermiT's classification, see `apply_swrl_rule`) derived 7,028: **identical**.
