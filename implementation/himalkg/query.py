"""Run the competency-question queries (queries/*.rq).

Local mode (default): queries run on an rdflib graph made of the ontology,
the converted data, the links and the reasoner's inferences.

Endpoint mode (--endpoint URL): queries are sent unchanged to a SPARQL
endpoint, e.g. GraphDB (http://localhost:7200/repositories/himalkg) or this
project's own server (http://localhost:5000/sparql).

Federated queries in local mode
-------------------------------
rdflib's own SERVICE support is not usable against Wikidata: it evaluates the
SERVICE block without the bindings already found (so it asks for e.g. the
continent of *every* Wikidata item and times out), and it sends Python's
default User-Agent, which Wikidata throttles (HTTP 429). Stores such as
GraphDB/RDF4J use a "bound join" instead, and that is what happens here:

1. the local part of the query is evaluated first, giving the values of the
   variables the SERVICE block shares with it (the join variables);
2. the SERVICE pattern is sent once, with those values as a VALUES clause,
   to the remote endpoint (descriptive User-Agent, retries);
3. the remote solutions replace the SERVICE block as an inline VALUES table,
   and rdflib evaluates the whole query locally.

The result is exactly what SERVICE means, and the .rq files stay plain
standard SPARQL that GraphDB runs unchanged.
"""
from __future__ import annotations

import csv
import logging
import re
import time
from pathlib import Path

import requests
from rdflib import Graph, Literal, URIRef

from . import config as C

log = logging.getLogger(__name__)
RESULTS_DIR = C.OUTPUT_DIR / "query_results"


# ---------------------------------------------------------------- graph loading

def graph_files(include_inferred: bool = True) -> list[Path]:
    files = [C.ONTOLOGY_TTL, C.DATA_TTL, C.LINKS_TTL]
    if include_inferred:
        files.append(C.INFERRED_TTL)
    return files


def load_graph(include_inferred: bool = True) -> Graph:
    g = Graph()
    C.bind_prefixes(g)
    for f in graph_files(include_inferred):
        if not f.exists():
            raise FileNotFoundError(f"{f} is missing - run the earlier pipeline steps first")
        t = time.time()
        g.parse(f, format="turtle")
        log.info("loaded %s (%.1f s)", f.name, time.time() - t)
    return g


# ---------------------------------------------------------------- query files

def query_files(only: list[str] | None = None) -> list[Path]:
    files = sorted(C.QUERIES_DIR.glob("*.rq"))
    if only:
        files = [f for f in files if any(f.stem.startswith(o) for o in only)]
    return files


def describe(path: Path) -> str:
    """First comment line of a query file, e.g. 'CQ1  Which peak ...'."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            return line.lstrip("# ").strip()
    return path.stem


def is_federated(text: str) -> bool:
    return re.search(r"\bSERVICE\s*<", text, re.IGNORECASE) is not None


# ---------------------------------------------------------------- bound join for rdflib

_SERVICE = re.compile(r"SERVICE\s*<([^>]+)>\s*\{", re.IGNORECASE)


def _matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise ValueError("unbalanced braces in query")


def _variables(text: str) -> set[str]:
    return set(re.findall(r"\?(\w+)", text))


def _prologue(query: str) -> str:
    """PREFIX/BASE declarations of a query (everything before SELECT/CONSTRUCT/ASK/DESCRIBE)."""
    m = re.search(r"\b(SELECT|CONSTRUCT|ASK|DESCRIBE)\b", query, re.IGNORECASE)
    return query[:m.start()] if m else ""


def _strip_comments(query: str) -> str:
    return "\n".join(line for line in query.splitlines() if not line.lstrip().startswith("#"))


def plan_services(query: str, graph: Graph) -> list[dict]:
    """For each SERVICE block: its span, endpoint and the remote query to send,
    with the join variables' local values injected as VALUES (bound join)."""
    query = _strip_comments(query)
    plans = []
    for m in _SERVICE.finditer(query):
        open_idx = m.end() - 1
        close_idx = _matching_brace(query, open_idx)
        body = query[open_idx + 1:close_idx]
        outside = query[:m.start()] + query[close_idx + 1:]
        where = re.search(r"\bWHERE\s*\{", outside, re.IGNORECASE)
        where_open = where.end() - 1
        local_where = outside[where_open:_matching_brace(outside, where_open) + 1]
        values = ""
        for var in sorted(_variables(body) & _variables(local_where)):
            local_q = f"{_prologue(query)}SELECT DISTINCT ?{var} WHERE {local_where}"
            vals = sorted({row[0] for row in graph.query(local_q) if row[0] is not None}, key=str)
            if vals:
                values += f"\n  VALUES ?{var} {{ " + " ".join(v.n3() for v in vals) + " }"
        remote = f"{_prologue(query)}SELECT * WHERE {{{values}\n{body}\n}}"
        plans.append(dict(start=m.start(), end=close_idx + 1, endpoint=m.group(1), query=remote, body=body))
    return plans


