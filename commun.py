"""Ce que plusieurs écrans partagent."""
from pathlib import Path

import streamlit as st

CSS = (Path(__file__).parent / "style.css").read_text(encoding="utf-8")

# Relevés de démonstration : type, air °C, moteur °C, vitesse, couple, usure
EXEMPLES = {
    "Pompe saine": ("M", 24.95, 35.45, 1551, 42.8, 0),
    "Atelier chaud, rotation lente": ("L", 29.35, 37.75, 1300, 55.0, 100),
    "Moteur en surpuissance": ("M", 24.95, 35.45, 1400, 65.0, 0),
    "Pulpe épaisse, pièce usée": ("L", 24.95, 35.45, 1380, 60.0, 190),
    "Pièces en fin de vie": ("L", 26.85, 36.85, 1500, 40.0, 215),
}


def choix_equipes(equipes):
    """Toutes les façons de confier un travail : à une équipe entière ou à l'un de ses techniciens."""
    return [(e["id"], t) for e in equipes for t in ("", *e["membres"])]


def nom_choix(equipes):
    noms = {e["id"]: e["nom"] for e in equipes}
    return lambda c: f"{noms[c[0]]}, {c[1]}" if c[1] else f"{noms[c[0]]} (toute l'équipe)"


def bouton_fiche(r):
    import composants as ui
    st.download_button("Télécharger la fiche à imprimer", ui.fiche_imprimable(r, CSS), f"diagnostic_{r['id']}.html", "text/html",
                       icon=":material/print:", help="S'ouvre dans le navigateur. Ctrl+P permet de l'enregistrer en PDF.")
