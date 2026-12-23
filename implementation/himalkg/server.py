"""Linked-data server, SPARQL endpoint and the HimalKG risk-explorer app.

    python -m himalkg serve                       # local rdflib graph as back end
    python -m himalkg serve --endpoint URL        # e.g. GraphDB as back end

Linked data
  /resource/{type}/{id}   dereferences http://himalkg.org/resource/{type}/{id}
                          (content negotiation: text/html, text/turtle,
                          application/ld+json, application/n-triples; or ?format=ttl|jsonld|nt)
  /ontology               the ontology (HTML overview, or Turtle by negotiation)
  /sparql                 SPARQL 1.1 Protocol endpoint (GET/POST, read-only)
  /void                   VoID dataset description

App
  /                       dashboard: peaks x seasons, success and death rates, causes of death
  /agencies               agency leaderboard
  /climbers               climber search -> person pages
  /queries                the competency questions, runnable
  /explore?uri=...        interactive neighbourhood graph of any resource
"""
from __future__ import annotations

import json
import logging
import re
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, url_for
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS

from . import config as C
from .query import describe, federate_locally, is_federated, load_graph, query_files

log = logging.getLogger(__name__)
RES = C.RES
PFX = C.sparql_prefix_block() + "\n"

RDF_FORMATS = {  # mimetype -> rdflib format
    "text/turtle": "turtle",
    "application/ld+json": "json-ld",
    "application/n-triples": "nt",
    "application/rdf+xml": "xml",
}
FORMAT_ALIASES = {"ttl": "text/turtle", "turtle": "text/turtle", "jsonld": "application/ld+json",
                  "json-ld": "application/ld+json", "nt": "application/n-triples", "rdf": "application/rdf+xml",
                  "xml": "application/rdf+xml"}


# ====================================================================== back ends

class LocalBackend:
    """rdflib graph in memory (ontology + data + links + inferences)."""
    name = "local rdflib graph"

    def __init__(self) -> None:
        t = time.time()
        self.graph = load_graph(include_inferred=True)
        log.info("graph loaded: %d triples in %.0f s", len(self.graph), time.time() - t)

    def select(self, query: str) -> tuple[list[str], list[dict]]:
        if is_federated(query):
            query = federate_locally(query, self.graph)
        res = self.graph.query(query)
        names = [str(v) for v in res.vars]
        return names, [{n: row[i] for i, n in enumerate(names)} for row in res]

    def raw(self, query: str):
        if is_federated(query):
            query = federate_locally(query, self.graph)
        return self.graph.query(query)

    def describe(self, uri: URIRef, incoming_limit: int = 300) -> Graph:
        g = Graph()
        C.bind_prefixes(g)
        for t in self.graph.triples((uri, None, None)):
            g.add(t)
            if isinstance(t[2], BNode):           # inline class expressions / lists
                for t2 in self.graph.triples((t[2], None, None)):
                    g.add(t2)
        for i, t in enumerate(self.graph.triples((None, None, uri))):
            if i >= incoming_limit:
                break
            g.add(t)
        return g


