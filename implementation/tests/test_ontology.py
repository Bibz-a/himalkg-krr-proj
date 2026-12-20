"""Ontology structure and reasoning. Requires Java (HermiT)."""
import shutil

import pytest
from rdflib import Graph
from rdflib.namespace import OWL, RDF, RDFS

from himalkg import config as C


@pytest.fixture(scope="module")
def tbox():
    return Graph().parse(C.ONTOLOGY_TTL, format="turtle")


def own(g, kind):
    return {s for s in g.subjects(RDF.type, kind) if str(s).startswith(str(C.HKG))}


def test_course_requirements_on_ontology(tbox):
    assert len(own(tbox, OWL.Class)) >= 20
    assert len(own(tbox, OWL.ObjectProperty)) >= 7
    assert len(own(tbox, OWL.DatatypeProperty)) >= 7
    assert own(tbox, OWL.FunctionalProperty) & own(tbox, OWL.ObjectProperty)
    assert own(tbox, OWL.InverseFunctionalProperty)
    assert len([p for p in own(tbox, OWL.ObjectProperty) if tbox.value(p, RDFS.range)]) >= 3
    for construct in (OWL.oneOf, OWL.unionOf, OWL.intersectionOf, OWL.complementOf,
                      OWL.minQualifiedCardinality, OWL.someValuesFrom, OWL.hasValue):
        assert any(tbox.triples((None, construct, None))), construct


@pytest.mark.skipif(shutil.which("java") is None, reason="HermiT needs Java")
def test_test_individuals_classify_as_expected():
    from himalkg import owlfiles, reason
    owlfiles.main()
    lines, ok = reason.run_test_individuals()
    assert ok, "\n".join(lines)


@pytest.mark.skipif(shutil.which("java") is None, reason="HermiT needs Java")
def test_every_inconsistency_scenario_is_detected():
    from himalkg import reason
    lines, ok = reason.run_inconsistency_scenarios()
    assert ok, "\n".join(lines)
