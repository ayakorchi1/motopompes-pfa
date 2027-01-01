"""Qui a le droit de faire quoi. Le contrôle est ici, dans le backend : cacher un bouton à l'écran ne suffirait pas.

Les droits de chaque rôle se règlent dans modele/droits.json. Ce fichier dit quelle action protège chaque adresse de l'API.
"""
import hmac
import json
import os
import secrets
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

RACINE = Path(__file__).parent.parent
ROLES = json.loads((RACINE / "modele" / "droits.json").read_text(encoding="utf-8"))

# Sans compte : la connexion, l'état du service, et les tables lues par Power BI (l'API n'écoute que cet ordinateur)
LIBRES = {("POST", "/connexion"), ("GET", "/sante"), ("GET", "/export/powerbi.zip"), ("GET", "/export/{table}.csv")}
# Tout compte connecté
CONNECTE = {("POST", "/deconnexion")}
# Une lecture est permise à tout compte connecté, sauf si elle appartient à une page réservée
PAGES = {"/modele": "fiabilite", "/comptes": "comptes"}
# Toute modification demande une action. Une adresse oubliée ici est refusée à tout le monde
ACTIONS = {
    ("PATCH", "/historique/{identifiant}"): "intervenir",
    ("POST", "/essai"): "saisir", ("POST", "/releves"): "saisir", ("POST", "/diagnostics"): "saisir",
    ("PUT", "/pannes/{panne}/affectation"): "confier",
    ("POST", "/equipes"): "confier", ("PUT", "/equipes/{identifiant}"): "confier", ("DELETE", "/equipes/{identifiant}"): "confier",
    ("POST", "/pompes"): "parc", ("PATCH", "/pompes/{repere:path}"): "parc",
    ("POST", "/demonstration"): "parc", ("DELETE", "/demonstration"): "parc",
    ("POST", "/comptes"): "comptes", ("PUT", "/comptes/{identifiant}"): "comptes", ("DELETE", "/comptes/{identifiant}"): "comptes",
}
# Ce que l'automate (ou le simulateur) peut faire avec sa clé, et rien d'autre
AUTOMATE = {("GET", "/pompes"), ("POST", "/releves")}


def cle_capteurs() -> str:
    """La clé de l'automate, tirée au hasard au premier lancement et gardée dans cle_capteurs.txt."""
    if os.environ.get("CLE_CAPTEURS"):
        return os.environ["CLE_CAPTEURS"]
    fichier = RACINE / "cle_capteurs.txt"
    if not fichier.exists():
        fichier.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    return fichier.read_text(encoding="utf-8").strip()


def peut(compte: dict, action: str) -> bool:
    return action in ROLES.get(compte["role"], {}).get("actions", [])


def fiche(compte: dict) -> dict:
    """Le compte, avec ce que son rôle permet : l'interface s'en sert pour choisir les pages et les boutons."""
    role = ROLES.get(compte["role"], {"nom": compte["role"], "pages": [], "actions": []})
    return {**compte, "titre": role["nom"], "pages": role["pages"], "actions": role["actions"]}


def controler(request: Request, jeton: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False))):
    """Passe avant chaque adresse de l'API."""
    adresse = (request.method, request.scope["route"].path)
    request.state.compte = request.state.jeton = None
    if adresse in LIBRES:
        return
    cle = request.headers.get("X-Cle-Capteurs")
    if cle and adresse in AUTOMATE and hmac.compare_digest(cle.encode(), request.app.state.cle_capteurs.encode()):
        return
    compte = request.app.state.comptes.de_la_session(jeton.credentials) if jeton else None
    if compte is None:
        raise HTTPException(401, "Connectez-vous pour continuer.", headers={"WWW-Authenticate": "Bearer"})
    request.state.compte, request.state.jeton = compte, jeton.credentials
    if adresse[0] == "GET":
        page = PAGES.get(adresse[1])
        permis = page is None or page in fiche(compte)["pages"]
    else:
        permis = adresse in CONNECTE or (adresse in ACTIONS and peut(compte, ACTIONS[adresse]))
    if not permis:
        raise HTTPException(403, "Votre compte ne permet pas cette action.")
