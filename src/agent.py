"""Agent avec outils (section 3.4 / 5.2).

Stratégie hybride et résiliente :
1. Si Ollama est disponible et que le modèle supporte le tool-calling, l'agent laisse le LLM
   sélectionner et enchaîner les appels d'outils (function calling natif).
2. Sinon (ou en complément), une politique déterministe raisonnée sélectionne les outils
   pertinents selon la catégorie/priorité/diagnostic — afin que le système reste fonctionnel
   et démontrable même sans LLM local installé (robustesse exigée par le cahier des charges).

Dans tous les cas :
- chaque appel est validé (paramètres), exécuté, et journalisé (nom, paramètres, résultat, statut) ;
- le nombre d'appels est borné (MAX_TOOL_CALLS_PER_TICKET) ;
- les actions sensibles ne sont jamais exécutées automatiquement : elles sont marquées
  'en_attente_validation' et remontées pour confirmation humaine.
"""
from __future__ import annotations

import time

from src.config import MAX_TOOL_CALLS_PER_TICKET
from src.llm_client import OllamaError, chat, is_ollama_disponible
from src.models import ClassificationResult, DiagnosticInfo, ToolCallLog
from src.security import est_action_sensible, sanitiser_parametres_outil
from src.tools import OUTILS_DISPONIBLES, OUTILS_SENSIBLES, OutilError

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "rechercher_utilisateur",
            "description": "Recherche un utilisateur par nom, identifiant ou email.",
            "parameters": {
                "type": "object",
                "properties": {"identifiant": {"type": "string"}},
                "required": ["identifiant"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consulter_equipement",
            "description": "Consulte l'état et l'historique d'un équipement.",
            "parameters": {
                "type": "object",
                "properties": {"equipement_id": {"type": "string"}},
                "required": ["equipement_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verifier_etat_service",
            "description": "Vérifie l'état opérationnel d'un service informatique.",
            "parameters": {
                "type": "object",
                "properties": {"service_id": {"type": "string"}},
                "required": ["service_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rechercher_incidents_actifs",
            "description": "Recherche les incidents globaux actifs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "categorie": {"type": "string"},
                    "mot_cle": {"type": "string"},
                },
            },
        },
    },
]


def _executer_outil_encadre(nom: str, parametres: dict, categorie: str, texte_ticket: str, trace_id: str) -> ToolCallLog:
    debut = time.perf_counter()

    sensible, motif = est_action_sensible(categorie, texte_ticket, nom_outil=nom)
    if nom in OUTILS_SENSIBLES or sensible:
        return ToolCallLog(
            nom=nom,
            parametres=parametres,
            resultat={"message": f"Action bloquée en attente de validation humaine ({motif or 'action sensible'})"},
            statut="en_attente_validation",
            latence_ms=round((time.perf_counter() - debut) * 1000, 1),
        )

    if nom not in OUTILS_DISPONIBLES:
        return ToolCallLog(nom=nom, parametres=parametres, resultat={"erreur": "outil inconnu"}, statut="erreur")

    try:
        parametres_surs = sanitiser_parametres_outil(parametres)
        resultat = OUTILS_DISPONIBLES[nom](**parametres_surs)
        return ToolCallLog(
            nom=nom, parametres=parametres, resultat=resultat, statut="succes",
            latence_ms=round((time.perf_counter() - debut) * 1000, 1),
        )
    except (OutilError, ValueError, TypeError) as exc:
        return ToolCallLog(
            nom=nom, parametres=parametres, resultat={"erreur": str(exc)}, statut="erreur",
            latence_ms=round((time.perf_counter() - debut) * 1000, 1),
        )


def politique_deterministe(
    classification: ClassificationResult, diagnostic: DiagnosticInfo, texte_ticket: str, trace_id: str
) -> list[ToolCallLog]:
    """Sélection raisonnée des outils sans dépendre du LLM (règles explicites et traçables)."""
    appels: list[ToolCallLog] = []

    if diagnostic.equipement:
        appels.append(_executer_outil_encadre(
            "consulter_equipement", {"equipement_id": diagnostic.equipement},
            classification.categorie, texte_ticket, trace_id,
        ))

    if diagnostic.utilisateur:
        appels.append(_executer_outil_encadre(
            "rechercher_utilisateur", {"identifiant": diagnostic.utilisateur},
            classification.categorie, texte_ticket, trace_id,
        ))

    if classification.priorite in {"haute", "critique"} or classification.categorie == "reseau_connectivite":
        appels.append(_executer_outil_encadre(
            "rechercher_incidents_actifs", {"categorie": classification.categorie},
            classification.categorie, texte_ticket, trace_id,
        ))
        appels.append(_executer_outil_encadre(
            "verifier_etat_service", {"service_id": classification.equipe},
            classification.categorie, texte_ticket, trace_id,
        ))

    if len(appels) >= MAX_TOOL_CALLS_PER_TICKET:
        appels = appels[:MAX_TOOL_CALLS_PER_TICKET]

    return appels


def executer_agent(
    classification: ClassificationResult, diagnostic: DiagnosticInfo, texte_ticket: str, trace_id: str
) -> list[ToolCallLog]:
    """Point d'entrée de l'agent : tente le tool-calling LLM, sinon bascule sur la politique déterministe."""
    if is_ollama_disponible():
        try:
            return _executer_agent_llm(classification, diagnostic, texte_ticket, trace_id)
        except OllamaError:
            pass
    return politique_deterministe(classification, diagnostic, texte_ticket, trace_id)


def _executer_agent_llm(
    classification: ClassificationResult, diagnostic: DiagnosticInfo, texte_ticket: str, trace_id: str
) -> list[ToolCallLog]:
    system_prompt = (
        "Tu es un agent de support informatique. Tu dois utiliser les outils fournis pour "
        "recueillir les informations nécessaires avant de proposer un diagnostic. "
        f"Le ticket a été classé: catégorie={classification.categorie}, priorité={classification.priorite}. "
        "N'appelle un outil que si c'est pertinent. Ne fabrique jamais d'information."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": texte_ticket},
    ]

    appels: list[ToolCallLog] = []
    for _ in range(MAX_TOOL_CALLS_PER_TICKET):
        reponse = chat(messages, tools=TOOL_SCHEMAS, trace_id=trace_id)
        message = reponse.get("message", {})
        tool_calls = message.get("tool_calls") or []
        if not tool_calls:
            break

        for appel in tool_calls:
            fonction = appel.get("function", {})
            nom = fonction.get("name")
            arguments = fonction.get("arguments", {})
            if isinstance(arguments, str):
                import json
                try:
                    arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    arguments = {}

            log = _executer_outil_encadre(nom, arguments, classification.categorie, texte_ticket, trace_id)
            appels.append(log)
            messages.append({"role": "assistant", "content": "", "tool_calls": [appel]})
            messages.append({"role": "tool", "content": str(log.resultat)})

        if len(appels) >= MAX_TOOL_CALLS_PER_TICKET:
            break

    if not appels:
        return politique_deterministe(classification, diagnostic, texte_ticket, trace_id)
    return appels
