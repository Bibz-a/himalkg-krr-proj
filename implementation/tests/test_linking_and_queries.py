import pandas as pd
from rdflib import Graph, URIRef
from rdflib.namespace import OWL

from himalkg.link import dbpedia_from_article, match_peaks, match_persons, names_compatible
from himalkg.query import is_federated, plan_services


def test_names_compatible():
    assert names_compatible("Kenton Edward Cool", "Kenton Cool")
    assert names_compatible("Kami Rita Sherpa", "Kami Rita")          # clan name dropped
    assert not names_compatible("Kenton Cool", "Kenton Smith")
    assert not names_compatible("Cool", "Kenton Cool")                 # single token never matches


def test_match_persons_requires_unique_candidate_with_same_birth_year():
    items = {
        "Q1": {"labels": {"Kenton Cool"}, "birth": {"1973"}, "article": "https://en.wikipedia.org/wiki/Kenton_Cool"},
        "Q2": {"labels": {"John Smith"}, "birth": {"1970"}, "article": ""},
        "Q3": {"labels": {"John Smith"}, "birth": {"1970"}, "article": ""},
    }
    df = match_persons([("u1", "Kenton Edward Cool", 1973), ("u2", "Kenton Cool", 1974),
                        ("u3", "John Smith", 1970)], items)
    assert df.wikidata.tolist() == ["Q1"]          # wrong year and ambiguous names are rejected
    assert df.dbpedia.tolist() == ["Kenton_Cool"]


def test_match_peaks_uses_height_tolerance():
    peaks = pd.DataFrame({"peakid": ["AMAD", "XXXX"], "pkname": ["Ama Dablam", "Ama Dablam"],
                          "pkname2": [None, None], "heightm": [6814, 7500]})
    items = {"Q1": {"labels": {"Ama Dablam"}, "elev": {"6812"}, "article": ""}}
    out = match_peaks(peaks, items)
    assert out.peakid.tolist() == ["AMAD"]          # same name but 688 m off -> not linked


def test_dbpedia_from_article():
    assert dbpedia_from_article("https://en.wikipedia.org/wiki/Mount_Everest") == "Mount_Everest"
    assert dbpedia_from_article("https://en.wikipedia.org/wiki/Mrika_Nik%C3%A7i") == "Mrika_Nikçi"
    assert dbpedia_from_article(None) == ""


def test_plan_services_builds_a_bound_join():
    g = Graph()
    g.add((URIRef("http://x/c1"), OWL.sameAs, URIRef("http://www.wikidata.org/entity/Q837")))
    q = """PREFIX owl: <http://www.w3.org/2002/07/owl#>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
SELECT ?c ?cont WHERE {
  ?c owl:sameAs ?wd .
  SERVICE <https://query.wikidata.org/sparql> { ?wd wdt:P30 ?cont }
}"""
    assert is_federated(q)
    plans = plan_services(q, g)
    assert len(plans) == 1 and plans[0]["endpoint"] == "https://query.wikidata.org/sparql"
    remote = plans[0]["query"]
    assert "VALUES ?wd { <http://www.wikidata.org/entity/Q837> }" in remote
    assert "PREFIX wdt:" in remote and "SERVICE" not in remote
