// =====================================================================
// EXTENSION : paquebot + itinéraire de croisière + règle de vitesse
// À charger APRÈS graph.cypher (idempotent : MERGE partout).
// Données illustratives.
// =====================================================================

// ---------- Paquebot ----------
MERGE (s:Ship {imo:'9400001'})
SET s += {name:'MS Mare Nostrum', type:'CRUISE', length:294.0, beam:32.0, draft:8.2, flag:'MT',
          gt:140000, passengers:3500, v_min:12, v_max:22, fuel_coeff:0.000833};

// ---------- Règle de vitesse en zone protégée (contrainte pour l'optimisation) ----------
MERGE (r:Regulation {id:'REG_SPEED_MPA'})
SET r += {name:'Limitation de vitesse - zone marine protégée (illustratif)', authority:'Autorité maritime',
          scope:'ZONE', severity:'MEDIUM', ship_types:['ALL'], max_speed_kn:16,
          description:'Vitesse plafonnée à 16 noeuds'};

MATCH (r:Regulation {id:'REG_SPEED_MPA'}), (z:WeatherZone {id:'WZ_LIGURIA'})
MERGE (r)-[:APPLIES_TO]->(z);

// ---------- Règles globales applicables au paquebot ----------
MATCH (s:Ship {imo:'9400001'}), (r:Regulation {scope:'GLOBAL'})
WHERE 'ALL' IN r.ship_types OR s.type IN r.ship_types
MERGE (s)-[:SUBJECT_TO]->(r);

// ---------- Route de croisière : Marseille - Gênes - Radès - Marseille ----------
MERGE (rt:Route {id:'R3'}) SET rt.name = 'Croisière Marseille - Gênes - Radès - Marseille';

// window_h = durée maximale (heures) de l'étape imposée par l'horaire des escales
UNWIND [
  {id:'L5', seq:1, from:'FRMRS', to:'ITGOA', nm:170.0, window_h:13.0, zones:['WZ_LION','WZ_LIGURIA']},
  {id:'L6', seq:2, from:'ITGOA', to:'TNRDS', nm:480.0, window_h:36.0, zones:['WZ_LIGURIA','WZ_SICILY']},
  {id:'L7', seq:3, from:'TNRDS', to:'FRMRS', nm:560.0, window_h:30.0, zones:['WZ_SICILY','WZ_LION']}
] AS l
MATCH (r:Route {id:'R3'})
MATCH (a:Port {unlocode: l.from})
MATCH (b:Port {unlocode: l.to})
MERGE (g:Leg {id: l.id}) SET g.seq = l.seq, g.distance_nm = l.nm, g.window_h = l.window_h
MERGE (r)-[:HAS_LEG]->(g)
MERGE (g)-[:DEPARTS_FROM]->(a)
MERGE (g)-[:ARRIVES_AT]->(b)
WITH g, l
UNWIND l.zones AS zid
MATCH (z:WeatherZone {id: zid})
MERGE (g)-[:CROSSES]->(z);

MATCH (s:Ship {imo:'9400001'}), (r:Route {id:'R3'})
MERGE (s)-[:ASSIGNED_TO]->(r);
