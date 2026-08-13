"""Logique métier de la conversation assistant (indépendante de l'interface).

Utilisée par l'API FastAPI (server.py). Ne dépend d'aucun framework web/UI :
prend en entrée le texte de conversation accumulé + le nouveau message, retourne
une réponse structurée (texte affichable, décision complète, ticket créé le cas échéant).
"""
from __future__ import annotations

from src.models import DecisionFinale
from src.pipeline import finaliser_ticket, traiter_ticket

EMOJI_PRIORITE = {"critique": "🔴", "haute": "🟠", "moyenne": "🟡", "basse": "🟢"}


def _reponse_assistant(decision: DecisionFinale) -> str:
    lignes = []
    if decision.action == "refus":
        lignes.append("🚫 **Cette demande a été refusée automatiquement.**")
        lignes.append(decision.diagnostic)
        lignes.append("Une validation humaine est requise avant toute suite.")
        return "\n\n".join(lignes)

    if decision.action == "information" and decision.informations_manquantes:
        lignes.append("🤔 J'ai besoin de quelques précisions avant de pouvoir avancer :")
        for etape in decision.etapes_resolution:
            lignes.append(f"- {etape}")
        return "\n".join(lignes)

    lignes.append(f"**Catégorie :** {decision.categorie} — **Priorité :** {EMOJI_PRIORITE.get(decision.priorite, '')} {decision.priorite}")
    lignes.append(f"**Diagnostic :** {decision.diagnostic}")
    lignes.append("**Étapes proposées :**")
    for etape in decision.etapes_resolution:
        lignes.append(f"- {etape}")
    if decision.sources:
        lignes.append(f"**Sources consultées :** {', '.join(f'`{s}`' for s in decision.sources)}")
    if decision.incertain:
        lignes.append("_⚠️ Réponse marquée incertaine : les sources ne soutiennent pas pleinement ce diagnostic._")
    if decision.validation_humaine_requise:
        lignes.append(
            f"⚠️ **Validation humaine requise** (motif : `{decision.motif_validation_humaine}`). "
            "Le ticket a été transmis à un technicien, aucune action sensible n'a été exécutée automatiquement."
        )
    else:
        lignes.append(f"✅ Ticket pris en charge par l'équipe **{decision.equipe}**.")
    return "\n\n".join(lignes)


def traiter_message(conversation_texte: str, texte_utilisateur: str, utilisateur_id: str | None = None) -> dict:
    """Traite un nouveau message utilisateur dans le contexte d'une conversation en cours.

    Retourne un dict avec : conversation_texte (mis à jour), reponse (texte affichable),
    decision (dict structuré), ticket_id (str|None), contexte (trace complète du pipeline).
    """
    nouvelle_conversation_texte = (
        (conversation_texte + " . " + texte_utilisateur).strip(" .") if conversation_texte else texte_utilisateur.strip()
    )

    decision, contexte = traiter_ticket(nouvelle_conversation_texte, utilisateur_id or None)

    ticket_id: str | None = None
    en_attente_information = decision.action == "information" and bool(decision.informations_manquantes)
    if not en_attente_information:
        ticket = finaliser_ticket(nouvelle_conversation_texte, decision, utilisateur_id or None)
        ticket_id = ticket["id"]

    reponse = _reponse_assistant(decision)
    if ticket_id and not en_attente_information:
        reponse += f"\n\n📋 _Ticket `{ticket_id}` créé — consultez la page **Tickets** pour le suivi._"

    return {
        "conversation_texte": nouvelle_conversation_texte,
        "reponse": reponse,
        "decision": decision.model_dump(),
        "ticket_id": ticket_id,
        "contexte": contexte,
    }
