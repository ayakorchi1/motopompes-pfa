import pandas as pd
import streamlit as st

import composants as ui
from client import ErreurAPI, appeler, peut
from commun import bouton_fiche, choix_equipes, nom_choix

lignes = appeler("GET", "/historique", params={"interventions": True, "limite": 5000})
st.html(ui.entete("Interventions", "Ouvertes automatiquement à chaque nouvelle panne. Une intervention se clôture avec la cause trouvée sur place."))
if not lignes:
    st.html(ui.panneau("Aucune intervention", "Une intervention apparaîtra ici dès qu'un diagnostic donnera une alerte."))
    st.stop()

equipes = appeler("GET", "/equipes")
try:
    numero = int(st.query_params.get("numero", ""))
except ValueError:
    numero = None
choisie = next((l for l in lignes if l["id"] == numero), None)
liste, detail = st.columns([1.35, 1], gap="small") if choisie else (st.container(), None)

with liste:
    # Une adresse comme /interventions?technicien=Technicien E1 ouvre directement la liste d'une personne
    noms = sorted({l["equipe"] for l in lignes} | {e["nom"] for e in equipes})
    personnes = sorted({l["technicien"] for l in lignes if l["technicien"]} | {m for e in equipes for m in e["membres"]})
    tous = [*noms, *personnes]
    voulu = st.query_params.get("technicien") or st.query_params.get("equipe")
    a, b = st.columns(2)
    qui = a.selectbox("Pour qui", tous, index=tous.index(voulu) if voulu in tous else None, placeholder="Toutes les équipes")
    code = b.selectbox("Panne", [c for c in ui.LIBELLES if c != "Normal"], index=None, format_func=ui.LIBELLES.get, placeholder="Toutes les pannes")
    lignes = [l for l in lignes if (not qui or qui in (l["equipe"], l["technicien"])) and (not code or l["panne"] == code)]
    compte = {k: sum(l["statut"] == k for l in lignes) for k in ("ouverte", "en_cours", "cloturee")}
    vue = st.segmented_control("Statut", ["a_traiter", "ouverte", "en_cours", "cloturee"], default="a_traiter", label_visibility="collapsed",
                               format_func=lambda k: f"À traiter ({compte['ouverte'] + compte['en_cours']})" if k == "a_traiter"
                               else f"{ui.STATUTS[k]}{'' if k == 'en_cours' else 's'} ({compte[k]})")
    vue = vue or "a_traiter"
    visibles = [l for l in lignes if l["statut"] == vue or (vue == "a_traiter" and l["statut"] in ("ouverte", "en_cours"))]
    if vue == "a_traiter":
        visibles.sort(key=lambda l: (l["alerte"] != "haute", l["date"]))
    colonnes = [("N°", ""), ("Pompe", ""), ("Panne", ""), ("Diagnostic", ""), ("Relevé du", ""), ("Statut", "")]
    st.html(ui.panneau("Liste", ui.tableau(colonnes + ([] if choisie else [("Pour qui", "large"), ("Cause trouvée", "large")]), [
        ("choisi" if l["id"] == numero else "", [ui.lien_intervention(l["id"]), ui.lien_pompe(l["pompe"]), ui.code_panne(l["panne"]), ui.etat(l["alerte"], l["titre"]),
         ui.date_courte(l["date"]), ui.STATUTS[l["statut"]], ui.pour_qui(l), ui.LIBELLES.get(l["constat"], "")]) for l in visibles[:200]],
        "Aucune intervention dans cette liste."), "cliquer sur un numéro pour l'ouvrir", corps=False))
    export = pd.DataFrame([{"N°": l["id"], "Date": ui.date(l["date"]), "Pompe": l["pompe"], "Panne": l["panne"], "Diagnostic": l["titre"],
                            "Équipe": l["equipe"], "Technicien": l["technicien"], "Statut": ui.STATUTS[l["statut"]], "Cause trouvée": l["constat"] or "",
                            "Commentaire": l["commentaire"] or "", "Source": ui.SOURCES[l["source"]] + (" (simulé)" if l["simule"] else "")} for l in lignes])
    st.download_button("Exporter toutes les interventions (CSV)", export.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       "interventions.csv", "text/csv", icon=":material/download:")

if choisie:
    with detail:
        r = appeler("GET", f"/diagnostic/{numero}")
        st.html(ui.panneau(f"Intervention n° {numero}", ui.verdict(r), f"relevé du {ui.date(r['date'])}"))
        suivi = [] if peut("confier") else [["Pour qui", ui.pour_qui(r)]]
        if not peut("intervenir"):
            suivi += [["Statut", ui.STATUTS[r["statut"]]], ["Cause trouvée", ui.LIBELLES.get(r["constat"], "Pas encore connue")], ["Commentaire", ui.escape(r["commentaire"] or "–")]]
        if r["modifie_par"]:
            suivi.append(["Dernière modification par", ui.escape(r["modifie_par"])])
        if suivi:
            st.html(ui.panneau("Suivi", f'<div class="sans-titres">{ui.tableau([("", ""), ("", "large")], suivi)}</div>', corps=False))
        if peut("intervenir"):
            with st.form(f"suivi_{numero}"):
                codes = list(ui.LIBELLES)
                etapes = ["ouverte", "en_cours", "cloturee"]
                qui = None
                if peut("confier"):
                    choix = choix_equipes(equipes)
                    ids = {e["nom"]: e["id"] for e in equipes}
                    actuel = (ids.get(r["equipe"]), r["technicien"])
                    qui = st.selectbox("Pour qui", choix, index=choix.index(actuel) if actuel in choix else None, format_func=nom_choix(equipes),
                                       placeholder=r["equipe"])
                statut = st.selectbox("Statut", etapes, index=etapes.index(r["statut"]), format_func=ui.STATUTS.get)
                constat = st.selectbox("Cause trouvée sur place", codes, index=codes.index(r["constat"]) if r["constat"] else None,
                                       format_func=ui.LIBELLES.get, placeholder="À remplir pour clôturer")
                commentaire = st.text_area("Commentaire", r["commentaire"] or "", max_chars=500, height=90)
                if st.form_submit_button("Enregistrer", type="primary", width="stretch"):
                    try:
                        appeler("PATCH", f"/historique/{numero}", json={"statut": statut, "constat": constat, "commentaire": commentaire,
                                                                          **({"equipe_id": qui[0], "technicien": qui[1]} if qui else {})})
                        st.toast("Intervention enregistrée")
                        st.rerun()
                    except ErreurAPI as e:
                        st.error(str(e))
        bouton_fiche(r)
        st.html(ui.analyse(r))
