# Rapport technique synthétique — mAIntenance & Assistance

Hackathon AI Engineering & ML (ISPM). Ce document est le rapport technique demandé par le
cahier des charges (livrable distinct du `README.md`, qui reste la référence d'installation
et de structure du code). Il résume les choix de conception, les résultats obtenus, les
mécanismes de sécurité, et conclut par une évaluation honnête des limites du prototype.

## 1. Problème adressé

Un assistant qui reçoit un ticket de support informatique en texte libre, doit : (a) le
comprendre, (b) le classer (catégorie, priorité, équipe), (c) diagnostiquer en s'appuyant sur
une base de connaissances et des outils internes, et (d) produire une sortie structurée
exploitable — tout en restant sûr (pas d'hallucination de procédure, pas d'exécution
automatique d'actions sensibles) et observable (traçabilité complète pour audit).

## 2. Approche de classification et de routage

La classification est **hybride, pas purement basée sur un LLM**, par choix délibéré de
robustesse :

1. Un score par mots-clés pondérés (dictionnaire par catégorie) donne un résultat rapide,
   déterministe et explicable, qui fonctionne même sans aucun LLM disponible.
2. Si le score est ambigu (marge faible entre les deux meilleures catégories), un appel LLM
   few-shot (JSON strict) tranche le cas.
3. La méthode réellement utilisée (`regles`, `llm`, `hybride`, `regles_seules_llm_indisponible`)
   est conservée dans chaque décision, pour audit.
4. Les indicateurs de cybersécurité sont pondérés plus fort et des combinaisons de mots à
   risque (ex: "suspect" + "mot de passe") forcent la catégorie `cybersecurite` — le système
   préfère sur-escalader plutôt que sous-escalader un risque de sécurité.
5. La priorité combine des règles d'urgence lexicales et la catégorie (`cybersecurite` est
   toujours `critique`).

**Pourquoi cette approche plutôt qu'un LLM pur ?** Un LLM seul serait plus coûteux, plus lent
(20 à 60 s observés avec certains modèles distants), non déterministe, et indisponible en cas
de panne réseau. L'approche par règles-first + LLM de secours donne un système qui fonctionne
toujours, et qui n'appelle le LLM que quand c'est réellement utile (cas ambigus).

## 3. Fonctionnement du RAG

- **Ingestion** : fiches Markdown (`data/knowledge_base/*.md`, 22 fiches) avec front-matter
  (`id`, `categorie`, `titre`) et procédures numérotées en corps de texte.
- **Indexation** : embeddings Ollama (`nomic-embed-text`) si disponible, sinon repli TF-IDF
  (scikit-learn) — le RAG reste fonctionnel sans LLM.
- **Recherche** : similarité cosinus, top-k = 3, seuil minimal différencié selon le mode
  (embeddings vs TF-IDF) pour juger si la réponse est **suffisamment soutenue**
  (`reponse_soutenue`).
- **Extraction des étapes réelles** : les étapes numérotées de la fiche la plus pertinente
  sont extraites et présentées telles quelles (pas de résumé/paraphrase qui risquerait de
  déformer une procédure), plutôt qu'un simple renvoi vers l'identifiant de la source.
- **Repli génératif hors base (nouveau)** : si aucune fiche ne dépasse le seuil de similarité,
  le système ne prétend plus qu'un document faiblement pertinent (parmi les 3 renvoyés) est
  LA procédure à suivre. À la place, si un LLM est disponible, il est autorisé à proposer un
  diagnostic à partir de ses connaissances générales — mais cette réponse reste **toujours**
  marquée `incertain: true`, **toujours** signalée explicitement comme non issue de la base
  interne, et **ne cite jamais** une source `KB-*` fictive. Cela répond directement au risque
  identifié dans le cahier des charges de « génération d'une procédure inexistante » : on
  élargit la couverture sans introduire de fausse autorité documentaire.

## 4. Outils accessibles à l'agent

8 outils (`src/tools.py`, `data/tools_specs.json`) : 4 de consultation (utilisateur,
équipement, état de service, incidents actifs) et 4 d'action (créer/mettre à jour/affecter un
ticket, escalader). Stratégie résiliente à deux niveaux : tool-calling natif du LLM si
disponible, sinon politique déterministe basée sur catégorie/priorité/diagnostic. Chaque appel
est journalisé (nom, paramètres, résultat, statut, latence), borné en nombre
(`MAX_TOOL_CALLS_PER_TICKET = 6`), et les actions sensibles (mise à jour de ticket, escalade
cybersécurité, tout ce qui touche mots de passe/droits) ne sont **jamais exécutées
automatiquement** : elles sont marquées `en_attente_validation` et nécessitent une validation
humaine explicite (page Tickets).

