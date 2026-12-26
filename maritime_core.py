"""
Acces aux donnees (Neo4j ou jeu de demonstration) et logique metier du tableau de bord.

Structure commune du graphe en memoire (identique pour Neo4j et la demo) :
  ships, ports, zones, regs : dict id -> proprietes
  regs[id]['zones'], regs[id]['ports'] : cibles de (Regulation)-[:APPLIES_TO]->(...)
  routes[id] = {name, legs:[ids tries]} ; legs[id] = {route, seq, frm, to, nm, window_h, zones}
  assigned[imo] = route_id ; subject_to[imo] = [ids de reglements globaux]
"""
from __future__ import annotations

ECA_IDS = {"REG_MED_ECA", "REG_NS_ECA"}


# ---------------------------------------------------------------- jeu de demonstration
def demo_graph() -> dict:
    ships = {
        "9300001": dict(imo="9300001", name="MV Carthage Star", type="CONTAINER", length=300.0, beam=48.0, draft=14.5, flag="TN"),
        "9300002": dict(imo="9300002", name="MT Tunis Spirit", type="TANKER", length=250.0, beam=44.0, draft=15.0, flag="MT"),
        "9300003": dict(imo="9300003", name="RoRo Sidi Bou Said", type="RORO", length=180.0, beam=28.0, draft=7.0, flag="TN"),
        "9400001": dict(imo="9400001", name="MS Mare Nostrum", type="CRUISE", length=294.0, beam=32.0, draft=8.2, flag="MT",
                        gt=140000, passengers=3500, v_min=12, v_max=22, fuel_coeff=0.000833),
    }
    ports = {p["unlocode"]: p for p in [
        dict(unlocode="TNRDS", name="Radès", country="TN", max_draft=12.0, max_length=330.0, lat=36.80, lon=10.28),
        dict(unlocode="TNGAE", name="La Goulette", country="TN", max_draft=8.0, max_length=200.0, lat=36.82, lon=10.30),
        dict(unlocode="FRMRS", name="Marseille-Fos", country="FR", max_draft=16.0, max_length=400.0, lat=43.30, lon=5.35),
        dict(unlocode="ITGOA", name="Gênes", country="IT", max_draft=14.0, max_length=350.0, lat=44.40, lon=8.93),
        dict(unlocode="ESALG", name="Algésiras", country="ES", max_draft=16.5, max_length=400.0, lat=36.13, lon=-5.44),
        dict(unlocode="NLRTM", name="Rotterdam", country="NL", max_draft=23.0, max_length=500.0, lat=51.95, lon=4.14),
    ]}
    zones = {z["id"]: z for z in [
        dict(id="WZ_SICILY", name="Canal de Sicile", risk_level=3, hazard="Vents forts (sirocco)", season="Toute l'année"),
        dict(id="WZ_LION", name="Golfe du Lion", risk_level=4, hazard="Mistral, tempêtes", season="Oct-Mars"),
        dict(id="WZ_LIGURIA", name="Mer Ligure", risk_level=3, hazard="Coups de vent, houle", season="Oct-Mars"),
        dict(id="WZ_ALBORAN", name="Mer d'Alboran", risk_level=2, hazard="Vent d'est (levante)", season="Toute l'année"),
        dict(id="WZ_GIB", name="Détroit de Gibraltar", risk_level=3, hazard="Trafic dense, courants", season="Toute l'année"),
        dict(id="WZ_BISCAY", name="Golfe de Gascogne", risk_level=5, hazard="Houle et tempêtes", season="Oct-Mars"),
        dict(id="WZ_CHANNEL", name="Manche", risk_level=3, hazard="Brouillard, trafic dense", season="Toute l'année"),
    ]}
    def R(id, name, authority, scope, severity, types, desc, zs=(), ps=(), **extra):
        return dict(id=id, name=name, authority=authority, scope=scope, severity=severity, ship_types=list(types),
                    description=desc, zones=list(zs), ports=list(ps), **extra)
    regs = {r["id"]: r for r in [
        R("REG_SOLAS", "SOLAS", "OMI", "GLOBAL", "HIGH", ["ALL"], "Sécurité de la vie humaine en mer"),
        R("REG_MARPOL6", "MARPOL Annexe VI (plafond soufre)", "OMI", "GLOBAL", "MEDIUM", ["ALL"], "Limite mondiale de soufre dans les combustibles"),
        R("REG_BWM", "Convention Eaux de ballast (BWM)", "OMI", "GLOBAL", "MEDIUM", ["ALL"], "Gestion et traitement des eaux de ballast"),
        R("REG_IBC", "Code IBC (produits chimiques/pétrole)", "OMI", "GLOBAL", "HIGH", ["TANKER"], "Exigences spécifiques aux navires-citernes"),
        R("REG_MED_ECA", "ECA Méditerranée (SOx)", "OMI", "ZONE", "HIGH", ["ALL"], "Zone de contrôle des émissions de soufre",
          zs=["WZ_SICILY", "WZ_LION", "WZ_LIGURIA", "WZ_ALBORAN"]),
        R("REG_NS_ECA", "ECA Mer du Nord / Manche", "OMI", "ZONE", "HIGH", ["ALL"], "Zone de contrôle des émissions SOx/NOx", zs=["WZ_CHANNEL"]),
        R("REG_GIB_TSS", "Dispositif de séparation du trafic - Gibraltar", "OMI", "ZONE", "MEDIUM", ["ALL"], "Respect des voies de circulation obligatoires", zs=["WZ_GIB"]),
        R("REG_BISCAY", "Routage météo recommandé - Gascogne", "Autorité maritime", "ZONE", "MEDIUM", ["ALL"], "Routage conseillé en période de tempêtes", zs=["WZ_BISCAY"]),
        R("REG_CH_PILOT", "Pilotage recommandé pour pétroliers - Manche", "Autorité maritime", "ZONE", "MEDIUM", ["TANKER"], "Recommandation de pilotage", zs=["WZ_CHANNEL"]),
        R("REG_MRS_BERTH", "Raccordement électrique à quai - Marseille", "Port", "PORT", "LOW", ["CONTAINER", "RORO"], "Limitation des émissions à quai", ps=["FRMRS"]),
        R("REG_SPEED_MPA", "Limitation de vitesse - zone marine protégée (illustratif)", "Autorité maritime", "ZONE", "MEDIUM", ["ALL"],
          "Vitesse plafonnée à 16 noeuds", zs=["WZ_LIGURIA"], max_speed_kn=16),
    ]}
    legs_raw = [
        ("L1", "R1", 1, "TNRDS", "FRMRS", 560.0, None, ["WZ_SICILY", "WZ_LION"]),
        ("L2", "R1", 2, "FRMRS", "ESALG", 650.0, None, ["WZ_LION", "WZ_ALBORAN"]),
        ("L3", "R1", 3, "ESALG", "NLRTM", 1600.0, None, ["WZ_GIB", "WZ_BISCAY", "WZ_CHANNEL"]),
        ("L4", "R2", 1, "TNGAE", "ITGOA", 450.0, None, ["WZ_SICILY", "WZ_LIGURIA"]),
        ("L5", "R3", 1, "FRMRS", "ITGOA", 170.0, 13.0, ["WZ_LION", "WZ_LIGURIA"]),
        ("L6", "R3", 2, "ITGOA", "TNRDS", 480.0, 36.0, ["WZ_LIGURIA", "WZ_SICILY"]),
        ("L7", "R3", 3, "TNRDS", "FRMRS", 560.0, 30.0, ["WZ_SICILY", "WZ_LION"]),
    ]
    legs = {i: dict(id=i, route=r, seq=q, frm=a, to=b, nm=nm, window_h=w, zones=zs) for i, r, q, a, b, nm, w, zs in legs_raw}
    routes = {
        "R1": dict(id="R1", name="Tunis - Rotterdam"),
        "R2": dict(id="R2", name="La Goulette - Gênes"),
        "R3": dict(id="R3", name="Croisière Marseille - Gênes - Radès - Marseille"),
    }
    assigned = {"9300001": "R1", "9300002": "R1", "9300003": "R2", "9400001": "R3"}
    g = dict(source="demo", ships=ships, ports=ports, zones=zones, regs=regs, routes=routes, legs=legs, assigned=assigned)
    return _finalize(g)


