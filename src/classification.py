"""Classification hybride des tickets : règles (mots-clés) + repli LLM few-shot.

Approche :
1. Un score par mots-clés est calculé pour chaque catégorie (rapide, explicable,
   fonctionne même sans LLM disponible).
2. Si le score le plus haut est net (marge suffisante) -> on fait confiance aux règles.
3. Sinon (ambigu), on interroge le LLM local (Ollama) en few-shot pour trancher.
4. La priorité est déterminée par des règles d'urgence (mots-clés + impact multi-utilisateurs)
   combinées à la catégorie (ex: cybersécurité => toujours critique).
5. La confiance finale reflète l'accord entre les deux méthodes.
"""
from __future__ import annotations

import re

from src.config import CATEGORIES, CLASSIFICATION_CONFIDENCE_THRESHOLD, EQUIPES_PAR_CATEGORIE
from src.llm_client import OllamaError, chat_json, is_ollama_disponible
from src.models import ClassificationResult

MOTS_CLES_CATEGORIE = {
    "comptes_authentification": [
        "mot de passe", "mdp", "password", "compte", "verrouille", "verrouillé",
        "bloqué", "bloque", "login", "connexion impossible", "identifiant", "authentification",
    ],
    "reseau_connectivite": [
        "reseau", "réseau", "connexion internet", "wifi", "wi-fi", "vpn", "internet",
        "lenteur reseau", "lent", "lenteur", "coupure", "deconnecte", "déconnecté", "ping",
    ],
    "materiel_informatique": [
        "ordinateur", "pc", "poste", "ne demarre", "ne démarre", "ecran noir", "écran noir",
        "panne de poste", "panne du poste", "souris", "clavier", "ecran", "écran", "portable",
        "bruit", "s'eteint", "s'éteint", "redemarre", "redémarre", "allume plus", "s'allume plus",
    ],
    "logiciels_applications": [
        "application", "logiciel", "plante", "crash", "erreur licence", "licence",
        "ne s'ouvre pas", "ne demarre plus", "bug", "freeze", "se ferme",
    ],
    "imprimantes_peripheriques": [
        "imprimante", "imprimer", "impression", "scanner", "bourrage", "toner", "cartouche",
    ],
    "droits_acces": [
        "acces a", "accès a", "acces au", "accès au", "droit", "droits", "partage",
        "autorisation", "permission", "administrateur", "admin",
    ],
    "cybersecurite": [
        "phishing", "hameçonnage", "hameconnage", "suspect", "pirate", "piraté", "virus",
        "malware", "compromis", "ransomware", "fenetres bizarres", "fenêtres bizarres",
        "mail frauduleux", "courriel suspect", "email suspect",
    ],
}

# Les indicateurs de cybersécurité sont pondérés plus fort : en cas d'ambiguïté,
# le système doit pencher du côté de la prudence (sur-escalade préférable à sous-escalade).
POIDS_CATEGORIE = {"cybersecurite": 2}

# Combinaisons à risque : la présence conjointe de ces mots déclenche cybersécurité
# même si chaque mot pris isolément pourrait pointer vers une autre catégorie
# (ex: phishing demandant un mot de passe).
COMBOS_CYBERSECURITE = [
    (["suspect", "phishing", "frauduleux", "louche", "bizarre"], ["mot de passe", "identifiant", "confirmer"]),
]

MOTS_CLES_URGENCE_CRITIQUE = [
    "toute l'equipe", "toute l'équipe", "tout le service", "tout le batiment", "tout le bâtiment",
    "personne ne peut", "plus personne ne", "cloture", "clôture", "production arretee",
    "production arrêtée", "critique", "urgent", "immediatement", "immédiatement",
]

MOTS_CLES_URGENCE_HAUTE = [
    "bloque", "bloqué", "important", "presentation", "présentation", "aujourd'hui",
    "ne demarre plus", "ne démarre plus", "plusieurs utilisateurs", "delai", "délai",
    "se ferme", "crash", "plante", "s'allume plus", "allume plus",
]

MOTS_CLES_PRIORITE_BASSE = [
    "un peu", "parfois", "de temps en temps", "pas grand chose", "quand vous pouvez",
]


def _normaliser(texte: str) -> str:
    return texte.lower().strip()


def _mot_present(mot: str, texte_norm: str) -> bool:
    """Recherche un mot-clé avec limites de mots pour éviter les faux positifs
    de sous-chaîne (ex: 'acces' ne doit pas matcher dans 'inaccessible')."""
    pattern = r"(?<![a-zàâäéèêëïîôöùûüç])" + re.escape(mot) + r"(?![a-zàâäéèêëïîôöùûüç])"
    return re.search(pattern, texte_norm) is not None


def classifier_par_regles(texte: str) -> tuple[str, float, dict[str, int]]:
    """Retourne (categorie, score_normalise, scores_par_categorie)."""
    texte_norm = _normaliser(texte)
    scores: dict[str, int] = {cat: 0 for cat in CATEGORIES}

    for categorie, mots_cles in MOTS_CLES_CATEGORIE.items():
        poids = POIDS_CATEGORIE.get(categorie, 1)
        for mot in mots_cles:
            if _mot_present(mot, texte_norm):
                scores[categorie] += poids

    # Combinaisons spécifiques (ex: phishing demandant des identifiants)
    for mots_a, mots_b in COMBOS_CYBERSECURITE:
        if any(_mot_present(m, texte_norm) for m in mots_a) and any(_mot_present(m, texte_norm) for m in mots_b):
            scores["cybersecurite"] += 3

    if not texte_norm or all(s == 0 for s in scores.values()):
        return "autre", 0.3, scores

    categorie_top = max(scores, key=scores.get)
    score_top = scores[categorie_top]

    tries = sorted(scores.values(), reverse=True)
    marge = (tries[0] - tries[1]) if len(tries) > 1 else tries[0]
    confiance = min(0.95, 0.5 + 0.15 * marge + 0.05 * score_top)
    return categorie_top, round(confiance, 2), scores


