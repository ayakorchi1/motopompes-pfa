"""La connexion : qui utilise l'application, et l'écran qui demande le mot de passe."""
import base64
from pathlib import Path

import streamlit as st

from en_ligne import EN_LIGNE
from client import ErreurAPI, NonConnecte, appeler

COOKIE, DUREE = "motopompes_session", 10 * 3600


# Streamlit Community Cloud retire les cookies avant qu'ils n'arrivent à Python. Ce petit script demande donc
# au navigateur de lire le sien, puis le renvoie. Sur un PC, il ne sert pas.
LIRE_COOKIE = f"""export default function({{ setStateValue }}) {{
  const c = document.cookie.split("; ").find(x => x.startsWith("{COOKIE}="));
  setStateValue("jeton", c ? c.slice({len(COOKIE) + 1}) : "aucun");
}}"""


def cookie_du_navigateur() -> str | None:
    """Le jeton gardé par le navigateur, « aucun », ou None s'il n'a pas encore répondu."""
    if not EN_LIGNE:
        return st.context.cookies.get(COOKIE, "aucun")
    return st.components.v2.component("lire_cookie", js=LIRE_COOKIE)(key="lire_cookie", on_jeton_change=lambda: None).jeton


def reconnaitre() -> bool | None:
    """Vrai si une session est ouverte. Le cookie évite de redemander le mot de passe à chaque page."""
    if "jeton" not in st.session_state:
        jeton = cookie_du_navigateur()
        if jeton is None:
            return None
        st.session_state.jeton = None if jeton == "aucun" else jeton
    if not st.session_state.jeton:
        return False
    st.session_state.pop("moi", None)
    try:
        st.session_state.moi = appeler("GET", "/moi")   # relu à chaque page : un droit retiré s'applique tout de suite
        return True
    except NonConnecte:
        st.session_state.jeton = None
        return False


def garder_cookie():
    # Le jeton ne contient que des lettres, des chiffres, « - » et « _ » : il peut être écrit ici sans risque
    st.html(f"<script>document.cookie = '{COOKIE}={st.session_state.jeton}; path=/; max-age={DUREE}; SameSite=Strict' + (location.protocol === 'https:' ? '; Secure' : '')</script>",
            unsafe_allow_javascript=True)


def icone(dessin: str, couleur: str, largeur: int = 32, hauteur: int = 32) -> str:
    """Un petit dessin au trait. Streamlit retire le SVG écrit dans une page : il passe donc par une image."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur} {hauteur}" width="{largeur * 3}" height="{hauteur * 3}" fill="none" stroke="{couleur}" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{dessin}</svg>')
    return f'<img alt="" src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}">'


MOTOPOMPE = ('<path d="M12 16h27v22H12zM12 19H7q-3 0-3 3v10q0 3 3 3h5M18 22h15M18 27h15M18 32h15M2 44h44M12 38v6M37 38v6M39 22h5V9h10v10M41 9h16M44 4h10M49 4v5"/>'
             '<circle cx="62" cy="31" r="13"/><path d="M55 35l5-6 4 3 6-7M66 25h4v4"/>')
ATOUTS = [   # dessin, puis les deux lignes de texte
    ('<path d="M4 4v24h25M8 22l6-8 5 4 9-11M22 7h6v6"/>', "Suivi en temps réel", "des équipements"),
    ('<path d="M16 3l11 4v8q0 9-11 14Q5 24 5 15V7zM11 15l4 4 7-7"/>', "Détection des anomalies", "et alertes"),
    ('<path d="M16 27H4V6h23v9M4 12h23M10 3v6M21 3v6M9 17h3M9 22h3"/><circle cx="23" cy="23" r="6"/><path d="M23 20v3h3"/>', "Meilleure disponibilité", "des motopompes"),
    ('<path d="M3 29h27M6 29v-8h4v8M13 29V16h4v13M20 29V10h4v19M27 29V4"/>', "Performance", "et efficacité"),
]
GOUTTE = '<path d="M16 3q10 12 10 18a10 9 0 0 1-20 0Q6 15 16 3zM11 21q1 4 5 4"/>'


def ecran_de_connexion():
    atouts = "".join(f"<div>{icone(dessin, '#37c3d6')}<b>{titre}</b>{suite}</div>" for dessin, titre, suite in ATOUTS)
    st.html(f"<style>{(Path(__file__).parent / 'connexion.css').read_text(encoding='utf-8')}</style>")
    st.html(f"""<div class="vitrine"><div class="marque">{icone(MOTOPOMPE, '#9fe3ee', 77, 48)}<div><b>Surveillance des<br>motopompes</b>
        <span>Suivez<i>•</i>Analysez<i>•</i>Anticipez</span></div></div><div class="photo"></div><div class="atouts">{atouts}</div>
        <div class="devise">{icone(GOUTTE, '#37c3d6')}Une gestion intelligente pour une exploitation durable</div></div><div class="formes"><i></i><i></i></div>""")
    with st.container(key="acces"):
        st.html(f'<div class="accueil">{icone(MOTOPOMPE, "#00708f", 77, 48)}<h1>Surveillance des motopompes</h1><p>Connectez-vous pour accéder à votre espace</p></div>')
        with st.container(key="carte", border=True):
            formulaire()
            with st.container(key="oubli"):
                if st.button("Mot de passe oublié ?", type="tertiary", icon=":material/lock:"):
                    st.info("Demandez au chef d'équipe : il peut vous en donner un nouveau dans la page Comptes.")


def formulaire():
    with st.form("connexion", border=False):
        identifiant = st.text_input(":material/person: Identifiant", max_chars=40, autocomplete="username", placeholder="Entrez votre identifiant")
        mot_de_passe = st.text_input(":material/lock: Mot de passe", type="password", max_chars=200, autocomplete="current-password", placeholder="Entrez votre mot de passe")
        if st.form_submit_button("Se connecter", type="primary", width="stretch", icon=":material/login:"):
            if not identifiant.strip() or not mot_de_passe:
                st.error("Indiquez l'identifiant et le mot de passe.")
                return
            try:
                st.session_state.jeton = appeler("POST", "/connexion", json={"identifiant": identifiant.strip(), "mot_de_passe": mot_de_passe})["jeton"]
            except ErreurAPI as e:
                st.error(str(e))
                return
            st.rerun()


def se_deconnecter():
    st.session_state.pop("moi", None)
    try:
        appeler("POST", "/deconnexion")
    except ErreurAPI:
        pass
    st.session_state.clear()
    st.session_state.jeton = None   # ne pas reprendre l'ancien cookie, de toute façon refusé par le backend
