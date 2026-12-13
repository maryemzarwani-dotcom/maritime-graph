// =====================================================================
// GRAPHE MARITIME - Schéma + données (Neo4j 5.x)
// Données illustratives : à remplacer par des données réelles.
// Modèle :
//   (Leg)-[:DEPARTS_FROM]->(Port)      (Leg)-[:ARRIVES_AT]->(Port)
//   (Leg)-[:CROSSES]->(WeatherZone)
//   (Ship)-[:SUBJECT_TO]->(Regulation)       règles globales (scope = GLOBAL)
//   (Regulation)-[:APPLIES_TO]->(WeatherZone|Port)   règles localisées
//   Relations de structure : (Route)-[:HAS_LEG]->(Leg), (Ship)-[:ASSIGNED_TO]->(Route)
// =====================================================================

// ---------- 1. Contraintes d'unicité ----------
CREATE CONSTRAINT ship_imo IF NOT EXISTS FOR (n:Ship) REQUIRE n.imo IS UNIQUE;
CREATE CONSTRAINT port_code IF NOT EXISTS FOR (n:Port) REQUIRE n.unlocode IS UNIQUE;
CREATE CONSTRAINT route_id IF NOT EXISTS FOR (n:Route) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT leg_id IF NOT EXISTS FOR (n:Leg) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT zone_id IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT reg_id IF NOT EXISTS FOR (n:Regulation) REQUIRE n.id IS UNIQUE;

// ---------- 2. Navires ----------
UNWIND [
  {imo:'9300001', name:'MV Carthage Star',  type:'CONTAINER', length:300.0, beam:48.0, draft:14.5, flag:'TN'},
  {imo:'9300002', name:'MT Tunis Spirit',   type:'TANKER',    length:250.0, beam:44.0, draft:15.0, flag:'MT'},
  {imo:'9300003', name:'RoRo Sidi Bou Said',type:'RORO',      length:180.0, beam:28.0, draft:7.0,  flag:'TN'}
] AS s
MERGE (n:Ship {imo: s.imo}) SET n += s;

// ---------- 3. Ports (limites physiques) ----------
UNWIND [
  {unlocode:'TNRDS', name:'Radès',        country:'TN', max_draft:12.0, max_length:330.0, lat:36.80, lon:10.28},
  {unlocode:'TNGAE', name:'La Goulette',  country:'TN', max_draft:8.0,  max_length:200.0, lat:36.82, lon:10.30},
  {unlocode:'FRMRS', name:'Marseille-Fos',country:'FR', max_draft:16.0, max_length:400.0, lat:43.30, lon:5.35},
  {unlocode:'ITGOA', name:'Gênes',        country:'IT', max_draft:14.0, max_length:350.0, lat:44.40, lon:8.93},
  {unlocode:'ESALG', name:'Algésiras',    country:'ES', max_draft:16.5, max_length:400.0, lat:36.13, lon:-5.44},
  {unlocode:'NLRTM', name:'Rotterdam',    country:'NL', max_draft:23.0, max_length:500.0, lat:51.95, lon:4.14}
] AS p
MERGE (n:Port {unlocode: p.unlocode}) SET n += p;

// ---------- 4. Zones météo / sensibles ----------
UNWIND [
  {id:'WZ_SICILY',  name:'Canal de Sicile',        risk_level:3, hazard:'Vents forts (sirocco)',     season:'Toute année'},
  {id:'WZ_LION',    name:'Golfe du Lion',          risk_level:4, hazard:'Mistral, tempêtes',         season:'Oct-Mars'},
  {id:'WZ_LIGURIA', name:'Mer Ligure',             risk_level:3, hazard:'Coups de vent, houle',      season:'Oct-Mars'},
  {id:'WZ_ALBORAN', name:'Mer d\'Alboran',         risk_level:2, hazard:'Vent d\'est (levante)',     season:'Toute année'},
  {id:'WZ_GIB',     name:'Détroit de Gibraltar',   risk_level:3, hazard:'Trafic dense, courants',    season:'Toute année'},
  {id:'WZ_BISCAY',  name:'Golfe de Gascogne',      risk_level:5, hazard:'Houle et tempêtes',         season:'Oct-Mars'},
  {id:'WZ_CHANNEL', name:'Manche',                 risk_level:3, hazard:'Brouillard, trafic dense',  season:'Toute année'}
] AS z
MERGE (n:WeatherZone {id: z.id}) SET n += z;

