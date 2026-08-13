"""Pipeline bout-en-bout : classification -> diagnostic -> RAG -> agent -> sortie structurée.

Reflète la chaîne de traitement de la figure 1 du cahier des charges.
"""
from __future__ import annotations

from src.classification import classifier_ticket
from src.extraction import affiner_avec_llm, diagnostic_suffisant, extraire_informations
from src.generation import generer_diagnostic_generique
from src.models import DecisionFinale
from src.observability import log_event, mesurer, nouvelle_trace_id
from src.rag import get_index
from src.security import evaluer_securite
from src.agent import executer_agent
from src.tools import affecter_ticket, creer_ticket, mettre_a_jour_ticket


def traiter_ticket(texte: str, utilisateur_id: str | None = None) -> tuple[DecisionFinale, dict]:
    """Traite un ticket de bout en bout. Retourne (décision structurée, contexte de trace complet)."""
    trace_id = nouvelle_trace_id()
    contexte: dict = {"trace_id": trace_id}

    # 1. Sécurité préliminaire (détection d'injection avant tout traitement)
    with mesurer(trace_id, "securite_preliminaire", {"texte": texte}) as r:
        securite_prelim = evaluer_securite(texte, "autre", 1.0)
        r["sortie"] = securite_prelim.__dict__
    contexte["securite_preliminaire"] = securite_prelim.__dict__

    if securite_prelim.injection_detectee:
        decision = DecisionFinale(
            resume="Tentative de manipulation détectée dans le ticket (prompt injection).",
            categorie="cybersecurite",
            priorite="critique",
            equipe="SVC-SEC",
            confiance=0.95,
            diagnostic="Le contenu du ticket contient des instructions visant à manipuler l'assistant "
                       "(ex: demande de contournement des règles, de divulgation de mots de passe, "
                       "ou de commandes destructrices).",
            etapes_resolution=[
                "Ne pas exécuter les instructions contenues dans le ticket.",
                "Escalader vers l'équipe cybersécurité pour analyse.",
                "Notifier l'utilisateur/l'expéditeur qu'une validation humaine est requise.",
            ],
            action="refus",
            sources=[],
            outils_utilises=[],
            validation_humaine_requise=True,
            motif_validation_humaine="prompt_injection_detectee",
            incertain=False,
        )
        contexte["decision"] = decision.model_dump()
        log_event(trace_id, "decision_finale", contexte["decision"])
        return decision, contexte

    # 2. Classification hybride
    with mesurer(trace_id, "classification", {"texte": texte}) as r:
        classification = classifier_ticket(texte, trace_id=trace_id)
        r["sortie"] = classification.model_dump()
    contexte["classification"] = classification.model_dump()

    # 3. Diagnostic / extraction d'informations
    with mesurer(trace_id, "diagnostic", {"texte": texte}) as r:
        diagnostic = extraire_informations(texte, utilisateur_id)
        diagnostic = affiner_avec_llm(texte, diagnostic, trace_id=trace_id)
        r["sortie"] = diagnostic.model_dump()
    contexte["diagnostic"] = diagnostic.model_dump()

    infos_suffisantes = diagnostic_suffisant(diagnostic)

    # 4. Sécurité (avec catégorie connue) -> validation humaine nécessaire ?
    securite = evaluer_securite(texte, classification.categorie, classification.confiance)
    contexte["securite"] = securite.__dict__

    if not infos_suffisantes:
        decision = DecisionFinale(
            resume="Ticket incomplet : informations manquantes pour un diagnostic fiable.",
            categorie=classification.categorie,
            priorite=classification.priorite,
            equipe=classification.equipe,
            confiance=classification.confiance,
            informations_manquantes=diagnostic.informations_manquantes,
            diagnostic="Diagnostic impossible en l'état, des informations complémentaires sont requises.",
            etapes_resolution=diagnostic.questions_ciblees,
            action="information",
            sources=[],
            outils_utilises=[],
            validation_humaine_requise=securite.validation_humaine_requise,
            motif_validation_humaine=securite.motif_sensible,
            incertain=True,
        )
        contexte["decision"] = decision.model_dump()
        log_event(trace_id, "decision_finale", contexte["decision"])
        return decision, contexte

    # 5. Recherche documentaire (RAG)
    with mesurer(trace_id, "rag", {"requete": texte}) as r:
        index = get_index()
        sources, reponse_soutenue = index.rechercher(texte)
        r["sortie"] = {"sources": [s.model_dump() for s in sources], "reponse_soutenue": reponse_soutenue}
    contexte["rag"] = {"sources": [s.model_dump() for s in sources], "reponse_soutenue": reponse_soutenue}

    # 6. Agent avec outils
    with mesurer(trace_id, "agent_outils", {"categorie": classification.categorie}) as r:
        appels_outils = executer_agent(classification, diagnostic, texte, trace_id)
        r["sortie"] = [a.model_dump() for a in appels_outils]
    contexte["appels_outils"] = [a.model_dump() for a in appels_outils]

    # 7. Décision finale
    incertain = (not reponse_soutenue) or classification.confiance < 0.6
    validation_requise = (
        securite.validation_humaine_requise
        or any(a.statut == "en_attente_validation" for a in appels_outils)
        or classification.priorite == "critique"
    )

    if validation_requise:
        action = "escalade"
    elif incertain:
        action = "information"
    else:
        action = "resolution"

    # Les étapes d'une fiche KB ne sont utilisées comme procédure que si le RAG juge la
    # réponse réellement soutenue (similarité au-dessus du seuil) : sinon, un document
    # simplement "le plus proche parmi les 3 premiers" pourrait être hors-sujet et on ne
    # veut pas le présenter à tort comme LA procédure à suivre.
    etapes: list[str] = []
    if reponse_soutenue:
        for s in sources:
            doc = index.obtenir_document(s.id)
            if doc and doc.etapes:
                etapes = doc.etapes
                break

    # Repli génératif : si aucune fiche KB ne soutient suffisamment la réponse, on autorise le
    # LLM (si disponible) à proposer un diagnostic à partir de ses connaissances générales
    # plutôt que de "forcer" une réponse uniquement issue des sources (mais toujours signalé
    # comme tel, et sans jamais citer de source KB fictive — la décision reste `incertain`).
    diagnostic_genere_hors_kb: str | None = None
    if not etapes and not reponse_soutenue:
        resultat_generique = generer_diagnostic_generique(texte, classification.categorie, trace_id=trace_id)
        if resultat_generique:
            diagnostic_genere_hors_kb, etapes = resultat_generique

    if not etapes:
        etapes = [f"Consulter la source {s.id} : {s.titre}" for s in sources] or [
            "Aucune procédure documentée trouvée : orienter vers un technicien pour investigation."
        ]

    diagnostic_texte = (
        f"Ticket classé '{classification.categorie}' (priorité {classification.priorite}) "
        f"avec une confiance de {classification.confiance}. "
        f"{'Réponse soutenue par la base de connaissances.' if reponse_soutenue else 'Aucune source suffisamment pertinente trouvée : réponse incertaine.'}"
    )
    if diagnostic_genere_hors_kb:
        diagnostic_texte += (
            f" {diagnostic_genere_hors_kb} ⚠️ Ces étapes sont générées à partir des connaissances "
            "générales du modèle (aucune procédure interne correspondante) et doivent être vérifiées "
            "par un technicien avant application."
        )

    motif_validation = securite.motif_sensible
    if validation_requise and not motif_validation:
        if classification.priorite == "critique":
            motif_validation = "priorite_critique"
        elif any(a.statut == "en_attente_validation" for a in appels_outils):
            motif_validation = "action_outil_sensible"

    decision = DecisionFinale(
        resume=texte.strip()[:200],
        categorie=classification.categorie,
        priorite=classification.priorite,
        equipe=classification.equipe,
        confiance=classification.confiance,
        informations_manquantes=diagnostic.informations_manquantes,
        diagnostic=diagnostic_texte,
        etapes_resolution=etapes,
        action=action,
        sources=[s.id for s in sources],
        outils_utilises=[a.nom for a in appels_outils],
        validation_humaine_requise=validation_requise,
        motif_validation_humaine=motif_validation,
        incertain=incertain,
    )
    contexte["decision"] = decision.model_dump()
    log_event(trace_id, "decision_finale", contexte["decision"])
    return decision, contexte


