import streamlit as st

import composants as ui
from client import ErreurAPI, appeler

s = appeler("GET", "/synthese")
st.html(ui.entete("Parc et capteurs", "Chaque pompe inscrite ici est attendue : si elle n'envoie plus rien, elle est signalée"))
gauche, droite = st.columns([1.9, 1], gap="small")
with gauche:
    st.html(ui.panneau("Pompes inscrites", ui.tableau(
        [("Pompe", ""), ("Type", ""), ("Emplacement", ""), ("Un relevé toutes les", "num"), ("Dernier relevé automatique", "")],
        [[ui.lien_pompe(p["pompe"]), p["type"], ui.escape(p["emplacement"]), f"{p['intervalle']} s" if p["surveillee"] else "–", ui.signal(p)]
         for p in s["pompes"]], "Aucune pompe inscrite."), f"{s['surveillees']} suivies automatiquement", corps=False))

with droite:
    with st.form("ajout", clear_on_submit=True):
        st.markdown("**Inscrire une pompe**")
        a, b = st.columns([1.6, 1])
        repere = a.text_input("Repère", max_chars=40, placeholder="P-201")
        type_ = b.selectbox("Type", ["L", "M", "H"], help="Gamme indiquée sur la plaque de la pompe")
        a, b = st.columns([1.6, 1])
        emplacement = a.text_input("Emplacement", max_chars=60)
        intervalle = b.number_input("Intervalle (s)", 5, 86400, 60, step=5, help="Temps attendu entre deux relevés automatiques")
        if st.form_submit_button("Inscrire", type="primary", width="stretch"):
            if not repere.strip():
                st.error("Indiquez le repère de la pompe.")
            else:
                try:
                    appeler("POST", "/pompes", json={"repere": repere.strip(), "type": type_, "emplacement": emplacement.strip(), "intervalle": intervalle})
                    st.toast(f"{repere.strip()} inscrite")
                    st.rerun()
                except ErreurAPI as e:
                    st.error(str(e))

    if s["pompes"]:
        with st.container(border=True, key="bloc_reglage"):
            st.markdown("**Régler une pompe**")
            parc = {p["pompe"]: p for p in s["pompes"]}
            p = parc[st.selectbox("Pompe", list(parc))]
            suivi = st.toggle("Suivi automatique", p["surveillee"], key=f"suivi_{p['pompe']}",
                              help="À couper si la pompe est arrêtée ou n'a pas de capteur. Elle ne sera plus attendue.")
            branche = st.toggle("Capteur branché (simulation)", p["branchee"], key=f"capteur_{p['pompe']}", disabled=not suivi,
                                help="Pour la démonstration : débrancher un capteur montre comment une pompe muette est repérée.")
            # Le jeu de test ne contient aucune panne HDF ou PWF sur une pompe de type H
            pannes = ["", "OSF"] if p["type"] == "H" else ["", "HDF", "PWF", "OSF"]
            panne = st.selectbox("Provoquer une panne (simulation)", pannes, index=pannes.index(p["panne"]), key=f"panne_{p['pompe']}_{p['panne']}",
                                 format_func=lambda c: ui.LIBELLES[c] if c else "Aucune", disabled=not (suivi and branche),
                                 help="La pompe envoie alors de vrais relevés de panne du jeu de test. Le modèle ne reçoit que les mesures. "
                                      "La panne s'arrête quand son intervention est clôturée.")
            if (suivi, branche, panne) != (p["surveillee"], p["branchee"], p["panne"]):
                appeler("PATCH", f"/pompes/{ui.quote(p['pompe'])}", json={"surveillee": suivi, "branchee": branche, "panne": panne})
                st.rerun()
            st.caption(f"Sans relevé pendant {2 * p['intervalle']} secondes, la pompe passe « sans signal ».")

    with st.container(border=True, key="bloc_exemple"):
        st.markdown("**Historique d'exemple**")
        st.caption("Ajoute 14 jours de relevés AI4I déjà traités, avec des dates fictives, pour montrer le suivi des interventions.")
        if st.button("Retirer l'historique d'exemple" if s["demo"] else "Charger l'historique d'exemple", width="stretch"):
            appeler("DELETE" if s["demo"] else "POST", "/demonstration")
            st.rerun()
