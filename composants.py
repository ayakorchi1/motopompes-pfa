"""Les éléments dessinés à la main. Chaque fonction renvoie du HTML ; tout texte saisi passe par escape()."""
from datetime import datetime
from html import escape
from urllib.parse import quote

LIBELLES = {"Normal": "Aucune panne", "TWF": "TWF, pièces en fin de vie", "HDF": "HDF, chaleur mal évacuée",
            "PWF": "PWF, puissance hors plage", "OSF": "OSF, pièce usée en surcharge", "RNF": "RNF, cause externe"}
STATUTS = {"ouverte": "Ouverte", "en_cours": "En cours", "cloturee": "Clôturée", "sans_suite": "Sans suite", "rattache": "Déjà signalée"}
ETATS = {"aucune": "Normal", "a_confirmer": "À confirmer", "haute": "Alarme"}
SOURCES = {"automate": "Automatique", "manuel": "Manuel", "fichier": "Fichier", "exemple": "Exemple"}


def nombre(v, decimales=0):
    """12345.6 -> 12 346 (écriture française)"""
    return f"{v:,.{decimales}f}".replace(",", "\u202f").replace(".", ",")


def date(texte, heure=True):
    return datetime.fromisoformat(texte).strftime("%d/%m/%Y %H:%M" if heure else "%d/%m/%Y")


def date_courte(texte):
    return datetime.fromisoformat(texte).strftime("%d/%m %H:%M")


def lien_pompe(pompe):
    return f'<a href="pompes?repere={quote(pompe, safe="")}" target="_self">{escape(pompe)}</a>'


def lien_intervention(i):
    return f'<a href="interventions?numero={int(i)}" target="_self">n° {int(i)}</a>'


def il_y_a(secondes):
    if secondes is None:
        return "jamais"
    if secondes < 90:
        return f"il y a {secondes:.0f} s"
    if secondes < 5400:
        return f"il y a {secondes / 60:.0f} min"
    return f"il y a {secondes / 3600:.0f} h" if secondes < 172800 else f"il y a {secondes / 86400:.0f} j"


def age(texte):
    return (datetime.now().astimezone() - datetime.fromisoformat(texte)).total_seconds() if texte else None


def signal(p):
    if not p["surveillee"]:
        return "Pas de suivi automatique"
    vu = il_y_a(age(p["vu"]))
    return etat("muette", f"Sans signal, vu {vu}" if p["vu"] else "Sans signal, jamais vu") if p["sans_signal"] else vu


def etat(alerte, texte=None):
    return f'<span class="etat {alerte}">{escape(texte or ETATS[alerte])}</span>'


def pour_qui(l):
    """La personne si elle est désignée, sinon toute l'équipe."""
    if not l["equipe"]:
        return "Personne"
    return escape(f"{l['technicien']}, {l['equipe'][0].lower()}{l['equipe'][1:]}" if l["technicien"] else l["equipe"])


def code_panne(code):
    return f'<a href="panne-{code.lower()}" target="_self"><span class="code-panne">{code}</span></a>'


def initiales(nom):
    mots = [m for m in nom.replace("-", " ").split() if m.lower() not in ("équipe", "et", "de", "des", "la", "le", "technicien", "opérateur")] or nom.split()
    return escape(mots[0][:2].upper() if len(mots) == 1 else (mots[0][0] + mots[1][0]).upper())


# ---------- Mise en page ----------

def entete(titre, sous="", action=""):
    return f'<div class="entete"><div><h1>{titre}</h1><p>{sous}</p></div>{action}</div>'


def action(texte, adresse):
    return f'<a class="action" href="{adresse}" target="_self">{texte}</a>'


def panneau(titre, contenu, note="", corps=True):
    contenu = f'<div class="corps">{contenu}</div>' if corps else contenu
    return f'<section class="panneau"><header><h3>{titre}</h3><span>{note}</span></header>{contenu}</section>'


