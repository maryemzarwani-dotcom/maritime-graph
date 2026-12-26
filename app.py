"""Tableau de bord d'aide a la navigation maritime : graphe Neo4j + optimisation OR-Tools."""
import math
import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import maritime_core as mc
import optimize as opt

st.set_page_config(page_title="Aide à la navigation - paquebot", page_icon="🚢", layout="wide")

RISK_COLORS = {0: "#9AA5B1", 1: "#4CAF50", 2: "#8BC34A", 3: "#F2C230", 4: "#F28C28", 5: "#D64545"}
SCEN_LABELS = {"Eco": "Éco", "Equilibre": "Équilibré", "Escales": "Escales"}


# ------------------------------------------------------------------ données
def neo4j_conf():
    try:
        s = st.secrets["neo4j"]
        return s["uri"], s["user"], s["password"], s.get("database")
    except Exception:
        pass
    if os.getenv("NEO4J_URI"):
        return (os.getenv("NEO4J_URI"), os.getenv("NEO4J_USER", "neo4j"), os.getenv("NEO4J_PASSWORD", ""),
                os.getenv("NEO4J_DATABASE") or None)
    return None


@st.cache_data(ttl=300, show_spinner="Lecture du graphe Neo4j...")
def graph_from_neo4j(uri, user, pwd, database=None):
    return mc.load_neo4j(uri, user, pwd, database)


@st.cache_data(show_spinner=False)
def run_solve(data, weights, cap):
    return opt.solve(data, weights, cap)


st.sidebar.title("🚢 Aide à la navigation")
conf = neo4j_conf()
options = ["Données de démonstration"] + (["Neo4j"] if conf else [])
source = st.sidebar.radio("Source des données", options, index=len(options) - 1)
g = None
if source == "Neo4j":
    try:
        g = graph_from_neo4j(*conf)
    except Exception as e:  # connexion impossible -> demo
        st.sidebar.error(f"Neo4j indisponible, bascule sur la démo. ({type(e).__name__})")
if g is None:
    g = mc.demo_graph()
if not g["ships"] or not g["routes"]:
    st.error("Le graphe est vide : chargez d'abord cypher/graph.cypher et cypher/cruise.cypher.")
    st.stop()
st.sidebar.caption(f"Source active : **{'Neo4j' if g['source'] == 'neo4j' else 'démonstration (embarquée)'}** "
                   f"- {len(g['ships'])} navires, {len(g['ports'])} ports, {len(g['routes'])} routes")

ship_ids = sorted(g["ships"], key=lambda i: (g["ships"][i]["type"] != "CRUISE", g["ships"][i]["name"]))
imo = st.sidebar.selectbox("Navire", ship_ids, format_func=lambda i: f"{g['ships'][i]['name']} ({g['ships'][i]['type']})")
ship = g["ships"][imo]
route_ids = list(g["routes"])
default_route = g["assigned"].get(imo, route_ids[0])
rid = st.sidebar.selectbox("Route", route_ids, index=route_ids.index(default_route) if default_route in route_ids else 0,
                           format_func=lambda r: f"{r} - {g['routes'][r]['name']}")
ukc = st.sidebar.slider("Marge sous quille (m)", 0.0, 2.0, 0.5, 0.1)
min_risk = st.sidebar.slider("Seuil de risque météo", 1, 5, 3)

rows = mc.route_table(g, imo, rid, ukc)
zones_sens = mc.sensitive_zones(g, imo, rid, min_risk)
alert_list = mc.alerts(g, imo, rid, ukc, min_risk)
ports_all = mc.compatible_ports(g, imo, ukc)
route_codes = {c for r in rows for c in (r["frm"], r["to"])}
bad_ports = [p for p in ports_all if p["code"] in route_codes and not p["compatible"]]

# ------------------------------------------------------------------ en-tête + KPI
st.title(f"{ship['name']} - {g['routes'][rid]['name']}")
k = st.columns(5)
k[0].metric("Distance", f"{sum(r['distance_nm'] for r in rows):,.0f} nm".replace(",", " "))
k[1].metric("Étapes", len(rows))
k[2].metric("Zones sensibles", len(zones_sens))
k[3].metric("Ports incompatibles", len(bad_ports), delta="à traiter" if bad_ports else "OK", delta_color="inverse" if bad_ports else "normal")
n_err = sum(1 for a in alert_list if a[0] == "error")
k[4].metric("Alertes", len(alert_list), delta=f"{n_err} bloquante(s)" if n_err else "aucune bloquante", delta_color="inverse" if n_err else "normal")