class RemoteBackend:
    """Any SPARQL endpoint, e.g. GraphDB (http://localhost:7200/repositories/himalkg)."""

    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint
        self.name = f"SPARQL endpoint {endpoint}"

    def _wrapper(self, query: str, fmt):
        from SPARQLWrapper import SPARQLWrapper
        sw = SPARQLWrapper(self.endpoint, agent=C.USER_AGENT)
        sw.setQuery(query)
        sw.setReturnFormat(fmt)
        sw.setMethod("POST")
        return sw.query()

    def select(self, query: str) -> tuple[list[str], list[dict]]:
        from SPARQLWrapper import JSON
        data = self._wrapper(query, JSON).convert()
        names = data["head"].get("vars", [])
        rows = []
        for b in data["results"]["bindings"]:
            row = {}
            for n in names:
                v = b.get(n)
                if v is None:
                    row[n] = None
                elif v["type"] == "uri":
                    row[n] = URIRef(v["value"])
                elif v["type"] == "bnode":
                    row[n] = BNode(v["value"])
                else:
                    row[n] = Literal(v["value"], lang=v.get("xml:lang"), datatype=v.get("datatype"))
            rows.append(row)
        return names, rows

    def raw_response(self, query: str, accept: str) -> Response:
        import requests
        r = requests.post(self.endpoint, data={"query": query}, headers={"Accept": accept}, timeout=300)
        return Response(r.content, status=r.status_code, content_type=r.headers.get("Content-Type"))

    def describe(self, uri: URIRef, incoming_limit: int = 300) -> Graph:
        from SPARQLWrapper import TURTLE
        q = (f"CONSTRUCT {{ <{uri}> ?p ?o . ?o ?p2 ?o2 . ?s ?pi <{uri}> }} WHERE {{ "
             f"{{ <{uri}> ?p ?o OPTIONAL {{ FILTER(isBlank(?o)) ?o ?p2 ?o2 }} }} UNION "
             f"{{ SELECT ?s ?pi WHERE {{ ?s ?pi <{uri}> }} LIMIT {incoming_limit} }} }}")
        g = Graph()
        C.bind_prefixes(g)
        g.parse(data=self._wrapper(q, TURTLE).convert(), format="turtle")
        return g


# ====================================================================== helpers

def local_href(term) -> str | None:
    s = str(term)
    if s.startswith(RES):
        return "/resource/" + s[len(RES):]
    if s.startswith(str(C.HKG)) or s.startswith(C.BASE + "ontology"):
        return "/describe?uri=" + quote(s, safe="")
    return None


def short(term, graph: Graph | None = None) -> str:
    if isinstance(term, Literal):
        return str(term)
    s = str(term)
    for prefix, ns in C.PREFIXES.items():
        if s.startswith(str(ns)) and len(s) > len(str(ns)):
            return f"{prefix}:{s[len(str(ns)):]}"
    return s


def cell(v) -> dict:
    """Template-friendly representation of one RDF term."""
    if v is None:
        return {"text": "", "href": None, "external": False}
    if isinstance(v, URIRef):
        href = local_href(v)
        return {"text": short(v), "href": href or str(v), "external": href is None, "uri": str(v)}
    if isinstance(v, Literal):
        py = v.toPython()
        if isinstance(py, float):
            py = round(py, 2)
        return {"text": str(py), "href": None, "external": False}
    return {"text": str(v), "href": None, "external": False}


def sparql_string(text: str) -> str:
    """Safely quote user input for a SPARQL string literal."""
    text = text[:100]
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ").replace("\r", " ") + '"'


def num(v, default=0):
    if v is None:
        return default
    try:
        return v.toPython() if hasattr(v, "toPython") else float(v)
    except Exception:
        return default


# ====================================================================== app factory

