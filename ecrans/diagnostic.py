import streamlit as st

import composants as ui
from client import ErreurAPI, appeler
from commun import EXEMPLES, bouton_fiche

ESSAI = "Essai, sans enregistrer"
CHAMPS = ["type", "air", "moteur", "vitesse", "couple", "usure"]
parc = {p["repere"]: p for p in appeler("GET", "/pompes")}
choix = [ESSAI, *parc]


def remplir():
    if st.session_state.exemple:
        st.session_state.update(zip(CHAMPS, EXEMPLES[st.session_state.exemple]))
        st.session_state.pop("resultat", None)


for champ, v in zip(CHAMPS, EXEMPLES["Pompe saine"]):
    st.session_state[champ] = st.session_state.get(champ, v)

st.html(ui.entete("Saisie manuelle", "En secours : capteur en panne, contrôle sur place, ou essai du modèle. Les pompes en ligne sont déjà contrôlées automatiquement."))
gauche, droite = st.columns([1, 2.3], gap="small")
with gauche:
    a, b = st.columns([1.7, 1])
    pompe = a.selectbox("Pompe", choix)
    if pompe == ESSAI:
        type_ = b.selectbox("Type", ["L", "M", "H"], key="type", help="Gamme indiquée sur la plaque de la pompe")
    else:
        b.text_input("Type", parc[pompe]["type"], disabled=True, help="Lu dans le parc")
    with st.form("releve"):
        a, b = st.columns(2)
        air = a.number_input("Air (°C)", -20.0, 75.0, step=0.1, format="%.2f", key="air")
        moteur = b.number_input("Moteur (°C)", -20.0, 125.0, step=0.1, format="%.2f", key="moteur")
        a, b = st.columns(2)
        vitesse = a.number_input("Vitesse (tr/min)", 1, 5000, step=10, key="vitesse")
        couple = b.number_input("Couple (N·m)", 0.0, 200.0, step=0.5, format="%.1f", key="couple")
        usure = st.number_input("Usure (minutes depuis le changement des pièces)", 0, 1000, step=5, key="usure")
        envoyer = st.form_submit_button("Établir le diagnostic", type="primary", width="stretch")
    if pompe == ESSAI:
        st.selectbox("Remplir avec un relevé d'exemple", list(EXEMPLES), index=None, key="exemple", on_change=remplir,
                     placeholder="Choisir un exemple")

with droite:
    if envoyer:
        st.session_state.pop("resultat", None)
        mesures = {"air_k": round(air + 273.15, 2), "moteur_k": round(moteur + 273.15, 2), "vitesse": vitesse, "couple": couple, "usure": usure}
        try:
            st.session_state.resultat = (appeler("POST", "/essai", json={"type": type_, **mesures}) if pompe == ESSAI
                                         else appeler("POST", "/releves", json={"pompe": pompe, "source": "manuel", **mesures}))
        except ErreurAPI as e:
            st.error(str(e))
    r = st.session_state.get("resultat")
    if r:
        st.html(ui.verdict(r))
        st.html(ui.analyse(r))
        if "id" not in r:
            st.caption("Essai : rien n'a été enregistré.")
        else:
            a, b = st.columns([1, 1.6], vertical_alignment="center")
            with a:
                bouton_fiche(r)
            suite = ("Aucune intervention nécessaire." if r["alerte"] == "aucune"
                     else f"Rattaché à l'intervention {ui.lien_intervention(r['intervention'])}, déjà ouverte." if r["intervention"]
                     else f"Intervention {ui.lien_intervention(r['id'])} créée.")
            b.html(f'<p class="fil" style="margin:0">Enregistré dans la fiche de {ui.lien_pompe(r["pompe"])}. {suite}</p>')
    else:
        derniers = [l for l in appeler("GET", "/historique", params={"limite": 300}) if l["source"] == "manuel"][:12]
        st.html(ui.panneau("Dernières saisies manuelles", ui.tableau(
            [("Date", ""), ("Pompe", ""), ("Type", ""), ("Diagnostic", ""), ("Pour qui", "")],
            [[ui.date_courte(l["date"]), ui.lien_pompe(l["pompe"]), l["releve"]["type"], ui.etat(l["alerte"], l["titre"]), ui.pour_qui(l)] for l in derniers],
            "Aucune saisie manuelle récente."), corps=False))