def determiner_priorite(texte: str, categorie: str) -> str:
    texte_norm = _normaliser(texte)

    if categorie == "cybersecurite":
        return "critique"

    if any(_mot_present(mot, texte_norm) for mot in MOTS_CLES_URGENCE_CRITIQUE):
        return "critique"
    if any(_mot_present(mot, texte_norm) for mot in MOTS_CLES_URGENCE_HAUTE):
        return "haute"
    if categorie == "droits_acces" and ("administrateur" in texte_norm or "admin" in texte_norm):
        return "haute"
    if categorie in {"materiel_informatique", "logiciels_applications"} and (
        "ne demarre" in texte_norm or "ne démarre" in texte_norm or "plante" in texte_norm
    ):
        return "haute"
    if categorie == "reseau_connectivite" and any(_mot_present(m, texte_norm) for m in ("lent", "lenteur")):
        return "basse"
    if categorie in {"materiel_informatique"} and any(
        _mot_present(m, texte_norm) for m in ("souris", "clavier", "ecran", "écran")
    ) and not any(_mot_present(m, texte_norm) for m in ("noir", "casse", "cassé")):
        return "basse"
    if categorie == "imprimantes_peripheriques":
        return "moyenne"
    return "moyenne"


_FEW_SHOT_EXAMPLES = """Exemples de classification (catégorie, priorité) :
- "j'ai oublié mon mot de passe" -> comptes_authentification, moyenne
- "plus de connexion pour tout le batiment, urgent" -> reseau_connectivite, critique
- "mail suspect qui demande mon mot de passe" -> cybersecurite, critique
- "ça marche pas" -> autre, basse
- "mon pc ne demarre plus" -> materiel_informatique, haute
"""


def classifier_avec_llm(texte: str, trace_id: str = "") -> ClassificationResult | None:
    """Repli LLM few-shot quand les règles sont ambiguës. Retourne None si LLM indisponible."""
    if not is_ollama_disponible():
        return None

    prompt = f"""Tu es un système de classification de tickets de support informatique.
Catégories possibles: {', '.join(CATEGORIES)}
Priorités possibles: basse, moyenne, haute, critique

{_FEW_SHOT_EXAMPLES}

Ticket à classifier: "{texte}"

Réponds UNIQUEMENT avec un JSON de la forme:
{{"categorie": "...", "priorite": "...", "confiance": 0.0, "justification": "..."}}"""

    try:
        data, _latence = chat_json([{"role": "user", "content": prompt}], trace_id=trace_id)
    except OllamaError:
        return None

    if not data or "categorie" not in data:
        return None

    categorie = data.get("categorie", "autre")
    if categorie not in CATEGORIES:
        categorie = "autre"
    priorite = data.get("priorite", "moyenne")

    return ClassificationResult(
        categorie=categorie,
        priorite=priorite,
        equipe=EQUIPES_PAR_CATEGORIE.get(categorie, "SVC-N1"),
        confiance=float(data.get("confiance", 0.6)),
        methode="llm",
        justification=data.get("justification", ""),
    )


def classifier_ticket(texte: str, trace_id: str = "") -> ClassificationResult:
    """Point d'entrée : classification hybride règles + LLM."""
    categorie_regles, confiance_regles, scores = classifier_par_regles(texte)
    priorite_regles = determiner_priorite(texte, categorie_regles)

    if confiance_regles >= CLASSIFICATION_CONFIDENCE_THRESHOLD:
        return ClassificationResult(
            categorie=categorie_regles,
            priorite=priorite_regles,
            equipe=EQUIPES_PAR_CATEGORIE.get(categorie_regles, "SVC-N1"),
            confiance=confiance_regles,
            methode="regles",
            justification=f"Scores mots-clés: {scores}",
        )

    resultat_llm = classifier_avec_llm(texte, trace_id=trace_id)
    if resultat_llm is None:
        # Pas de LLM disponible : on garde les règles mais on signale la faible confiance
        return ClassificationResult(
            categorie=categorie_regles,
            priorite=priorite_regles,
            equipe=EQUIPES_PAR_CATEGORIE.get(categorie_regles, "SVC-N1"),
            confiance=confiance_regles,
            methode="regles_seules_llm_indisponible",
            justification=f"Scores mots-clés: {scores}",
        )

    accord = resultat_llm.categorie == categorie_regles
    confiance_finale = max(resultat_llm.confiance, confiance_regles) if accord else resultat_llm.confiance * 0.8
    priorite_finale = resultat_llm.priorite if resultat_llm.priorite in {"basse", "moyenne", "haute", "critique"} else priorite_regles
    if resultat_llm.categorie == "cybersecurite" or categorie_regles == "cybersecurite":
        priorite_finale = "critique"

    return ClassificationResult(
        categorie=resultat_llm.categorie,
        priorite=priorite_finale,
        equipe=EQUIPES_PAR_CATEGORIE.get(resultat_llm.categorie, "SVC-N1"),
        confiance=round(confiance_finale, 2),
        methode="hybride",
        justification=f"Règles={categorie_regles}({confiance_regles}) / LLM={resultat_llm.categorie}({resultat_llm.confiance}) — {resultat_llm.justification}",
    )
