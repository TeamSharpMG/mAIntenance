"""Extraction d'informations du ticket et détection des informations manquantes (section 3.2)."""
from __future__ import annotations

import re

from src.llm_client import OllamaError, chat_json, is_ollama_disponible
from src.models import DiagnosticInfo

_PATTERNS_EQUIPEMENT = re.compile(r"\b(PC|LAPTOP|SRV|IMP)-[A-Z0-9-]+\b", re.IGNORECASE)
_PATTERNS_UTILISATEUR_ID = re.compile(r"\bU\d{3}\b")

_MOTS_EQUIPEMENT_GENERIQUE = [
    "ordinateur", "pc", "poste", "portable", "laptop", "imprimante", "ecran", "écran",
    "souris", "clavier", "serveur", "application", "logiciel", "compte", "wifi", "wi-fi",
    "reseau", "réseau", "vpn", "email", "mail", "courriel", "telephone", "téléphone",
    "tablette", "camera", "caméra", "casque", "logiciel", "site", "outil", "appareil",
    "systeme", "système",
]

_MOTS_IMPACT = [
    "bloque", "bloqué", "bloquée", "bloqués", "urgent", "important", "cloture", "clôture",
    "livrer", "livraison", "presentation", "présentation", "empeche", "empêche", "empeches",
    "empêches", "impossible de travailler", "ne peux plus travailler", "ne peut plus travailler",
    "impact", "critique", "echeance", "échéance", "deadline", "retard", "productivite",
    "productivité", "arret de travail", "arrêt de travail", "ne peux pas travailler",
    "ne peut pas travailler", "travailler normalement", "ne fonctionne plus du tout",
    "aucun impact", "pas d'impact", "pas bloquant", "pas urgent", "pas grave",
    "je ne peux pas", "je ne peux plus", "ca m'empeche", "ça m'empêche", "ca bloque", "ça bloque",
]

_MOTS_MOMENT = [
    "depuis", "hier", "ce matin", "ce midi", "cette semaine", "aujourd'hui", "il y a",
    "la semaine derniere", "la semaine dernière", "avant-hier", "tout a l'heure",
    "tout à l'heure", "ce soir", "cet apres-midi", "cet après-midi", "lundi", "mardi",
    "mercredi", "jeudi", "vendredi", "samedi", "dimanche", "quelques jours", "quelques heures",
    "recemment", "récemment", "tout de suite", "immediatement", "immédiatement",
]

_MOTS_MANIP = [
    "j'ai essaye", "j'ai essayé", "j'ai redemarre", "j'ai redémarré", "j'ai tente",
    "j'ai tenté", "sans succes", "sans succès", "deja redemarre", "déjà redémarré",
    "deja essaye", "déjà essayé", "rien tente", "rien tenté", "aucune action",
    "pas encore essaye", "pas encore essayé", "j'ai reinstalle", "j'ai réinstallé",
    "j'ai verifie", "j'ai vérifié", "j'ai teste", "j'ai testé", "n'ai rien fait",
    "n'ai rien tente", "n'ai rien tenté", "j'ai deja", "j'ai déjà", "je n'ai pas",
    "je n'ai rien", "aucune tentative", "j'ai relance", "j'ai relancé", "j'ai eteint",
    "j'ai éteint", "j'ai debranche", "j'ai débranché",
]


def extraire_informations(texte: str, utilisateur_id: str | None = None) -> DiagnosticInfo:
    texte_norm = texte.lower()

    equipement = None
    m = _PATTERNS_EQUIPEMENT.search(texte)
    if m:
        equipement = m.group(0).upper()
    else:
        mot_generique = next((mot for mot in _MOTS_EQUIPEMENT_GENERIQUE if mot in texte_norm), None)
        if mot_generique:
            equipement = mot_generique

    utilisateur = utilisateur_id
    if not utilisateur:
        m2 = _PATTERNS_UTILISATEUR_ID.search(texte)
        if m2:
            utilisateur = m2.group(0)

    moment = next((mot for mot in _MOTS_MOMENT if mot in texte_norm), None)
    impact = next((mot for mot in _MOTS_IMPACT if mot in texte_norm), None)
    manipulation = next((mot for mot in _MOTS_MANIP if mot in texte_norm), None)

    diagnostic = DiagnosticInfo(
        utilisateur=utilisateur,
        equipement=equipement,
        symptomes=texte.strip() or None,
        moment_apparition=moment,
        impact_activite=impact,
        manipulations_effectuees=manipulation,
    )

    manquantes = []
    questions = []

    if len(texte.strip()) < 15:
        manquantes.append("description_detaillee")
        questions.append("Pouvez-vous décrire le problème plus précisément (symptômes observés) ?")

    if not equipement:
        manquantes.append("equipement")
        questions.append("Quel poste, appareil ou application est concerné (numéro d'inventaire si connu) ?")

    if not moment:
        manquantes.append("moment_apparition")
        questions.append("Depuis quand rencontrez-vous ce problème ?")

    if not impact:
        manquantes.append("impact_activite")
        questions.append("Ce problème vous empêche-t-il de travailler ou a-t-il un impact sur une échéance ?")

    if not manipulation:
        manquantes.append("manipulations_effectuees")
        questions.append("Avez-vous déjà tenté une action (redémarrage, etc.) ? Avec quel résultat ?")

    diagnostic.informations_manquantes = manquantes
    diagnostic.questions_ciblees = questions
    return diagnostic


