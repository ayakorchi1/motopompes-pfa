import streamlit as st

import composants as ui
from client import ErreurAPI, appeler


@st.fragment(run_every=5)
def liste():
    pompes = appeler("GET", "/synthese")["pompes"]
    st.html(ui.entete("Pompes", f"{len(pompes)} pompes inscrites dans le parc"))
    a, b = st.columns([2, 1])
    cherche = a.text_input("Rechercher un repère ou un emplacement", placeholder="P-101").strip().lower()
    etats = {**ui.ETATS, "muette": "Sans signal"}
    choix = b.multiselect("État", list(etats), format_func=etats.get, placeholder="Tous")
    vues = [p for p in pompes if cherche in (p["pompe"] + " " + p["emplacement"]).lower()
            and (not choix or p["etat"] in choix or (p["sans_signal"] and "muette" in choix))]
    st.html(ui.panneau("Liste des pompes", ui.tableau(
        [("Pompe", ""), ("Emplacement", ""), ("Type", ""), ("État", ""), ("Motif", ""), ("Dernier relevé automatique", ""), ("Usure", "num")],
        [[ui.lien_pompe(p["pompe"]), ui.escape(p["emplacement"]), p["type"], ui.etat(p["etat"]), p["titre"], ui.signal(p),
          f"{ui.nombre(p['usure'])} min" if p["usure"] is not None else "–"] for p in vues], "Aucune pompe ne correspond."), corps=False))


@st.fragment(run_every=5)
def fiche(repere):
    p = next(p for p in appeler("GET", "/synthese")["pompes"] if p["pompe"] == repere)
    st.html(ui.entete(f"Pompe {ui.escape(repere)}", f'<a href="pompes" target="_self">Pompes</a> / type {p["type"]}'
                      + (f', {ui.escape(p["emplacement"])}' if p["emplacement"] else ""), f'<span class="direct">Dernier relevé automatique : {ui.signal(p)}</span>'))
    lignes = appeler("GET", "/historique", params={"pompe": repere, "limite": 60})
    if p["sans_signal"]:
        st.html('<div class="desaccord" style="margin:0"><b>Cette pompe n\'envoie plus de relevé.</b> Contrôler le capteur et la liaison. '
                "En attendant, un technicien peut faire une saisie manuelle.</div>")
    if not lignes:
        st.html(ui.panneau("Aucun relevé", "Le premier relevé de cette pompe apparaîtra ici."))
        return
    vu = appeler("GET", f"/diagnostic/{p['intervention'] or lignes[0]['id']}")
    historique = ui.tableau(
        [("N°", ""), ("Date", ""), ("Diagnostic", ""), ("Suivi", ""), ("Source", ""), ("Cause", "")],
        [[ui.lien_intervention(l["intervention"] or l["id"]) if l["alerte"] != "aucune" else f"n° {l['id']}", ui.date_courte(l["date"]),
          ui.etat(l["alerte"], l["titre"]), ui.STATUTS[l["statut"]], ui.SOURCES[l["source"]],
          "Aucune" if l["constat"] == "Normal" else l["constat"] or ""] for l in lignes[:15]])
    st.html('<div class="grille" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))"><div class="colonne">'
            + ui.panneau("Intervention à traiter" if p["intervention"] else "Dernier diagnostic connu" if p["sans_signal"] else "Dernier diagnostic", ui.verdict(vu), f"relevé du {ui.date(vu['date'])}")
            + ui.panneau("Mesures et limites", ui.cadrans(vu), "zone grise : plage normale")
            + '</div><div class="colonne">'
            + ui.panneau("Évolution", ui.evolution(lignes), f"relevés affichés : {len(lignes)}")
            + ui.panneau("Historique", historique, "15 derniers relevés", corps=False) + "</div></div>")


demandee = st.query_params.get("repere")
connue = demandee and any(p["repere"] == demandee for p in appeler("GET", "/pompes"))
try:
    if connue:
        fiche(demandee)
    else:
        liste()
except ErreurAPI as e:   # le service s'est arrêté pendant une mise à jour automatique
    st.error(str(e))
