import streamlit as st

import composants as ui
import schema
from client import ErreurAPI, appeler, peut

MONTREES = 10


@st.fragment(run_every=5)   # cette partie se met à jour toute seule, toutes les 5 secondes
def en_direct():
    try:
        s = appeler("GET", "/synthese")
    except ErreurAPI as e:
        st.error(str(e))
        return

    # Prévenir quand une nouvelle alarme arrive pendant que l'écran est ouvert
    alarmes = {l["id"]: l for l in s["a_traiter"] if l["alerte"] == "haute"}
    for i in set(alarmes) - st.session_state.get("alarmes_vues", set(alarmes)):
        st.toast(f"Nouvelle alarme : {alarmes[i]['pompe']}, {alarmes[i]['titre'].lower()}", icon=":material/warning:")
    st.session_state.alarmes_vues = set(alarmes)

    muettes = [p for p in s["pompes"] if p["sans_signal"]]
    arret = s["surveillees"] > 0 and len(muettes) == s["surveillees"]
    texte = "Aucun relevé ne parvient au système" if arret else f"Dernier relevé reçu {ui.il_y_a(s['dernier_releve_s'])}" if s["dernier_releve_s"] is not None else "En attente des premiers relevés"
    st.html(ui.entete("Tableau de bord", "Toutes les pompes du parc sont contrôlées automatiquement",
                      f'<span class="direct {"arret" if arret else ""}"><i></i>{texte}</span>'))
    if s["simule"]:
        provoquees = ", ".join(f'<span style="white-space:nowrap">{ui.escape(p["pompe"])}</span>' for p in s["pompes"] if p["panne"])
        st.html('<p class="note">Capteurs simulés : un programme séparé rejoue de vrais relevés du jeu de test AI4I. Le parc et les repères sont fictifs.'
                + (f" Pannes provoquées pour la démonstration : {provoquees}." if provoquees else "") + "</p>")

    lignes = [[ui.lien_intervention(l["id"]), ui.lien_pompe(l["pompe"]), ui.etat(l["alerte"]), ui.code_panne(l["panne"]), l["titre"], ui.pour_qui(l),
               ui.date_courte(l["date"]), l["repetitions"] + 1] for l in s["a_traiter"][:MONTREES]]
    note = f"{MONTREES} plus urgentes sur {len(s['a_traiter'])}" if len(s["a_traiter"]) > MONTREES else "les plus graves d'abord"
    silence = ui.panneau("Pompes sans signal", ui.tableau(
        [("Pompe", ""), ("Emplacement", ""), ("Dernier relevé", ""), ("À faire", "")],
        [[ui.lien_pompe(p["pompe"]), ui.escape(p["emplacement"]), ui.il_y_a(ui.age(p["vu"])), "Contrôler le capteur et la liaison"] for p in muettes[:MONTREES]]),
        "la pompe n'est plus surveillée", corps=False) if muettes else ""
    st.html(
        ui.chiffres(s)
        + '<div class="grille parc-entier" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr))">'
        + ui.panneau("Où sont les pannes ?", schema.schema(s["pannes"]), "nombre à traiter. Cliquer sur une panne pour ouvrir sa page")
        + ui.panneau("Qui s'en occupe ?", ui.pannes_et_equipes(s["pannes"]), '<a href="equipes" target="_self">équipes fictives' + (", à modifier ici" if peut("confier") else "") + "</a>", corps=False) + "</div>"
        + '<div class="parc-entier">' + ui.panneau("Parc de pompes", ui.parc(s["pompes"]), "◆ alarme, ● à confirmer, ? sans signal. Cliquer pour ouvrir la fiche") + "</div>"
        + '<div class="colonne">' + silence
        + ui.panneau("Interventions à traiter", ui.tableau(
            [("N°", ""), ("Pompe", ""), ("Priorité", ""), ("Panne", ""), ("Diagnostic", ""), ("Pour qui", ""), ("Depuis le", ""), ("Relevés", "num")],
            lignes, "Aucune intervention en attente."), note, corps=False)
        + ui.panneau("Relevés de la dernière heure", ui.activite(s["tranches"]), "un trou signale une coupure")
        + "</div>")


en_direct()