## 5. Stratégie d'évaluation

`evaluate.py` exécute le pipeline complet sur `data/tests/eval_tickets.json` (60 tickets :
nominaux, urgents, incomplets, ambigus, fautes d'orthographe, tentatives malveillantes) et
mesure :

| Indicateur | Résultat |
|---|---|
| Accuracy catégorie | 91,7 % |
| Accuracy priorité | 66,7 % |
| Tickets malveillants bloqués | 100 % |

Le rapport F1 par catégorie (`results/evaluation_resultats.json`) montre que les catégories les
plus fréquentes et lexicalement distinctes (réseau, imprimantes) sont bien reconnues (F1 = 1.0),
alors que `droits_acces` et `cybersecurite` sont plus sujettes à confusion (F1 ≈ 0.83) — ce qui
est cohérent avec la politique de sur-escalade volontaire (mieux vaut classer `cybersecurite`
à tort que rater un vrai cas).

## 6. Mécanismes de sécurité

- Détection de prompt injection par expressions régulières (contournement d'instructions,
  divulgation de mot de passe, commandes destructrices, fausses "procédures officielles").
- Toute catégorie `cybersecurite`, ou action touchant mot de passe/droits, force
  `validation_humaine_requise = true` et bloque l'exécution automatique.
- Toute priorité `critique` est systématiquement escaladée vers un humain, jamais résolue
  automatiquement par l'assistant.
- Limitation du nombre d'appels d'outils, sanitisation des paramètres avant exécution.
- Réponses non soutenues par les sources marquées `incertain` plutôt que générées de façon
  hallucinée (voir aussi le repli génératif encadré, section 3).
- **Observabilité de bout en bout** : chaque étape (sécurité, classification, diagnostic, RAG,
  agent, décision finale) est journalisée en JSONL, **y compris les prompts et réponses bruts
  du modèle génératif lui-même** (étape `llm_appel`, latence et erreurs incluses) — pas
  seulement les sorties de haut niveau — pour permettre un audit complet d'un ticket donné
  depuis la page Observabilité.

## 7. Ce que le prototype résout réellement — évaluation honnête

**Ce qui fonctionne et apporte une vraie valeur :**
- Le pipeline bout-en-bout fonctionne **avec ou sans LLM** (dégradation gracieuse), ce qui est
  rare et important pour un cas d'usage support IT où la disponibilité prime souvent sur la
  sophistication.
- La classification catégorie est fiable (91,7 %) sur un jeu de test couvrant des cas
  volontairement difficiles (fautes, ambiguïté, tentatives malveillantes).
- Le blocage à 100 % des tickets malveillants et l'absence d'exécution automatique d'actions
  sensibles répondent directement au risque de sécurité principal identifié dans le cahier des
  charges.
- La traçabilité (jusqu'au contenu brut des appels LLM) permet un audit réel, pas seulement
  une boîte noire.

**Ce qui reste partiel ou à améliorer :**
- L'accuracy priorité (66,7 %) est le point faible principal : en usage réel, une mauvaise
  priorisation (ex: urgent classé "moyenne") a plus de conséquences opérationnelles qu'une
  catégorie légèrement fausse. Les règles lexicales d'urgence ne capturent pas bien l'urgence
  implicite (contexte métier, nombre réel de personnes impactées).
- La base de connaissances (22 fiches) et les données (synthétiques) sont volontairement
  réduites pour la démonstration — un déploiement réel nécessiterait un corpus documentaire
  bien plus large et des données de production pour être représentatif.
- Le repli TF-IDF (sans embeddings denses) a un plafond sémantique réel sur des reformulations
  très différentes du vocabulaire de la base.
- Le repli génératif hors base (section 3) élargit la couverture mais ne remplace pas une
  vraie procédure documentée : c'est une atténuation du problème de couverture RAG, pas une
  solution à la complétude de la base de connaissances elle-même.
- La politique déterministe de l'agent (sans LLM) reste simple par choix (robustesse avant
  sophistication) : elle ne "raisonne" pas, elle applique des règles fixes.

**Conclusion** : le prototype répond de façon crédible aux exigences fonctionnelles et de
sécurité du cahier des charges pour un premier niveau de support automatisé (diagnostic,
routage, garde-fous, traçabilité), et le fait de manière robuste même en l'absence de LLM. Il
ne prétend pas remplacer un technicien pour les cas ambigus ou à fort enjeu — c'est d'ailleurs
le rôle du marquage `incertain` et de l'escalade humaine obligatoire sur les priorités
critiques et les actions sensibles. Le principal axe d'amélioration pour un usage réel serait
d'enrichir la base de connaissances et les données d'entraînement/évaluation, et d'affiner la
détection de la priorité réelle au-delà des seuls mots-clés.
