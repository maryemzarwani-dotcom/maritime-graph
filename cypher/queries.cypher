// =====================================================================
// REQUÊTES CYPHER
// Paramètres (Neo4j Browser) :
//   :param imo => '9300001';
//   :param routeId => 'R1';
//   :param ukc => 0.5;          // marge de sécurité sous quille (m)
//   :param minRisk => 3;        // seuil de risque météo
// =====================================================================

// Q:q1a_global_regulations - Règles globales applicables au navire
MATCH (s:Ship {imo: $imo})-[:SUBJECT_TO]->(r:Regulation)
RETURN s.name AS navire, r.name AS reglementation, r.authority AS autorite,
       r.severity AS severite, r.description AS description
ORDER BY r.severity, r.name

// Q:q1b_constraints_on_route - Contraintes leg par leg pour ce navire sur cette route
MATCH (s:Ship {imo: $imo})
MATCH (:Route {id: $routeId})-[:HAS_LEG]->(l:Leg)
MATCH (l)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port)
CALL {
  WITH l, s
  OPTIONAL MATCH (l)-[:CROSSES]->(z:WeatherZone)
  OPTIONAL MATCH (reg:Regulation)-[:APPLIES_TO]->(z)
    WHERE 'ALL' IN reg.ship_types OR s.type IN reg.ship_types
  RETURN collect(DISTINCT z {.name, .risk_level, .hazard}) AS zones,
         collect(DISTINCT reg {.name, .severity}) AS zone_regulations
}
CALL {
  WITH a, b, s
  OPTIONAL MATCH (preg:Regulation)-[:APPLIES_TO]->(p:Port)
    WHERE p IN [a, b] AND ('ALL' IN preg.ship_types OR s.type IN preg.ship_types)
  RETURN collect(DISTINCT preg {.name, .severity, port: p.name}) AS port_regulations
}
RETURN l.seq AS etape, l.id AS leg, a.name AS depart, b.name AS arrivee,
       l.distance_nm AS distance_nm,
       zones, zone_regulations, port_regulations,
       (a.max_draft >= s.draft + $ukc AND a.max_length >= s.length) AS depart_compatible,
       (b.max_draft >= s.draft + $ukc AND b.max_length >= s.length) AS arrivee_compatible
ORDER BY etape

// Q:q2_compatible_ports - Ports compatibles avec le tirant d'eau et la longueur du navire
MATCH (s:Ship {imo: $imo})
MATCH (p:Port)
WHERE p.max_draft >= s.draft + $ukc
  AND p.max_length >= s.length
RETURN s.name AS navire, p.unlocode AS code, p.name AS port, p.country AS pays,
       round((p.max_draft - s.draft) * 10) / 10 AS marge_tirant_eau_m,
       p.max_length - s.length AS marge_longueur_m
ORDER BY marge_tirant_eau_m DESC

// Q:q2b_incompatible_ports_on_route - Ports de la route qui posent problème (avec raison)
MATCH (s:Ship {imo: $imo})
MATCH (:Route {id: $routeId})-[:HAS_LEG]->(:Leg)-[:DEPARTS_FROM|ARRIVES_AT]->(p:Port)
WITH DISTINCT s, p
WHERE p.max_draft < s.draft + $ukc OR p.max_length < s.length
RETURN p.name AS port,
       CASE WHEN p.max_draft < s.draft + $ukc
            THEN 'Tirant d\'eau insuffisant (' + p.max_draft + ' m < ' + (s.draft + $ukc) + ' m)' END AS raison_tirant_eau,
       CASE WHEN p.max_length < s.length
            THEN 'Longueur excessive (' + s.length + ' m > ' + p.max_length + ' m)' END AS raison_longueur

// Q:q3_sensitive_zones - Zones sensibles (météo >= seuil ou réglementation sévère)
MATCH (z:WeatherZone)
OPTIONAL MATCH (r:Regulation)-[:APPLIES_TO]->(z)
WITH z, collect(r) AS regs
WHERE z.risk_level >= $minRisk OR any(x IN regs WHERE x.severity = 'HIGH')
RETURN z.name AS zone, z.risk_level AS risque_meteo, z.hazard AS danger, z.season AS saison,
       [x IN regs | x.name + ' [' + x.severity + ']'] AS reglementations
ORDER BY risque_meteo DESC

// Q:q3b_sensitive_zones_on_route - Zones sensibles traversées par une route donnée
MATCH (:Route {id: $routeId})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(z:WeatherZone)
OPTIONAL MATCH (r:Regulation)-[:APPLIES_TO]->(z)
WITH z, collect(DISTINCT l.id) AS legs, collect(DISTINCT r.name) AS regs
WHERE z.risk_level >= $minRisk OR size(regs) > 0
RETURN z.name AS zone, z.risk_level AS risque_meteo, z.hazard AS danger, legs, regs
ORDER BY risque_meteo DESC

// Q:q4_speed_limits - Étapes soumises à une limite de vitesse (entrée du modèle d'optimisation)
MATCH (:Route {id: $routeId})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(z:WeatherZone)<-[:APPLIES_TO]-(r:Regulation)
WHERE r.max_speed_kn IS NOT NULL
RETURN l.id AS etape, z.name AS zone, r.name AS reglementation, r.max_speed_kn AS vitesse_max_noeuds
ORDER BY etape
