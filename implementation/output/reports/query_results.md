# Competency-question results

Back end: local rdflib graph (ontology + data + links + inferences)

## CQ1  Which peak and season is deadliest?

Query: `queries/cq01_deadliest_peak_season.rq`; 21 rows; 4.0 s.

| peak | season | memberships | deaths | deathRatePct |
|---|---|---|---|---|
| Makalu | Spring | 676 | 9 | 1.3 |
| Dhaulagiri I | Spring | 413 | 5 | 1.2 |
| Kangchenjunga | Spring | 418 | 5 | 1.2 |
| Cho Oyu | Spring | 206 | 2 | 1 |
| Everest | Spring | 8241 | 75 | 0.9 |
| Annapurna I | Spring | 451 | 4 | 0.9 |
| Dhaulagiri I | Autumn | 247 | 2 | 0.8 |
| Lhotse | Spring | 1442 | 6 | 0.4 |
| Manaslu | Autumn | 3091 | 10 | 0.3 |
| Everest | Autumn | 56 | 0 | 0 |

_21 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ2  What are the causes and heights of deaths on each peak?

Query: `queries/cq02_death_causes_heights.rq`; 34 rows; 0.9 s.

| peak | cause | deaths | minHeightM | avgHeightM | maxHeightM |
|---|---|---|---|---|---|
| Annapurna I | Fall | 2 | 7400 | 7400 | 7400 |
| Annapurna I | Acute mountain sickness | 2 | 6700 | 7125 | 7550 |
| Cho Oyu | Exhaustion | 1 | 6400 | 6400 | 6400 |
| Cho Oyu | Crevasse | 1 | 7200 | 7200 | 7200 |
| Dhaulagiri I | Fall | 2 | 6680 | 6828 | 6976 |
| Dhaulagiri I | Disappearance (unexplained) | 1 |  | 0 |  |
| Dhaulagiri I | Acute mountain sickness | 1 | 6600 | 6600 | 6600 |
| Dhaulagiri I | Exhaustion | 1 | 7400 | 7400 | 7400 |
| Dhaulagiri I | Avalanche | 1 | 6600 | 6600 | 6600 |
| Dhaulagiri I | Exposure / frostbite | 1 | 7900 | 7900 | 7900 |

_34 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ3  Who summited without bottled oxygen?

Query: `queries/cq03_oxygenless_summits.rq`; 367 rows; 0.5 s.

| person | citizenship | oxygenlessSummits | ascents |
|---|---|---|---|
| Nirmal Purja Pun Magar | Nepal/UK | 11 | Annapurna I 2023, Cho Oyu 2023, Dhaulagiri I 2021, Dhaulagiri I 2023, Everest 2022, Kangchenjunga 2022, Lhotse 2022, Lhotse 2024, Makalu 2023, Manaslu 2021, Manaslu 2023 |
| Mingma Gyalje Sherpa | Nepal | 9 | Annapurna I 2015, Annapurna I 2021, Cho Oyu 2023, Dhaulagiri I 2017, Everest 2022, Makalu 2017, Makalu 2022, Manaslu 2016, Manaslu 2023 |
| Sirbaz Khan | Pakistan | 7 | Cho Oyu 2023, Dhaulagiri I 2021, Everest 2024, Lhotse 2019, Makalu 2022, Manaslu 2019, Manaslu 2023 |
| Victor Hugo Rimac Trejo | Peru | 6 | Cho Oyu 2016, Everest 2017, Lhotse 2022, Makalu 2022, Manaslu 2015, Manaslu 2023 |
| Graciela Flor Cuenca Blas | Peru | 5 | Annapurna I 2024, Cho Oyu 2016, Dhaulagiri I 2021, Kangchenjunga 2023, Manaslu 2017 |
| Jing He | China | 5 | Annapurna I 2019, Dhaulagiri I 2021, Everest 2022, Makalu 2018, Manaslu 2017 |
| Juan Pablo Mohr Prieto | Chile | 5 | Annapurna I 2017, Dhaulagiri I 2019, Everest 2019, Lhotse 2019, Manaslu 2018 |
| Bartosz Kacper Ziemski | Poland | 4 | Annapurna I 2023, Dhaulagiri I 2023, Kangchenjunga 2024, Makalu 2024 |
| Boyan Petrov Petrov | Bulgaria | 4 | Annapurna I 2016, Dhaulagiri I 2017, Makalu 2016, Manaslu 2015 |
| Jangbu Sherpa | Nepal | 4 | Cho Oyu 2016, Manaslu 2015, Manaslu 2017, Manaslu 2019 |

_367 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ4  Agencies by number of expeditions and success rate (agencies with >= 10 expeditions).

Query: `queries/cq04_agency_success.rq`; 36 rows; 0.6 s.

| agency | expeditions | successful | successPct | fatal |
|---|---|---|---|---|
| Seven Summit Treks | 219 | 142 | 65 | 22 |
| Himalayan Guides | 110 | 80 | 73 | 8 |
| Satori Adventures | 42 | 29 | 69 | 2 |
| Shangri-La Nepal Treks | 42 | 31 | 74 | 2 |
| Prestige Adventure | 35 | 24 | 69 | 1 |
| Pioneer Adventure | 34 | 28 | 82 | 3 |
| Expedition Himalaya | 31 | 13 | 42 | 1 |
| Everest Parivar | 31 | 22 | 71 | 3 |
| Asian Trekking | 30 | 24 | 80 | 1 |
| Snowy Horizon Treks | 28 | 18 | 64 | 1 |

_36 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ5  Who summited two or more different eight-thousanders (2015-2024)?

Query: `queries/cq05_multi_eightthousanders.rq`; 1373 rows; 2.3 s.

