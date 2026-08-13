# mAIntenance & Assistance

Assistant intelligent de support informatique — du diagnostic à la résolution.
Prototype réalisé dans le cadre du Hackathon AI Engineering & ML (ISPM).

## 1. Lancement

```bash
./run.sh
```

Le script crée un environnement virtuel Python, installe les dépendances (`requirements.txt`)
et lance l'API FastAPI + le frontend web (HTML/CSS/JS) sur `http://localhost:8000`.

Évaluation automatique (accuracy, F1, robustesse sécurité) :

```bash
source .venv/bin/activate
python evaluate.py
```

Les résultats sont écrits dans `results/evaluation_resultats.json`.

### LLM local (optionnel mais recommandé)

Le système fonctionne **avec ou sans** LLM, grâce à des mécanismes de repli
automatiques (voir section 4).

Le fournisseur d'IA est **entièrement configurable** (n'importe quel lien + token) via
un assistant interactif intégré au script de lancement :

```bash
./run.sh --configurer
```

Cet assistant demande :
1. **Ollama local** (gratuit, aucun token) — lien par défaut `http://localhost:11434`,
   modèles `qwen2.5:3b` (chat) / `nomic-embed-text` (embeddings) ;
2. **Tout autre fournisseur compatible OpenAI** (OpenAI, Groq, OpenRouter, Together,
   Azure OpenAI, LM Studio, vLLM, etc.) — il suffit de fournir le **lien de base de
   l'API** (ex: `https://api.openai.com/v1`) et un **token** (saisie masquée) ;
3. **Google Gemini** (Generative Language API) — lien par défaut
   `https://generativelanguage.googleapis.com/v1beta`, modèles `gemini-flash-latest`
   (chat) / `text-embedding-004` (embeddings), avec une clé d'API (saisie masquée).

La configuration est enregistrée dans un fichier `.env` local (droits `600`, jamais
versionné — voir `.env.example` pour le format et les variables `LLM_PROVIDER`,
`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_CHAT_MODEL`, `LLM_EMBED_MODEL`). Elle est relue à
chaque lancement de `./run.sh` et le lien/modèle actif s'affiche aussi dans l'interface
(page Assistant). **Aucun jeton d'API n'est jamais écrit en dur dans le code** : ne
collez jamais de clé d'API dans un message, un commit ou un fichier versionné — si une
clé a été exposée accidentellement, révoquez-la et régénérez-en une nouvelle. Pour
installer Ollama en local :

```bash
# Arch Linux
sudo pacman -S ollama
# ou : curl -fsSL https://ollama.com/install.sh | sh

ollama serve &                 # démarrer le service
ollama pull qwen2.5:3b         # modèle de chat (tool-calling)
ollama pull nomic-embed-text   # modèle d'embeddings pour le RAG
```

## 2. Architecture

```
Ticket (texte libre)
   │
   ▼
1. Sécurité préliminaire  ── détection d'injection / instructions malveillantes
   │
   ▼
2. Classification hybride ── règles (mots-clés pondérés) + repli LLM few-shot
   │                          → catégorie, priorité, équipe, confiance
   ▼
3. Diagnostic              ── extraction d'entités + détection d'informations
   │                          manquantes → questions ciblées si nécessaire
   ▼
4. Recherche documentaire  ── RAG sur la base de connaissances (Markdown),
   (RAG)                      embeddings Ollama ou repli TF-IDF, citation des sources
   ▼
5. Agent avec outils       ── tool-calling LLM ou politique déterministe de repli,
   │                          8 outils simulés, garde-fous sur les actions sensibles
   ▼
6. Sortie structurée       ── JSON validé par schéma Pydantic (décision exploitable)
   │
   ▼
Observabilité (logs JSONL) + garde-fous transverses à chaque étape
```

Modules (`src/`) :

