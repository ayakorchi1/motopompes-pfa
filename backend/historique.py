"""La base de données (un fichier SQLite) : le parc de pompes, les relevés diagnostiqués et les interventions."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

TABLES = """
CREATE TABLE IF NOT EXISTS diagnostics (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    date      TEXT NOT NULL,
    pompe     TEXT NOT NULL,
    releve    TEXT NOT NULL,   -- les 6 mesures, en JSON
    code      TEXT NOT NULL,   -- la réponse du modèle
    score     REAL NOT NULL,
    desaccord INTEGER NOT NULL DEFAULT 0,  -- 1 si un seuil physique contredit le modèle
    constat   TEXT             -- la cause trouvée sur place, remplie après l'intervention
);
CREATE TABLE IF NOT EXISTS pompes (
    repere      TEXT PRIMARY KEY,
    type        TEXT NOT NULL,
    emplacement TEXT NOT NULL DEFAULT '',
    intervalle  INTEGER NOT NULL DEFAULT 60,  -- secondes attendues entre deux relevés automatiques
    surveillee  INTEGER NOT NULL DEFAULT 1,   -- 1 si la pompe doit envoyer ses relevés toute seule
    branchee    INTEGER NOT NULL DEFAULT 1,   -- simulation : 0 pour imiter un capteur en panne
    panne       TEXT NOT NULL DEFAULT '',     -- simulation : la panne que le simulateur doit imiter
    attendue_depuis TEXT NOT NULL,            -- début de la surveillance
    vu          TEXT,                         -- date du dernier relevé automatique reçu
    dernier     INTEGER                       -- numéro du dernier diagnostic
);
CREATE TABLE IF NOT EXISTS equipes (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nom     TEXT NOT NULL UNIQUE,
    role    TEXT NOT NULL DEFAULT '',
    membres TEXT NOT NULL DEFAULT '[]'        -- les noms des techniciens, en JSON
);
CREATE TABLE IF NOT EXISTS affectations (
    panne      TEXT PRIMARY KEY,              -- TWF, HDF, PWF, OSF ou RNF
    equipe     INTEGER NOT NULL REFERENCES equipes (id),
    technicien TEXT NOT NULL DEFAULT ''       -- vide : toute l'équipe
);"""
# Colonnes ajoutées après la version 1 : une ancienne base est complétée sans rien perdre
AJOUTS = {"titre": "TEXT", "equipe": "TEXT", "alerte": "TEXT", "statut": "TEXT", "commentaire": "TEXT", "cloture": "TEXT",
          "demo": "INTEGER NOT NULL DEFAULT 0", "source": "TEXT NOT NULL DEFAULT 'manuel'",
          "simule": "INTEGER NOT NULL DEFAULT 0", "intervention": "INTEGER",
          "panne": "TEXT", "technicien": "TEXT NOT NULL DEFAULT ''", "debut": "TEXT",
          "modifie_par": "TEXT"}
A_TRAITER = "statut IN ('ouverte', 'en_cours')"
GARDE_JOURS = 30   # les relevés normaux plus anciens sont effacés, les alertes sont gardées


def maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class Historique:
    def __init__(self, fichier: Path | str):
        self.fichier = str(fichier)
        with closing(self._ouvrir()) as c, c:
            c.executescript(TABLES)
            presentes = {l["name"] for l in c.execute("PRAGMA table_info(diagnostics)")}
            for nom, type_ in AJOUTS.items():
                if nom not in presentes:
                    c.execute(f"ALTER TABLE diagnostics ADD COLUMN {nom} {type_}")
            # Une base de la version 3.0 ne connaît pas encore les pannes provoquées
            self.sans_pannes = "panne" not in {l["name"] for l in c.execute("PRAGMA table_info(pompes)")}
            if self.sans_pannes:
                c.execute("ALTER TABLE pompes ADD COLUMN panne TEXT NOT NULL DEFAULT ''")
            c.execute("CREATE INDEX IF NOT EXISTS par_pompe ON diagnostics (pompe, id)")
            c.execute("CREATE INDEX IF NOT EXISTS par_date ON diagnostics (date)")
            c.execute("CREATE INDEX IF NOT EXISTS par_statut ON diagnostics (statut)")

    def _ouvrir(self):
        c = sqlite3.connect(self.fichier, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def _tout(self, requete, valeurs=()):
        with closing(self._ouvrir()) as c:
            return [dict(l) for l in c.execute(requete, valeurs)]

    # ---------- Le parc ----------

    def version(self) -> int:
        """La version du parc d'exemple déjà installée dans cette base (0 si aucune)."""
        return self._tout("PRAGMA user_version")[0]["user_version"]

    def noter_version(self, version: int):
        with closing(self._ouvrir()) as c, c:
            c.execute(f"PRAGMA user_version = {int(version)}")

    def pompes(self) -> list[dict]:
        return self._tout("SELECT * FROM pompes ORDER BY repere")

    def pompe(self, repere: str) -> dict | None:
        return next(iter(self._tout("SELECT * FROM pompes WHERE repere = ?", (repere,))), None)

    def ajouter_pompes(self, pompes: list[dict]) -> int:
        """Inscrit des pompes. Une pompe déjà connue n'est pas modifiée."""
        with closing(self._ouvrir()) as c, c:
            return sum(c.execute("INSERT OR IGNORE INTO pompes (repere, type, emplacement, intervalle, surveillee, panne, attendue_depuis)"
                                 " VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (p["repere"], p["type"], p.get("emplacement", ""), p.get("intervalle", 60),
                                  int(p.get("surveillee", True)), p.get("panne", ""), maintenant())).rowcount for p in pompes)

    def modifier_pompe(self, repere: str, changements: dict) -> bool:
        # Les noms de colonnes viennent du schéma ReglagePompe, jamais de l'utilisateur
        if changements.get("surveillee"):
            changements = {**changements, "attendue_depuis": maintenant()}
        champs = ", ".join(f"{c} = ?" for c in changements)
        with closing(self._ouvrir()) as c, c:
            return c.execute(f"UPDATE pompes SET {champs} WHERE repere = ?", [*changements.values(), repere]).rowcount == 1

    # ---------- Les relevés ----------

    def ajouter(self, lignes: list[dict]) -> list[int]:
        """Chaque ligne : pompe, releve, r (résultat du modèle), source et, au besoin, simule, date, constat, statut."""
        ids = []
        # Tout est enregistré, ou rien. BEGIN IMMEDIATE : deux relevés simultanés ne peuvent pas ouvrir deux fois la même intervention
        with closing(self._ouvrir()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            pour = self._affectations(c)
            for l in lignes:
                r, date, demo = l["r"], l.get("date") or maintenant(), bool(l.get("demo"))
                statut, intervention = l.get("statut"), None
                if statut is None and r["alerte"] == "aucune":
                    statut = "sans_suite"
                elif statut is None:
                    # Même pompe, même panne, intervention pas encore clôturée : on s'y rattache au lieu d'en créer une autre
                    deja = c.execute(f"SELECT id FROM diagnostics WHERE pompe = ? AND code = ? AND panne = ? AND {A_TRAITER} ORDER BY id LIMIT 1",
                                     (l["pompe"], r["code"], r["panne"])).fetchone()
                    statut, intervention = ("rattache", deja["id"]) if deja else ("ouverte", None)
                # Une alerte est confiée tout de suite à l'équipe chargée de cette panne
                a = pour.get(r["panne"]) if r["alerte"] != "aucune" else None
                equipe, technicien = (a["equipe"], a["technicien"]) if a else (r["equipe"], "")
                # Les « ? » empêchent l'injection SQL : la saisie n'est jamais collée dans la requête
                i = c.execute(
                    "INSERT INTO diagnostics (date, pompe, releve, code, score, desaccord, titre, equipe, alerte, statut, constat,"
                    " cloture, demo, source, simule, intervention, panne, technicien, debut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (date, l["pompe"], json.dumps(l["releve"]), r["code"], r["scores"][r["code"]], int(r["desaccord"]), r["titre"],
                     equipe, r["alerte"], statut, l.get("constat"), l.get("cloture"), int(demo), l["source"],
                     int(bool(l.get("simule"))), intervention, r["panne"], technicien, l.get("debut"))).lastrowid
                if not demo:
                    c.execute("UPDATE pompes SET dernier = ? WHERE repere = ?", (i, l["pompe"]))
                if l["source"] == "automate":   # seule une mesure automatique prouve que le capteur marche
                    c.execute("UPDATE pompes SET vu = ? WHERE repere = ?", (date, l["pompe"]))
                ids.append(i)
        return ids

    # ---------- Les équipes ----------

    def equipes(self) -> list[dict]:
        return [{**e, "membres": json.loads(e["membres"])} for e in self._tout("SELECT * FROM equipes ORDER BY id")]

    @staticmethod
    def _affectations(c) -> dict[str, dict]:
        return {l["panne"]: dict(l) for l in c.execute(
            "SELECT a.panne, a.technicien, e.nom AS equipe, e.id AS equipe_id FROM affectations a JOIN equipes e ON e.id = a.equipe")}

    def affectations(self) -> dict[str, dict]:
        """Qui s'occupe de chaque panne."""
        with closing(self._ouvrir()) as c:
            return self._affectations(c)

    def installer_equipes(self, exemple: list[dict]):
        """Premier lancement : les équipes d'exemple."""
        for e in exemple:
            i = self.enregistrer_equipe(None, e["nom"], e["role"], e["membres"])
            for panne, technicien in e["pannes"].items():
                self.affecter(panne, i, technicien)

    def enregistrer_equipe(self, identifiant: int | None, nom: str, role: str, membres: list[str]) -> int | None:
        """Crée une équipe ou la modifie. Renvoie son numéro, ou None si elle n'existe pas."""
        with closing(self._ouvrir()) as c, c:
            if identifiant is None:
                return c.execute("INSERT INTO equipes (nom, role, membres) VALUES (?, ?, ?)", (nom, role, json.dumps(membres))).lastrowid
            ancien = c.execute("SELECT nom FROM equipes WHERE id = ?", (identifiant,)).fetchone()
            if ancien is None:
                return None
            c.execute("UPDATE equipes SET nom = ?, role = ?, membres = ? WHERE id = ?", (nom, role, json.dumps(membres), identifiant))
            c.execute("UPDATE diagnostics SET equipe = ? WHERE equipe = ?", (nom, ancien["nom"]))
            # Un technicien parti ne garde pas de travail : il revient à toute l'équipe
            presents = ", ".join("?" * len(membres)) or "''"
            c.execute(f"UPDATE affectations SET technicien = '' WHERE equipe = ? AND technicien NOT IN ({presents})", (identifiant, *membres))
            c.execute(f"UPDATE diagnostics SET technicien = '' WHERE equipe = ? AND {A_TRAITER} AND technicien NOT IN ({presents})", (nom, *membres))
            return identifiant

    def supprimer_equipe(self, identifiant: int) -> bool:
        with closing(self._ouvrir()) as c, c:
            return c.execute("DELETE FROM equipes WHERE id = ?", (identifiant,)).rowcount == 1

    def affecter(self, panne: str, equipe: int, technicien: str) -> int:
        """Confie une panne à une équipe. Les interventions pas encore commencées suivent, sauf celles confiées à la main à quelqu'un d'autre."""
        with closing(self._ouvrir()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            avant = self._affectations(c).get(panne)
            c.execute("INSERT OR REPLACE INTO affectations (panne, equipe, technicien) VALUES (?, ?, ?)", (panne, equipe, technicien))
            apres = self._affectations(c)[panne]
            if avant is None:
                return 0
            return c.execute("UPDATE diagnostics SET equipe = ?, technicien = ? WHERE panne = ? AND statut = 'ouverte' AND equipe = ? AND technicien = ?",
                             (apres["equipe"], technicien, panne, avant["equipe"], avant["technicien"])).rowcount

    def lire(self, pompe: str | None = None, interventions: bool = False, a_traiter: bool = False, limite: int = 200,
             panne: str | None = None) -> list[dict]:
        filtres, valeurs = [], []
        if pompe:
            filtres.append("pompe = ?")
            valeurs.append(pompe)
        if panne:
            filtres.append("panne = ?")
            valeurs.append(panne)
        if interventions:
            filtres.append("alerte <> 'aucune' AND statut <> 'rattache'")
        if a_traiter:
            filtres.append(A_TRAITER)
        ou = " WHERE " + " AND ".join(filtres) if filtres else ""
        return [self._ligne(l) for l in self._tout(f"SELECT * FROM diagnostics{ou} ORDER BY date DESC, id DESC LIMIT ?", [*valeurs, limite])]

    def un(self, identifiant: int) -> dict | None:
        l = self._tout("SELECT * FROM diagnostics WHERE id = ?", (identifiant,))
        return self._ligne(l[0]) if l else None

    @staticmethod
    def _ligne(l) -> dict:
        return {**l, "releve": json.loads(l["releve"]), **{c: bool(l[c]) for c in ("desaccord", "demo", "simule")}}

    def suivre(self, identifiant: int, statut: str, constat: str | None, commentaire: str | None,
               equipe: str | None = None, technicien: str | None = None, par: str | None = None) -> bool:
        cloture = maintenant() if statut == "cloturee" else None
        debut = maintenant() if statut != "ouverte" else None
        with closing(self._ouvrir()) as c, c:
            trouve = c.execute("UPDATE diagnostics SET statut = ?, constat = ?, commentaire = ?,"
                               # La première date est gardée : corriger un commentaire ne change pas les durées
                               " debut = CASE WHEN ? IS NULL THEN NULL ELSE COALESCE(debut, ?) END,"
                               " cloture = CASE WHEN ? IS NULL THEN NULL ELSE COALESCE(cloture, ?) END,"
                               " equipe = COALESCE(?, equipe), technicien = COALESCE(?, technicien), modifie_par = ? WHERE id = ?"
                               " AND alerte <> 'aucune' AND statut <> 'rattache'",
                               (statut, constat, commentaire, debut, debut, cloture, cloture, equipe, technicien, par, identifiant)).rowcount == 1
            if trouve and cloture:   # simulation : la pompe est réparée, le simulateur n'imite plus sa panne
                c.execute("UPDATE pompes SET panne = '' WHERE repere = (SELECT pompe FROM diagnostics WHERE id = ?)", (identifiant,))
            return trouve

    # ---------- Les chiffres du tableau de bord ----------

    def derniers(self) -> dict[str, dict]:
        """Le dernier diagnostic de chaque pompe."""
        lignes = self._tout("SELECT d.* FROM diagnostics d JOIN pompes p ON d.id = p.dernier")
        return {l["pompe"]: self._ligne(l) for l in lignes}

    def repetitions(self) -> dict[int, int]:
        """Combien de relevés ont répété chaque intervention."""
        return {l["i"]: l["n"] for l in self._tout(
            "SELECT intervention AS i, COUNT(*) AS n FROM diagnostics WHERE intervention IS NOT NULL GROUP BY intervention")}

    def comptes(self) -> dict:
        return self._tout("SELECT COUNT(*) AS releves, COALESCE(SUM(constat IS NOT NULL), 0) AS verifies,"
                          " COALESCE(SUM(constat = panne), 0) AS confirmes, COALESCE(SUM(demo), 0) AS demo FROM diagnostics")[0]

    def charge(self) -> list[dict]:
        """Le nombre d'interventions par panne, équipe, technicien, gravité et statut."""
        return self._tout("SELECT panne, equipe, technicien, alerte, statut, COUNT(*) AS n FROM diagnostics"
                          " WHERE alerte <> 'aucune' AND statut <> 'rattache' GROUP BY panne, equipe, technicien, alerte, statut")

    def flux(self, depuis: datetime) -> list[dict]:
        return self._tout("SELECT date, alerte, simule FROM diagnostics WHERE date >= ? AND source = 'automate'",
                          (depuis.isoformat(timespec="seconds"),))

    # ---------- Entretien ----------

    def completer(self, diagnostiquer):
        """Met à niveau une base des versions 1 et 2, et efface les vieux relevés normaux."""
        with closing(self._ouvrir()) as c, c:
            for l in c.execute("SELECT id, releve, constat FROM diagnostics WHERE alerte IS NULL").fetchall():
                r = diagnostiquer([json.loads(l["releve"])])[0]
                statut = "cloturee" if l["constat"] else "sans_suite" if r["alerte"] == "aucune" else "ouverte"
                c.execute("UPDATE diagnostics SET titre = ?, equipe = ?, alerte = ?, statut = ? WHERE id = ?",
                          (r["titre"], r["equipe"], r["alerte"], statut, l["id"]))
            # Avant la version 4, les interventions n'étaient confiées à personne en particulier
            pour = self._affectations(c)
            c.execute("UPDATE diagnostics SET panne = 'Normal' WHERE panne IS NULL AND alerte = 'aucune'")
            for l in c.execute("SELECT id, code, releve FROM diagnostics WHERE panne IS NULL").fetchall():
                panne = l["code"] if l["code"] != "Normal" else diagnostiquer([json.loads(l["releve"])])[0]["panne"]
                a = pour.get(panne)
                c.execute("UPDATE diagnostics SET panne = ?, equipe = COALESCE(?, equipe), technicien = ? WHERE id = ?",
                          (panne, a and a["equipe"], a["technicien"] if a else "", l["id"]))
            # L'ancien jeu de démonstration de la version 2 laissait de fausses interventions ouvertes
            c.execute("DELETE FROM diagnostics WHERE demo = 1 AND source = 'manuel'")
            # Les pompes saisies avant la version 3 rejoignent le parc, sans surveillance automatique
            c.execute("INSERT OR IGNORE INTO pompes (repere, type, surveillee, attendue_depuis, dernier) SELECT pompe, json_extract(releve, '$.type'), 0, date, id"
                      " FROM diagnostics WHERE id IN (SELECT MAX(id) FROM diagnostics GROUP BY pompe)")
            c.execute("DELETE FROM diagnostics WHERE alerte = 'aucune' AND date < ? AND id NOT IN (SELECT dernier FROM pompes WHERE dernier IS NOT NULL)",
                      ((datetime.now().astimezone() - timedelta(days=GARDE_JOURS)).isoformat(timespec="seconds"),))

    def effacer_demo(self) -> int:
        with closing(self._ouvrir()) as c, c:
            return c.execute("DELETE FROM diagnostics WHERE demo = 1").rowcount
