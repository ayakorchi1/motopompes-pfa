"""L'interface. Elle affiche et transmet ; tous les calculs sont faits par le backend.

Ce fichier pose le cadre (menu, style, erreurs). Chaque page est dans le dossier ecrans.
"""
import streamlit as st

import composants as ui
import en_ligne
import session
from client import ErreurAPI, voit
from commun import CSS
from ecrans import panne

st.set_page_config(page_title="Surveillance des motopompes", page_icon=":material/water_pump:", layout="wide")
st.html(f"<style>{CSS}</style>")


def ecran(fichier, titre, icone, adresse, **options):
    return st.Page(f"ecrans/{fichier}.py", title=titre, icon=f":material/{icone}:", url_path=adresse, **options)


def page_de_panne(code, titre, icone):
    return st.Page(lambda: panne.afficher(code), title=f"{code}, {titre}", icon=f":material/{icone}:", url_path=f"panne-{code.lower()}")


MENU = {
    "Suivi": [("tableau_de_bord", ecran("tableau_de_bord", "Tableau de bord", "dashboard", "accueil", default=True)),
              ("pompes", ecran("pompes", "Pompes", "water_pump", "pompes")),
              ("interventions", ecran("interventions", "Interventions", "build", "interventions"))],
    "Une page par panne": [("pannes", page_de_panne("TWF", "fin de vie", "timelapse")), ("pannes", page_de_panne("HDF", "chaleur", "device_thermostat")),
                            ("pannes", page_de_panne("PWF", "puissance", "bolt")), ("pannes", page_de_panne("OSF", "surcharge", "compress")),
                            ("pannes", page_de_panne("RNF", "cause externe", "help"))],
    "Organisation": [("equipes", ecran("equipes", "Équipes", "groups", "equipes")),
                     ("powerbi", ecran("powerbi", "Power BI", "bar_chart", "powerbi")),
                     ("comptes", ecran("comptes", "Comptes", "key", "comptes"))],
    "Outils": [("diagnostic", ecran("diagnostic", "Saisie manuelle", "edit_note", "diagnostic")),
               ("fichier", ecran("fichier", "Importer un fichier", "upload_file", "fichier")),
               ("parc", ecran("parc", "Parc et capteurs", "settings_input_antenna", "parc")),
               ("fiabilite", ecran("fiabilite", "Fiabilité du modèle", "fact_check", "fiabilite"))],
}


def menu(permise) -> dict:
    sections = {titre: [p for nom, p in pages if permise(nom)] for titre, pages in MENU.items()}
    return {titre: pages for titre, pages in sections.items() if pages}


try:
    en_ligne.demarrer()
except en_ligne.AConfigurer as e:
    st.navigation(menu(lambda nom: True), position="hidden")
    st.warning(f"L'application n'est pas encore configurée. {e} Ouvrez Manage app, puis Settings, puis Secrets.")
    st.stop()

try:
    connecte = session.reconnaitre()
except ErreurAPI as e:   # le service est arrêté
    st.navigation(menu(lambda nom: True), position="hidden")
    st.error(str(e))
    st.stop()
if connecte is None:   # en ligne, le navigateur n'a pas encore répondu
    st.navigation(menu(lambda nom: True), position="hidden")
    st.stop()
if not connecte:
    st.navigation(menu(lambda nom: True), position="hidden")   # l'adresse demandée est gardée pour après la connexion
    session.ecran_de_connexion()
    st.stop()

page = st.navigation(menu(voit), expanded=True)
moi = st.session_state.moi
with st.sidebar:
    session.garder_cookie()
    titre = f"{ui.escape(moi['titre'])}<br>" if moi["titre"] != moi["nom"] else ""
    lecture = "" if moi["actions"] else '<span class="lecture">Lecture seule</span><br>'
    st.html(f'<div class="pied"><b>{ui.escape(moi["nom"])}</b><br>{titre}{lecture}<i></i>Service en ligne<br>Prototype de PFA, version 4.4</div>')
    st.button("Se déconnecter", on_click=session.se_deconnecter, width="stretch")

try:
    page.run()
except ErreurAPI as e:
    st.error(str(e))