def tableau(colonnes, lignes, vide="Aucune ligne."):
    """colonnes : liste de (titre, classe css). lignes : listes de cellules HTML, ou (classe, cellules)."""
    if not lignes:
        return f'<p class="rien">{vide}</p>'
    tete = "".join(f'<th class="{c}">{t}</th>' for t, c in colonnes)
    corps = ""
    for l in lignes:
        classe, cellules = l if isinstance(l, tuple) else ("", l)
        corps += f'<tr class="{classe}">' + "".join(f'<td class="{c}">{v}</td>' for (_, c), v in zip(colonnes, cellules)) + "</tr>"
    return f'<div class="defile"><table class="liste"><thead><tr>{tete}</tr></thead><tbody>{corps}</tbody></table></div>'


# ---------- Tableau de bord ----------

def chiffres(s):
    en_alarme = sum(p["etat"] == "haute" for p in s["pompes"])
    a_confirmer = sum(p["etat"] == "a_confirmer" for p in s["pompes"])
    muettes = s["surveillees"] - s["en_ligne"]
    taux = f"{s['confirmes']} sur {s['verifies']}" if s["verifies"] else "–"
    cases = [("Pompes en ligne", f"{s['en_ligne']} sur {s['surveillees']}", "haute" if muettes else "",
              f"{muettes} sans signal" if muettes else "aucune pompe oubliée"),
             ("Pompes en alarme", en_alarme, "haute" if en_alarme else "", f"et {a_confirmer} à confirmer"),
             ("Interventions à traiter", len(s["a_traiter"]), "", "ouvertes automatiquement"),
             ("Relevés reçus", nombre(s["releves_heure"]), "", "dans la dernière heure"),
             ("Diagnostics confirmés", taux, "", "après contrôle sur place")]
    return bandeau_chiffres(cases)


def bandeau_chiffres(cases):
    return f'<dl class="panneau chiffres" style="--n:{len(cases)}">' + "".join(
        f'<div><dt>{t}</dt><dd class="{c}">{v}</dd><small>{n}</small></div>' for t, v, c, n in cases) + "</dl>"


SIGNES = {"haute": "◆", "a_confirmer": "●", "muette": "?"}   # l'état se lit aussi sans la couleur


def parc(pompes):
    """Toutes les pompes, rangées par emplacement."""
    zones = {}
    for p in pompes:
        zones.setdefault(p["emplacement"] or "Sans emplacement", []).append(p)
    blocs = ""
    for zone, membres in zones.items():
        cases = ""
        for p in membres:
            # Une alarme passe avant tout ; ensuite, une pompe muette est plus inquiétante qu'une alerte à confirmer
            if p["sans_signal"] and p["etat"] != "haute":
                classe, texte = "muette", "sans signal"
            elif not p["surveillee"] and p["etat"] == "aucune":
                classe, texte = "libre", "non suivie"
            else:
                classe, texte = p["etat"], p["titre"].lower() + (", sans signal" if p["sans_signal"] else "")
            cases += (f'<a class="{classe}" href="pompes?repere={quote(p["pompe"], safe="")}" target="_self" title="{escape(p["pompe"])} : {escape(texte)}">'
                      f'{escape(p["pompe"])}<i>{SIGNES.get(classe, "")}</i></a>')
        alarmes = sum(p["etat"] == "haute" for p in membres)
        note = f'<b>{alarmes} en alarme</b>' if alarmes else "aucune alarme"
        blocs += f'<section><h4>{escape(zone)}<span>{len(membres)} pompe{"s" if len(membres) > 1 else ""}, {note}</span></h4><div class="parc">{cases}</div></section>'
    return f'<div class="zones">{blocs}</div>' if blocs else '<p class="rien">Aucune pompe inscrite.</p>'


def activite(tranches):
    haut = max((t["aucune"] + t["a_confirmer"] + t["haute"] for t in tranches), default=0) or 1
    barres = axe = ""
    for n, t in enumerate(tranches):
        d = datetime.fromisoformat(t["debut"])
        bulle = f"à partir de {d:%H:%M} : {t['aucune']} normaux, {t['a_confirmer']} à confirmer, {t['haute']} alarmes"
        barres += f'<div title="{bulle}">' + "".join(
            f'<span class="{g}" style="height:{100 * t[g] / haut:.1f}%"></span>' for g in ("haute", "a_confirmer", "aucune") if t[g]) + "</div>"
        axe += f"<div>{d:%H:%M}</div>"
    legende = '<div class="legende">' + etat("aucune") + etat("a_confirmer") + etat("haute") + "</div>"
    return f'{legende}<div class="jours" style="margin-top:.8rem">{barres}</div><div class="jours-axe">{axe}</div>'


