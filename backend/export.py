"""Les tables données à Power BI. Un modèle « en étoile » : deux tables de faits (interventions, releves), trois tables qui les décrivent."""
import csv
import io
import math
import zipfile
from datetime import datetime

from .fiches import PANNES
from .historique import Historique
from .tableau import etat_du_parc

ETATS = {"aucune": "Normal", "a_confirmer": "À confirmer", "haute": "Alarme"}
STATUTS = {"ouverte": "Ouverte", "en_cours": "En cours", "cloturee": "Clôturée"}


def _date(texte: str | None) -> str:
    """Une date sans fuseau, que Power BI lit sans réglage."""
    return datetime.fromisoformat(texte).strftime("%Y-%m-%d %H:%M:%S") if texte else ""


def _heures(debut: str | None, fin: str | None):
    return round((datetime.fromisoformat(fin) - datetime.fromisoformat(debut)).total_seconds() / 3600, 2) if debut and fin else ""


def _origine(l: dict) -> str:
    return "Exemple fictif" if l["demo"] else "Capteur simulé" if l["simule"] else {"automate": "Capteur", "manuel": "Saisie", "fichier": "Fichier"}[l["source"]]


def interventions(h: Historique, _):
    repetitions = h.repetitions()
    for l in h.lire(interventions=True, limite=100_000):
        yield {"numero": l["id"], "date": _date(l["date"]), "jour": _date(l["date"])[:10], "pompe": l["pompe"], "panne": l["panne"], "gravite": ETATS[l["alerte"]],
               "statut": STATUTS[l["statut"]], "equipe": l["equipe"], "technicien": l["technicien"] or "Toute l'équipe",
               "debut": _date(l["debut"]), "cloture": _date(l["cloture"]), "attente_h": _heures(l["date"], l["debut"]),
               "traitement_h": _heures(l["debut"], l["cloture"]), "cause_trouvee": l["constat"] or "",
               "confirmee": "" if l["constat"] is None else int(l["constat"] == l["panne"]),
               "releves": repetitions.get(l["id"], 0) + 1, "origine": _origine(l)}


def releves(h: Historique, _):
    for l in h.lire(limite=200_000):
        m = l["releve"]
        yield {"numero": l["id"], "date": _date(l["date"]), "jour": _date(l["date"])[:10], "pompe": l["pompe"], "panne": l["panne"], "etat": ETATS[l["alerte"]],
               "air_k": m["air_k"], "moteur_k": m["moteur_k"], "vitesse": m["vitesse"], "couple": m["couple"], "usure": m["usure"],
               "ecart_k": round(m["moteur_k"] - m["air_k"], 2), "puissance_w": round(m["couple"] * 2 * math.pi * m["vitesse"] / 60, 1),
               "fatigue": round(m["couple"] * m["usure"], 1), "origine": _origine(l)}


def pompes(h: Historique, demarrage: datetime):
    for p in etat_du_parc(h, demarrage):
        yield {"pompe": p["pompe"], "type": p["type"], "zone": p["emplacement"] or "Sans emplacement", "etat": ETATS[p["etat"]],
               "signal": "Non suivie" if not p["surveillee"] else "Sans signal" if p["sans_signal"] else "En ligne"}


def pannes(h: Historique, _):
    pour = h.affectations()
    yield {"panne": "Normal", "libelle": "Fonctionnement normal", "zone_a_controler": "", "confiee_a": ""}
    for code, f in PANNES.items():
        a = pour.get(code)
        yield {"panne": code, "libelle": f"{code}, {f['nom'].lower()}", "zone_a_controler": f["zone"],
               "confiee_a": (a["technicien"] or a["equipe"]) if a else ""}


def equipes(h: Historique, _):
    connues = {e["nom"]: e for e in h.equipes()}
    # Une ancienne équipe supprimée garde ses interventions passées : elle doit rester dans la table
    for nom in dict.fromkeys([*connues, *(l["equipe"] for l in h.charge())]):
        e = connues.get(nom)
        yield {"equipe": nom, "role": e["role"] if e else "Ancienne équipe", "techniciens": len(e["membres"]) if e else 0}


COLONNES = {
    interventions: ["numero", "date", "jour", "pompe", "panne", "gravite", "statut", "equipe", "technicien", "debut", "cloture", "attente_h",
                    "traitement_h", "cause_trouvee", "confirmee", "releves", "origine"],
    releves: ["numero", "date", "jour", "pompe", "panne", "etat", "air_k", "moteur_k", "vitesse", "couple", "usure", "ecart_k", "puissance_w",
              "fatigue", "origine"],
    pompes: ["pompe", "type", "zone", "etat", "signal"],
    pannes: ["panne", "libelle", "zone_a_controler", "confiee_a"],
    equipes: ["equipe", "role", "techniciens"],
}
TABLES = {f.__name__: f for f in COLONNES}


def en_csv(table: str, h: Historique, demarrage: datetime) -> bytes:
    f = TABLES[table]
    texte = io.StringIO()
    w = csv.DictWriter(texte, COLONNES[f], lineterminator="\r\n")   # les titres sont écrits même si la table est vide
    w.writeheader()
    w.writerows(f(h, demarrage))
    return texte.getvalue().encode("utf-8-sig")


def archive(h: Historique, demarrage: datetime) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for table in TABLES:
            z.writestr(f"{table}.csv", en_csv(table, h, demarrage))
    return tampon.getvalue()
