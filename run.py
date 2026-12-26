"""
Charge le graphe maritime dans Neo4j puis exécute les requêtes.

Installation : pip install neo4j
Usage        : NEO4J_URI=bolt://localhost:7687 NEO4J_USER=neo4j NEO4J_PASSWORD=secret python run.py
Options      : python run.py --no-load      (ne pas recharger les données)
               python run.py --reset        (vider la base avant chargement)
"""
import os
import re
import sys
from pathlib import Path

from neo4j import GraphDatabase

BASE = Path(__file__).parent
PARAMS = {"imo": "9300001", "routeId": "R1", "ukc": 0.5, "minRisk": 3}


def split_statements(text: str):
    """Découpe un fichier .cypher en instructions (séparées par ';')."""
    lines = [l for l in text.splitlines() if not l.strip().startswith("//")]
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


def load_queries(text: str):
    """Lit queries.cypher : chaque requête commence par '// Q:nom - description'."""
    queries = {}
    for m in re.finditer(r"^// Q:(\w+)[^\n]*\n(.*?)(?=^// Q:|\Z)", text, re.S | re.M):
        body = "\n".join(l for l in m.group(2).splitlines() if not l.strip().startswith("//"))
        queries[m.group(1)] = body.strip().rstrip(";")
    return queries


def main():
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    pwd = os.getenv("NEO4J_PASSWORD", "maritime123")

    with GraphDatabase.driver(uri, auth=(user, pwd)) as driver:
        driver.verify_connectivity()
        with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
            if "--reset" in sys.argv:
                session.run("MATCH (n) DETACH DELETE n").consume()
                print("Base vidée.")

            if "--no-load" not in sys.argv:
                for fname in ("graph.cypher", "cruise.cypher"):
                    for stmt in split_statements((BASE / "cypher" / fname).read_text(encoding="utf-8")):
                        session.run(stmt).consume()
                n = session.run("MATCH (n) RETURN count(n) AS n").single()["n"]
                r = session.run("MATCH ()-[r]->() RETURN count(r) AS n").single()["n"]
                print(f"Graphe chargé : {n} noeuds, {r} relations.\n")

            queries = load_queries((BASE / "cypher" / "queries.cypher").read_text(encoding="utf-8"))
            for name, cypher in queries.items():
                print("=" * 80)
                print(name, "| params:", PARAMS)
                print("-" * 80)
                for rec in session.run(cypher, PARAMS):
                    print(dict(rec))
                print()


if __name__ == "__main__":
    main()