| person | eightThousanders | peaks |
|---|---|---|
| Adrian Laza | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Alasdair Scot McKenzie | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Alina Pekova | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Anna Gutu | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Atanas Georgiev Skatov | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Dawa Gyalje Sherpa | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Dawa Nurbu Sherpa | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Dorota Lidia Rasinska-Samocko | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Gina Marie Rzucidlo | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |
| Jing He | 8 | Dhaulagiri I, Kangchenjunga, Annapurna I, Makalu, Cho Oyu, Lhotse, Manaslu, Everest |

_1373 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ6  How many summits did hired staff make on each peak in each year?

Query: `queries/cq06_hired_summits_peak_year.rq`; 57 rows; 1.0 s.

| peak | year | hiredSummits |
|---|---|---|
| Annapurna I | 2015 | 6 |
| Annapurna I | 2016 | 16 |
| Annapurna I | 2018 | 4 |
| Annapurna I | 2019 | 17 |
| Annapurna I | 2021 | 31 |
| Annapurna I | 2022 | 15 |
| Annapurna I | 2023 | 46 |
| Annapurna I | 2024 | 19 |
| Cho Oyu | 2016 | 74 |
| Cho Oyu | 2017 | 10 |

_57 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ7  Why do failed expeditions turn back?

Query: `queries/cq07_failure_reasons.rq`; 14 rows; 0.3 s.

| reason | expeditions |
|---|---|
| Other | 144 |
| Bad weather (storms, high winds) | 86 |
| Bad conditions (deep snow, avalanching, falling ice, or rock) | 66 |
| Illness, AMS, exhaustion, or frostbite | 48 |
| Success (subpeak, foresummit) | 37 |
| Lack (or loss) of supplies, support or equipment | 25 |
| Accident (death or serious injury) | 22 |
| Unknown | 16 |
| Route technically too difficult, lack of experience, strength, or motivation | 8 |
| Did not attempt climb | 7 |

_14 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ8  Which winter expeditions succeeded?

Query: `queries/cq08_winter_successes.rq`; 1 rows; 0.2 s.

| expedition | peak | year | agency | summiters |
|---|---|---|---|---|
| MANA22401 | Manaslu | 2022 | Seven Summit Treks | 7 |

## CQ9  Which transborder peaks were climbed from China, and how successfully?

Query: `queries/cq09_transborder_from_china.rq`; 2 rows; 0.9 s.

| peak | expeditionsFromChina | successful |
|---|---|---|
| Everest | 142 | 103 |
| Cho Oyu | 96 | 66 |

## CQ10 (federated) How many summits were made by citizens of each continent?

Query: `queries/cq10_federated_summits_by_continent.rq`; 7 rows; 9.3 s.

| continent | summits |
|---|---|
| Asia | 7551 |
| Europe | 1674 |
| North America | 745 |
| Eurasia | 241 |
| South America | 160 |
| Oceania | 138 |
| Africa | 35 |

## CQ11 (federated) Do our peak heights match Wikidata?

Query: `queries/cq11_federated_peak_heights.rq`; 15 rows; 1.9 s.

| peak | heightM | wikidataHeightM | differenceM |
|---|---|---|---|
| Everest | 8849 | 8848.86 | 0.14 |
| Kangchenjunga | 8586 | 8586 | 0 |
| Lhotse | 8516 | 8516 | 0 |
| Yalung Kang | 8505 | 8505 | 0 |
| Makalu | 8485 | 8485 | 0 |
| Kangchenjunga South | 8476 | 8476 | 0 |
| Kangchenjunga Central | 8473 | 8473 | 0 |
| Lhotse Middle | 8410 | 8410 | 0 |
| Lhotse Shar | 8382 | 8383 | -1 |
| Cho Oyu | 8188 | 8188 | 0 |

_15 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ12 (reasoning) Which expeditions are inferred to be fatal?

Query: `queries/cq12_reasoning_fatal_expeditions.rq`; 88 rows; 0.3 s.

| expedition | peak | year | season | deaths | causes |
|---|---|---|---|---|---|
| EVER15159 | Everest | 2015 | Spring | 6 | Avalanche |
| EVER24109 | Everest | 2024 | Spring | 5 | Acute mountain sickness, Exhaustion, Falling rock / ice |
| EVER15154 | Everest | 2015 | Spring | 3 | Avalanche |
| EVER16148 | Everest | 2016 | Spring | 3 | Disappearance (unexplained), Exhaustion |
| KANG19104 | Kangchenjunga | 2019 | Spring | 3 | Exposure / frostbite, Disappearance (unexplained) |
| MAKA19102 | Makalu | 2019 | Spring | 3 | Acute mountain sickness, Exhaustion |
| EVER23102 | Everest | 2023 | Spring | 3 | Icefall collapse |
| ANN115101 | Annapurna I | 2015 | Spring | 2 | Fall |
| EVER15161 | Everest | 2015 | Spring | 2 | Avalanche |
| EVER16105 | Everest | 2016 | Spring | 2 | Acute mountain sickness |

_88 rows in total; first 10 shown. Full result: `output/query_results/<query>.csv`._

## CQ13 (federated, DBpedia) Does DBpedia agree with our first-ascent years?

Query: `queries/cq13_federated_dbpedia_first_ascent.rq`; 7 rows; 1.0 s.

| peak | firstAscentYear | dbpediaYear | verdict |
|---|---|---|---|
| Annapurna I | 1950 | 1950 | agree |
| Annapurna I East | 1974 | 1974 | agree |
| Annapurna I Middle | 1980 | 1987 | DIFFER |
| Everest | 1953 | 1953 | agree |
| Lhotse | 1956 | 1956 | agree |
| Lhotse Middle | 2001 | 2001 | agree |
| Lhotse Shar | 1970 | 1970 | agree |

