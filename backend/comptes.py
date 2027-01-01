"""Les comptes et les sessions. Un mot de passe n'est jamais enregistré : on garde seulement son empreinte."""
import hashlib
import hmac
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

DUREE = 10 * 3600   # une session dure 10 heures, le temps d'une journée de travail
ESSAIS, PAUSE = 5, 60   # après 5 mots de passe faux, l'identifiant attend 60 secondes

TABLES = """
CREATE TABLE IF NOT EXISTS comptes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    identifiant TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nom         TEXT NOT NULL,
    role        TEXT NOT NULL,
    sel         BLOB NOT NULL,
    empreinte   BLOB NOT NULL,
    exemple     INTEGER NOT NULL DEFAULT 0   -- 1 tant que le mot de passe d'exemple n'a pas été changé
);
CREATE TABLE IF NOT EXISTS sessions (
    empreinte TEXT PRIMARY KEY,              -- l'empreinte du jeton, pas le jeton
    compte    INTEGER NOT NULL,
    expire    REAL NOT NULL
);"""
PUBLIC = "c.id, c.identifiant, c.nom, c.role, c.exemple"


class DernierChef(Exception):
    """Il faut toujours au moins un compte capable de gérer les autres."""


def calculer(mot_de_passe: str, sel: bytes) -> bytes:
    """Volontairement lent : essayer des millions de mots de passe devient impossible."""
    return hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=2**14, r=8, p=1)


def empreinte_du_jeton(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


class Comptes:
    def __init__(self, fichier: Path | str, roles_gestionnaires: set[str]):
        self.fichier, self.gestionnaires, self.echecs = str(fichier), roles_gestionnaires, {}
        with closing(self._ouvrir()) as c, c:
            c.executescript(TABLES)

    def _ouvrir(self):
        c = sqlite3.connect(self.fichier, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def tous(self) -> list[dict]:
        with closing(self._ouvrir()) as c:
            return [dict(l) for l in c.execute(f"SELECT {PUBLIC} FROM comptes c ORDER BY c.role, c.nom")]

    def installer(self, comptes: list[dict], exemple: bool = True):
        connus = {c["identifiant"].lower(): c["id"] for c in self.tous()}
        for c in comptes:
            self.enregistrer(connus.get(c["identifiant"].lower()), c["identifiant"], c["nom"], c["role"], c["mot_de_passe"], exemple)

    def enregistrer(self, identifiant_compte: int | None, identifiant: str, nom: str, role: str, mot_de_passe: str | None, exemple: bool = False) -> int | None:
        """Crée ou modifie un compte. Changer le rôle ou le mot de passe ferme ses sessions ouvertes."""
        sel = secrets.token_bytes(16)
        secret = calculer(mot_de_passe, sel) if mot_de_passe else None
        with closing(self._ouvrir()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            if identifiant_compte is None:
                return c.execute("INSERT INTO comptes (identifiant, nom, role, sel, empreinte, exemple) VALUES (?, ?, ?, ?, ?, ?)",
                                 (identifiant, nom, role, sel, secret, int(exemple))).lastrowid
            ancien = c.execute("SELECT role FROM comptes WHERE id = ?", (identifiant_compte,)).fetchone()
            if ancien is None:
                return None
            c.execute("UPDATE comptes SET identifiant = ?, nom = ?, role = ? WHERE id = ?", (identifiant, nom, role, identifiant_compte))
            if secret:
                c.execute("UPDATE comptes SET sel = ?, empreinte = ?, exemple = 0 WHERE id = ?", (sel, secret, identifiant_compte))
            self._garder_un_gestionnaire(c)
            if secret or role != ancien["role"]:
                c.execute("DELETE FROM sessions WHERE compte = ?", (identifiant_compte,))
            return identifiant_compte

    def supprimer(self, identifiant_compte: int) -> bool:
        with closing(self._ouvrir()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            trouve = c.execute("DELETE FROM comptes WHERE id = ?", (identifiant_compte,)).rowcount == 1
            self._garder_un_gestionnaire(c)
            c.execute("DELETE FROM sessions WHERE compte = ?", (identifiant_compte,))
            return trouve

    def _garder_un_gestionnaire(self, c):
        if not any(l["role"] in self.gestionnaires for l in c.execute("SELECT role FROM comptes")):
            raise DernierChef   # la modification en cours est annulée

    # ---------- Connexion ----------

    def attente(self, identifiant: str) -> int:
        """Secondes à attendre avant un nouvel essai."""
        nombre, dernier = self.echecs.get(identifiant.lower(), (0, 0.0))
        return max(0, round(dernier + PAUSE - time.monotonic())) if nombre >= ESSAIS else 0

    def connecter(self, identifiant: str, mot_de_passe: str) -> str | None:
        """Renvoie un jeton de session, ou None si l'identifiant ou le mot de passe est faux."""
        cle = identifiant.lower()
        with closing(self._ouvrir()) as c, c:
            compte = c.execute("SELECT id, sel, empreinte FROM comptes WHERE identifiant = ?", (identifiant,)).fetchone()
            # Un identifiant inconnu prend le même temps : la durée ne révèle pas quels comptes existent
            calcule = calculer(mot_de_passe, compte["sel"] if compte else b"0" * 16)
            if compte is None or not hmac.compare_digest(calcule, compte["empreinte"]):
                nombre, dernier = self.echecs.get(cle, (0, 0.0))
                if time.monotonic() - dernier > PAUSE:
                    nombre = 0
                if len(self.echecs) > 1000:
                    self.echecs.clear()
                self.echecs[cle] = (nombre + 1, time.monotonic())
                return None
            self.echecs.pop(cle, None)
            jeton = secrets.token_urlsafe(32)
            c.execute("DELETE FROM sessions WHERE expire < ?", (time.time(),))
            c.execute("INSERT INTO sessions VALUES (?, ?, ?)", (empreinte_du_jeton(jeton), compte["id"], time.time() + DUREE))
            return jeton

    def deconnecter(self, jeton: str):
        with closing(self._ouvrir()) as c, c:
            c.execute("DELETE FROM sessions WHERE empreinte = ?", (empreinte_du_jeton(jeton),))

    def de_la_session(self, jeton: str) -> dict | None:
        with closing(self._ouvrir()) as c:
            l = c.execute(f"SELECT {PUBLIC} FROM sessions s JOIN comptes c ON c.id = s.compte WHERE s.empreinte = ? AND s.expire > ?",
                          (empreinte_du_jeton(jeton), time.time())).fetchone()
            return dict(l) if l else None
