import streamlit as st

import composants as ui
from client import appeler

st.html(ui.entete("Fiabilité et limites", "Ce que le modèle sait faire, et ce qu'il ne sait pas faire"))
classes = appeler("GET", "/modele")["classes"]
pc = lambda v: ui.nombre(100 * v, 1) + " %"
fiabilite = ui.tableau([("Code", ""), ("Diagnostic", ""), ("Cas retrouvés", "num"), ("Réponses justes", "num")],
                       [[c["code"], c["titre"], pc(c["rappel"]), pc(c["precision"])] for c in classes])
seuils = ui.tableau([("Panne", ""), ("Seuil physique", "large")], [
    ["HDF", "écart moteur − air sous 8,6 K et vitesse sous 1 380 tr/min"], ["PWF", "puissance hors de 3 500 à 9 000 W"],
    ["OSF", "fatigue au-dessus de 11 000 (type L), 12 000 (M) ou 13 000 (H)"]])
limites = """<ul style="margin:0;padding-left:1.1rem">
<li><b>Données simulées.</b> Le modèle a appris sur le jeu AI4I 2020, qui décrit une fraiseuse. Il faut le valider sur de vraies pompes avant de s'en servir en atelier.</li>
<li><b>TWF.</b> Le modèle repère les pièces en fin de vie, pas l'instant de la casse. La plupart de ces alertes sont donc prématurées.</li>
<li><b>RNF.</b> Aucune mesure n'annonce ces pannes. Une réponse normale ne les exclut pas.</li>
<li><b>Une seule réponse.</b> Une pompe qui a deux pannes à la fois ne reçoit qu'un diagnostic.</li>
<li><b>Situations nouvelles.</b> Le modèle peut se tromper sur un cas absent de ses données. Le contrôle des seuils sert de filet de sécurité.</li></ul>"""
st.html('<div class="grille" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,430px),1fr))"><div class="colonne">'
        + ui.panneau("Fiabilité par type de panne", fiabilite, "validation croisée", corps=False)
        + ui.panneau("Contrôle des seuils, en plus du modèle", seuils, corps=False)
        + '</div><div class="colonne">' + ui.panneau("Limites", limites) + "</div></div>")
