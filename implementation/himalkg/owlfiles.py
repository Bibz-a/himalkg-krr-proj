"""Produce the ontology deliverables in RDF/XML (.owl).

Turtle is the source of truth (ontology/*.ttl, edited by hand). owlready2
cannot parse Turtle and some Protege setups prefer RDF/XML, so this step
writes:

  ontology/himalkg.owl                    T-Box only (submission: "without individuals")
  ontology/himalkg_with_individuals.owl   T-Box + hand-annotated test individuals, one
                                          self-contained file (submission: "with individuals")
  ontology/himalkg_test_individuals.owl   individuals only, owl:imports the T-Box
  ontology/catalog-v001.xml               lets Protege resolve the import from the local folder
"""
from __future__ import annotations

import logging

from rdflib import Graph, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF

from . import config as C

log = logging.getLogger(__name__)

ONTOLOGY_IRI = URIRef(C.BASE + "ontology")
TEST_IRI = URIRef(C.BASE + "test-individuals")


def _load(*paths) -> Graph:
    g = Graph()
    C.bind_prefixes(g)
    for p in paths:
        g.parse(p, format="turtle")
    return g


def _write_xml(g: Graph, path) -> None:
    """Serialise as RDF/XML and verify the round trip is lossless.

    (rdflib's "pretty-xml" serializer drops triples on OWL list nodes, so the
    plain "xml" serializer is used and checked.)"""
    g.serialize(path, format="xml")
    back = Graph().parse(path, format="xml")
    if not isomorphic(g, back):
        raise RuntimeError(f"RDF/XML round trip of {path} is not lossless")


def main() -> None:
    tbox = _load(C.ONTOLOGY_TTL)
    _write_xml(tbox, C.ONTOLOGY_DIR / "himalkg.owl")

    test = _load(C.TEST_INDIVIDUALS_TTL)
    _write_xml(test, C.ONTOLOGY_DIR / "himalkg_test_individuals.owl")

    merged = _load(C.ONTOLOGY_TTL, C.TEST_INDIVIDUALS_TTL)
    # One self-contained ontology: drop the test header and its import.
    merged.remove((TEST_IRI, None, None))
    _write_xml(merged, C.ONTOLOGY_DIR / "himalkg_with_individuals.owl")
    merged.serialize(C.ONTOLOGY_DIR / "himalkg_with_individuals.ttl", format="turtle")

    (C.ONTOLOGY_DIR / "catalog-v001.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>\n'
        '<catalog prefer="public" xmlns="urn:oasis:names:tc:entity:xmlns:xml:catalog">\n'
        f'    <uri name="{ONTOLOGY_IRI}" uri="himalkg.ttl"/>\n'
        '</catalog>\n', encoding="utf-8")

    n_cls = len(set(tbox.subjects(RDF.type, OWL.Class)) & set(s for s in tbox.subjects() if str(s).startswith(str(C.HKG))))
    n_op = len([s for s in tbox.subjects(RDF.type, OWL.ObjectProperty) if str(s).startswith(str(C.HKG))])
    n_dp = len([s for s in tbox.subjects(RDF.type, OWL.DatatypeProperty) if str(s).startswith(str(C.HKG))])
    log.info("ontology: %d classes, %d object properties, %d datatype properties (hkg namespace)", n_cls, n_op, n_dp)
    log.info("wrote himalkg.owl, himalkg_with_individuals.owl/.ttl, himalkg_test_individuals.owl, catalog-v001.xml")