def _finalize(g: dict) -> dict:
    for rid, r in g["routes"].items():
        r["legs"] = [l["id"] for l in sorted((l for l in g["legs"].values() if l["route"] == rid), key=lambda l: l["seq"])]
    if "subject_to" not in g:
        g["subject_to"] = {imo: [r["id"] for r in g["regs"].values() if r["scope"] == "GLOBAL" and _applicable(r, s)]
                           for imo, s in g["ships"].items()}
    return g


# ---------------------------------------------------------------- lecture Neo4j
def load_neo4j(uri: str, user: str, pwd: str, database: str | None = None) -> dict:
    """Lit le graphe depuis Neo4j (memes structures que demo_graph)."""
    from neo4j import GraphDatabase
    g = dict(source="neo4j", ships={}, ports={}, zones={}, regs={}, routes={}, legs={}, assigned={}, subject_to={})
    with GraphDatabase.driver(uri, auth=(user, pwd)) as drv:
        drv.verify_connectivity()
        with drv.session(database=database) as s:
            for r in s.run("MATCH (n:Ship) RETURN properties(n) AS p"):
                g["ships"][r["p"]["imo"]] = dict(r["p"])
            for r in s.run("MATCH (n:Port) RETURN properties(n) AS p"):
                g["ports"][r["p"]["unlocode"]] = dict(r["p"])
            for r in s.run("MATCH (n:WeatherZone) RETURN properties(n) AS p"):
                g["zones"][r["p"]["id"]] = dict(r["p"])
            for r in s.run("MATCH (n:Regulation) RETURN properties(n) AS p"):
                reg = dict(r["p"]); reg["zones"] = []; reg["ports"] = []
                g["regs"][reg["id"]] = reg
            for r in s.run("MATCH (r:Regulation)-[:APPLIES_TO]->(t) RETURN r.id AS rid, labels(t) AS lab, coalesce(t.id, t.unlocode) AS tid"):
                g["regs"][r["rid"]]["zones" if "WeatherZone" in r["lab"] else "ports"].append(r["tid"])
            for r in s.run("MATCH (n:Route) RETURN n.id AS id, n.name AS name"):
                g["routes"][r["id"]] = dict(id=r["id"], name=r["name"])
            q = ("MATCH (r:Route)-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(a:Port) "
                 "MATCH (l)-[:ARRIVES_AT]->(b:Port) OPTIONAL MATCH (l)-[:CROSSES]->(z:WeatherZone) "
                 "RETURN r.id AS route, properties(l) AS l, a.unlocode AS frm, b.unlocode AS to, collect(z.id) AS zones")
            for r in s.run(q):
                l = r["l"]
                g["legs"][l["id"]] = dict(id=l["id"], route=r["route"], seq=l.get("seq", 0), frm=r["frm"], to=r["to"],
                                          nm=l.get("distance_nm", 0.0), window_h=l.get("window_h"), zones=list(r["zones"]))
            for r in s.run("MATCH (s:Ship)-[:ASSIGNED_TO]->(r:Route) RETURN s.imo AS imo, r.id AS rid"):
                g["assigned"][r["imo"]] = r["rid"]
            for imo in g["ships"]:
                g["subject_to"][imo] = []
            for r in s.run("MATCH (s:Ship)-[:SUBJECT_TO]->(r:Regulation) RETURN s.imo AS imo, r.id AS rid"):
                g["subject_to"][r["imo"]].append(r["rid"])
    return _finalize(g)


