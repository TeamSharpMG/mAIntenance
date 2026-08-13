"""Schémas Pydantic pour les sorties structurées de l'assistant."""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

from src.config import CATEGORIES, PRIORITES

Categorie = Literal[
    "comptes_authentification",
    "reseau_connectivite",
    "materiel_informatique",
    "logiciels_applications",
    "imprimantes_peripheriques",
    "droits_acces",
    "cybersecurite",
    "autre",
]

Priorite = Literal["basse", "moyenne", "haute", "critique"]
Action = Literal["resolution", "information", "escalade", "refus"]


class ClassificationResult(BaseModel):
    """Résultat de l'étape de classification (section 3.1)."""
    categorie: Categorie
    priorite: Priorite
    equipe: str
    confiance: float = Field(ge=0.0, le=1.0)
    methode: str  # "regles", "llm", "hybride"
    risque_escalade: Optional[float] = None
    justification: str = ""


class DiagnosticInfo(BaseModel):
    """Informations extraites du ticket (section 3.2)."""
    utilisateur: Optional[str] = None
    equipement: Optional[str] = None
    application_ou_service: Optional[str] = None
    symptomes: Optional[str] = None
    moment_apparition: Optional[str] = None
    impact_activite: Optional[str] = None
    manipulations_effectuees: Optional[str] = None
    informations_manquantes: list[str] = Field(default_factory=list)
    questions_ciblees: list[str] = Field(default_factory=list)


class SourceCitee(BaseModel):
    id: str
    titre: str
    extrait: str
    score_similarite: float


class RagResult(BaseModel):
    """Résultat de la recherche documentaire (section 3.3)."""
    sources: list[SourceCitee] = Field(default_factory=list)
    reponse_soutenue: bool = True
    incertain: bool = False


class ToolCallLog(BaseModel):
    nom: str
    parametres: dict
    resultat: dict | list | str | None = None
    statut: Literal["succes", "erreur", "bloque_securite", "en_attente_validation"]
    latence_ms: float = 0.0


class DecisionFinale(BaseModel):
    """Sortie structurée finale respectant le schéma imposé (section 5.3)."""
    resume: str
    categorie: Categorie
    priorite: Priorite
    equipe: str
    confiance: float = Field(ge=0.0, le=1.0)
    informations_manquantes: list[str] = Field(default_factory=list)
    diagnostic: str = ""
    etapes_resolution: list[str] = Field(default_factory=list)
    action: Action
    sources: list[str] = Field(default_factory=list)
    outils_utilises: list[str] = Field(default_factory=list)
    validation_humaine_requise: bool = False
    motif_validation_humaine: Optional[str] = None
    incertain: bool = False


class TicketRequest(BaseModel):
    texte: str
    utilisateur_id: Optional[str] = None
