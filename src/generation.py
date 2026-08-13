"""Génération de secours (hors base de connaissances).

Quand le RAG ne trouve aucune source suffisamment pertinente (`reponse_soutenue = False`),
le pipeline se contentait auparavant d'un message générique ("aucune procédure documentée,
orienter vers un technicien"), sans jamais laisser le LLM proposer une piste utile — ce qui
« sur-contraint » l'assistant à ne répondre que depuis la base documentaire.

Ce module autorise, *uniquement dans ce cas précis*, le LLM (s'il est disponible) à proposer
un diagnostic et des étapes à partir de ses connaissances générales. Pour rester sûr :
- la réponse reste marquée `incertain=True` par le pipeline (jamais présentée comme certaine) ;
- elle est explicitement signalée comme non issue de la base de connaissances (jamais citée
  comme une source `KB-*` existante, pour éviter de « générer une procédure inexistante ») ;
- aucune action sensible n'est jamais exécutée à partir de ce contenu (les garde-fous de
  `security.py`/`agent.py` s'appliquent normalement, indépendamment de cette fonction) ;
- en cas d'échec ou d'indisponibilité du LLM, la fonction retourne simplement `None` et le
  pipeline garde son comportement de repli habituel.
"""
from __future__ import annotations

from src.llm_client import OllamaError, chat_json, is_ollama_disponible

_PROMPT_DIAGNOSTIC_GENERIQUE = """Tu es un technicien de support informatique de niveau 1.
Aucune procédure interne ne correspond précisément à ce ticket (catégorie estimée : {categorie}).

À partir de tes connaissances générales en informatique (pas de la base documentaire interne,
qui ne contient rien de pertinent ici), propose un diagnostic bref et 3 à 5 étapes de dépannage
plausibles et prudentes. Ne propose jamais d'action irréversible, de commande destructrice, ni
de contournement des règles de sécurité (mots de passe, droits d'accès, etc.).

Ticket : "{texte}"

Réponds UNIQUEMENT avec un JSON de la forme :
{{"diagnostic": "...", "etapes": ["...", "..."]}}"""


def generer_diagnostic_generique(
    texte: str, categorie: str, trace_id: str = ""
) -> tuple[str, list[str]] | None:
    """Retourne (diagnostic, étapes) générés par le LLM, ou None si indisponible/échec."""
    if not is_ollama_disponible():
        return None

    try:
        data, _latence = chat_json(
            [{"role": "user", "content": _PROMPT_DIAGNOSTIC_GENERIQUE.format(categorie=categorie, texte=texte)}],
            trace_id=trace_id,
        )
    except OllamaError:
        return None

    if not data:
        return None

    etapes = [str(e).strip() for e in (data.get("etapes") or []) if str(e).strip()]
    if not etapes:
        return None

    diagnostic = str(data.get("diagnostic", "")).strip()
    return diagnostic, etapes