# ---------------------------------------------------------------- logique metier
def _applicable(reg: dict, ship: dict) -> bool:
    return "ALL" in reg["ship_types"] or ship["type"] in reg["ship_types"]


def port_status(port: dict, ship: dict, ukc: float) -> dict:
    need = ship["draft"] + ukc
    draft_ok = port["max_draft"] >= need
    length_ok = port["max_length"] >= ship["length"]
    reasons = []
    if not draft_ok:
        reasons.append(f"tirant d'eau insuffisant ({port['max_draft']:g} m < {need:g} m)")
    if not length_ok:
        reasons.append(f"longueur excessive ({ship['length']:g} m > {port['max_length']:g} m)")
    return dict(ok=draft_ok and length_ok, reasons=reasons,
                margin_draft=round(port["max_draft"] - ship["draft"], 1),
                margin_length=round(port["max_length"] - ship["length"], 1))


def global_regs(g: dict, imo: str) -> list[dict]:
    return [g["regs"][i] for i in g["subject_to"].get(imo, []) if i in g["regs"]]


def compatible_ports(g: dict, imo: str, ukc: float) -> list[dict]:
    ship = g["ships"][imo]
    rows = []
    for p in g["ports"].values():
        st = port_status(p, ship, ukc)
        rows.append(dict(code=p["unlocode"], port=p["name"], pays=p["country"], tirant_eau_max=p["max_draft"],
                         longueur_max=p["max_length"], marge_tirant_eau=st["margin_draft"], marge_longueur=st["margin_length"],
                         compatible=st["ok"], raison="; ".join(st["reasons"])))
    return sorted(rows, key=lambda r: (not r["compatible"], -r["marge_tirant_eau"]))


def zone_regs(g: dict, zone_id: str, ship: dict) -> list[dict]:
    return [r for r in g["regs"].values() if zone_id in r["zones"] and _applicable(r, ship)]


def leg_speed_cap(g: dict, leg: dict, ship: dict):
    caps = [r["max_speed_kn"] for z in leg["zones"] for r in zone_regs(g, z, ship) if r.get("max_speed_kn")]
    return min(caps) if caps else None


