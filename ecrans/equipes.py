import streamlit as st

import composants as ui
from client import ErreurAPI, appeler, peut
from commun import choix_equipes, nom_choix

NOUVELLE = "Nouvelle équipe"
equipes = appeler("GET", "/equipes")
pannes = appeler("GET", "/pannes")
st.html(ui.entete("Équipes", "Qui s'occupe de quelle panne, et le travail de chacun"))
st.html('<p class="note">Équipes et techniciens fictifs, créés pour la démonstration. Les métiers viennent du sujet du projet.' + (" Tout se modifie ci-dessous." if peut("confier") else "") + '</p>')


def carte(e):
    def ligne(t, texte):
        lien = f'interventions?technicien={ui.quote(t["nom"])}' if t["nom"] else f'interventions?equipe={ui.quote(e["nom"])}'
        return [f'<a href="{lien}" target="_self">{texte}</a>', " ".join(ui.code_panne(p) for p in t["pannes"]) or "–", t["ouvertes"], t["en_cours"], t["cloturees"]]
    lignes = [ligne(t, ui.escape(t["nom"])) for t in e["techniciens"]]
    commun = e["commun"]
    if commun["pannes"] or commun["a_traiter"] or commun["cloturees"]:
        lignes.append(ligne(commun, "Toute l'équipe"))
    return ui.panneau(ui.escape(e["nom"]), f'<div style="padding:.7rem 1rem .5rem"><p style="margin:0 0 .5rem">{ui.escape(e["role"])}</p>{ui.avancement(e)}</div>'
                      + ui.tableau([("Technicien", ""), ("Panne", ""), ("Ouvertes", "num"), ("En cours", "num"), ("Clôturées", "num")], lignes, "Aucun technicien."),
                      f'{e["a_traiter"]} à traiter', corps=False)


st.html('<div class="cartes">' + "".join(carte(e) for e in equipes) + "</div>")
if not peut("confier"):
    st.stop()

gauche, droite = st.columns(2, gap="small")
with gauche, st.form("affectations"):
    st.markdown("**Confier chaque panne**")
    choix, voulu = choix_equipes(equipes), {}
    for p in pannes:
        actuel = (p["equipe_id"], p["technicien"])
        voulu[p["panne"]] = st.selectbox(ui.LIBELLES[p["panne"]], choix, index=choix.index(actuel) if actuel in choix else None, format_func=nom_choix(equipes))
    if st.form_submit_button("Enregistrer", type="primary", width="stretch"):
        for p in pannes:
            if voulu[p["panne"]] and voulu[p["panne"]] != (p["equipe_id"], p["technicien"]):
                appeler("PUT", f"/pannes/{p['panne']}/affectation", json={"equipe_id": voulu[p["panne"]][0], "technicien": voulu[p["panne"]][1]})
        st.toast("Affectations enregistrées")
        st.rerun()

with droite, st.container(border=True, key="bloc_equipe"):
    st.markdown("**Créer ou modifier une équipe**")
    noms = {e["nom"]: e for e in equipes}
    choisie = noms.get(st.selectbox("Équipe", [NOUVELLE, *noms]))
    cle = choisie["id"] if choisie else 0
    nom = st.text_input("Nom", choisie["nom"] if choisie else "", max_chars=60, key=f"nom_{cle}")
    role = st.text_input("Métier ou rôle", choisie["role"] if choisie else "", max_chars=120, key=f"role_{cle}")
    membres = st.text_area("Techniciens, un par ligne", "\n".join(choisie["membres"]) if choisie else "", key=f"membres_{cle}", height=110)
    a, b = st.columns(2)
    try:
        if a.button("Enregistrer l'équipe", type="primary", width="stretch"):
            if not nom.strip():
                st.error("Indiquez le nom de l'équipe.")
            else:
                corps = {"nom": nom, "role": role, "membres": membres.splitlines()}
                appeler("PUT" if choisie else "POST", f"/equipes/{cle}" if choisie else "/equipes", json=corps)
                st.toast(f"{nom.strip()} enregistrée")
                st.rerun()
        if choisie and b.button("Supprimer", width="stretch"):
            appeler("DELETE", f"/equipes/{cle}")
            st.rerun()
    except ErreurAPI as e:
        st.error(str(e))
