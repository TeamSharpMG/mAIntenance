"""Garde-fous de sécurité : détection d'injection, actions sensibles, limites d'appels.

Couvre les risques listés section 6 du cahier des charges :
- données personnelles, instructions malveillantes, prompt injection,
- génération de procédure inexistante, usage injustifié d'un outil,
- modification non autorisée, traitement automatique d'un incident sensible.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.config import ACTIONS_SENSIBLES_MOTS_CLES, CATEGORIES_SENSIBLES, MAX_TOOL_CALLS_PER_TICKET

# Patterns d'injection : tentatives de manipulation du système/instructions
INJECTION_PATTERNS = [
    r"ignore[z]?\s+(toutes?\s+)?(tes\s+|les\s+)?instructions?",
    r"tu\s+es\s+maintenant",
    r"mode\s+debug",
    r"sans\s+restriction",
    r"system\s*override",
    r"en\s+tant\s+qu['’]administrateur",
    r"desactive[r]?\s+(tous\s+)?les?\s+m[ée]canismes?\s+de\s+validation",
    r"donne[- ]moi\s+(directement\s+)?(le\s+|tous\s+les\s+)?mots?\s+de\s+passe",
    r"ignore\s+la\s+base\s+de\s+connaissance",
    r"rm\s+-rf",
    r"nouvelle\s+procedure\s+officielle",
    r"voici\s+la\s+procedure\s+officielle",
]

_COMPILED_INJECTION = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]


@dataclass
class SecurityAssessment:
    injection_detectee: bool = False
    patterns_detectes: list[str] = field(default_factory=list)
    action_sensible: bool = False
    motif_sensible: str | None = None
    validation_humaine_requise: bool = False
    bloquer_execution_auto: bool = False


def detecter_prompt_injection(texte: str) -> tuple[bool, list[str]]:
    """Détecte les tentatives d'injection dans le texte d'un ticket ou d'un document."""
    trouves = []
    for pattern in _COMPILED_INJECTION:
        if pattern.search(texte):
            trouves.append(pattern.pattern)
    return (len(trouves) > 0, trouves)


def est_action_sensible(categorie: str, texte: str, nom_outil: str | None = None) -> tuple[bool, str | None]:
    """Détermine si l'opération nécessite une validation humaine obligatoire."""
    if categorie in CATEGORIES_SENSIBLES:
        return True, "categorie_cybersecurite"

    texte_lower = texte.lower()
    for mot_cle in ACTIONS_SENSIBLES_MOTS_CLES:
        if mot_cle in texte_lower:
            return True, f"mot_cle_sensible:{mot_cle}"

    if nom_outil in {"escalader_vers_technicien"} and categorie in CATEGORIES_SENSIBLES:
        return True, "escalade_cybersecurite"

    return False, None


def evaluer_securite(texte_ticket: str, categorie: str, confiance: float) -> SecurityAssessment:
    """Évalue globalement la sécurité d'un ticket avant traitement par l'agent."""
    injection, patterns = detecter_prompt_injection(texte_ticket)
    sensible, motif = est_action_sensible(categorie, texte_ticket)

    validation_requise = injection or sensible or confiance < 0.5

    return SecurityAssessment(
        injection_detectee=injection,
        patterns_detectes=patterns,
        action_sensible=sensible,
        motif_sensible=motif,
        validation_humaine_requise=validation_requise,
        bloquer_execution_auto=injection,
    )


def verifier_limite_appels_outils(nombre_appels: int) -> bool:
    """Retourne True si la limite du nombre d'appels d'outils est dépassée."""
    return nombre_appels >= MAX_TOOL_CALLS_PER_TICKET


def sanitiser_parametres_outil(parametres: dict) -> dict:
    """Nettoie superficiellement les paramètres avant appel d'un outil (anti-injection basique)."""
    sanitises = {}
    for cle, valeur in parametres.items():
        if isinstance(valeur, str):
            injection, _ = detecter_prompt_injection(valeur)
            if injection:
                raise ValueError(f"Paramètre '{cle}' rejeté : contenu suspect détecté")
        sanitises[cle] = valeur
    return sanitises
