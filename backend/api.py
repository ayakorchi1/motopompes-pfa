"""L'API : reçoit les relevés des pompes, contrôle, appelle le modèle, enregistre.

Documentation interactive, une fois lancée : http://127.0.0.1:8000/docs
"""
import csv
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from random import Random
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response

from .comptes import Comptes, DernierChef
from .diagnostic import FICHES, Diagnostiqueur
from .droits import ROLES, cle_capteurs, controler, fiche, peut
from .export import TABLES, archive, en_csv
from .fiches import PANNES
from .historique import Historique
from .schemas import Affectation, CodePanne, Compte, Connexion, Equipe, Lot, NouvellePompe, ReglagePompe, Releve, ReleveDePompe, Suivi
from .tableau import etat_des_equipes, etat_des_pannes, synthese

RACINE = Path(__file__).parent.parent


VERSION_PARC = 2   # à augmenter quand modele/parc.csv reçoit de nouvelles pompes


def lire_csv(nom: str) -> list[dict]:
    with open(RACINE / "modele" / nom, encoding="utf-8") as f:
        return list(csv.DictReader(f))


@asynccontextmanager
async def demarrage(app: FastAPI):
    # Le modèle est chargé une fois : chaque relevé est ensuite diagnostiqué très vite
    app.state.modele = Diagnostiqueur()
    app.state.historique = h = Historique(os.environ.get("HISTORIQUE_DB", RACINE / "historique.db"))
    app.state.demarrage = datetime.now().astimezone()
    if h.version() < VERSION_PARC:   # premier lancement ou mise à jour : le parc d'exemple. Une pompe déjà inscrite ne change pas
        h.ajouter_pompes(lire_csv("parc.csv"))
        h.noter_version(VERSION_PARC)
    if h.sans_pannes:                          # base de la version 3.0 : on y ajoute les pannes d'exemple
        for p in lire_csv("parc.csv"):
            h.modifier_pompe(p["repere"], {"panne": p["panne"]})
    if not h.equipes():   # premier lancement ou mise à jour : les équipes d'exemple
        h.installer_equipes(json.loads((RACINE / "modele" / "equipes.json").read_text(encoding="utf-8")))
    h.completer(app.state.modele.diagnostiquer)
    app.state.comptes = Comptes(h.fichier, {r for r, d in ROLES.items() if "comptes" in d["actions"]})
    if os.environ.get("COMPTES"):   # version en ligne : les mots de passe viennent des secrets, et font foi à chaque démarrage
        app.state.comptes.installer(json.loads(os.environ["COMPTES"]), exemple=False)
    elif not app.state.comptes.tous():   # premier lancement ou mise à jour : un compte d'exemple par rôle
        app.state.comptes.installer(json.loads((RACINE / "modele" / "comptes.json").read_text(encoding="utf-8")))
    app.state.cle_capteurs = cle_capteurs()
    yield


app = FastAPI(title="Surveillance des motopompes", version="4.4", lifespan=demarrage, dependencies=[Depends(controler)])


@app.get("/sante")
def sante():
    """L'API répond-elle ?"""
    return {"etat": "ok", "version": app.version}


# ---------- Les comptes ----------

@app.post("/connexion")
def se_connecter(c: Connexion, request: Request):
    """Échange un identifiant et un mot de passe contre un jeton, à joindre à chaque demande."""
    comptes = request.app.state.comptes
    attente = comptes.attente(c.identifiant)
    if attente:
        raise HTTPException(429, f"Trop d'essais. Réessayez dans {attente} secondes.")
    jeton = comptes.connecter(c.identifiant, c.mot_de_passe)
    if jeton is None:
        raise HTTPException(401, "Identifiant ou mot de passe incorrect.")
    return {"jeton": jeton}


@app.post("/deconnexion")
def se_deconnecter(request: Request):
    """Le jeton ne marche plus."""
    request.app.state.comptes.deconnecter(request.state.jeton)
    return {"etat": "ok"}


@app.get("/moi")
def moi(request: Request):
    """Le compte connecté, ses pages et ses actions."""
    return fiche(request.state.compte)


@app.get("/comptes")
def comptes(request: Request):
    """Les comptes, sans leur mot de passe : il n'est enregistré nulle part."""
    return {"comptes": request.app.state.comptes.tous(), "roles": {r: d["nom"] for r, d in ROLES.items()},
            "actions": {r: d["actions"] for r, d in ROLES.items()}}


