"""Le dessin de la motopompe : chaque panne est montrée à l'endroit à contrôler. Dessin simplifié, pas un plan de montage."""
import base64
import math
from html import escape

# Pour chaque panne : position de l'étiquette, puis point du dessin qu'elle désigne
REPERES = {"PWF": ((60, 34), (60, 92)), "HDF": ((232, 34), (232, 98)), "OSF": ((408, 34), (408, 126)),
           "TWF": ((516, 34), (540, 128)), "RNF": ((690, 34), None)}


def _dessin() -> str:
    ailettes = "".join(f'<line x1="208" x2="368" y1="{y}" y2="{y}"/>' for y in range(112, 196, 12))
    grille = "".join(f'<line x1="177" x2="197" y1="{y}" y2="{y}"/>' for y in range(118, 190, 10))
    aubes = "".join(f'<path d="M550 150 q{18 * math.cos(a):.1f} {18 * math.sin(a):.1f} {31 * math.cos(a + .75):.1f} {31 * math.sin(a + .75):.1f}"/>'
                    for a in (k * math.pi / 3 for k in range(6)))
    return f"""
  <path class="socle" d="M150 214 h490 v12 h-490 z M225 202 h26 v12 h-26 z M330 202 h26 v12 h-26 z M522 202 h58 v12 h-58 z"/>
  <g class="z PWF"><rect x="22" y="92" width="78" height="134" rx="2"/><rect class="clair" x="34" y="104" width="54" height="24"/>
    <path class="fil" d="M40 120 l8 -9 8 9 8 -9 8 9 8 -9"/><circle class="clair" cx="44" cy="146" r="5"/><circle class="clair" cx="61" cy="146" r="5"/>
    <path class="fil" d="M100 190 h28 v-98 h134"/><rect x="262" y="82" width="52" height="18"/></g>
  <g class="z HDF"><path d="M204 102 h-20 q-12 0 -12 12 v76 q0 12 12 12 h20 z"/><rect x="204" y="98" width="168" height="106" rx="3"/><g class="fin">{ailettes}{grille}</g></g>
  <g class="z OSF"><rect x="372" y="144" width="70" height="13"/><rect x="394" y="126" width="12" height="49"/><rect x="410" y="126" width="12" height="49"/><path d="M442 122 h44 l12 10 v37 l-12 10 h-44 z"/></g>
  <path class="corps" d="M550 90 a60 60 0 1 0 60 60 v-96 h-38 v40 a60 60 0 0 0 -22 -4 z"/><rect class="corps" x="566" y="44" width="50" height="10"/>
  <rect class="corps" x="609" y="132" width="86" height="36"/><rect class="corps" x="695" y="124" width="10" height="52"/>
  <g class="z TWF"><circle cx="550" cy="150" r="36"/><g class="fin">{aubes}</g><circle class="clair" cx="550" cy="150" r="6"/></g>
  <path class="flux" d="M744 150 h-28 m9 -6 l-9 6 9 6"/><path class="flux" d="M591 40 v-26 m-6 9 l6 -9 6 9"/>"""


NEUTRE, TRAIT = "#e9eef0", "#55656d"
COULEURS = {"vue": ("#bcd6e2", "#1d5c7a"), "a_confirmer": ("#ffe3a1", "#9a6200"), "haute": ("#eeb3ae", "#b3261e")}
STYLE = (f"svg{{stroke:{TRAIT};stroke-width:1.3;fill:{NEUTRE}}}.socle{{fill:#cfd7db}}.corps{{fill:#f4f6f7}}.clair{{fill:#fff}}.fil,.flux{{fill:none;stroke-width:1.6}}"
         ".fin line,.fin path{fill:none;stroke-width:1;opacity:.65}.renvoi{stroke-dasharray:3 3;stroke-width:1}")
LARGEUR, HAUTEUR = 760, 236


def schema(pannes: list[dict], choisie: str | None = None) -> str:
    """Colore les zones : rouge ou orange s'il y a des interventions à traiter, bleu pour la page en cours.

    Streamlit retire le SVG écrit dans une page. Le dessin passe donc par une image, et les étiquettes cliquables sont posées dessus."""
    style, traits, marques = STYLE, "", ""
    for p in pannes:
        code = p["panne"]
        if choisie and code != choisie:
            continue
        etat = "vue" if choisie else "haute" if p["alarmes"] else "a_confirmer" if p["a_traiter"] else ""
        if etat:
            fond, bord = COULEURS[etat]
            zones = ["PWF", "HDF", "OSF", "TWF"] if code == "RNF" and choisie else [code]
            style += "".join(f".{z}{{fill:{fond};stroke:{bord}}}" for z in zones)
        (x, y), point = REPERES[code]
        if point:
            traits += f'<line class="renvoi" x1="{x}" y1="{y}" x2="{point[0]}" y2="{point[1]}"/>'
        texte = code if choisie else f"{code} : {p['a_traiter']}"
        marques += (f'<a class="{etat}" href="panne-{code.lower()}" target="_self" title="{escape(p["nom"])}" '
                    f'style="left:{100 * x / LARGEUR:.2f}%;top:{100 * y / HAUTEUR:.2f}%">{texte}</a>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGEUR} {HAUTEUR}" width="{LARGEUR}" height="{HAUTEUR}">'
           f"<style>{style}</style>{_dessin()}{traits}</svg>")
    image = base64.b64encode(svg.encode()).decode()
    return (f'<div class="schema"><img src="data:image/svg+xml;base64,{image}" alt="Schéma simplifié de la motopompe">{marques}'
            f'<small style="left:{100 * 730 / LARGEUR:.1f}%;top:{100 * 176 / HAUTEUR:.1f}%">pulpe</small></div>')