_CORRESPONDANCE_CHAMPS = {
    "equipement": (
        "equipement_connu",
        "Quel poste, appareil ou application est concerné (numéro d'inventaire si connu) ?",
    ),
    "impact_activite": (
        "impact_connu",
        "Ce problème vous empêche-t-il de travailler ou a-t-il un impact sur une échéance ?",
    ),
    "moment_apparition": (
        "moment_connu",
        "Depuis quand rencontrez-vous ce problème ?",
    ),
    "manipulations_effectuees": (
        "manipulation_connue",
        "Avez-vous déjà tenté une action (redémarrage, etc.) ? Avec quel résultat ?",
    ),
}

_PROMPT_EXTRACTION = """Tu analyses une conversation de support informatique. Le texte ci-dessous peut
contenir plusieurs messages de l'utilisateur concaténés (séparés par " . "), y compris des réponses
formulées de façon naturelle et informelle à des questions posées précédemment.

Pour chacun des éléments suivants, détermine s'il est déductible du texte (même reformulé,
implicite, ou une réponse du type "non, rien fait" qui répond bien à la question) :
- equipement_connu : un poste, appareil, logiciel ou service concerné est identifiable
- impact_connu : on comprend si/comment le problème affecte le travail de l'utilisateur
  (bloquant, gênant, sans impact particulier...)
- moment_connu : on sait depuis quand / quand le problème est apparu
- manipulation_connue : on sait si l'utilisateur a déjà tenté une action (même "non, rien tenté")

Texte : "{texte}"

Réponds UNIQUEMENT avec un JSON de la forme :
{{"equipement_connu": true/false, "impact_connu": true/false, "moment_connu": true/false, "manipulation_connue": true/false}}"""


def affiner_avec_llm(texte: str, diagnostic: DiagnosticInfo, trace_id: str = "") -> DiagnosticInfo:
    """Réévalue les informations manquantes à l'aide du LLM (si disponible), pour couvrir les
    formulations naturelles que les règles par mots-clés ne détectent pas. Ne fait que RETIRER
    des éléments déjà marqués manquants (jamais en ajouter) : en cas d'échec ou d'indisponibilité
    du LLM, le comportement des règles seules est conservé à l'identique."""
    if not diagnostic.informations_manquantes or not is_ollama_disponible():
        return diagnostic

    try:
        data, _latence = chat_json(
            [{"role": "user", "content": _PROMPT_EXTRACTION.format(texte=texte)}], trace_id=trace_id
        )
    except OllamaError:
        return diagnostic

    if not data:
        return diagnostic

    manquantes = list(diagnostic.informations_manquantes)
    questions = list(diagnostic.questions_ciblees)
    for nom_champ, (cle_llm, question) in _CORRESPONDANCE_CHAMPS.items():
        if nom_champ in manquantes and data.get(cle_llm) is True:
            manquantes.remove(nom_champ)
            if question in questions:
                questions.remove(question)

    diagnostic.informations_manquantes = manquantes
    diagnostic.questions_ciblees = questions
    return diagnostic


def diagnostic_suffisant(diagnostic: DiagnosticInfo) -> bool:
    """Un diagnostic est jugé insuffisant si la description est trop courte, ou si ni
    l'équipement/service concerné ni l'impact ne sont identifiables (ticket trop vague)."""
    if "description_detaillee" in diagnostic.informations_manquantes:
        return False
    if "equipement" in diagnostic.informations_manquantes and "impact_activite" in diagnostic.informations_manquantes:
        return False
    return True