def enregistrer_compte(request: Request, identifiant: int | None, c: Compte) -> dict:
    if c.role not in ROLES:
        raise HTTPException(409, "Ce rôle n'existe pas.")
    if identifiant is None and not c.mot_de_passe:
        raise HTTPException(409, "Un nouveau compte doit avoir un mot de passe.")
    try:
        i = request.app.state.comptes.enregistrer(identifiant, c.identifiant, c.nom, c.role, c.mot_de_passe)
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"L'identifiant « {c.identifiant} » est déjà pris.") from None
    except DernierChef:
        raise HTTPException(409, "Il faut garder au moins un compte qui peut gérer les autres.") from None
    if i is None:
        raise HTTPException(404, "Ce compte n'existe pas.")
    return next(x for x in request.app.state.comptes.tous() if x["id"] == i)


@app.post("/comptes", status_code=201)
def creer_compte(compte: Compte, request: Request):
    return enregistrer_compte(request, None, compte)


@app.put("/comptes/{identifiant}")
def modifier_compte(identifiant: int, compte: Compte, request: Request):
    """Sans mot de passe, l'ancien est gardé."""
    return enregistrer_compte(request, identifiant, compte)


@app.delete("/comptes/{identifiant}")
def supprimer_compte(identifiant: int, request: Request):
    if identifiant == request.state.compte["id"]:
        raise HTTPException(409, "Vous ne pouvez pas supprimer votre propre compte.")
    try:
        if not request.app.state.comptes.supprimer(identifiant):
            raise HTTPException(404, "Ce compte n'existe pas.")
    except DernierChef:
        raise HTTPException(409, "Il faut garder au moins un compte qui peut gérer les autres.") from None
    return {"supprime": identifiant}


@app.get("/modele")
def modele(request: Request):
    """Fiche du modèle : classes, équipes et fiabilité mesurée en validation."""
    infos = request.app.state.modele.infos
    return {"classes": [{"code": c, **FICHES[c], "rappel": infos["rappel"][c], "precision": infos["precision"][c]}
                        for c in infos["classes"]]}


@app.get("/synthese")
def tableau_de_bord(request: Request):
    """L'état de tout le parc, les interventions à traiter et l'activité de la dernière heure."""
    return synthese(request.app.state.historique, request.app.state.demarrage)


# ---------- Le parc ----------

@app.get("/pompes")
def pompes(request: Request):
    """Les pompes inscrites."""
    return request.app.state.historique.pompes()


@app.post("/pompes", status_code=201)
def inscrire(pompe: NouvellePompe, request: Request):
    """Ajoute une pompe au parc."""
    repere = pompe.repere.strip()
    if not repere or not request.app.state.historique.ajouter_pompes([{**pompe.model_dump(), "repere": repere}]):
        raise HTTPException(409, f"La pompe {repere} est déjà inscrite.")
    return request.app.state.historique.pompe(repere)


@app.patch("/pompes/{repere:path}")
def regler(repere: str, reglage: ReglagePompe, request: Request):
    """Modifie les réglages d'une pompe."""
    changements = reglage.model_dump(exclude_none=True)
    if not changements:
        raise HTTPException(400, "Aucun réglage à modifier.")
    if not request.app.state.historique.modifier_pompe(repere, changements):
        raise HTTPException(404, f"La pompe {repere} n'est pas inscrite dans le parc.")
    return request.app.state.historique.pompe(repere)


# ---------- Les relevés ----------

@app.post("/releves", status_code=201)
def recevoir(releve: ReleveDePompe, request: Request):
    """L'entrée des automates : un relevé arrive, il est diagnostiqué, et une alerte ouvre une intervention."""
    # Une personne ne peut pas se faire passer pour un capteur, ni l'inverse
    if (request.state.compte is None) != (releve.source == "automate") or (request.state.compte and releve.simule):
        raise HTTPException(403, "Un relevé automatique vient de l'automate, une saisie manuelle vient d'un compte.")
    h = request.app.state.historique
    pompe = h.pompe(releve.pompe.strip())
    if pompe is None:
        raise HTTPException(404, f"La pompe {releve.pompe} n'est pas inscrite dans le parc.")
    mesures = {"type": pompe["type"], **releve.model_dump(exclude={"pompe", "source", "simule"})}
    r = request.app.state.modele.diagnostiquer([mesures])[0]
    identifiant = h.ajouter([{"pompe": pompe["repere"], "releve": mesures, "r": r, "source": releve.source, "simule": releve.simule}])[0]
    return {**r, **h.un(identifiant)}


