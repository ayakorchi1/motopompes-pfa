"""Le cœur du backend : transformer un relevé en diagnostic. Aucun code web ici."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

DOSSIER_MODELE = Path(__file__).parent.parent / "modele"
TYPES = {"L": 0, "M": 1, "H": 2}
LIMITE_FATIGUE = {"L": 11000, "M": 12000, "H": 13000}

FICHES = {
    "Normal": {"titre": "Fonctionnement normal", "equipe": "Aucune",
               "consigne": "Aucune intervention. Poursuivre la surveillance."},
    "TWF": {"titre": "Pièces en fin de vie", "equipe": "Mécanicien",
            "consigne": "Contrôler la roue de la pompe et préparer son remplacement."},
    "HDF": {"titre": "Chaleur mal évacuée", "equipe": "Électricien",
            "consigne": "Contrôler le ventilateur, le refroidissement et la propreté du moteur."},
    "PWF": {"titre": "Puissance hors plage", "equipe": "Électricien",
            "consigne": "Contrôler l'alimentation, le variateur et les protections."},
    "OSF": {"titre": "Pièce usée en surcharge", "equipe": "Mécanicien et conduite",
            "consigne": "Contrôler l'usure de la roue et faire vérifier la densité de la pulpe."},
    "RNF": {"titre": "Relevé atypique", "equipe": "Inspection",
            "consigne": "Faire une inspection générale : aucune mesure ne désigne une cause précise."},
}
NOMS = {"Type": "Type de pompe", "Air_temp_K": "Température de l'air", "Process_temp_K": "Température du moteur",
        "Vitesse_rpm": "Vitesse", "Torque_Nm": "Couple", "Tool_wear_min": "Usure", "DeltaT_K": "Écart moteur − air",
        "Puissance_W": "Puissance", "Fatigue": "Fatigue"}


def calculer_variables(releves: list[dict]) -> pd.DataFrame:
    """Les 9 colonnes du modèle, calculées exactement comme dans les notebooks."""
    d = pd.DataFrame(releves)
    x = pd.DataFrame({"Type": d["type"].map(TYPES), "Air_temp_K": d["air_k"], "Process_temp_K": d["moteur_k"],
                      "Vitesse_rpm": d["vitesse"], "Torque_Nm": d["couple"], "Tool_wear_min": d["usure"]}).astype(float)
    x["DeltaT_K"] = x["Process_temp_K"] - x["Air_temp_K"]
    x["Puissance_W"] = x["Torque_Nm"] * 2 * np.pi * x["Vitesse_rpm"] / 60
    x["Fatigue"] = x["Torque_Nm"] * x["Tool_wear_min"]
    return x


def seuils_depasses(x, type_pompe: str) -> list[dict]:
    """Contrôle indépendant du modèle : les seuils physiques donnés par la documentation du jeu de données."""
    ecart, vitesse, puissance, fatigue = x["DeltaT_K"], x["Vitesse_rpm"], x["Puissance_W"], x["Fatigue"]
    trouves = []
    if ecart < 8.6 and vitesse < 1380:
        trouves.append({"code": "HDF", "texte": f"écart moteur − air de {ecart:.1f} K (limite 8,6) avec {vitesse:.0f} tr/min (limite 1 380)".replace(".", ",")})
    if puissance < 3500 or puissance > 9000:
        trouves.append({"code": "PWF", "texte": f"puissance de {puissance:.0f} W, hors de la plage 3 500 à 9 000 W"})
    if fatigue > LIMITE_FATIGUE[type_pompe]:
        trouves.append({"code": "OSF", "texte": f"fatigue de {fatigue:.0f} min·N·m, au-dessus de {LIMITE_FATIGUE[type_pompe]} pour le type {type_pompe}"})
    return trouves


class Diagnostiqueur:
    """Charge le modèle une seule fois, au démarrage, puis répond aux demandes."""

    def __init__(self, dossier: Path = DOSSIER_MODELE):
        self.infos = json.loads((dossier / "infos.json").read_text(encoding="utf-8"))
        self.classes, self.colonnes = self.infos["classes"], self.infos["colonnes"]
        self.modele = xgb.Booster()
        self.modele.load_model(dossier / "modele.json")
        if self.modele.feature_names != self.colonnes:
            raise RuntimeError("modele.json et infos.json ne correspondent pas : relancez le notebook de modélisation.")

    def diagnostiquer(self, releves: list[dict]) -> list[dict]:
        x = calculer_variables(releves)[self.colonnes]
        donnees = xgb.DMatrix(x)
        scores = self.modele.predict(donnees)
        # Contributions SHAP : relevés x classes x (9 variables + 1 base)
        apports = self.modele.predict(donnees, pred_contribs=True)
        return [self._resultat(x.iloc[i], scores[i], apports[i], releves[i]["type"]) for i in range(len(x))]

    def _resultat(self, x, scores, apports, type_pompe) -> dict:
        k = int(scores.argmax())
        code = self.classes[k]
        raisons = sorted(({"variable": c, "nom": NOMS[c], "valeur": float(x[c]), "apport": float(a)}
                          for c, a in zip(self.colonnes, apports[k, :-1])), key=lambda r: -abs(r["apport"]))
        seuils = seuils_depasses(x, type_pompe)
        resultat = {
            "code": code, **FICHES[code], "technicien": "",
            # La panne à traiter : celle du modèle ou, s'il répond « normal », celle du seuil franchi
            "panne": code if code != "Normal" or not seuils else seuils[0]["code"],
            "scores": {c: float(s) for c, s in zip(self.classes, scores)},
            "precision": self.infos["precision"][code],
            # Une alerte juste moins d'une fois sur deux n'est pas une urgence : elle se confirme d'abord
            "alerte": "aucune" if code == "Normal" else "haute" if self.infos["precision"][code] >= 0.5 else "a_confirmer",
            "indicateurs": {"ecart_k": float(x["DeltaT_K"]), "puissance_w": float(x["Puissance_W"]),
                            "fatigue": float(x["Fatigue"]), "limite_fatigue": LIMITE_FATIGUE[type_pompe]},
            "raisons": raisons[:4],
            "avertissements": self._avertissements(x),
            "seuils_depasses": seuils,
            # Filet de sécurité : un seuil est franchi, mais le modèle répond autre chose
            "desaccord": bool(seuils) and code not in [s["code"] for s in seuils],
        }
        if resultat["desaccord"] and code == "Normal":
            # On ne dit jamais « rien à faire » quand un seuil est franchi : on envoie l'équipe du seuil
            fiche = FICHES[seuils[0]["code"]]
            resultat.update(titre="Seuil franchi, à vérifier", equipe=fiche["equipe"], consigne=fiche["consigne"], alerte="a_confirmer")
        return resultat

    def _avertissements(self, x) -> list[str]:
        """Un modèle ne sait rien des valeurs qu'il n'a jamais vues : on le signale."""
        hors = [NOMS[c].lower() for c in self.colonnes
                if not self.infos["min"][c] - 1e-6 <= x[c] <= self.infos["max"][c] + 1e-6]
        return [f"Valeur jamais vue pendant l'apprentissage ({', '.join(hors)}) : diagnostic peu fiable."] if hors else []
