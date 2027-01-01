"""L'état du parc et les chiffres du tableau de bord."""
from datetime import datetime, timedelta

from .fiches import PANNES
from .historique import Historique

GRAVITE = {"aucune": 0, "a_confirmer": 1, "haute": 2}
RELEVES_MANQUES = 2   # au-delà de 2 relevés manqués, la pompe est déclarée sans signal
TRANCHE = 5           # minutes par barre du graphique


def etat_du_parc(h: Historique, demarrage: datetime) -> list[dict]:
    """Une ligne par pompe inscrite, même si elle n'a jamais rien envoyé : c'est ce qui empêche d'en oublier une."""
    maintenant = datetime.now().astimezone()
    derniers, ouvertes = h.derniers(), {}
    for l in h.lire(a_traiter=True, limite=10000):
        if l["pompe"] not in ouvertes or GRAVITE[l["alerte"]] > GRAVITE[ouvertes[l["pompe"]]["alerte"]]:
            ouvertes[l["pompe"]] = l
    parc = []
    for p in h.pompes():
        dernier, ouverte = derniers.get(p["repere"]), ouvertes.get(p["repere"])
        # Après un démarrage ou une inscription, on laisse à la pompe le temps d'envoyer son premier relevé
        reference = max(demarrage, *(datetime.fromisoformat(d) for d in (p["vu"], p["attendue_depuis"]) if d))
        silence = (maintenant - reference).total_seconds()
        parc.append({
            "pompe": p["repere"], "type": p["type"], "emplacement": p["emplacement"], "intervalle": p["intervalle"],
            "surveillee": bool(p["surveillee"]), "branchee": bool(p["branchee"]), "panne": p["panne"], "vu": p["vu"],
            "sans_signal": bool(p["surveillee"]) and silence > RELEVES_MANQUES * p["intervalle"],
            "etat": ouverte["alerte"] if ouverte else "aucune",
            "titre": ouverte["titre"] if ouverte else "Fonctionnement normal",
            "intervention": ouverte["id"] if ouverte else None,
            "date": dernier["date"] if dernier else None, "usure": dernier["releve"]["usure"] if dernier else None,
        })
    return parc


def compter(charge: list[dict]) -> dict:
    """Résume des interventions en quelques chiffres."""
    def n(*statuts, **filtres):
        return sum(l["n"] for l in charge if l["statut"] in statuts and all(l[k] == v for k, v in filtres.items()))
    return {"ouvertes": n("ouverte"), "en_cours": n("en_cours"), "cloturees": n("cloturee"),
            "a_traiter": n("ouverte", "en_cours"), "alarmes": n("ouverte", "en_cours", alerte="haute")}


def etat_des_pannes(h: Historique) -> list[dict]:
    """Une ligne par panne : à qui elle est confiée et où en sont ses interventions."""
    pour, charge = h.affectations(), h.charge()
    return [{"panne": p, "nom": PANNES[p]["nom"], "equipe_id": None, "equipe": "", "technicien": "", **pour.get(p, {}),
             **compter([l for l in charge if l["panne"] == p])} for p in PANNES]


def etat_des_equipes(h: Historique) -> list[dict]:
    """Une ligne par équipe : ses pannes et le travail de chaque technicien."""
    pour, charge = h.affectations(), h.charge()
    lignes = []
    for e in h.equipes():
        sienne = [l for l in charge if l["equipe"] == e["nom"]]
        def travail(technicien):
            return {"nom": technicien, "pannes": [p for p, a in pour.items() if a["equipe_id"] == e["id"] and a["technicien"] == technicien],
                    **compter([l for l in sienne if l["technicien"] == technicien])}
        lignes.append({**e, "pannes": [p for p in PANNES if p in pour and pour[p]["equipe_id"] == e["id"]], **compter(sienne),
                       "techniciens": [travail(m) for m in e["membres"]], "commun": travail("")})
    return lignes


def synthese(h: Historique, demarrage: datetime) -> dict:
    maintenant = datetime.now().astimezone()
    pompes, repetitions, comptes = etat_du_parc(h, demarrage), h.repetitions(), h.comptes()
    a_traiter = sorted(h.lire(a_traiter=True, limite=10000), key=lambda l: (-GRAVITE[l["alerte"]], l["date"]))

    debut = maintenant - timedelta(minutes=60)
    tranches = [{"debut": (debut + timedelta(minutes=TRANCHE * i)).isoformat(timespec="seconds"), **dict.fromkeys(GRAVITE, 0)}
                for i in range(60 // TRANCHE)]
    flux = h.flux(debut)
    for l in flux:
        i = int((datetime.fromisoformat(l["date"]) - debut).total_seconds() // (60 * TRANCHE))
        tranches[max(0, min(i, len(tranches) - 1))][l["alerte"]] += 1
    dernier = max((datetime.fromisoformat(p["vu"]) for p in pompes if p["vu"]), default=None)
    surveillees = [p for p in pompes if p["surveillee"]]
    return {
        "pompes": pompes,
        "surveillees": len(surveillees),
        "en_ligne": sum(not p["sans_signal"] for p in surveillees),
        "a_traiter": [{**l, "repetitions": repetitions.get(l["id"], 0)} for l in a_traiter],
        "releves": comptes["releves"], "releves_heure": len(flux),
        "dernier_releve_s": max(0, round((maintenant - dernier).total_seconds())) if dernier else None,
        "verifies": comptes["verifies"], "confirmes": comptes["confirmes"],
        "tranches": tranches,
        "pannes": etat_des_pannes(h),
        "simule": any(l["simule"] for l in flux), "demo": bool(comptes["demo"]),
    }
