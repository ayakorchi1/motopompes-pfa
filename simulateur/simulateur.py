"""Le simulateur de capteurs. Il joue le rôle de l'automate de la laverie, car nous n'avons pas de vraies pompes.

Il ne connaît ni le modèle, ni la base de données, ni l'écran : il envoie seulement des mesures à l'API, comme un vrai automate.
Le jour où de vrais capteurs existent, on arrête ce programme et on branche l'automate sur la même adresse : POST /releves,
avec la même clé (fichier cle_capteurs.txt) dans l'en-tête X-Cle-Capteurs.

Les mesures sont de vrais relevés du jeu de TEST AI4I (jamais vus par le modèle), tirés au hasard et rangés par usure croissante :
chaque pompe vieillit, puis ses pièces sont changées.
Pour la démonstration, on peut aussi demander une panne sur une pompe : elle envoie alors des relevés de test réellement notés
HDF, PWF ou OSF dans AI4I. L'API ne reçoit que les 5 mesures, jamais la panne : personne ne souffle la réponse au modèle.
"""
import csv
import os
import random
import time
from pathlib import Path

import httpx

API = os.environ.get("API_URL", "http://127.0.0.1:8000")
RELEVES_PAR_CYCLE = 150


def cle() -> str:
    """La clé qui autorise l'envoi des relevés. Le backend la crée à son premier lancement."""
    return os.environ.get("CLE_CAPTEURS") or (Path(__file__).parent.parent / "cle_capteurs.txt").read_text(encoding="utf-8").strip()


def charger(fichier: str = "releves_test.csv") -> dict[tuple, list[dict]]:
    """Les relevés d'un fichier, rangés par type de pompe et par panne (vide pour le fonctionnement courant)."""
    ranges = {}
    with open(Path(__file__).parent / fichier, encoding="utf-8") as f:
        for l in csv.DictReader(f):
            cle = l.pop("type"), l.pop("panne", "")
            ranges.setdefault(cle, []).append({c: float(v) for c, v in l.items()})
    return ranges


class Pompe:
    def __init__(self, repere: str, releves: list[dict], prochain: float):
        hasard = random.Random(repere)   # le même repère redonne le même scénario à chaque lancement
        self.releves = sorted(hasard.sample(releves, RELEVES_PAR_CYCLE), key=lambda r: r["usure"])
        self.position = hasard.randrange(RELEVES_PAR_CYCLE)
        self.prochain = prochain
        self.panne = ""

    def mesurer(self, pannes: list[dict]) -> dict:
        if pannes:
            return random.choice(pannes)
        r = self.releves[self.position % RELEVES_PAR_CYCLE]
        self.position += 1
        return r


def tour(api: httpx.Client, releves: dict, pompes: dict[str, Pompe]):
    """Envoie les relevés des pompes dont c'est l'heure."""
    parc = [p for p in api.get("/pompes").raise_for_status().json() if p["surveillee"]]
    for n, p in enumerate(parc):
        maintenant = time.monotonic()
        nouvelle = p["repere"] not in pompes
        if nouvelle:
            pompes[p["repere"]] = Pompe(p["repere"], releves[p["type"], ""], maintenant)
        pompe = pompes[p["repere"]]
        if p["panne"] != pompe.panne:   # panne provoquée ou réparée : on envoie un relevé sans attendre
            pompe.panne, pompe.prochain = p["panne"], maintenant
        if maintenant < pompe.prochain:
            continue
        # Au premier envoi, on décale les pompes pour qu'elles n'émettent pas toutes à la même seconde
        attente = p["intervalle"] * (n + 1) / len(parc) if nouvelle else p["intervalle"]
        pompe.prochain = maintenant + attente
        mesures = pompe.mesurer(releves.get((p["type"], p["panne"]), []) if p["panne"] else [])
        if p["branchee"]:   # un capteur débranché n'envoie rien : c'est au backend de s'en apercevoir
            r = api.post("/releves", json={"pompe": p["repere"], "source": "automate", "simule": True, **mesures})
            if r.is_error:
                print(f"Relevé de {p['repere']} refusé : {r.text}", flush=True)


def main():
    releves, pompes = {**charger(), **charger("pannes_test.csv")}, {}
    with httpx.Client(base_url=API, timeout=15, trust_env=False, headers={"X-Cle-Capteurs": cle()}) as api:
        while True:
            try:
                tour(api, releves, pompes)
            except httpx.HTTPError:
                pass   # l'API est arrêtée ou occupée : on réessaie à la seconde suivante
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