def _remote_select(endpoint: str, query: str, retries: int = 4) -> tuple[list[str], list[dict]]:
    headers = {"User-Agent": C.USER_AGENT, "Accept": "application/sparql-results+json"}
    for attempt in range(retries):
        try:
            r = requests.post(endpoint, data={"query": query}, headers=headers, timeout=120)
            if r.status_code == 200:
                data = r.json()
                return data["head"]["vars"], data["results"]["bindings"]
            log.warning("  %s answered HTTP %s, retrying", endpoint, r.status_code)
        except requests.RequestException as exc:
            log.warning("  %s request failed (%s), retrying", endpoint, exc)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"SERVICE endpoint {endpoint} did not answer")


def _term(b: dict) -> str:
    if b["type"] == "uri":
        return URIRef(b["value"]).n3()
    if b["type"] == "bnode":
        return "UNDEF"     # blank nodes cannot be joined across endpoints
    return Literal(b["value"], lang=b.get("xml:lang"), datatype=b.get("datatype")).n3()


def federate_locally(query: str, graph: Graph) -> str:
    """Replace each SERVICE block by an inline VALUES table of its remote solutions."""
    query = _strip_comments(query)
    plans = plan_services(query, graph)
    for plan in reversed(plans):                     # right to left keeps offsets valid
        t = time.time()
        names, rows = _remote_select(plan["endpoint"], plan["query"])
        names = [n for n in names if n in _variables(plan["body"])]
        if rows:
            table = " ".join("(" + " ".join(_term(r[n]) if n in r else "UNDEF" for n in names) + ")" for r in rows)
        else:
            table = ""
        inline = f"VALUES ({' '.join('?' + n for n in names)}) {{ {table} }}" if names else "FILTER(false)"
        query = query[:plan["start"]] + inline + query[plan["end"]:]
        log.info("  SERVICE <%s>: 1 request, %d solutions, %.1f s", plan["endpoint"], len(rows), time.time() - t)
    return query


# ---------------------------------------------------------------- execution

def run_local(graph: Graph, text: str) -> tuple[list[str], list[list]]:
    if is_federated(text):
        text = federate_locally(text, graph)
    res = graph.query(text)
    header = [str(v) for v in res.vars]
    rows = [[_plain(v) for v in row] for row in res]
    return header, rows


def run_endpoint(endpoint: str, text: str) -> tuple[list[str], list[list]]:
    from SPARQLWrapper import JSON, SPARQLWrapper
    sw = SPARQLWrapper(endpoint, agent=C.USER_AGENT)
    sw.setQuery(text)
    sw.setReturnFormat(JSON)
    sw.setMethod("POST")
    data = sw.query().convert()
    header = data["head"]["vars"]
    rows = [[b.get(v, {}).get("value") for v in header] for b in data["results"]["bindings"]]
    return header, rows


def _plain(v):
    if v is None:
        return None
    try:
        return v.toPython()
    except AttributeError:
        return str(v)


def format_table(header: list[str], rows: list[list], limit: int = 10) -> str:
    shown = [[("" if c is None else str(c)) for c in r] for r in rows[:limit]]
    shown = [[c if len(c) <= 70 else c[:67] + "..." for c in r] for r in shown]
    widths = [max([len(h)] + [len(r[i]) for r in shown]) for i, h in enumerate(header)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths))
    out = [line(header), line(["-" * w for w in widths])] + [line(r) for r in shown]
    if len(rows) > limit:
        out.append(f"... ({len(rows)} rows in total)")
    return "\n".join(out)


def markdown_table(header: list[str], rows: list[list], limit: int = 10) -> str:
    esc = lambda c: ("" if c is None else str(c)).replace("|", "\\|")
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows[:limit]]
    if len(rows) > limit:
        lines.append(f"\n_{len(rows)} rows in total; first {limit} shown. Full result: "
                     f"`output/query_results/<query>.csv`._")
    return "\n".join(lines)


def main(endpoint: str | None = None, only: list[str] | None = None, federated: bool = True) -> dict:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    graph = None if endpoint else load_graph()
    report = ["# Competency-question results", "",
              f"Back end: {'SPARQL endpoint ' + endpoint if endpoint else 'local rdflib graph (ontology + data + links + inferences)'}", ""]
    results = {}
    for f in query_files(only):
        text = f.read_text(encoding="utf-8")
        if is_federated(text) and not federated:
            log.info("skipping federated %s", f.name)
            continue
        title = describe(f)
        print(f"\n=== {f.stem}: {title}")
        t = time.time()
        try:
            header, rows = run_endpoint(endpoint, text) if endpoint else run_local(graph, text)
        except Exception as exc:  # report and continue: a remote endpoint may be down
            log.error("%s failed: %s", f.name, exc)
            report += [f"## {title}", "", f"**Failed:** `{exc}`", ""]
            results[f.stem] = None
            continue
        secs = time.time() - t
        print(format_table(header, rows))
        print(f"({len(rows)} rows, {secs:.1f} s)")
        with open(RESULTS_DIR / f"{f.stem}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        report += [f"## {title}", "", f"Query: `queries/{f.name}`; {len(rows)} rows; {secs:.1f} s.", "",
                   markdown_table(header, rows), ""]
        results[f.stem] = (header, rows)
    C.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    name = "query_results_endpoint.md" if endpoint else "query_results.md"
    (C.REPORTS_DIR / name).write_text("\n".join(report) + "\n", encoding="utf-8")
    log.info("wrote output/reports/%s and output/query_results/*.csv", name)
    return results