def confier(request: Request, resultats: list[dict]) -> list[dict]:
    """Remplace le métier conseillé par l'équipe réellement chargée de la panne."""
    pour = request.app.state.historique.affectations()
    for r in resultats:
        if r["alerte"] != "aucune" and r["panne"] in pour:
            r.update(equipe=pour[r["panne"]]["equipe"], technicien=pour[r["panne"]]["technicien"])
    return resultats


@app.post("/essai")
def essayer(releve: Releve, request: Request):
    """Diagnostique des mesures sans rien enregistrer."""
    mesures = releve.model_dump()
    return {"pompe": "Essai", "releve": mesures, **confier(request, request.app.state.modele.diagnostiquer([mesures]))[0]}


@app.post("/diagnostics")
def diagnostics(lot: Lot, request: Request):
    """Diagnostique un fichier entier et, sur demande, l'ajoute à l'historique."""
    h = request.app.state.historique
    mesures = [r.model_dump(exclude={"pompe"}) for r in lot.releves]
    if lot.enregistrer:
        # Une pompe inconnue rejoint le parc, sans surveillance automatique ; une pompe connue doit garder son type
        h.ajouter_pompes([{"repere": l.pompe.strip(), "type": l.type, "surveillee": False} for l in lot.releves])
        types = {p["repere"]: p["type"] for p in h.pompes()}
        faux = sorted({l.pompe for l in lot.releves if types[l.pompe.strip()] != l.type})
        if faux:
            raise HTTPException(409, "Type différent de celui du parc pour : " + ", ".join(faux[:5]))
    rs = confier(request, request.app.state.modele.diagnostiquer(mesures))
    if lot.enregistrer:
        h.ajouter([{"pompe": l.pompe.strip(), "releve": m, "r": r, "source": "fichier"} for l, m, r in zip(lot.releves, mesures, rs)])
    return [{k: r[k] for k in ("code", "panne", "titre", "equipe", "technicien", "alerte", "desaccord")} for r in rs]


# ---------- L'historique et les interventions ----------

@app.get("/historique")
def historique(request: Request, pompe: str | None = None, panne: CodePanne | None = None, interventions: bool = False,
               limite: int = Query(200, ge=1, le=20000)):
    """Les relevés enregistrés, ou seulement les interventions, du plus récent au plus ancien."""
    return request.app.state.historique.lire(pompe, interventions, limite=limite, panne=panne)


@app.get("/diagnostic/{identifiant}")
def relire(identifiant: int, request: Request):
    """Un diagnostic enregistré, avec ses explications recalculées à partir des mesures."""
    ligne = request.app.state.historique.un(identifiant)
    if ligne is None:
        raise HTTPException(404, "Ce diagnostic n'existe pas.")
    return {**request.app.state.modele.diagnostiquer([ligne["releve"]])[0], **ligne}


@app.patch("/historique/{identifiant}")
def suivre(identifiant: int, suivi: Suivi, request: Request):
    """Fait avancer une intervention, jusqu'à la cause réellement trouvée."""
    if suivi.equipe_id is not None and not peut(request.state.compte, "confier"):
        raise HTTPException(403, "Votre compte ne permet pas de confier une intervention à quelqu'un d'autre.")
    commentaire = (suivi.commentaire or "").strip() or None
    equipe = verifier_membre(request, suivi.equipe_id, suivi.technicien)["nom"] if suivi.equipe_id is not None else None
    if not request.app.state.historique.suivre(identifiant, suivi.statut, suivi.constat, commentaire, equipe,
                                               suivi.technicien if equipe else None, request.state.compte["nom"]):
        raise HTTPException(404, "Cette intervention n'existe pas.")
    return request.app.state.historique.un(identifiant)


# ---------- Les pannes et les équipes ----------

def verifier_membre(request: Request, equipe_id: int, technicien: str) -> dict:
    equipe = next((e for e in request.app.state.historique.equipes() if e["id"] == equipe_id), None)
    if equipe is None:
        raise HTTPException(404, "Cette équipe n'existe pas.")
    if technicien and technicien not in equipe["membres"]:
        raise HTTPException(409, f"{technicien} ne fait pas partie de : {equipe['nom']}.")
    return equipe


@app.get("/pannes")
def pannes(request: Request):
    """Les 5 pannes : leur fiche, à qui elles sont confiées et leurs interventions en chiffres."""
    infos = request.app.state.modele.infos
    return [{**PANNES[p["panne"]], "precision": infos["precision"][p["panne"]], "rappel": infos["rappel"][p["panne"]], **p}
            for p in etat_des_pannes(request.app.state.historique)]


