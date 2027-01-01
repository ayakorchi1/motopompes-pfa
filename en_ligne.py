"""La version en ligne (Streamlit Community Cloud), où une seule commande lance tout : l'interface.

C'est donc elle qui démarre le backend et le simulateur, une fois pour tous les visiteurs.
Sur un PC, lancer.py s'en charge et ce fichier ne fait rien.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import streamlit as st

from client import ADRESSE

ICI = Path(__file__).parent
EN_LIGNE = (ICI / "streamlit_app.py").exists()   # ce fichier n'existe que dans la version en ligne
LONGUEUR = 10


class AConfigurer(Exception):
    """Les mots de passe n'ont pas été donnés à Streamlit."""


def comptes_secrets() -> str:
    """Les comptes, avec les mots de passe écrits dans les secrets de Streamlit et jamais dans le code."""
    comptes = json.loads((ICI / "modele" / "comptes.json").read_text(encoding="utf-8"))
    try:
        secrets = dict(st.secrets["mots_de_passe"])
    except (KeyError, FileNotFoundError):
        raise AConfigurer("La partie [mots_de_passe] manque dans les secrets.") from None
    for c in comptes:
        mot = str(secrets.get(c["identifiant"], ""))
        if len(mot) < LONGUEUR or "CHANGER" in mot or mot.endswith("-2027"):
            raise AConfigurer(f"Choisissez un mot de passe personnel d'au moins {LONGUEUR} caractères pour le compte « {c['identifiant']} ».")
        c["mot_de_passe"] = mot
    return json.dumps(comptes)


def demarrer():
    """Garde les deux programmes en marche. Appelé à chaque page, il ne fait presque rien quand tout va bien."""
    if not EN_LIGNE:
        return
    # Gardé dans sys : une mise à jour du code recharge ce fichier, mais pas les programmes déjà lancés
    service = sys.__dict__.setdefault("_motopompes", {"verrou": threading.Lock(), "programmes": [], "comptes": None})
    comptes = comptes_secrets()
    with service["verrou"]:
        if service["comptes"] == comptes and service["programmes"] and all(p.poll() is None for p in service["programmes"]):
            return
        for p in service["programmes"]:
            p.terminate()
            p.wait(timeout=15)
        # Heure du Maroc. La seconde forme sert si le serveur ne connaît pas les fuseaux
        os.environ["TZ"] = "Africa/Casablanca" if Path("/usr/share/zoneinfo/Africa/Casablanca").exists() else "<+01>-1"
        if hasattr(time, "tzset"):
            time.tzset()
        api = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.api:app", "--port", "8000", "--log-level", "warning"], cwd=ICI, env={**os.environ, "COMPTES": comptes})
        service["programmes"] = [api]
        with st.spinner("Démarrage de l'application, environ 30 secondes…"):
            for _ in range(240):
                try:
                    httpx.get(ADRESSE + "/sante", timeout=2, trust_env=False).raise_for_status()
                    break
                except httpx.HTTPError:
                    time.sleep(0.5)
        service["programmes"].append(subprocess.Popen([sys.executable, "simulateur.py"], cwd=ICI / "simulateur"))
        service["comptes"] = comptes
