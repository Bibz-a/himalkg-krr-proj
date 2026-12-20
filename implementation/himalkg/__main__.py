"""Command-line entry point.

    python -m himalkg convert      CSV -> output/himalkg_data.ttl
    python -m himalkg link         Wikidata / DBpedia links -> output/himalkg_links.ttl
                                   (--refresh re-queries Wikidata instead of using mappings/*.csv)
    python -m himalkg reason       HermiT + SWRL -> output/himalkg_inferred.ttl
    python -m himalkg query        run queries/*.rq (--endpoint URL to use GraphDB / any SPARQL endpoint)
    python -m himalkg validate     integrity checks + cross-check against the CSVs
    python -m himalkg build-owl    write RDF/XML copies of the ontology files for Protege / owlready2
    python -m himalkg all          convert, link, build-owl, reason, validate, query
    python -m himalkg serve        linked-data server, SPARQL endpoint and web app
    python -m himalkg graphdb      create a GraphDB repository and upload the graph
"""
from __future__ import annotations

import argparse
import logging
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="himalkg", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("convert")
    p_link = sub.add_parser("link")
    p_link.add_argument("--refresh", action="store_true", help="re-query Wikidata and rewrite mappings/*.csv")
    sub.add_parser("build-owl")
    sub.add_parser("reason")
    p_query = sub.add_parser("query")
    p_query.add_argument("--endpoint", help="SPARQL endpoint URL (default: local rdflib graph)")
    p_query.add_argument("--only", nargs="*", help="query file stems to run, e.g. cq01 cq10")
    p_query.add_argument("--no-federated", action="store_true", help="skip queries that call remote SERVICEs")
    sub.add_parser("validate")
    sub.add_parser("all")
    p_serve = sub.add_parser("serve")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=5000)
    p_serve.add_argument("--endpoint", help="use a remote SPARQL endpoint (e.g. GraphDB) as the back end")
    p_gdb = sub.add_parser("graphdb")
    p_gdb.add_argument("--url", default="http://localhost:7200")
    p_gdb.add_argument("--repo", default="himalkg")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(name)s: %(message)s")

    if args.cmd in ("convert", "all"):
        from . import convert
        convert.main()
    if args.cmd in ("link", "all"):
        from . import link
        link.main(refresh=getattr(args, "refresh", False))
    if args.cmd in ("build-owl", "all"):
        from . import owlfiles
        owlfiles.main()
    if args.cmd in ("reason", "all"):
        from . import reason
        reason.main()
    if args.cmd in ("validate", "all"):
        from . import validate
        if not validate.main():
            return 1
    if args.cmd in ("query", "all"):
        from . import query
        query.main(endpoint=getattr(args, "endpoint", None), only=getattr(args, "only", None),
                   federated=not getattr(args, "no_federated", False))
    if args.cmd == "serve":
        from . import server
        server.main(host=args.host, port=args.port, endpoint=args.endpoint)
    if args.cmd == "graphdb":
        from . import graphdb
        graphdb.main(url=args.url, repo=args.repo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