def create_app(endpoint: str | None = None) -> Flask:
    app = Flask(__name__, template_folder=str(Path(__file__).parent / "templates"),
                static_folder=str(Path(__file__).parent / "static"))
    backend = RemoteBackend(endpoint) if endpoint else LocalBackend()
    app.config["BACKEND"] = backend

    @app.context_processor
    def inject():
        return {"backend_name": backend.name, "canonical_base": RES}

    # ------------------------------------------------------------ dashboard data (cached)
    @lru_cache(maxsize=1)
    def dashboard_data():
        _, kpi = backend.select(PFX + """
            SELECT (COUNT(DISTINCT ?e) AS ?exp) (COUNT(DISTINCT ?m) AS ?mem) (COUNT(DISTINCT ?p) AS ?persons)
                   (SUM(IF(?s, 1, 0)) AS ?summits) (COUNT(DISTINCT ?d) AS ?deaths)
            WHERE { ?e hkg:hasMembership ?m . ?m hkg:summited ?s ; hkg:ofPerson ?p .
                    OPTIONAL { ?m hkg:diedOf ?c BIND(?m AS ?d) } }""")
        _, peak_season = backend.select(PFX + """
            SELECT ?code ?peak ?season (COUNT(DISTINCT ?e) AS ?exp) (COUNT(DISTINCT ?ok) AS ?succ)
                   (COUNT(DISTINCT ?m) AS ?mem) (COUNT(DISTINCT ?d) AS ?deaths)
            WHERE { ?e a hkg:Expedition ; hkg:onPeak ?k ; hkg:inSeason/rdfs:label ?season ; hkg:hasMembership ?m .
                    ?k rdfs:label ?peak ; hkg:peakCode ?code .
                    OPTIONAL { ?e a hkg:SuccessfulExpedition BIND(?e AS ?ok) }
                    OPTIONAL { ?m hkg:diedOf ?c BIND(?m AS ?d) } }
            GROUP BY ?code ?peak ?season ORDER BY ?peak ?season""")
        _, causes = backend.select(PFX + """
            SELECT ?cause (COUNT(?m) AS ?n) WHERE { ?m hkg:diedOf/rdfs:label ?cause }
            GROUP BY ?cause ORDER BY DESC(?n)""")
        _, years = backend.select(PFX + """
            SELECT ?year (COUNT(?m) AS ?n) WHERE { ?m hkg:summited true ; hkg:membershipOf/hkg:year ?year }
            GROUP BY ?year ORDER BY ?year""")
        k = kpi[0]
        rows = []
        for r in peak_season:
            exp, succ, mem, deaths = (int(num(r[x])) for x in ("exp", "succ", "mem", "deaths"))
            rows.append(dict(code=str(r["code"]), peak=str(r["peak"]), season=str(r["season"]), exp=exp,
                             succ=succ, succ_pct=100 * succ / exp if exp else 0, mem=mem, deaths=deaths,
                             death_pct=100 * deaths / mem if mem else 0))
        # death rate per peak (all seasons)
        per_peak = {}
        for r in rows:
            p = per_peak.setdefault(r["peak"], {"peak": r["peak"], "code": r["code"], "mem": 0, "deaths": 0})
            p["mem"] += r["mem"]
            p["deaths"] += r["deaths"]
        peaks = sorted(({**p, "rate": 100 * p["deaths"] / p["mem"]} for p in per_peak.values()),
                       key=lambda p: -p["rate"])
        return dict(kpi={x: int(num(k[x])) for x in ("exp", "mem", "persons", "summits", "deaths")},
                    rows=rows, peaks=peaks,
                    causes=[dict(label=str(r["cause"]), n=int(num(r["n"]))) for r in causes],
                    years=[dict(label=str(r["year"]), n=int(num(r["n"]))) for r in years])

    @lru_cache(maxsize=4)
    def agency_stats(season: str) -> list[dict]:
        """Per-agency counts. Four flat GROUP BY queries joined in Python: a single query with
        several OPTIONAL/sub-select aggregates is fine on GraphDB but takes minutes in rdflib,
        which re-evaluates sub-selects once per outer solution."""
        # a FILTER, not a constant object: with "?e hkg:inSeason hkg:Spring" and "?m hkg:summited true"
        # rdflib starts from both constants and builds their cross product (over a minute)
        season_filter = f"?e hkg:inSeason ?s . FILTER(?s = hkg:{season})" if season else ""
        def counts(pattern: str, var: str = "?e") -> dict:
            _, rows = backend.select(PFX + f"""
                SELECT ?a (COUNT(DISTINCT {var}) AS ?n)
                WHERE {{ ?e hkg:organisedBy ?a . {season_filter} {pattern} }} GROUP BY ?a""")
            return {str(r["a"]): int(num(r["n"])) for r in rows}
        exp = counts("")
        succ = counts("?e a hkg:SuccessfulExpedition .")
        fatal = counts("?e a hkg:FatalExpedition .")
        summits = counts("?e hkg:hasMembership ?m . ?m hkg:summited true .", "?m")
        _, labels = backend.select(PFX + "SELECT ?a ?agency WHERE { ?a a hkg:Agency ; rdfs:label ?agency }")
        names = {str(r["a"]): str(r["agency"]) for r in labels}
        data = [dict(href=local_href(URIRef(a)), agency=names.get(a, short(URIRef(a))), exp=n,
                     succ=succ.get(a, 0), fatal=fatal.get(a, 0), summits=summits.get(a, 0))
                for a, n in exp.items()]
        return sorted(data, key=lambda d: (-d["exp"], d["agency"]))

    # ------------------------------------------------------------ app pages
    @app.route("/")
    def index():
        return render_template("index.html", d=dashboard_data())

    @app.route("/agencies")
    def agencies():
        minimum = max(1, min(200, request.args.get("min", 10, type=int)))
        season = request.args.get("season", "")
        data = agency_stats(season if season in ("Spring", "Autumn", "Winter") else "")
        data = [d for d in data if d["exp"] >= minimum]
        for d in data:
            d["succ_pct"] = 100 * d["succ"] / d["exp"]
            d["fatal_pct"] = 100 * d["fatal"] / d["exp"]
        return render_template("agencies.html", rows=data, minimum=minimum, season=season)

    @app.route("/climbers")
    def climbers():
        q = request.args.get("q", "").strip()
        rows = []
        if len(q) >= 2:
            _, res = backend.select(PFX + f"""
                SELECT ?p ?name ?yob (COUNT(DISTINCT ?m) AS ?exps) (SUM(IF(?s, 1, 0)) AS ?summits)
                       (SAMPLE(?wd) AS ?wikidata)
                WHERE {{ ?p a hkg:Person ; hkg:name ?name .
                        FILTER(CONTAINS(LCASE(?name), LCASE({sparql_string(q)})))
                        OPTIONAL {{ ?p hkg:birthYear ?yob }}
                        ?m hkg:ofPerson ?p ; hkg:summited ?s .
                        OPTIONAL {{ ?p owl:sameAs ?wd FILTER(STRSTARTS(STR(?wd), "http://www.wikidata.org/")) }} }}
                GROUP BY ?p ?name ?yob ORDER BY DESC(?summits) ?name LIMIT 200""")
            rows = [dict(href=local_href(r["p"]), name=str(r["name"]), yob=r["yob"] or "",
                         exps=int(num(r["exps"])), summits=int(num(r["summits"])),
                         wikidata=str(r["wikidata"]) if r["wikidata"] else None) for r in res]
        return render_template("climbers.html", q=q, rows=rows)

    @app.route("/queries")
    def queries():
        items = [dict(stem=f.stem, title=describe(f), federated=is_federated(f.read_text(encoding="utf-8")))
                 for f in query_files()]
        return render_template("queries.html", items=items)

    @app.route("/queries/<stem>")
    def run_query(stem):
        files = [f for f in query_files() if f.stem == stem]
        if not files:
            abort(404)
        text = files[0].read_text(encoding="utf-8")
        t = time.time()
        error, names, rows = None, [], []
        try:
            names, res = backend.select(text)
            rows = [[cell(r[n]) for n in names] for r in res]
        except Exception as exc:
            error = str(exc)
        return render_template("query_result.html", stem=stem, title=describe(files[0]), text=text,
                               names=names, rows=rows, error=error, seconds=time.time() - t)

    # ------------------------------------------------------------ linked data
    def negotiate():
        fmt = request.args.get("format")
        if fmt:
            return FORMAT_ALIASES.get(fmt.lower())
        best = request.accept_mimetypes.best_match(["text/html", *RDF_FORMATS])
        return None if best in (None, "text/html") else best

    def resource_view(uri: URIRef):
        g = backend.describe(uri)
        mime = negotiate()
        if mime:
            return Response(g.serialize(format=RDF_FORMATS[mime]), content_type=f"{mime}; charset=utf-8")
        if len(g) == 0:
            abort(404)
        label = g.value(uri, RDFS.label) or g.value(uri, C.HKG.name) or short(uri)
        types = [cell(t) for t in g.objects(uri, RDF.type) if t != OWL.NamedIndividual]
        outgoing = sorted(((short(p), cell(p), cell(o)) for p, o in g.predicate_objects(uri)
                           if p != RDF.type and not isinstance(o, BNode)), key=lambda x: (x[0], x[2]["text"]))
        expressions = [(short(p), expression_text(g, o)) for p, o in g.predicate_objects(uri) if isinstance(o, BNode)]
        incoming = sorted(((short(p), cell(s), cell(p)) for s, p in g.subject_predicates(uri)),
                          key=lambda x: (x[0], x[1]["text"]))
        same_as = [str(o) for o in g.objects(uri, OWL.sameAs)]
        extra = person_summary(uri) if (uri, RDF.type, C.HKG.Person) in g else None
        return render_template("resource.html", uri=str(uri), label=str(label), types=types, outgoing=outgoing,
                               incoming=incoming, expressions=expressions, same_as=same_as, person=extra)

    def person_summary(uri: URIRef):
        _, rows = backend.select(PFX + f"""
            SELECT ?e ?expId ?peak ?year ?season ?role ?summited ?oxygen ?cause WHERE {{
              ?m hkg:ofPerson <{uri}> ; hkg:membershipOf ?e ; hkg:summited ?summited .
              ?e hkg:expId ?expId ; hkg:year ?year ; hkg:onPeak/rdfs:label ?peak ; hkg:inSeason/rdfs:label ?season .
              OPTIONAL {{ ?m hkg:roleTitle ?role }} OPTIONAL {{ ?m hkg:usedOxygen ?oxygen }}
              OPTIONAL {{ ?m hkg:diedOf/rdfs:label ?cause }}
            }} ORDER BY ?year ?expId""")
        return [dict(href=local_href(r["e"]), exp=str(r["expId"]), peak=str(r["peak"]), year=str(r["year"]),
                     season=str(r["season"]), role=str(r["role"] or ""), summited=num(r["summited"], False),
                     oxygen=("unknown" if r["oxygen"] is None else ("yes" if num(r["oxygen"]) else "no")),
                     cause=str(r["cause"] or "")) for r in rows]

    @app.route("/resource/<path:rest>")
    def resource(rest):
        return resource_view(URIRef(RES + rest))

    @app.route("/describe")
    def describe_any():
        uri = request.args.get("uri", "")
        if not uri.startswith(("http://", "https://")):
            abort(400)
        return resource_view(URIRef(uri))

    @app.route("/ontology")
    def ontology():
        mime = negotiate()
        if mime:
            g = Graph().parse(C.ONTOLOGY_TTL, format="turtle")
            return Response(g.serialize(format=RDF_FORMATS[mime]), content_type=f"{mime}; charset=utf-8")
        g = Graph().parse(C.ONTOLOGY_TTL, format="turtle")
        classes = []
        for c in sorted(set(g.subjects(RDF.type, OWL.Class)), key=str):
            if not str(c).startswith(str(C.HKG)):
                continue
            defs = [expression_text(g, o) for o in g.objects(c, OWL.equivalentClass)]
            supers = [short(o) if not isinstance(o, BNode) else expression_text(g, o)
                      for o in g.objects(c, RDFS.subClassOf)]
            classes.append(dict(name=short(c), href=local_href(c), comment=str(g.value(c, RDFS.comment) or ""),
                                defs=defs, supers=supers))
        props = []
        for kind, cls in (("object", OWL.ObjectProperty), ("datatype", OWL.DatatypeProperty)):
            for p in sorted(set(g.subjects(RDF.type, cls)), key=str):
                if not str(p).startswith(str(C.HKG)):
                    continue
                chars = [short(t).split(":")[1] for t in g.objects(p, RDF.type)
                         if t in (OWL.FunctionalProperty, OWL.InverseFunctionalProperty)]
                props.append(dict(kind=kind, name=short(p), href=local_href(p),
                                  domain=short(g.value(p, RDFS.domain)) if g.value(p, RDFS.domain) else "",
                                  range=short(g.value(p, RDFS.range)) if g.value(p, RDFS.range) else "",
                                  chars=", ".join(chars)))
        return render_template("ontology.html", classes=classes, props=props)

    @app.route("/void")
    def void():
        return Response((C.OUTPUT_DIR / "void.ttl").read_text(encoding="utf-8"), content_type="text/turtle; charset=utf-8")

    # ------------------------------------------------------------ SPARQL endpoint
    @app.route("/sparql", methods=["GET", "POST"])
    def sparql():
        query = request.values.get("query")
        if request.method == "POST" and request.mimetype == "application/sparql-query":
            query = request.get_data(as_text=True)
        if request.values.get("update") or (request.method == "POST" and request.mimetype == "application/sparql-update"):
            return Response("This endpoint is read-only.", status=403)
        if not query:
            return render_template("sparql.html", default_query=DEFAULT_QUERY)
        accept = request.accept_mimetypes
        if isinstance(backend, RemoteBackend):
            return backend.raw_response(query, request.headers.get("Accept", "application/sparql-results+json"))
        try:
            result = backend.raw(query)
        except Exception as exc:
            return Response(f"Query error: {exc}", status=400, content_type="text/plain")
        if result.type in ("CONSTRUCT", "DESCRIBE"):
            mime = accept.best_match(list(RDF_FORMATS)) or "text/turtle"
            return Response(result.serialize(format=RDF_FORMATS[mime]), content_type=f"{mime}; charset=utf-8")
        choices = {"application/sparql-results+json": "json", "application/json": "json",
                   "application/sparql-results+xml": "xml", "text/csv": "csv", "text/tab-separated-values": "tsv"}
        out = request.values.get("format")
        mime = {"json": "application/sparql-results+json", "xml": "application/sparql-results+xml",
                "csv": "text/csv", "tsv": "text/tab-separated-values"}.get(out) or \
            accept.best_match(list(choices)) or "application/sparql-results+json"
        if accept.best_match(["text/html", *choices]) == "text/html" and not out:
            names = [str(v) for v in result.vars] if result.type == "SELECT" else ["ASK"]
            rows = ([[cell(r[i]) for i in range(len(names))] for r in result] if result.type == "SELECT"
                    else [[cell(Literal(result.askAnswer))]])
            return render_template("sparql.html", default_query=query, names=names, rows=rows)
        return Response(result.serialize(format=choices[mime]), content_type=f"{mime}; charset=utf-8")

    # ------------------------------------------------------------ graph explorer
    @app.route("/explore")
    def explore():
        return render_template("explore.html", uri=request.args.get("uri", str(C.PEAK["EVER"])))

    @app.route("/api/neighbourhood")
    def neighbourhood():
        uri = request.args.get("uri", "")
        if not uri.startswith(("http://", "https://")):
            abort(400)
        g = backend.describe(URIRef(uri), incoming_limit=60)
        nodes, edges = {}, []

        def node(t, group, key=None):
            key = key or str(t)
            if key not in nodes:
                lab = g.value(t, RDFS.label) if isinstance(t, URIRef) else None
                nodes[key] = {"id": key, "label": (str(lab) if lab else short(t))[:40], "group": group,
                              "href": local_href(t) if isinstance(t, URIRef) else None}
            return key

        center = node(URIRef(uri), "center")
        for p, o in g.predicate_objects(URIRef(uri)):
            if isinstance(o, BNode) or p in (RDFS.label, RDFS.comment) or o == OWL.NamedIndividual:
                continue
            group = "literal" if isinstance(o, Literal) else ("type" if p == RDF.type else
                                                               "external" if not local_href(o) else "resource")
            # literals get one node per (property, value) so equal values don't merge
            target = node(o, group, key=f"{p}|{o}" if isinstance(o, Literal) else None)
            edges.append({"from": center, "to": target, "label": short(p)})
        for s, p in g.subject_predicates(URIRef(uri)):
            edges.append({"from": node(s, "resource"), "to": center, "label": short(p)})
        return jsonify({"nodes": list(nodes.values()), "edges": edges})

    return app