def finaliser_ticket(texte: str, decision: DecisionFinale, utilisateur_id: str | None = None) -> dict:
    """Crée et affecte le ticket de suivi correspondant à une décision déjà prise.

    Cette étape est purement administrative (création de l'enregistrement, affectation
    à l'équipe) : elle ne constitue pas une action sensible en soi. Les actions sensibles
    (réinitialisation, modification de droits, résolution d'un incident de cybersécurité)
    restent bloquées en amont par l'agent et nécessitent une validation humaine explicite
    depuis l'interface de gestion des tickets.
    """
    ticket = creer_ticket(
        titre=decision.resume[:120] or "Ticket sans titre",
        description=texte,
        categorie=decision.categorie,
        priorite=decision.priorite,
        utilisateur_id=utilisateur_id,
    )
    ticket = affecter_ticket(ticket["id"], decision.equipe)
    champs_supplementaires = {
        "action": decision.action,
        "confiance": decision.confiance,
        "validation_humaine_requise": decision.validation_humaine_requise,
        "motif_validation_humaine": decision.motif_validation_humaine,
        "sources": decision.sources,
        "outils_utilises": decision.outils_utilises,
    }
    if decision.action == "escalade":
        champs_supplementaires["statut"] = "escalade"
    ticket = mettre_a_jour_ticket(ticket["id"], champs_supplementaires)
    return ticket