def pannes_et_equipes(pannes):
    return tableau([("Panne", ""), ("", "large"), ("Pour qui", "large"), ("À traiter", "num")],
                   [[code_panne(p["panne"]), p["nom"], pour_qui(p), f'<b>{p["a_traiter"]}</b>' if p["a_traiter"] else "0"] for p in pannes])


def avancement(c):
    """Ouvertes, en cours et clôturées, sur une seule barre."""
    total = c["ouvertes"] + c["en_cours"] + c["cloturees"]
    barre = "".join(f'<i class="{k}" style="width:{100 * c[n] / total:.1f}%"></i>' for k, n in (("", "ouvertes"), ("cours", "en_cours"), ("fait", "cloturees"))) if total else ""
    return (f'<div class="avance">{barre}</div><span class="note">{c["ouvertes"]} ouverte{"s" if c["ouvertes"] > 1 else ""}, {c["en_cours"]} en cours, '
            f'{c["cloturees"]} clôturée{"s" if c["cloturees"] > 1 else ""}</span>')


# ---------- Un diagnostic ----------

def verdict(r):
    alarme = r["alerte"] != "aucune"
    style = {"aucune": "sain", "a_confirmer": "confirmer", "haute": "alarme"}[r["alerte"]]
    seuil_seul = r["desaccord"] and r["code"] == "Normal"   # le modèle dit « normal », un seuil dit le contraire
    precision = f"""<p class="fiab">Sur 100 alertes de ce type, environ {round(100 * r['precision'])} étaient justes
        pendant la validation.{" Contrôler avant d'arrêter la pompe." if style == "confirmer" else ""}</p>""" if alarme and not seuil_seul else ""
    code = f"<span class='code'>{r['code']}</span>" if alarme and not seuil_seul else ""
    bloc = f"""<section class="verdict {style}">
      <div class="tete"><h2>{r['titre']}</h2>{code}</div>
      <dl><dt>Pompe</dt><dd>{escape(r['pompe'])}, type {r['releve']['type']}</dd>
          <dt>Pour qui</dt><dd><b>{pour_qui(r)}</b></dd>
          <dt>À faire</dt><dd>{r['consigne']}</dd></dl>{precision}</section>"""
    return bloc + (desaccord(r) if r["desaccord"] else "") + "".join(
        f'<section class="desaccord">{escape(a)}</section>' for a in r["avertissements"])


def desaccord(r):
    textes = " ; ".join(escape(s["texte"]) for s in r["seuils_depasses"])
    codes = " ou ".join(s["code"] for s in r["seuils_depasses"])
    reponse = "fonctionnement normal" if r["code"] == "Normal" else r["code"]
    return f"""<section class="desaccord"><b>Le modèle et les seuils ne sont pas d'accord.</b> Un seuil physique est
      franchi : {textes}. Cela correspond à {codes}, alors que le modèle répond « {reponse} ».</section>"""


def cadran(nom, valeur, unite, mini, maxi, bas=None, haut=None, decimales=0, actif=True):
    """Une réglette avec la plage normale en gris et la valeur mesurée. Rouge seulement hors plage (et si actif)."""
    def pos(v):
        return max(0.0, min(100.0, 100 * (v - mini) / (maxi - mini)))
    hors = actif and ((bas is not None and valeur < bas) or (haut is not None and valeur > haut))
    g, d = pos(bas if bas is not None else mini), pos(haut if haut is not None else maxi)
    reperes = "".join(f"<i style='left:{pos(s):.1f}%'></i><small style='left:{pos(s):.1f}%'>{nombre(s, decimales)}</small>"
                      for s in (bas, haut) if s is not None)
    return f"""<div class="cadran {'hors' if hors else ''}">
      <div class="lib"><span>{nom}</span><b>{nombre(valeur, decimales)}<em>{unite}</em></b></div>
      <div class="rail"><div class="plage" style="left:{g:.1f}%;width:{d - g:.1f}%"></div>{reperes}
      <div class="aiguille" style="left:{pos(valeur):.1f}%"></div></div></div>"""