@app.put("/pannes/{panne}/affectation")
def affecter(panne: CodePanne, a: Affectation, request: Request):
    """Confie une panne à une équipe ou à un technicien. Les interventions pas encore commencées suivent."""
    verifier_membre(request, a.equipe_id, a.technicien)
    return {"deplacees": request.app.state.historique.affecter(panne, a.equipe_id, a.technicien)}


@app.get("/equipes")
def equipes(request: Request):
    """Les équipes, leurs techniciens, leurs pannes et leur charge de travail."""
    return etat_des_equipes(request.app.state.historique)


def enregistrer(request: Request, identifiant: int | None, e: Equipe) -> dict:
    try:
        i = request.app.state.historique.enregistrer_equipe(identifiant, e.nom, e.role, e.membres)
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"Une équipe s'appelle déjà « {e.nom} ».") from None
    if i is None:
        raise HTTPException(404, "Cette équipe n'existe pas.")
    return next(x for x in etat_des_equipes(request.app.state.historique) if x["id"] == i)


@app.post("/equipes", status_code=201)
def creer_equipe(equipe: Equipe, request: Request):
    return enregistrer(request, None, equipe)


@app.put("/equipes/{identifiant}")
def modifier_equipe(identifiant: int, equipe: Equipe, request: Request):
    return enregistrer(request, identifiant, equipe)


@app.delete("/equipes/{identifiant}")
def supprimer_equipe(identifiant: int, request: Request):
    """Une équipe qui a encore du travail ne peut pas être supprimée."""
    e = next((x for x in etat_des_equipes(request.app.state.historique) if x["id"] == identifiant), None)
    if e is None:
        raise HTTPException(404, "Cette équipe n'existe pas.")
    if e["pannes"] or e["a_traiter"]:
        raise HTTPException(409, "Cette équipe a encore des pannes ou des interventions. Confiez-les d'abord à une autre équipe.")
    request.app.state.historique.supprimer_equipe(identifiant)
    return {"supprimee": e["nom"]}


# ---------- Les données pour Power BI ----------

@app.get("/export/powerbi.zip")
def exporter_tout(request: Request):
    """Les 5 tables dans un seul fichier, pour travailler sans l'application."""
    return Response(archive(request.app.state.historique, request.app.state.demarrage), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=donnees_powerbi.zip"})


@app.get("/export/{table}.csv")
def exporter(table: str, request: Request):
    """Une table, lue directement par Power BI à chaque actualisation."""
    if table not in TABLES:
        raise HTTPException(404, "Tables disponibles : " + ", ".join(TABLES))
    return Response(en_csv(table, request.app.state.historique, request.app.state.demarrage), media_type="text/csv; charset=utf-8")


# ---------- Un historique d'exemple ----------

@app.post("/demonstration", status_code=201)
def charger_demonstration(request: Request):
    """Ajoute 14 jours d'historique : de vrais relevés du jeu AI4I, avec des repères de pompe, des dates et des délais fictifs."""
    h, maintenant, a_ajouter = request.app.state.historique, datetime.now().astimezone(), []
    lignes = lire_csv("demonstration.csv")
    mesures = [{"type": l["type"], **{c: float(l[c]) for c in ("air_k", "moteur_k", "vitesse", "couple", "usure")}} for l in lignes]
    hasard = Random(1)   # délais inventés, toujours les mêmes, pour que les graphiques aient quelque chose à montrer
    for l, m, r in zip(lignes, mesures, request.app.state.modele.diagnostiquer(mesures)):
        date = maintenant - timedelta(days=1, hours=float(l["il_y_a_heures"]))
        ligne = {"pompe": l["pompe"], "releve": m, "r": r, "demo": True, "source": "exemple", "date": date.isoformat(timespec="seconds")}
        if r["alerte"] != "aucune":   # ces alertes passées sont déjà traitées, avec la vraie cause du jeu de données
            debut = date + timedelta(hours=hasard.uniform(0.5, 6))
            ligne.update(statut="cloturee", constat=l["verite"], debut=debut.isoformat(timespec="seconds"),
                         cloture=(debut + timedelta(hours=hasard.uniform(1, 12))).isoformat(timespec="seconds"))
        a_ajouter.append(ligne)
    h.effacer_demo()
    return {"ajoutes": len(h.ajouter(a_ajouter))}


@app.delete("/demonstration")
def effacer_demonstration(request: Request):
    """Retire l'historique d'exemple. Les autres relevés restent."""
    return {"effaces": request.app.state.historique.effacer_demo()}
