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
python run.py --reset          # charge graph.cypher + cruise.cypher
python optimize.py             # optimisation vitesse/consommation/horaires (3 scénarios)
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

## Tableau de bord (Streamlit)

```bash
pip install -r requirements.txt
streamlit run app.py
```

L'application lit le graphe dans Neo4j si des identifiants sont fournis (`.streamlit/secrets.toml`, voir `.streamlit/secrets.toml.example`, ou variables `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`). Sinon, ou si Neo4j est injoignable, elle bascule sur un jeu de données de démonstration identique à `cypher/*.cypher`.

Onglets : fiche navire, carte des routes et escales, alertes et contraintes (météo, réglementation, ports), ports compatibles, optimisation (scénarios comparés + scénario personnalisé avec plafond de CO2), description du modèle.

### Déploiement en ligne (URL consultable à distance)

1. Créer une base gratuite sur [Neo4j Aura](https://neo4j.com/cloud/platform/aura-graph-database/) et noter l'URI et le mot de passe.
2. Charger les données dans Aura depuis votre PC :
   ```powershell
   $env:NEO4J_URI="neo4j+s://<id>.databases.neo4j.io"; $env:NEO4J_USER="<NEO4J_USERNAME>"; $env:NEO4J_PASSWORD="<mot-de-passe>"; $env:NEO4J_DATABASE="<NEO4J_DATABASE>"
   python run.py --reset
   ```
3. Pousser le dépôt sur GitHub, puis sur [share.streamlit.io](https://share.streamlit.io) : *Create app* → dépôt `maritime-graph`, branche `main`, fichier principal `app.py`.
4. Dans *Advanced settings* → *Secrets*, coller :
   ```toml
   [neo4j]
   uri = "neo4j+s://<id>.databases.neo4j.io"
   user = "<NEO4J_USERNAME du fichier Aura>"
   password = "<NEO4J_PASSWORD du fichier Aura>"
   database = "<NEO4J_DATABASE du fichier Aura>"
   ```
5. Déployer : l'URL `https://<nom>.streamlit.app` est celle à remettre.

## Paquebot et optimisation

`cypher/cruise.cypher` ajoute un paquebot (MS Mare Nostrum, 3 500 passagers), la croisière Marseille - Gênes - Radès - Marseille et une limite de vitesse en zone protégée. `optimize.py` (OR-Tools CP-SAT) choisit la vitesse de chaque étape pour arbitrer carburant, confort et temps à terre, sous contraintes d'horaires et de réglementation. Trois scénarios sont comparés (Éco, Équilibré, Escales). Les paramètres économiques sont illustratifs ; `load_from_neo4j()` lit les entrées dans le graphe (à valider sur votre base).

## Structure

```
.
├── cypher/
│   ├── graph.cypher      # contraintes + données
│   ├── cruise.cypher     # paquebot + croisière + limite de vitesse
│   └── queries.cypher    # requêtes métier
├── run.py                # chargement + exécution
├── optimize.py           # modèle d'optimisation (OR-Tools)
├── maritime_core.py      # accès aux données + logique métier
├── app.py                # tableau de bord Streamlit
├── .streamlit/           # thème + exemple de secrets
├── docs/poster_maritime_graph.pdf
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## Licence

MIT
