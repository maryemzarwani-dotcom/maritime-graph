"""
Optimisation vitesse / consommation / horaires / confort pour une croisiere.
Solveur : OR-Tools CP-SAT.  Donnees : graphe Neo4j (load_from_neo4j) ou jeu embarque (DEMO).

Modele (une vitesse v_l par etape l, choisie parmi des paliers entiers en noeuds) :
  carburant_l  = a * v^2 * d_l                (loi cubique : puissance ~ v^3, duree d/v)
  duree_l      = d_l / v                      doit verifier  duree_l <= fenetre_l  (horaires)
  inconfort_l  = risque_l * (v/18)^2 * duree_l (exposition x severite des mouvements)
  escale_l     = min(3 h, fenetre_l - duree_l) (temps a terre gagne par une arrivee anticipee)
  v <= limite imposee par la reglementation de zone (APPLIES_TO), v_min <= v <= v_max navire
  min  w_f * cout_carburant + w_c * c_D * inconfort - w_s * V * temps_a_terre   (sous plafond CO2 optionnel)
Parametres economiques ILLUSTRATIFS : a remplacer par des valeurs reelles.
"""
from ortools.sat.python import cp_model

CO2_PER_T_FUEL = 3.114          # t CO2 / t carburant
PRICE_STD, PRICE_ECA = 650.0, 750.0   # $/t (carburant conforme en zone ECA plus cher)
C_DISCOMFORT = 150.0            # $ par unite d'inconfort
V_SHORE = 10000.0               # $ par heure a terre gagnee (proxy satisfaction / revenus d'escale)
SHORE_CAP_H = 3.0

DEMO = {
    "ship": dict(name="MS Mare Nostrum", type="CRUISE", length=294, draft=8.2,
                 passengers=3500, v_min=12, v_max=22, fuel_coeff=8.33e-4),
    "legs": [
        dict(id="L5", frm="FRMRS", to="ITGOA", nm=170, window_h=13, risks=[4, 3], cap=16, eca=True),
        dict(id="L6", frm="ITGOA", to="TNRDS", nm=480, window_h=36, risks=[3, 3], cap=16, eca=True),
        dict(id="L7", frm="TNRDS", to="FRMRS", nm=560, window_h=30, risks=[3, 4], cap=None, eca=True),
    ],
}

SCENARIOS = {                       # (w_carburant, w_confort, w_temps_a_terre)
    "Eco":        (1.0, 0.5, 0.0),
    "Equilibre":  (1.0, 1.0, 1.0),
    "Escales":    (0.4, 2.0, 2.0),
}

def load_from_neo4j(uri, user, pwd, imo="9400001", route_id="R3"):
    """Construit les donnees d'entree depuis Neo4j (non teste ici : a valider sur votre base)."""
    from neo4j import GraphDatabase
    q = """
    MATCH (s:Ship {imo:$imo})
    MATCH (:Route {id:$route})-[:HAS_LEG]->(l:Leg)
    MATCH (l)-[:DEPARTS_FROM]->(a:Port), (l)-[:ARRIVES_AT]->(b:Port)
    OPTIONAL MATCH (l)-[:CROSSES]->(z:WeatherZone)
    OPTIONAL MATCH (r:Regulation)-[:APPLIES_TO]->(z)
    RETURN s {.*} AS ship, l.id AS id, l.seq AS seq, a.unlocode AS frm, b.unlocode AS to,
           l.distance_nm AS nm, l.window_h AS window_h,
           collect(DISTINCT z.risk_level) AS risks,
           [x IN collect(DISTINCT r.max_speed_kn) WHERE x IS NOT NULL] AS caps,
           'REG_MED_ECA' IN collect(DISTINCT r.id) AS eca
    ORDER BY seq
    """
    with GraphDatabase.driver(uri, auth=(user, pwd)) as d, d.session() as ses:
        rows = list(ses.run(q, imo=imo, route=route_id))
    legs = [dict(id=r["id"], frm=r["frm"], to=r["to"], nm=r["nm"], window_h=r["window_h"],
                 risks=r["risks"], cap=min(r["caps"]) if r["caps"] else None, eca=r["eca"]) for r in rows]
    return {"ship": dict(rows[0]["ship"]), "legs": legs}

def leg_options(ship, leg):
    """Paliers de vitesse admissibles + indicateurs de chaque palier."""
    risk = sum(leg["risks"]) / len(leg["risks"])
    price = PRICE_ECA if leg["eca"] else PRICE_STD
    out = []
    for v in range(ship["v_min"], ship["v_max"] + 1):
        if leg["cap"] and v > leg["cap"]:
            continue
        hours = leg["nm"] / v
        if hours > leg["window_h"]:
            continue
        fuel = ship["fuel_coeff"] * v ** 2 * leg["nm"]
        out.append(dict(v=v, hours=hours, fuel_t=fuel, fuel_cost=fuel * price, co2_t=fuel * CO2_PER_T_FUEL,
                        discomfort=risk * (v / 18) ** 2 * hours,
                        shore_h=min(SHORE_CAP_H, leg["window_h"] - hours)))
    return out

def solve(data, weights, co2_cap_t=None):
    wf, wc, ws = weights
    ship, legs = data["ship"], data["legs"]
    opts = [leg_options(ship, l) for l in legs]
    if any(not o for o in opts):
        return None        # etape infaisable (fenetre trop courte ou limite de vitesse trop basse)
    m = cp_model.CpModel()
    x = [[m.NewBoolVar(f"x{i}_{k}") for k in range(len(o))] for i, o in enumerate(opts)]
    for row in x:
        m.AddExactlyOne(row)
    if co2_cap_t is not None:
        m.Add(sum(int(round(o["co2_t"] * 1000)) * x[i][k] for i, os_ in enumerate(opts) for k, o in enumerate(os_))
              <= int(co2_cap_t * 1000))
    def cost(o):
        return int(round(100 * (wf * o["fuel_cost"] + wc * C_DISCOMFORT * o["discomfort"] - ws * V_SHORE * o["shore_h"])))
    m.Minimize(sum(cost(o) * x[i][k] for i, os_ in enumerate(opts) for k, o in enumerate(os_)))
    s = cp_model.CpSolver()
    if s.Solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    ch = [opts[i][next(k for k in range(len(opts[i])) if s.Value(x[i][k]))] for i in range(len(legs))]
    return dict(speeds=[c["v"] for c in ch], hours=sum(c["hours"] for c in ch),
                fuel_t=sum(c["fuel_t"] for c in ch), fuel_cost=sum(c["fuel_cost"] for c in ch),
                co2_t=sum(c["co2_t"] for c in ch), discomfort=sum(c["discomfort"] for c in ch),
                shore_h=sum(c["shore_h"] for c in ch),
                legs=[dict(leg=legs[i]["id"], **c) for i, c in enumerate(ch)])

if __name__ == "__main__":
    data = DEMO
    print("Navire :", data["ship"]["name"])
    print(f"{'Scenario':<11}{'Vitesses (kn)':<16}{'Duree h':>8}{'Carb. t':>9}{'Cout k$':>9}{'CO2 t':>8}{'Inconfort':>10}{'A terre h':>10}")
    for name, w in SCENARIOS.items():
        r = solve(data, w)
        print(f"{name:<11}{str(r['speeds']):<16}{r['hours']:>8.1f}{r['fuel_t']:>9.0f}{r['fuel_cost']/1000:>9.0f}"
              f"{r['co2_t']:>8.0f}{r['discomfort']:>10.0f}{r['shore_h']:>10.1f}")