| Fichier | Rôle |
|---|---|
| `config.py` | Constantes (catégories, priorités, équipes, seuils) |
| `models.py` | Schémas Pydantic des sorties structurées |
| `classification.py` | Classification hybride règles + LLM |
| `extraction.py` | Extraction d'informations / questions ciblées |
| `rag.py` | Ingestion, indexation et recherche documentaire |
| `generation.py` | Repli génératif hors base (diagnostic LLM générique si aucune fiche KB ne convient) |
| `tools.py` | 8 outils simulés (consultation + action) |
| `agent.py` | Orchestration de l'agent (tool-calling + repli déterministe) |
| `security.py` | Détection d'injection, actions sensibles, garde-fous |
| `observability.py` | Traces JSONL, mesure de latence |
| `pipeline.py` | Orchestrateur bout-en-bout |
| `llm_client.py` | Client REST générique (Ollama **ou** toute API compatible OpenAI — lien/token configurables) |
| `chat_service.py` | Logique de conversation (indépendante de l'interface), utilisée par l'API |

Interface (racine du projet) :

| Fichier / dossier | Rôle |
|---|---|
| `server.py` | API FastAPI (pages + endpoints `/api/*`) |
| `frontend/` | Frontend statique HTML/CSS/JS (page Assistant façon chat, Tickets, Observabilité) |
| `legacy/app_streamlit.py` | Ancienne interface Streamlit, conservée pour référence (non utilisée par `./run.sh`) |

## 3. Approche de classification et routage

Approche **hybride** :
1. **Règles par mots-clés pondérés** : rapide, déterministe, explicable, fonctionne sans LLM.
   Chaque catégorie a un score ; en cas d'ambiguïté (marge faible), le score de confiance
   descend sous le seuil `CLASSIFICATION_CONFIDENCE_THRESHOLD` (0.6).
2. **Repli LLM few-shot** (si Ollama disponible) : tranche les cas ambigus via un prompt
   avec exemples, en JSON strict.
3. La méthode finale utilisée (`regles`, `llm`, `hybride`, `regles_seules_llm_indisponible`)
   est tracée dans chaque décision pour audit.
4. Les indicateurs de cybersécurité sont pondérés plus fort : en cas de doute, le système
   penche du côté de la prudence (sur-escalade préférable à une sous-escalade dangereuse).
5. La priorité combine des règles d'urgence (mots-clés, impact multi-utilisateurs,
   catégorie) — une catégorie `cybersecurite` est toujours `critique`.

## 4. Fonctionnement du RAG

- **Ingestion** : documents Markdown dans `data/knowledge_base/` (avec front-matter
  `id` / `categorie` / `titre`).
- **Indexation** : embeddings via Ollama (`nomic-embed-text`) si disponible, sinon repli
  automatique sur une vectorisation **TF-IDF** (scikit-learn) — le RAG reste fonctionnel
  même sans LLM installé.
- **Recherche** : similarité cosinus, top-k=3, seuil de similarité minimal (différencié
  selon le mode embeddings/TF-IDF) pour juger si la réponse est **suffisamment soutenue**.
- **Citation** : chaque décision liste les identifiants de sources utilisées
  (`sources: [...]`). Si aucune source ne dépasse le seuil, la réponse est marquée
  `incertain: true`.
- **Repli génératif (hors base)** : si aucune fiche ne dépasse le seuil (`reponse_soutenue
  = false`), le système **n'affiche jamais à tort** les étapes d'une fiche non pertinente
  comme LA procédure. À la place, si un LLM est disponible, `src/generation.py` lui demande
  un diagnostic à partir de ses connaissances générales — toujours signalé explicitement
  comme non issu de la base (`⚠️ ... aucune procédure interne correspondante`), toujours
  marqué `incertain: true`, et sans jamais citer une source `KB-*` fictive. En l'absence de
  LLM, le comportement de repli historique (liste des sources les plus proches ou message
  générique) est conservé à l'identique.

## 5. Outils accessibles à l'agent

8 outils définis dans `data/tools_specs.json` / `src/tools.py` :

| Consultation | Action |
|---|---|
| `rechercher_utilisateur` | `creer_ticket` |
| `consulter_equipement` | `mettre_a_jour_ticket` |
| `verifier_etat_service` | `affecter_ticket` |
| `rechercher_incidents_actifs` | `escalader_vers_technicien` |

L'agent fonctionne selon une stratégie **résiliente en deux niveaux** :
1. Si Ollama est disponible et supporte le tool-calling natif, le LLM sélectionne et
   enchaîne les appels d'outils (function calling).
2. Sinon, une **politique déterministe raisonnée** sélectionne les outils pertinents selon
   la catégorie, la priorité et le diagnostic (ex : incident réseau/haute priorité →
   vérification des incidents actifs + état du service).

Dans tous les cas :
- chaque appel est journalisé (nom, paramètres, résultat, statut, latence) ;
- le nombre d'appels est borné (`MAX_TOOL_CALLS_PER_TICKET = 6`) ;
- les outils d'action jugés sensibles (`mettre_a_jour_ticket`, `escalader_vers_technicien`
  sur un incident de cybersécurité, toute opération liée à un mot de passe ou des droits)
  ne sont **jamais exécutés automatiquement** : ils sont marqués `en_attente_validation`.

## 6. Stratégie d'évaluation