// ---------- 5. Réglementations ----------
// scope = GLOBAL : s'applique au navire selon son type (ship_types)
// scope = ZONE / PORT : s'applique via APPLIES_TO
UNWIND [
  {id:'REG_SOLAS',  name:'SOLAS',                              authority:'OMI', scope:'GLOBAL', severity:'HIGH',   ship_types:['ALL'],
   description:'Sécurité de la vie humaine en mer'},
  {id:'REG_MARPOL6',name:'MARPOL Annexe VI (plafond soufre)',  authority:'OMI', scope:'GLOBAL', severity:'MEDIUM', ship_types:['ALL'],
   description:'Limite mondiale de soufre dans les combustibles'},
  {id:'REG_BWM',    name:'Convention Eaux de ballast (BWM)',   authority:'OMI', scope:'GLOBAL', severity:'MEDIUM', ship_types:['ALL'],
   description:'Gestion et traitement des eaux de ballast'},
  {id:'REG_IBC',    name:'Code IBC (produits chimiques/pétrole)',authority:'OMI',scope:'GLOBAL', severity:'HIGH',   ship_types:['TANKER'],
   description:'Exigences spécifiques aux navires-citernes'},
  {id:'REG_MED_ECA',name:'ECA Méditerranée (SOx)',             authority:'OMI', scope:'ZONE',   severity:'HIGH',   ship_types:['ALL'],
   description:'Zone de contrôle des émissions de soufre'},
  {id:'REG_NS_ECA', name:'ECA Mer du Nord / Manche',           authority:'OMI', scope:'ZONE',   severity:'HIGH',   ship_types:['ALL'],
   description:'Zone de contrôle des émissions SOx/NOx'},
  {id:'REG_GIB_TSS',name:'Dispositif de séparation du trafic - Gibraltar',authority:'OMI',scope:'ZONE',severity:'MEDIUM',ship_types:['ALL'],
   description:'Respect des voies de circulation obligatoires'},
  {id:'REG_BISCAY', name:'Routage météo recommandé - Gascogne',authority:'Autorité maritime',scope:'ZONE',severity:'MEDIUM',ship_types:['ALL'],
   description:'Routage conseillé en période de tempêtes'},
  {id:'REG_CH_PILOT',name:'Pilotage recommandé pour pétroliers - Manche',authority:'Autorité maritime',scope:'ZONE',severity:'MEDIUM',ship_types:['TANKER'],
   description:'Recommandation de pilotage'},
  {id:'REG_MRS_BERTH',name:'Raccordement électrique à quai - Marseille',authority:'Port',scope:'PORT',severity:'LOW',ship_types:['CONTAINER','RORO'],
   description:'Limitation des émissions à quai'}
] AS r
MERGE (n:Regulation {id: r.id}) SET n += r;

// ---------- 6. Applicabilité des règlements (APPLIES_TO) ----------
UNWIND [
  {reg:'REG_MED_ECA',  targets:['WZ_SICILY','WZ_LION','WZ_LIGURIA','WZ_ALBORAN']},
  {reg:'REG_NS_ECA',   targets:['WZ_CHANNEL']},
  {reg:'REG_GIB_TSS',  targets:['WZ_GIB']},
  {reg:'REG_BISCAY',   targets:['WZ_BISCAY']},
  {reg:'REG_CH_PILOT', targets:['WZ_CHANNEL']}
] AS m
MATCH (r:Regulation {id: m.reg})
UNWIND m.targets AS zid
MATCH (z:WeatherZone {id: zid})
MERGE (r)-[:APPLIES_TO]->(z);

MATCH (r:Regulation {id:'REG_MRS_BERTH'}), (p:Port {unlocode:'FRMRS'})
MERGE (r)-[:APPLIES_TO]->(p);

// ---------- 7. Navires -> règles globales (SUBJECT_TO) ----------
MATCH (s:Ship), (r:Regulation {scope:'GLOBAL'})
WHERE 'ALL' IN r.ship_types OR s.type IN r.ship_types
MERGE (s)-[:SUBJECT_TO]->(r);

// ---------- 8. Routes ----------
UNWIND [
  {id:'R1', name:'Tunis - Rotterdam'},
  {id:'R2', name:'La Goulette - Gênes'}
] AS r
MERGE (n:Route {id: r.id}) SET n += r;

// ---------- 9. Legs : DEPARTS_FROM / ARRIVES_AT / CROSSES ----------
UNWIND [
  {id:'L1', route:'R1', seq:1, from:'TNRDS', to:'FRMRS', nm:560.0,  zones:['WZ_SICILY','WZ_LION']},
  {id:'L2', route:'R1', seq:2, from:'FRMRS', to:'ESALG', nm:650.0,  zones:['WZ_LION','WZ_ALBORAN']},
  {id:'L3', route:'R1', seq:3, from:'ESALG', to:'NLRTM', nm:1600.0, zones:['WZ_GIB','WZ_BISCAY','WZ_CHANNEL']},
  {id:'L4', route:'R2', seq:1, from:'TNGAE', to:'ITGOA', nm:450.0,  zones:['WZ_SICILY','WZ_LIGURIA']}
] AS l
MATCH (r:Route {id: l.route})
MATCH (a:Port {unlocode: l.from})
MATCH (b:Port {unlocode: l.to})
MERGE (g:Leg {id: l.id}) SET g.seq = l.seq, g.distance_nm = l.nm
MERGE (r)-[:HAS_LEG]->(g)
MERGE (g)-[:DEPARTS_FROM]->(a)
MERGE (g)-[:ARRIVES_AT]->(b)
WITH g, l
UNWIND l.zones AS zid
MATCH (z:WeatherZone {id: zid})
MERGE (g)-[:CROSSES]->(z);

// ---------- 10. Affectation navire -> route ----------
UNWIND [
  {imo:'9300001', route:'R1'},
  {imo:'9300002', route:'R1'},
  {imo:'9300003', route:'R2'}
] AS a
MATCH (s:Ship {imo: a.imo}), (r:Route {id: a.route})
MERGE (s)-[:ASSIGNED_TO]->(r);