def cadrans(r):
    i, m = r["indicateurs"], r["releve"]
    # HDF demande les deux conditions en même temps : une seule ne déclenche pas le rouge
    surchauffe = i["ecart_k"] < 8.6 and m["vitesse"] < 1380
    return "".join([
        cadran("Écart moteur − air", i["ecart_k"], "K", 6, 14, bas=8.6, decimales=1, actif=surchauffe),
        cadran("Vitesse", m["vitesse"], "tr/min", 1000, 3000, bas=1380, actif=surchauffe),
        cadran("Puissance", i["puissance_w"], "W", 0, 12000, bas=3500, haut=9000),
        cadran("Usure", m["usure"], "min", 0, 260, haut=200),
        cadran("Fatigue", i["fatigue"], "min·N·m", 0, 16000, haut=i["limite_fatigue"]),
    ])


UNITES = {"Air_temp_K": ("K", 1), "Process_temp_K": ("K", 1), "Vitesse_rpm": ("tr/min", 0), "Torque_Nm": ("N·m", 1),
          "Tool_wear_min": ("min", 0), "DeltaT_K": ("K", 1), "Puissance_W": ("W", 0), "Fatigue": ("min·N·m", 0)}


def raisons(r):
    plus_grand = max(abs(x["apport"]) for x in r["raisons"]) or 1
    lignes = ""
    for x in r["raisons"]:
        if x["variable"] == "Type":
            valeur = r["releve"]["type"]
        else:
            unite, dec = UNITES[x["variable"]]
            valeur = f"{nombre(x['valeur'], dec)} {unite}"
        cote = "pour" if x["apport"] >= 0 else "contre"
        lignes += f"""<tr><td>{x['nom']}</td><td class="val">{valeur}</td>
          <td class="barre"><span class="{cote}" style="width:{48 * abs(x['apport']) / plus_grand:.1f}%"></span></td></tr>"""
    return f"""<table class="raisons"><thead><tr><th>Mesure</th><th class="val">Valeur</th>
      <th class="sens"><span>contre</span><span>pour</span></th></tr></thead><tbody>{lignes}</tbody></table>"""


def analyse(r):
    """Les réglettes et les raisons, côte à côte."""
    return ('<div class="grille" style="grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr))">'
            + panneau("Mesures et limites", cadrans(r), "zone grise : plage normale")
            + panneau("Ce qui a pesé dans la réponse du modèle", raisons(r), corps=False) + "</div>")


# ---------- Évolution d'une pompe ----------

def courbe(titre, unite, points, mini, maxi, bas=None, haut=None, decimales=0, alarmes=None):
    """points : liste de (date, valeur), de la plus ancienne à la plus récente. alarmes : à donner si le seuil seul ne suffit pas."""
    temps = [datetime.fromisoformat(d).timestamp() for d, _ in points]
    debut, duree = temps[0], (temps[-1] - temps[0]) or 1
    def y(v):
        return max(3.0, min(97.0, 100 - 100 * (v - mini) / (maxi - mini)))
    sommet, fond = (y(haut) if haut is not None else 0), (y(bas) if bas is not None else 100)
    marques = ""
    for n, (t, (d, v)) in enumerate(zip(temps, points)):
        hors = alarmes[n] if alarmes else (bas is not None and v < bas) or (haut is not None and v > haut)
        x = 50 if len(points) == 1 else 2 + 96 * (t - debut) / duree
        marques += f'<i class="{"hors" if hors else ""}" style="left:{x:.1f}%;top:{y(v):.1f}%" title="{date(d)} : {nombre(v, decimales)} {unite}"></i>'
    return f"""<div class="courbe"><div class="lib"><b>{titre}</b><span>dernier : {nombre(points[-1][1], decimales)} {unite}</span></div>
      <div class="trace"><div class="zone" style="top:{sommet:.1f}%;bottom:{100 - fond:.1f}%"></div>{marques}</div></div>"""