def expression_text(g: Graph, node) -> str:
    """Render an OWL class expression in a compact Manchester-like syntax."""
    if not isinstance(node, BNode):
        return short(node)
    if (node, OWL.intersectionOf, None) in g:
        return " and ".join(_wrap(g, x) for x in _list(g, g.value(node, OWL.intersectionOf)))
    if (node, OWL.unionOf, None) in g:
        return " or ".join(_wrap(g, x) for x in _list(g, g.value(node, OWL.unionOf)))
    if (node, OWL.complementOf, None) in g:
        return "not " + _wrap(g, g.value(node, OWL.complementOf))
    if (node, OWL.oneOf, None) in g:
        return "{" + ", ".join(short(x).split(":")[-1] for x in _list(g, g.value(node, OWL.oneOf))) + "}"
    if (node, RDF.type, OWL.Restriction) in g:
        p = short(g.value(node, OWL.onProperty))
        for pred, word in ((OWL.someValuesFrom, "some"), (OWL.allValuesFrom, "only")):
            v = g.value(node, pred)
            if v is not None:
                return f"{p} {word} {expression_text(g, v)}"
        v = g.value(node, OWL.hasValue)
        if v is not None:
            return f"{p} value {short(v).split(':')[-1] if isinstance(v, URIRef) else v}"
        for pred, word in ((OWL.qualifiedCardinality, "exactly"), (OWL.minQualifiedCardinality, "min"),
                           (OWL.maxQualifiedCardinality, "max"), (OWL.cardinality, "exactly"),
                           (OWL.minCardinality, "min"), (OWL.maxCardinality, "max")):
            v = g.value(node, pred)
            if v is not None:
                on = g.value(node, OWL.onClass)
                return f"{p} {word} {v}" + (f" {short(on)}" if on else "")
    if (node, OWL.onDatatype, None) in g:
        facets = []
        for f in _list(g, g.value(node, OWL.withRestrictions)):
            for fp, fv in g.predicate_objects(f):
                facets.append(f"{'>=' if 'minInclusive' in str(fp) else '<=' if 'maxInclusive' in str(fp) else short(fp)} {fv}")
        return f"{short(g.value(node, OWL.onDatatype))}[{', '.join(facets)}]"
    return "(expression)"


def _wrap(g, x) -> str:
    t = expression_text(g, x)
    return f"({t})" if isinstance(x, BNode) and (" and " in t or " or " in t) else t


def _list(g, head):
    out = []
    while head is not None and head != RDF.nil:
        out.append(g.value(head, RDF.first))
        head = g.value(head, RDF.rest)
    return out


DEFAULT_QUERY = """PREFIX hkg:  <http://himalkg.org/ontology#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

# Deadliest peaks: deaths per peak
SELECT ?peak (COUNT(?m) AS ?deaths)
WHERE {
  ?e hkg:onPeak/rdfs:label ?peak ; hkg:hasMembership ?m .
  ?m a hkg:DeceasedMembership .
}
GROUP BY ?peak
ORDER BY DESC(?deaths)"""


def main(host: str = "127.0.0.1", port: int = 5000, endpoint: str | None = None) -> None:
    app = create_app(endpoint)
    log.info("HimalKG server on http://%s:%d  (SPARQL endpoint: /sparql)", host, port)
    app.run(host=host, port=port, debug=False, threaded=True)
