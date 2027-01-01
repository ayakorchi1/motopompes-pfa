import pandas as pd
import streamlit as st

import composants as ui
from client import appeler
from commun import EXEMPLES

COLONNES = {"Type": "type", "Air temperature [K]": "air_k", "Process temperature [K]": "moteur_k",
            "Rotational speed [rpm]": "vitesse", "Torque [Nm]": "couple", "Tool wear [min]": "usure"}

st.html(ui.entete("Importer un fichier", "Pour des relevés pris hors ligne, ou un ancien historique"))
a, b = st.columns([1.6, 1], gap="small")
fichier = a.file_uploader("Fichier CSV, un relevé par ligne", type="csv")
exemple = pd.DataFrame([[f"P-20{i}", t, round(x + 273.15, 2), round(m + 273.15, 2), v, c, u]
                        for i, (t, x, m, v, c, u) in enumerate(EXEMPLES.values(), 1)], columns=["Pompe", *COLONNES])
with b:
    st.html(ui.panneau("Format attendu", "Les colonnes du jeu AI4I, avec les températures en kelvins : " + ", ".join(COLONNES)
                       + ".<br>Ajoutez une colonne <b>Pompe</b> pour enregistrer les diagnostics dans l'historique."))
    st.download_button("Télécharger un fichier d'exemple", exemple.to_csv(index=False), "exemple_releves.csv", "text/csv",
                       icon=":material/download:")
if not fichier:
    st.stop()

try:
    df = pd.read_csv(fichier, sep=None, engine="python")
except Exception:
    st.error("Ce fichier n'est pas un CSV lisible.")
    st.stop()
manque = [c for c in COLONNES if c not in df.columns]
if manque:
    st.error("Colonnes manquantes : " + ", ".join(manque))
    st.stop()
if len(df) > 20000:
    st.error("Ce fichier dépasse 20 000 relevés. Découpez-le en plusieurs parties.")
    st.stop()

releves = df[list(COLONNES)].rename(columns=COLONNES)
for c in releves.columns[1:]:
    releves[c] = pd.to_numeric(releves[c], errors="coerce")
valide = releves["type"].isin(["L", "M", "H"]) & releves.notna().all(axis=1) & (releves["moteur_k"] > releves["air_k"])
if (~valide).any():
    st.warning(f"{(~valide).sum()} ligne(s) écartée(s) : type inconnu, mesure absente ou moteur plus froid que l'air.")
if not valide.any():
    st.stop()
df, releves = df[valide].reset_index(drop=True), releves[valide].reset_index(drop=True)
if "Pompe" in df.columns:
    releves["pompe"] = df["Pompe"].astype(str).str.strip()
lignes = releves.to_dict("records")
rs = pd.DataFrame(appeler("POST", "/diagnostics", json={"releves": lignes}))

n = {g: int((rs["alerte"] == g).sum()) for g in ui.ETATS}
st.html(ui.bandeau_chiffres([("Relevés lus", ui.nombre(len(df)), "", ""), ("Normaux", ui.nombre(n["aucune"]), "", ""),
                             ("À confirmer", ui.nombre(n["a_confirmer"]), "", ""), ("Alarmes", ui.nombre(n["haute"]), "haute" if n["haute"] else "", "")]))

resultat = pd.concat([rs[["code", "titre", "equipe"]].rename(columns={"code": "Code", "titre": "Diagnostic", "equipe": "Équipe"}), df], axis=1)
a, b, c = st.columns([2, 1, 1], vertical_alignment="center")
seulement = a.toggle("Afficher seulement les alertes", value=True)
b.download_button("Télécharger les diagnostics", resultat.to_csv(index=False, sep=";").encode("utf-8-sig"), "diagnostics.csv", "text/csv",
                  icon=":material/download:", width="stretch")
deja = st.session_state.get("fichier_enregistre") == fichier.file_id   # évite d'enregistrer deux fois le même fichier
if c.button("Enregistré" if deja else "Enregistrer dans l'historique", type="primary", width="stretch", disabled=deja or "Pompe" not in df.columns,
            help="Il faut une colonne Pompe dans le fichier." if "Pompe" not in df.columns else None):
    appeler("POST", "/diagnostics", json={"releves": lignes, "enregistrer": True})
    st.session_state.fichier_enregistre = fichier.file_id
    st.toast(f"{len(lignes)} diagnostics enregistrés")
    st.rerun()
st.dataframe(resultat[rs["alerte"] != "aucune"] if seulement else resultat, hide_index=True, width="stretch", height=460)