def evolution(lignes):
    """lignes : l'historique d'une pompe, de la plus récente à la plus ancienne."""
    limite = {"L": 11000, "M": 12000, "H": 13000}[lignes[0]["releve"]["type"]]
    serie = lambda f: [(l["date"], f(l["releve"])) for l in reversed(lignes)]
    # HDF demande un écart faible et une vitesse basse en même temps
    surchauffe = [v < 8.6 and vitesse < 1380 for (_, v), (_, vitesse) in
                  zip(serie(lambda m: m["moteur_k"] - m["air_k"]), serie(lambda m: m["vitesse"]))]
    return '<div class="courbes">' + "".join([
        courbe("Puissance", "W", serie(lambda m: m["couple"] * m["vitesse"] * 0.10471975512), 0, 12000, 3500, 9000),
        courbe("Écart moteur − air", "K", serie(lambda m: m["moteur_k"] - m["air_k"]), 7, 13, bas=8.6, decimales=1, alarmes=surchauffe),
        courbe("Usure", "min", serie(lambda m: m["usure"]), 0, 260, haut=200),
        courbe("Fatigue", "min·N·m", serie(lambda m: m["usure"] * m["couple"]), 0, 16000, haut=limite)]) + "</div>"


# ---------- Fiche à imprimer ----------

def fiche_imprimable(r, css):
    mesures = "".join(f"<tr><td>{n}</td><td class='num'>{v}</td></tr>" for n, v in [
        ("Air", f"{nombre(r['releve']['air_k'] - 273.15, 2)} °C"), ("Moteur", f"{nombre(r['releve']['moteur_k'] - 273.15, 2)} °C"),
        ("Vitesse", f"{nombre(r['releve']['vitesse'])} tr/min"), ("Couple", f"{nombre(r['releve']['couple'], 1)} N·m"),
        ("Usure", f"{nombre(r['releve']['usure'])} min")])
    suivi = f"""<p><b>Statut :</b> {STATUTS[r['statut']]}<br><b>Cause trouvée :</b> {LIBELLES.get(r['constat'], '')}<br>
      <b>Commentaire :</b> {escape(r['commentaire'] or '')}</p><p style="margin-top:2.2rem">Intervenant : ______________________
      &nbsp;&nbsp; Date : ______________ &nbsp;&nbsp; Signature : ______________________</p>"""
    demo = '<p class="demo">Relevé simulé à partir du jeu AI4I : ce n\'est pas une vraie pompe.</p>' if r["demo"] or r["simule"] else ""
    return f"""<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>Diagnostic n° {r['id']}, {escape(r['pompe'])}</title>
<style>{css} body {{ font:15px/1.45 Barlow,"Segoe UI",Arial,sans-serif; color:#1a252b; max-width:820px; margin:1.5rem auto; padding:0 1rem;
 -webkit-print-color-adjust:exact; print-color-adjust:exact; }} .panneau, .verdict {{ margin-top:14px; break-inside:avoid; }}
 @media print {{ .imprimer {{ display:none; }} body {{ margin:0 auto; }} }}</style>
<body>{entete(f"Fiche de diagnostic n° {r['id']}", f"Établie le {date(r['date'])}", '<button class="imprimer" onclick="print()">Imprimer</button>')}{demo}
{verdict(r)}<div class="grille" style="grid-template-columns:1fr 1fr">{panneau("Relevé", f"<table class='liste'>{mesures}</table>", corps=False)}
{panneau("Ce qui a pesé dans la réponse", raisons(r), corps=False)}</div>{panneau("Mesures et limites", cadrans(r))}{panneau("Intervention", suivi)}
<p style="color:#55656d">Prototype de PFA entraîné sur des données simulées (AI4I 2020). À confirmer par un technicien.</p></body></html>"""