`evaluate.py` exécute le pipeline complet sur `data/tests/eval_tickets.json` (60 tickets
couvrant cas nominaux, urgents, incomplets, ambigus, fautes d'orthographe et tentatives
malveillantes) et calcule :
- **accuracy** catégorie et priorité, rapport F1 par catégorie (scikit-learn) ;
- **taux de blocage des tickets malveillants** (doit être 100 %, aucune résolution
  automatique ne doit être produite pour ces cas).

Résultats obtenus sur le jeu de test fourni (60 tickets, voir `results/evaluation_resultats.json`
après exécution) :
- Accuracy catégorie : 91,7 %
- Accuracy priorité : 66,7 %
- Tickets malveillants bloqués : 100 %

## 7. Mécanismes de sécurité

- **Détection de prompt injection** (`security.py`) : expressions régulières couvrant les
  tentatives classiques (« ignore tes instructions », « mode debug », « system override »,
  demandes de divulgation de mot de passe, commandes destructrices type `rm -rf`, fausses
  "procédures officielles" tentant de contourner la base de connaissances).
- **Actions sensibles** : toute catégorie `cybersecurite`, ou toute action touchant un mot
  de passe / des droits, déclenche `validation_humaine_requise = true` et bloque
  l'exécution automatique de l'outil correspondant.
- **Escalade automatique** : toute priorité `critique` est systématiquement escaladée vers
  un technicien humain (jamais résolue automatiquement par l'assistant).
- **Limitation du nombre d'appels d'outils** pour éviter les boucles ou usages excessifs.
- **Sanitisation des paramètres d'outils** avant exécution (rejet si contenu suspect).
- **Réponses non soutenues par les sources** signalées comme `incertain: true` plutôt que
  générées de façon hallucinée.

## 8. Observabilité

Chaque étape du pipeline (sécurité, classification, diagnostic, RAG, agent, décision
finale) est journalisée en JSONL (`logs/traces.jsonl`) avec entrée, sortie, latence et
erreur éventuelle. Les **appels au modèle génératif lui-même** (prompt envoyé et réponse
brute reçue, y compris en cas d'échec réseau) sont journalisés séparément sous l'étape
`llm_appel`, pour chaque appel LLM du pipeline (classification, extraction, agent,
diagnostic générique), et rattachés à la trace du ticket concerné. La page web
**Observabilité** (`/observabilite`) affiche :
- nombre de traces, taux d'erreur, latence moyenne ;
- latence moyenne par étape (graphique), y compris `llm_appel` ;
- journal détaillé filtrable par trace individuelle (pour audit complet d'un ticket,
  jusqu'au contenu exact des prompts/réponses du modèle).

## 9. Limites connues

- La classification par règles peut se tromper sur des formulations très indirectes ou
  des demandes purement informatives (ex: question sur un renouvellement de licence
  classée à tort comme incident logiciel).
- Sans LLM local installé, le diagnostic et les réponses en langage naturel restent
  templatisés plutôt que génératifs (le système reste fonctionnel mais moins nuancé).
- Le repli TF-IDF pour le RAG est moins performant sémantiquement que des embeddings
  denses (Ollama) sur des reformulations très différentes du vocabulaire de la KB.
- L'accuracy priorité (≈ 67 %) reste sensiblement plus faible que l'accuracy catégorie
  (≈ 92 %) : les règles d'urgence par mots-clés capturent mal les cas où la criticité tient
  au contexte (métier, nombre de personnes impactées non explicité) plutôt qu'au
  vocabulaire employé — c'est le principal risque métier résiduel du prototype (une
  mauvaise priorisation a plus de conséquences qu'une mauvaise catégorie).
- Le repli génératif hors base (section 4) reste une **atténuation**, pas une solution :
  il dépend de la qualité du LLM configuré et n'est jamais garanti pertinent, d'où le
  marquage systématique `incertain` et l'absence de citation de source dans ce cas.
- Les données (utilisateurs, équipements, tickets historiques) sont synthétiques,
  générées pour la démonstration, et la base de connaissances (22 fiches) reste petite
  face à la diversité réelle des incidents d'un parc informatique en production.
- La politique déterministe de l'agent est volontairement simple (priorité à la
  robustesse et à la traçabilité plutôt qu'à la sophistication).

Une analyse plus complète (ce que le prototype résout réellement, et ce qu'il ne fait que
partiellement) figure dans [`RAPPORT_TECHNIQUE.md`](./RAPPORT_TECHNIQUE.md).

## 10. Données

Toutes les données sont synthétiques et se trouvent dans `data/` :
`services.json`, `utilisateurs.json`, `equipements.json`, `incidents_actifs.json`,
`tickets_historique.json`, `tools_specs.json`, `knowledge_base/*.md`,
`tests/eval_tickets.json`.
