"""La page d'une panne : ce que c'est, à qui elle est confiée et ses interventions. Le même code sert aux 5 pages."""
import streamlit as st

import composants as ui
import schema
from client import ErreurAPI, appeler, peut
from commun import choix_equipes, nom_choix

MONTREES = 15


@st.fragment(run_every=5)
def suivi(code):
    try:
        p = next(x for x in appeler("GET", "/pannes") if x["panne"] == code)
        lignes = appeler("GET", "/historique", params={"interventions": True, "panne": code, "limite": 5000})
    except ErreurAPI as e:
        st.error(str(e))
        return
    actives = [l for l in lignes if l["statut"] in ("ouverte", "en_cours")]
    actives.sort(key=lambda l: (l["statut"] != "ouverte", l["alerte"] != "haute", l["date"]))
    finies = [l for l in lignes if l["statut"] == "cloturee"]
    verifiees = [l for l in finies if l["constat"]]
    justes = sum(l["constat"] == code for l in verifiees)
    st.html(ui.bandeau_chiffres([
        ("Ouvertes", p["ouvertes"], "haute" if p["alarmes"] and p["ouvertes"] else "", "à commencer"),
        ("En cours", p["en_cours"], "", "déjà prises"),
        ("Clôturées", p["cloturees"], "", "cause trouvée"),
        ("Pompes touchées", len({l["pompe"] for l in actives}), "", "en ce moment"),
        ("Panne confirmée", f"{justes} sur {len(verifiees)}" if verifiees else "–", "", "après contrôle sur place")]))
    st.html('<div class="colonne">' + ui.panneau("Interventions à traiter", ui.tableau(
        [("N°", ""), ("Pompe", ""), ("Priorité", ""), ("Depuis le", ""), ("Statut", ""), ("Pour qui", "large")],
        [[ui.lien_intervention(l["id"]), ui.lien_pompe(l["pompe"]), ui.etat(l["alerte"]), ui.date_courte(l["date"]), ui.STATUTS[l["statut"]],
          ui.pour_qui(l)] for l in actives[:MONTREES]], "Aucune intervention à traiter pour cette panne."),
        f"{MONTREES} premières sur {len(actives)}" if len(actives) > MONTREES else "cliquer sur un numéro pour l'ouvrir", corps=False)
        + ui.panneau("Dernières interventions clôturées", ui.tableau(
            [("N°", ""), ("Pompe", ""), ("Clôturée le", ""), ("Par", "large"), ("Cause trouvée", "large")],
            [[ui.lien_intervention(l["id"]), ui.lien_pompe(l["pompe"]), ui.date_courte(l["cloture"]) if l["cloture"] else "–", ui.pour_qui(l),
              ui.LIBELLES.get(l["constat"], "")] for l in finies[:8]], "Aucune intervention clôturée pour cette panne."), corps=False) + "</div>")


def afficher(code):
    p = next(x for x in appeler("GET", "/pannes") if x["panne"] == code)
    equipes = appeler("GET", "/equipes")
    st.html(ui.entete(f'{p["nom"]} <span class="code-panne">{code}</span>', f'À contrôler : {p["zone"].lower()}'))
    gauche, droite = st.columns([1.75, 1], gap="small")
    with droite:
        nom = p["technicien"] or p["equipe"]
        st.html(ui.panneau("Pour qui ?", f'<div class="pour-qui"><span class="initiales">{ui.initiales(nom)}</span><div><b>{ui.escape(nom)}</b>'
                           f'<span>{ui.escape(p["equipe"]) if p["technicien"] else "toute l’équipe"}</span></div></div>' if nom else "Cette panne n'est confiée à personne."))
        if peut("confier"):
            with st.form(f"affectation_{code}"):
                choix, actuel = choix_equipes(equipes), (p["equipe_id"], p["technicien"])
                qui = st.selectbox("Confier cette panne à", choix, index=choix.index(actuel) if actuel in choix else None, format_func=nom_choix(equipes),
                                   help="Les interventions pas encore commencées suivent. Celles en cours restent à la même personne.")
                if st.form_submit_button("Enregistrer", width="stretch") and qui:
                    n = appeler("PUT", f"/pannes/{code}/affectation", json={"equipe_id": qui[0], "technicien": qui[1]})["deplacees"]
                    st.toast(f"{code} confiée à {nom_choix(equipes)(qui)}" + (f", {n} intervention{'s' if n > 1 else ''} déplacée{'s' if n > 1 else ''}" if n else ""))
                    st.rerun()
        # « Sur 100 alertes » vient de la validation du modèle, pas des interventions affichées à gauche
        fiable = f"Sur 100 alertes {code}, environ {round(100 * p['precision'])} étaient justes pendant la validation du modèle."
        st.html(ui.panneau("Reconnaître et traiter", f'<div class="fiche-panne"><p>{p["explication"]}</p>'
                           + "<h4>Ce que disent les mesures</h4><ul>" + "".join(f"<li>{x}</li>" for x in p["signes"]) + "</ul>"
                           + "<h4>Contrôles proposés</h4><ol>" + "".join(f"<li>{x}</li>" for x in p["etapes"]) + "</ol>"
                           + f'<h4>Confiance</h4><p>{fiable}</p></div>'))
    with gauche:
        st.html(ui.panneau("Où regarder", schema.schema([{**p, "alarmes": 0, "a_traiter": 0}], code), "schéma simplifié"))
        suivi(code)
