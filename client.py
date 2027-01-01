"""Le seul endroit où l'interface parle au backend."""
import os

import httpx
import streamlit as st

ADRESSE = os.environ.get("API_URL", "http://127.0.0.1:8000")


class ErreurAPI(Exception):
    """Message lisible par l'utilisateur."""


class NonConnecte(ErreurAPI):
    """La session est finie, ou n'a pas commencé."""


def appeler(methode: str, chemin: str, **options):
    jeton = st.session_state.get("jeton")
    try:
        r = httpx.request(methode, ADRESSE + chemin, timeout=60, trust_env=False,
                          headers={"Authorization": f"Bearer {jeton}"} if jeton else {}, **options)
    except httpx.HTTPError:
        raise ErreurAPI("Le service de diagnostic ne répond pas. Relancez l'application.") from None
    if r.status_code == 422:
        messages = []
        for e in r.json()["detail"]:
            champ = next((str(p) for p in reversed(e["loc"]) if isinstance(p, str)), "")
            messages.append(e["msg"].removeprefix("Value error, ") if e["type"] == "value_error" else f"valeur refusée pour « {champ} »")
        raise ErreurAPI("Saisie refusée : " + " ; ".join(dict.fromkeys(messages[:3])))
    if r.status_code == 401:
        if "moi" in st.session_state:   # la session s'est terminée pendant l'utilisation : retour à l'écran de connexion
            del st.session_state.moi
            st.rerun()
        raise NonConnecte(r.json()["detail"])
    if r.status_code in (400, 403, 404, 409, 429):
        raise ErreurAPI(r.json()["detail"])
    if r.is_error:
        raise ErreurAPI(f"Le service de diagnostic a renvoyé une erreur ({r.status_code}).")
    return r.json()


def peut(action: str) -> bool:
    """Le compte connecté peut-il faire cette action ? Le backend vérifie aussi, à chaque demande."""
    return action in st.session_state.moi["actions"]


def voit(page: str) -> bool:
    return page in st.session_state.moi["pages"]
