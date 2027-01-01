import streamlit as st

import composants as ui
from client import ErreurAPI, appeler
from en_ligne import EN_LIGNE

NOUVEAU = "Nouveau compte"
donnees = appeler("GET", "/comptes")
comptes, roles = donnees["comptes"], donnees["roles"]
st.html(ui.entete("Comptes", "Qui peut se connecter, et avec quel rôle"))
if any(c["exemple"] for c in comptes):
    st.html('<div class="desaccord" style="margin:0"><b>Des mots de passe d\'exemple sont encore utilisés.</b> Ils sont écrits dans le README : changez-les avant un usage réel.</div>')

if EN_LIGNE:
    st.html('<p class="note">Version en ligne : les comptes créés ici disparaissent quand l\'application redémarre. Les trois comptes de départ reprennent le mot de passe écrit dans les secrets.</p>')

gauche, droite = st.columns([1.5, 1], gap="small")
with gauche:
    st.html(ui.panneau("Comptes", ui.tableau([("Nom", ""), ("Identifiant", ""), ("Rôle", ""), ("Mot de passe", "")], [
        [ui.escape(c["nom"]), ui.escape(c["identifiant"]), ui.escape(roles.get(c["role"], c["role"])), "d\'exemple" if c["exemple"] else "personnel"] for c in comptes]), corps=False))
    oui = lambda *noms: ["Oui" if n in noms else "Non" for n in roles]
    st.html(ui.panneau("Ce que chaque rôle peut faire", ui.tableau([("", "large")] + [(ui.escape(n), "") for n in roles.values()], [
        ["Voir le tableau de bord, les pompes, les pannes et les interventions", *oui(*roles)],
        *[[texte, *["Oui" if a in donnees["actions"][r] else "Non" for r in roles]] for a, texte in (
            ("intervenir", "Commencer et clôturer une intervention"), ("saisir", "Saisir ou importer des relevés"),
            ("confier", "Confier le travail et modifier les équipes"), ("parc", "Modifier le parc et la simulation"), ("comptes", "Gérer les comptes"))]]),
        "réglé dans modele/droits.json", corps=False))

with droite, st.container(border=True, key="bloc_compte"):
    st.markdown("**Créer ou modifier un compte**")
    choix = {f"{c['nom']} ({c['identifiant']})": c for c in comptes}
    choisi = choix.get(st.selectbox("Compte", [NOUVEAU, *choix]))
    cle = choisi["id"] if choisi else 0
    nom = st.text_input("Nom", choisi["nom"] if choisi else "", max_chars=60, key=f"nom_{cle}")
    identifiant = st.text_input("Identifiant", choisi["identifiant"] if choisi else "", max_chars=40, key=f"id_{cle}", autocomplete="off")
    codes = list(roles)
    role = st.selectbox("Rôle", codes, index=codes.index(choisi["role"]) if choisi and choisi["role"] in codes else 0, format_func=roles.get, key=f"role_{cle}")
    mot = st.text_input("Nouveau mot de passe" if choisi else "Mot de passe", type="password", max_chars=200, key=f"mot_{cle}", autocomplete="new-password",
                        help="8 caractères au moins." + (" Laisser vide pour garder l'ancien." if choisi else ""))
    a, b = st.columns(2)
    try:
        if a.button("Enregistrer le compte", type="primary", width="stretch"):
            if len(identifiant.strip()) < 3 or not nom.strip():
                st.error("Indiquez un nom, et un identifiant d'au moins 3 caractères.")
            elif mot and len(mot) < 8:
                st.error("Le mot de passe doit avoir au moins 8 caractères.")
            else:
                appeler("PUT" if choisi else "POST", f"/comptes/{cle}" if choisi else "/comptes",
                        json={"nom": nom, "identifiant": identifiant.strip(), "role": role, "mot_de_passe": mot or None})
                st.toast(f"Compte {identifiant.strip()} enregistré")
                st.rerun()
        if choisi and choisi["id"] != st.session_state.moi["id"] and b.button("Supprimer", width="stretch"):
            appeler("DELETE", f"/comptes/{cle}")
            st.rerun()
    except ErreurAPI as e:
        st.error(str(e))
