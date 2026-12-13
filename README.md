# Maritime Graph

Modélisation d'un monde maritime sous forme de graphe **Neo4j** : navires, ports, routes, étapes (legs), zones météo et réglementations. Le projet fournit le schéma, un jeu de données illustratif et des requêtes Cypher métier.

> Les données sont fictives/illustratives et ne doivent pas servir à la navigation ou à la conformité réglementaire réelle.

## Modèle

```mermaid
graph LR
  Ship -- ASSIGNED_TO --> Route
  Route -- HAS_LEG --> Leg
  Leg -- DEPARTS_FROM --> Port
  Leg -- ARRIVES_AT --> Port
  Leg -- CROSSES --> WeatherZone
  Ship -- SUBJECT_TO --> Regulation
  Regulation -- APPLIES_TO --> WeatherZone
  Regulation -- APPLIES_TO --> Port
```

| Nœud | Propriétés principales |
|------|------------------------|
| `Ship` | imo, name, type, length, beam, draft, flag |
| `Port` | unlocode, name, country, max_draft, max_length, lat, lon |
| `Route` | id, name |
| `Leg` | id, seq, distance_nm |
| `WeatherZone` | id, name, risk_level (1-5), hazard, season |
| `Regulation` | id, name, authority, scope (GLOBAL/ZONE/PORT), severity, ship_types |

## Démarrage rapide

```bash
# 1. Lancer Neo4j
docker compose up -d          # Browser : http://localhost:7474 (neo4j / maritime123)

# 2. Installer les dépendances
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Charger le graphe et exécuter les requêtes
python run.py --reset
```

Variables d'environnement (voir `.env.example`) : `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`.
Options : `--reset` (vide la base avant chargement), `--no-load` (n'exécute que les requêtes).

## Requêtes (`cypher/queries.cypher`)

| Requête | Question |
|---------|----------|
| `q1a_global_regulations` | Quelles règles globales s'appliquent au navire ? |
| `q1b_constraints_on_route` | Quelles contraintes s'appliquent à ce navire sur cette route (par étape) ? |
| `q2_compatible_ports` | Quels ports sont compatibles avec son tirant d'eau et sa longueur ? |
| `q2b_incompatible_ports_on_route` | Quels ports de la route posent problème, et pourquoi ? |
| `q3_sensitive_zones` | Quelles zones sont sensibles (météo, réglementation) ? |
| `q3b_sensitive_zones_on_route` | Quelles zones sensibles la route traverse-t-elle ? |

Paramètres : `imo`, `routeId`, `ukc` (marge sous quille, m), `minRisk` (seuil de risque météo). Dans Neo4j Browser : `:param imo => '9300001'`.

## Structure

```
.
├── cypher/
│   ├── graph.cypher      # contraintes + données
│   └── queries.cypher    # requêtes métier
├── run.py                # chargement + exécution
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Licence

MIT