def route_table(g: dict, imo: str, route_id: str, ukc: float) -> list[dict]:
    ship = g["ships"][imo]
    rows = []
    for lid in g["routes"][route_id]["legs"]:
        l = g["legs"][lid]
        a, b = g["ports"][l["frm"]], g["ports"][l["to"]]
        zs = [g["zones"][z] for z in l["zones"]]
        regs = {r["id"]: r for z in l["zones"] for r in zone_regs(g, z, ship)}
        port_regs = {r["id"]: r for p in (a, b) for r in g["regs"].values()
                     if p["unlocode"] in r["ports"] and _applicable(r, ship)}
        sa, sb = port_status(a, ship, ukc), port_status(b, ship, ukc)
        rows.append(dict(leg=lid, seq=l["seq"], depart=a["name"], arrivee=b["name"], distance_nm=l["nm"], fenetre_h=l["window_h"],
                         zones=zs, risk_max=max((z["risk_level"] for z in zs), default=0),
                         zone_regs=list(regs.values()), port_regs=list(port_regs.values()),
                         vitesse_max=leg_speed_cap(g, l, ship), depart_ok=sa["ok"], arrivee_ok=sb["ok"],
                         depart_raison="; ".join(sa["reasons"]), arrivee_raison="; ".join(sb["reasons"]),
                         frm=l["frm"], to=l["to"]))
    return rows


def sensitive_zones(g: dict, imo: str, route_id: str, min_risk: int) -> list[dict]:
    ship = g["ships"][imo]
    seen = {}
    for lid in g["routes"][route_id]["legs"]:
        for zid in g["legs"][lid]["zones"]:
            z = g["zones"][zid]
            regs = zone_regs(g, zid, ship)
            d = seen.setdefault(zid, dict(zone=z["name"], risque=z["risk_level"], danger=z["hazard"], saison=z.get("season", ""),
                                          etapes=[], reglementations=[r["name"] for r in regs], severe=any(r["severity"] == "HIGH" for r in regs)))
            d["etapes"].append(lid)
    rows = [d for d in seen.values() if d["risque"] >= min_risk or d["reglementations"]]
    return sorted(rows, key=lambda d: -d["risque"])


def alerts(g: dict, imo: str, route_id: str, ukc: float, min_risk: int) -> list[tuple[str, str]]:
    ship, out = g["ships"][imo], []
    rows = route_table(g, imo, route_id, ukc)
    flagged = set()
    for r in rows:
        for ok, code, name, why in ((r["depart_ok"], r["frm"], r["depart"], r["depart_raison"]),
                                    (r["arrivee_ok"], r["to"], r["arrivee"], r["arrivee_raison"])):
            if not ok and code not in flagged:
                flagged.add(code); out.append(("error", f"Port incompatible : {name} ({why})"))
        l = g["legs"][r["leg"]]
        if l.get("window_h"):
            need = l["nm"] / l["window_h"]
            vmax = min(filter(None, [ship.get("v_max"), r["vitesse_max"]]), default=None)
            if vmax is not None and need > vmax:
                out.append(("error", f"Étape {r['leg']} : horaire intenable ({need:.1f} nœuds requis > {vmax:g} nœuds autorisés)"))
        if r["vitesse_max"]:
            out.append(("info", f"Étape {r['leg']} ({r['depart']} - {r['arrivee']}) : vitesse limitée à {r['vitesse_max']:g} nœuds"))
    for z in sensitive_zones(g, imo, route_id, min_risk):
        if z["risque"] >= 4:
            out.append(("warning", f"Risque météo élevé : {z['zone']} (niveau {z['risque']}/5) - {z['danger']}"))
        if z["severe"]:
            out.append(("warning", f"Réglementation sévère sur {z['zone']} : {', '.join(z['reglementations'])}"))
    order = {"error": 0, "warning": 1, "info": 2}
    return sorted(set(out), key=lambda a: order[a[0]])


def opt_input(g: dict, imo: str, route_id: str):
    """Donnees d'entree du modele d'optimisation, ou (None, raison)."""
    ship = g["ships"][imo]
    need = [k for k in ("v_min", "v_max", "fuel_coeff") if ship.get(k) is None]
    if need:
        return None, f"Le navire {ship['name']} n'a pas de modèle de consommation (propriétés manquantes : {', '.join(need)})."
    legs = []
    for lid in g["routes"][route_id]["legs"]:
        l = g["legs"][lid]
        if not l.get("window_h"):
            return None, f"L'étape {lid} n'a pas de fenêtre horaire (window_h) : l'optimisation des vitesses nécessite un horaire d'escales."
        zones = [g["zones"][z] for z in l["zones"]]
        legs.append(dict(id=lid, frm=l["frm"], to=l["to"], nm=l["nm"], window_h=l["window_h"],
                         risks=[z["risk_level"] for z in zones] or [1], cap=leg_speed_cap(g, l, ship),
                         eca=any(r["id"] in ECA_IDS for z in l["zones"] for r in zone_regs(g, z, ship))))
    return dict(ship=dict(ship), legs=legs), ""