tabs = st.tabs(["Fiche navire", "Carte", "Alertes et contraintes", "Ports compatibles", "Optimisation", "Modèle"])

# ------------------------------------------------------------------ fiche navire
with tabs[0]:
    c = st.columns(4)
    c[0].metric("Longueur", f"{ship['length']:g} m")
    c[1].metric("Largeur", f"{ship['beam']:g} m")
    c[2].metric("Tirant d'eau", f"{ship['draft']:g} m")
    c[3].metric("Pavillon", ship.get("flag", "-"))
    if ship.get("passengers"):
        c = st.columns(4)
        c[0].metric("Passagers", f"{ship['passengers']:,}".replace(",", " "))
        c[1].metric("Jauge brute", f"{ship['gt']:,} GT".replace(",", " ") if ship.get("gt") else "-")
        c[2].metric("Vitesse min", f"{ship['v_min']:g} nœuds" if ship.get("v_min") else "-")
        c[3].metric("Vitesse max", f"{ship['v_max']:g} nœuds" if ship.get("v_max") else "-")
    st.subheader("Réglementations globales applicables (SUBJECT_TO)")
    gr = mc.global_regs(g, imo)
    st.dataframe(pd.DataFrame([dict(Réglementation=r["name"], Autorité=r["authority"], Sévérité=r["severity"], Description=r["description"]) for r in gr]),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ carte
with tabs[1]:
    fig = go.Figure()
    for r in rows:
        a, b = g["ports"][r["frm"]], g["ports"][r["to"]]
        zt = ", ".join(f"{z['name']} (risque {z['risk_level']})" for z in r["zones"]) or "-"
        fig.add_trace(go.Scattermap(
            lat=[a["lat"], b["lat"]], lon=[a["lon"], b["lon"]], mode="lines", line=dict(width=5, color=RISK_COLORS[r["risk_max"]]),
            name=f"{r['leg']} (risque max {r['risk_max']})",
            hovertext=f"<b>{r['leg']}</b> {r['depart']} → {r['arrivee']}<br>{r['distance_nm']:g} nm<br>Zones : {zt}", hoverinfo="text"))
    shown = ports_all
    fig.add_trace(go.Scattermap(
        lat=[g["ports"][p["code"]]["lat"] for p in shown], lon=[g["ports"][p["code"]]["lon"] for p in shown], mode="markers+text",
        marker=dict(size=[16 if p["code"] in route_codes else 9 for p in shown],
                    color=["#13A89E" if p["compatible"] else "#D64545" for p in shown]),
        text=[p["port"] if p["code"] in route_codes else "" for p in shown], textposition="top right", showlegend=False,
        hovertext=[f"<b>{p['port']}</b><br>Tirant d'eau max {p['tirant_eau_max']:g} m, longueur max {p['longueur_max']:g} m<br>"
                   f"{'Compatible' if p['compatible'] else 'Incompatible : ' + p['raison']}" for p in shown], hoverinfo="text"))
    lats = [g["ports"][c]["lat"] for c in route_codes]; lons = [g["ports"][c]["lon"] for c in route_codes]
    span = max(max(lats) - min(lats), (max(lons) - min(lons)) / 1.6, 0.5)
    fig.update_layout(map=dict(style="open-street-map", center=dict(lat=sum(lats) / len(lats), lon=sum(lons) / len(lons)),
                                  zoom=max(2.0, min(7.0, 7.6 - math.log2(span + 0.3)))),
                      margin=dict(l=0, r=0, t=0, b=0), height=560, legend=dict(orientation="h", y=1.02))
    st.plotly_chart(fig, width="stretch")
    st.caption("Tracé schématique (lignes droites entre escales). Étapes colorées par niveau de risque météo maximal ; "
               "ports verts = compatibles avec le navire, rouges = incompatibles.")

# ------------------------------------------------------------------ alertes et contraintes
with tabs[2]:
    st.subheader("Alertes")
    if not alert_list:
        st.success("Aucune alerte sur cette route.")
    for lvl, msg in alert_list:
        {"error": st.error, "warning": st.warning, "info": st.info}[lvl](msg)
    st.subheader("Contraintes étape par étape")
    st.dataframe(pd.DataFrame([dict(
        Étape=r["leg"], Départ=r["depart"], Arrivée=r["arrivee"], **{"Distance (nm)": r["distance_nm"]},
        **{"Fenêtre (h)": r["fenetre_h"]}, **{"Vitesse max (nœuds)": r["vitesse_max"]},
        Zones=", ".join(f"{z['name']} ({z['risk_level']})" for z in r["zones"]),
        **{"Réglementations de zone": ", ".join(x["name"] for x in r["zone_regs"])},
        **{"Règles portuaires": ", ".join(x["name"] for x in r["port_regs"])},
        Ports="OK" if r["depart_ok"] and r["arrivee_ok"] else "⚠ incompatible") for r in rows]),
        hide_index=True, width="stretch")
    st.subheader("Zones sensibles")
    st.dataframe(pd.DataFrame([dict(Zone=z["zone"], Risque=z["risque"], Danger=z["danger"], Saison=z["saison"],
                                    Étapes=", ".join(z["etapes"]), Réglementations=", ".join(z["reglementations"])) for z in zones_sens]),
                 hide_index=True, width="stretch",
                 column_config={"Risque": st.column_config.ProgressColumn("Risque", min_value=0, max_value=5, format="%d")})

# ------------------------------------------------------------------ ports
with tabs[3]:
    st.write(f"Ports compatibles avec **{ship['name']}** : tirant d'eau {ship['draft']:g} m + marge {ukc:g} m, longueur {ship['length']:g} m.")
    df = pd.DataFrame(ports_all)
    fig = go.Figure(go.Bar(x=df["port"], y=df["marge_tirant_eau"], marker_color=["#13A89E" if c else "#D64545" for c in df["compatible"]],
                           text=[f"{v:+.1f} m" for v in df["marge_tirant_eau"]], textposition="outside"))
    fig.add_hline(y=ukc, line_dash="dash", line_color="#7B8794", annotation_text="marge requise")
    fig.update_layout(yaxis_title="Marge de tirant d'eau (m)", height=360, margin=dict(t=20, b=10))
    st.plotly_chart(fig, width="stretch")
    st.dataframe(df.rename(columns=dict(code="Code", port="Port", pays="Pays", tirant_eau_max="Tirant d'eau max (m)", longueur_max="Longueur max (m)",
                                        marge_tirant_eau="Marge tirant d'eau (m)", marge_longueur="Marge longueur (m)", compatible="Compatible", raison="Raison")),
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ optimisation
with tabs[4]:
    data, why = mc.opt_input(g, imo, rid)
    if data is None:
        st.info(why + " Choisissez le paquebot et sa croisière pour accéder à l'optimisation.")
    else:
        opts = [opt.leg_options(data["ship"], l) for l in data["legs"]]
        blocked = [l for l, o in zip(data["legs"], opts) if not o]
        if blocked:
            for l in blocked:
                st.error(f"Étape {l['id']} infaisable : il faut au moins {l['nm'] / l['window_h']:.1f} nœuds pour tenir l'horaire, "
                         f"mais la limite est {min(filter(None, [l['cap'], data['ship']['v_max']])):g} nœuds.")
        else:
            st.write("Le modèle choisit la vitesse de chaque étape pour arbitrer **carburant**, **confort** et **temps à terre**, "
                     "sous contraintes d'horaires (fenêtres) et de limites de vitesse lues dans le graphe.")
            presets = {n: run_solve(data, w, None) for n, w in opt.SCENARIOS.items()}
            comp = pd.DataFrame([{"Scénario": SCEN_LABELS[n], "Vitesses (nœuds)": " - ".join(str(v) for v in [lg["v"] for lg in r["legs"]]),
                                  "Durée (h)": round(r["hours"], 1), "Carburant (t)": round(r["fuel_t"]), "Coût carburant (k$)": round(r["fuel_cost"] / 1000),
                                  "CO2 (t)": round(r["co2_t"]), "Inconfort": round(r["discomfort"]), "Temps à terre (h)": round(r["shore_h"], 1)}
                                 for n, r in presets.items()])
            st.subheader("Scénarios comparés")
            st.dataframe(comp, hide_index=True, width="stretch")
            cc = st.columns(3)
            for col, (field, title, color) in zip(cc, [("Carburant (t)", "Carburant (t)", "#D9622F"), ("CO2 (t)", "CO2 (t)", "#7A5195"),
                                                      ("Temps à terre (h)", "Temps à terre (h)", "#13A89E")]):
                f = go.Figure(go.Bar(x=comp["Scénario"], y=comp[field], marker_color=color, text=comp[field], textposition="outside"))
                f.update_layout(title=title, height=300, margin=dict(t=40, b=10), yaxis=dict(rangemode="tozero"))
                col.plotly_chart(f, width="stretch")

            st.subheader("Scénario personnalisé")
            w = st.columns(3)
            wf = w[0].slider("Poids carburant", 0.0, 3.0, 1.0, 0.1)
            wc = w[1].slider("Poids inconfort", 0.0, 3.0, 1.0, 0.1)
            ws = w[2].slider("Poids temps à terre", 0.0, 3.0, 1.0, 0.1)
            co2_lo = sum(min(x["co2_t"] for x in o) for o in opts); co2_hi = sum(max(x["co2_t"] for x in o) for o in opts)
            cap = None
            if st.checkbox("Plafonner les émissions de CO2 du voyage"):
                cap = float(st.slider("Plafond CO2 (t)", int(math.ceil(co2_lo)), int(math.floor(co2_hi)), int(math.floor(co2_hi))))
            res = run_solve(data, (wf, wc, ws), cap)
            if res is None:
                st.error("Aucune solution : le plafond de CO2 est trop bas pour tenir les horaires.")
            else:
                m = st.columns(5)
                m[0].metric("Durée", f"{res['hours']:.1f} h"); m[1].metric("Carburant", f"{res['fuel_t']:.0f} t")
                m[2].metric("Coût carburant", f"{res['fuel_cost'] / 1000:.0f} k$"); m[3].metric("CO2", f"{res['co2_t']:.0f} t")
                m[4].metric("Temps à terre", f"{res['shore_h']:.1f} h")
                st.dataframe(pd.DataFrame([{"Étape": lg["leg"], "Vitesse (nœuds)": lg["v"], "Durée (h)": round(lg["hours"], 1),
                                            "Carburant (t)": round(lg["fuel_t"], 1), "CO2 (t)": round(lg["co2_t"], 1),
                                            "Inconfort": round(lg["discomfort"], 1), "Temps à terre (h)": round(lg["shore_h"], 1)}
                                           for lg in res["legs"]]), hide_index=True, width="stretch")
            st.caption("Paramètres économiques illustratifs : carburant 650 $/t (750 $/t en zone ECA), 10 000 $ par heure à terre gagnée, "
                       "150 $ par unité d'inconfort.")

# ------------------------------------------------------------------ modèle
with tabs[5]:
    st.markdown("""
**Architecture** : Neo4j (graphe de connaissances) → requêtes Cypher → modèle OR-Tools (CP-SAT) → ce tableau de bord.

**Graphe** : `Ship`, `Port`, `Route`, `Leg`, `WeatherZone`, `Regulation` reliés par `DEPARTS_FROM`, `ARRIVES_AT`, `CROSSES`,
`SUBJECT_TO`, `APPLIES_TO` (plus `HAS_LEG` et `ASSIGNED_TO`).

**Modèle d'optimisation** (une vitesse *v* par étape *l*, paliers de 1 nœud) :
- Carburant : `a · v² · d` (puissance ∝ v³, durée d/v)
- Durée : `d / v` avec `durée ≤ fenêtre` (horaires des escales)
- Inconfort : `risque · (v/18)² · durée`
- Temps à terre : `min(3 h, fenêtre − durée)`
- Contraintes : `v_min ≤ v ≤ v_max`, `v ≤ limite de zone` (réglementation `APPLIES_TO`), plafond de CO2 optionnel
- Objectif : `min  w_f · Carburant + w_c · Inconfort − w_s · Temps à terre`

Les données sont **illustratives** : ne pas utiliser pour la navigation.
""")
