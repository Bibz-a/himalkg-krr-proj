# Validation report

## 1. Graph versus source CSVs

Expected counts are recomputed from the CSVs with pandas (independently of the converter).
Graph counts come from SPARQL over data + inferences.

| Class | Expected (CSV) | Graph | OK |
|---|---:|---:|---|
| Expedition | 1,443 | 1,443 | yes |
| Membership | 16,155 | 16,155 | yes |
| SummitMembership | 9,903 | 9,903 | yes |
| NonSummitMembership | 6,252 | 6,252 | yes |
| DeceasedMembership | 118 | 118 | yes |
| OxygenlessSummit | 485 | 485 | yes |
| HiredMembership | 6,554 | 6,554 | yes |
| SuccessfulExpedition | 976 | 976 | yes |
| FatalExpedition | 88 | 88 | yes |
| WinterExpedition | 20 | 20 | yes |
| CommercialExpedition | 992 | 992 | yes |
| Peak | 480 | 480 | yes |
| EightThousander | 16 | 16 | yes |
| TransborderPeak | 168 | 168 | yes |

## 2. Integrity checks (closed-world, SPARQL)

| Check | Violations | OK |
|---|---:|---|
| every expedition has exactly one peak | 0 | yes |
| every expedition has exactly one season | 0 | yes |
| every membership has exactly one person | 0 | yes |
| every membership belongs to exactly one expedition | 0 | yes |
| every membership has exactly one role class | 0 | yes |
| every membership states whether the person summited | 0 | yes |
| no membership is both summit and non-summit | 0 | yes |
| hasMembership and membershipOf are exact inverses | 0 | yes |
| every person has a name | 0 | yes |
| every death has a death cause from the enumeration | 0 | yes |
| every peak has at least one host country | 0 | yes |
| all subset peaks are linked to Wikidata | 0 | yes |
| all countries are linked to Wikidata | 0 | yes |

## 3. Data findings (reported, not errors)

* expeditions with no member records in members.csv: 2 (EVER19185, EVER23150)
* expeditions whose termination reason says success but which have no summit membership: 2 (EVER19185, EVER21110)

These are gaps in the source, not conversion errors. Under the open-world assumption the
reasoner rightly does not classify such an expedition as successful: nothing in the graph supports it.

## 4. What reasoning adds

Members of defined classes in the asserted data alone vs after HermiT:

| Defined class | Asserted only | With inferences |
|---|---:|---:|
| SuccessfulExpedition | 0 | 976 |
| FatalExpedition | 0 | 88 |
| WinterExpedition | 0 | 20 |
| CommercialExpedition | 0 | 992 |
| EightThousander | 0 | 16 |
| TransborderPeak | 0 | 168 |
| SummitMembership | 0 | 9,903 |
| NonSummitMembership | 0 | 6,252 |
| OxygenlessSummit | 0 | 485 |
| DeceasedMembership | 0 | 118 |
| StaffMembership | 0 | 6,671 |

**Overall: ALL CHECKS PASSED**
