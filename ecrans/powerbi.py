"""Comment ouvrir le tableau de bord Power BI fourni, et de quoi le refaire à la main."""
import os
from pathlib import Path

import httpx
import streamlit as st

import composants as ui
from client import ADRESSE, appeler, voit
from en_ligne import EN_LIGNE

PROJET = Path(__file__).resolve().parents[2] / "powerbi" / "Tableau_de_bord_pannes.pbip"

st.html(ui.entete("Power BI", "Analyser l'historique : combien de pannes, quelles équipes, quels délais"))
s = appeler("GET", "/synthese")
clos = sum(p["cloturees"] for p in s["pannes"])
if clos < 5:
    st.html('<div class="desaccord" style="margin:0"><b>Peu d\'interventions clôturées pour le moment.</b> Les délais resteront vides dans Power BI. '
            + ('Pour la démonstration, chargez l\'historique d\'exemple dans <a href="parc" target="_self">Parc et capteurs</a>. Ses dates et ses délais sont inventés.'
               if voit("parc") else "") + "</div>")


def boutons_csv():
    if st.button("Préparer les données en CSV", width="stretch", help="Pour travailler sans l'application, ou refaire le tableau de bord soi-même"):
        st.session_state.csv = httpx.get(ADRESSE + "/export/powerbi.zip", timeout=120, trust_env=False).raise_for_status().content
    if "csv" in st.session_state:
        st.download_button("Télécharger les 5 tables (zip)", st.session_state.csv, "donnees_powerbi.zip", "application/zip", width="stretch", icon=":material/download:")


gauche, droite = st.columns([1.5, 1], gap="small")
with gauche:
    if EN_LIGNE:
        st.html(ui.panneau("Le tableau de bord Power BI est sur le PC", """<div class="fiche-panne"><p>Power BI Desktop lit l'application installée sur le PC, pas cette version en ligne.</p>
          <p style="margin-top:.6rem">Ici, vous pouvez télécharger les mêmes tables en CSV, puis les ouvrir dans Power BI ou Excel.</p></div>"""))
        boutons_csv()
        st.stop()
    st.html(ui.panneau("Ouvrir le tableau de bord", f"""<div class="fiche-panne"><ol>
      <li>Installer <b>Power BI Desktop</b> depuis le Microsoft Store. Il est gratuit et ne demande pas de licence.</li>
      <li>Garder cette application ouverte : Power BI lit ses données ici.</li>
      <li>Ouvrir ce fichier :</li></ol></div>"""))
    st.code(str(PROJET), language=None, wrap_lines=True)
    if os.name == "nt" and PROJET.exists() and st.button("Ouvrir dans Power BI", type="primary"):
        try:
            os.startfile(PROJET)
        except OSError:
            st.error("Windows ne sait pas ouvrir ce fichier. Installez d'abord Power BI Desktop.")
    st.html(ui.panneau("Dans Power BI", """<div class="fiche-panne"><ol>
      <li>Cliquer sur <b>Actualiser</b>, dans l'onglet Accueil. Les graphiques sont vides avant cette étape.</li>
      <li>Si Power BI demande comment se connecter, choisir <b>Anonyme</b>, puis Se connecter.</li>
      <li>Parcourir les 4 pages : vue d'ensemble, par panne, équipes, mesures des pompes.</li>
      <li>Pour garder le résultat : Fichier, Enregistrer sous, format <b>.pbix</b>.</li></ol>
      <h4>Limites de la version gratuite</h4><p>Tout se fait sur cet ordinateur. Il faut une licence Pro seulement pour partager le rapport en ligne avec d'autres personnes.</p></div>"""))
with droite:
    st.html(ui.panneau("Qui fait quoi ?", """<div class="fiche-panne"><p><b>L'application</b> agit en direct : elle reçoit les mesures, trouve la panne et suit les interventions.</p>
      <p style="margin-top:.6rem"><b>Power BI</b> analyse après coup. Il ne modifie rien et se met à jour quand on clique sur Actualiser.</p></div>"""))
    st.html(ui.panneau("Les données envoyées", ui.tableau([("Table", ""), ("Contenu", "large")], [
        ["interventions", "Une ligne par intervention, avec l'équipe et les délais"], ["releves", "Une ligne par relevé, avec les mesures"],
        ["pompes", "Type, zone et état"], ["pannes", "Nom et responsable"], ["equipes", "Métier et nombre de techniciens"]]),
        "modèle en étoile", corps=False))
    boutons_csv()
with st.expander("Le fichier ne s'ouvre pas ? Refaire le tableau de bord à la main"):
    st.markdown("""
1. Dans Power BI : **Obtenir les données**, puis **Web**. Coller une adresse, puis recommencer pour chaque table :""")
    st.code("\n".join(f"{ADRESSE}/export/{t}.csv" for t in ("interventions", "releves", "pompes", "pannes", "equipes")), language=None)
    st.markdown("""2. Dans la **vue Modèle**, relier `pompe`, `panne` et `equipe` de la table interventions aux tables pompes, pannes et equipes. Relier aussi `pompe` et `panne` de la table releves.
3. Créer ces mesures dans la table interventions (**Nouvelle mesure**, une par ligne) :""")
    st.code('''Nb interventions = COUNTROWS(interventions)
A traiter = CALCULATE([Nb interventions], interventions[statut] <> "Clôturée")
Attente moyenne (h) = AVERAGE(interventions[attente_h])
Traitement moyen (h) = AVERAGE(interventions[traitement_h])
Pannes confirmees = AVERAGE(interventions[confirmee])''', language=None)
    st.markdown("""4. Ajouter les visuels :

| Visuel | Axe | Valeur | Légende |
|---|---|---|---|
| Histogramme empilé | interventions, jour | Nb interventions | pannes, libelle |
| Barres empilées | pannes, libelle | Nb interventions | interventions, statut |
| Barres empilées | equipes, equipe | Nb interventions | interventions, statut |
| Cartes | | les 5 mesures | |
| Segments | pannes, libelle | | |
""")
