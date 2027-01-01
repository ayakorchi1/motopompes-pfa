"""Le contrôle des saisies. Une valeur impossible est refusée avant d'arriver au modèle."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Code = Literal["Normal", "TWF", "HDF", "PWF", "OSF", "RNF"]
CodePanne = Literal["TWF", "HDF", "PWF", "OSF", "RNF"]
TypePompe = Literal["L", "M", "H"]
REPERE = r"^[\w .\-/]+$"


class Mesures(BaseModel):
    """Les 5 mesures des capteurs."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    air_k: float = Field(ge=250, le=350, description="Température de l'air (K)")
    moteur_k: float = Field(ge=250, le=400, description="Température du moteur (K)")
    vitesse: float = Field(gt=0, le=5000, description="Vitesse (tr/min)")
    couple: float = Field(ge=0, le=200, description="Couple (N·m)")
    usure: float = Field(ge=0, le=1000, description="Minutes depuis le changement des pièces")

    @model_validator(mode="after")
    def moteur_plus_chaud(self):
        if self.moteur_k <= self.air_k:
            raise ValueError("Le moteur doit être plus chaud que l'air : vérifiez les deux températures.")
        return self


class ReleveDePompe(Mesures):
    """Ce qu'envoie un automate, ou un technicien, pour une pompe du parc. Le type est lu dans le parc."""
    pompe: str = Field(min_length=1, max_length=40, pattern=REPERE, description="Repère de la pompe")
    source: Literal["automate", "manuel"] = "automate"
    simule: bool = Field(default=False, description="Vrai si le relevé vient du simulateur")


class Releve(Mesures):
    type: TypePompe = Field(description="Gamme de la pompe, sur sa plaque")


class ReleveDeLot(Releve):
    pompe: str | None = Field(default=None, min_length=1, max_length=40, pattern=REPERE)


class Lot(BaseModel):
    releves: list[ReleveDeLot] = Field(min_length=1, max_length=20000)
    enregistrer: bool = Field(default=False, description="Ajouter aussi les diagnostics à l'historique")

    @model_validator(mode="after")
    def pompes_connues(self):
        if self.enregistrer and any(not r.pompe for r in self.releves):
            raise ValueError("Pour enregistrer un fichier, chaque ligne doit indiquer sa pompe.")
        return self


class NouvellePompe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repere: str = Field(min_length=1, max_length=40, pattern=REPERE)
    type: TypePompe
    emplacement: str = Field(default="", max_length=60)
    intervalle: int = Field(default=60, ge=5, le=86400, description="Secondes entre deux relevés")
    surveillee: bool = True


class ReglagePompe(BaseModel):
    model_config = ConfigDict(extra="forbid")

    emplacement: str | None = Field(default=None, max_length=60)
    intervalle: int | None = Field(default=None, ge=5, le=86400)
    surveillee: bool | None = None
    branchee: bool | None = Field(default=None, description="Simulation : faux pour imiter un capteur en panne")
    panne: Literal["", "HDF", "PWF", "OSF"] | None = Field(default=None, description="Simulation : la panne à imiter, vide pour aucune")


class Suivi(BaseModel):
    """L'avancement d'une intervention."""
    statut: Literal["ouverte", "en_cours", "cloturee"]
    constat: Code | None = Field(default=None, description="Ce que l'équipe a réellement trouvé sur place")
    commentaire: str | None = Field(default=None, max_length=500)
    equipe_id: int | None = Field(default=None, description="Pour confier l'intervention à une autre équipe")
    technicien: str = Field(default="", max_length=60, description="Un membre de cette équipe, vide pour toute l'équipe")

    @model_validator(mode="after")
    def constat_obligatoire(self):
        if self.statut == "cloturee" and self.constat is None:
            raise ValueError("Pour clôturer, indiquez la cause trouvée sur place.")
        return self


class Equipe(BaseModel):
    """Une équipe de maintenance et ses techniciens."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    nom: str = Field(min_length=1, max_length=60)
    role: str = Field(default="", max_length=120)
    membres: list[str] = Field(default=[], max_length=30)

    @model_validator(mode="after")
    def membres_propres(self):
        self.membres = list(dict.fromkeys(m.strip() for m in self.membres if m.strip()))   # sans vide ni doublon
        if any(len(m) > 60 for m in self.membres):
            raise ValueError("Le nom d'un technicien ne doit pas dépasser 60 caractères.")
        return self


class Affectation(BaseModel):
    """À qui confier une panne."""
    model_config = ConfigDict(extra="forbid")

    equipe_id: int
    technicien: str = Field(default="", max_length=60, description="Vide : toute l'équipe")


class Connexion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifiant: str = Field(min_length=1, max_length=40)
    mot_de_passe: str = Field(min_length=1, max_length=200)


class Compte(BaseModel):
    """Une personne qui se connecte à l'application."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    identifiant: str = Field(min_length=3, max_length=40, pattern=r"^[\w.\-]+$")
    nom: str = Field(min_length=1, max_length=60)
    role: str = Field(max_length=40)
    mot_de_passe: str | None = Field(default=None, min_length=8, max_length=200, description="8 caractères au moins")
