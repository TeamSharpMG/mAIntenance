"""Configuration centrale du projet mAIntenance & Assistance."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
KB_DIR = DATA_DIR / "knowledge_base"
LOGS_DIR = ROOT_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

load_dotenv(ROOT_DIR / ".env")

# --- Fournisseur LLM (configurable via .env, généré par le script run.sh) ---
# LLM_PROVIDER   : "gemini" (Google Generative Language API — fournisseur par défaut) ,
#                  "ollama" (local, sans jeton) ou "openai" (toute API compatible OpenAI :
#                  OpenAI, Groq, OpenRouter, Together, Azure OpenAI, LM Studio, vLLM, etc.)
# LLM_BASE_URL   : URL de base de l'API (par défaut https://generativelanguage.googleapis.com/v1beta
#                  pour Gemini, ou http://localhost:11434/https://api.openai.com/v1 selon le fournisseur)
# LLM_API_KEY    : jeton d'authentification (vide pour Ollama en local, requis pour Gemini/OpenAI)
# LLM_CHAT_MODEL / LLM_EMBED_MODEL : noms des modèles à utiliser
_URL_BASE_PAR_DEFAUT = {
    "ollama": "http://localhost:11434",
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
}
_MODELE_CHAT_PAR_DEFAUT = {
    "ollama": "qwen2.5:3b",
    "openai": "gpt-4o-mini",
    "gemini": "gemini-flash-latest",
}
_MODELE_EMBED_PAR_DEFAUT = {
    "ollama": "nomic-embed-text",
    "openai": "text-embedding-3-small",
    "gemini": "text-embedding-004",
}

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", _URL_BASE_PAR_DEFAUT.get(LLM_PROVIDER, _URL_BASE_PAR_DEFAUT["gemini"])).rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_CHAT_MODEL = os.getenv("LLM_CHAT_MODEL", _MODELE_CHAT_PAR_DEFAUT.get(LLM_PROVIDER, _MODELE_CHAT_PAR_DEFAUT["gemini"])).strip()
LLM_EMBED_MODEL = os.getenv("LLM_EMBED_MODEL", _MODELE_EMBED_PAR_DEFAUT.get(LLM_PROVIDER, _MODELE_EMBED_PAR_DEFAUT["gemini"])).strip()
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "60"))

# --- RAG ---
RAG_TOP_K = 3
RAG_MIN_SIMILARITY_EMBEDDINGS = 0.35  # seuil pour les embeddings denses (espace dense)
RAG_MIN_SIMILARITY_TFIDF = 0.12  # seuil pour le repli TF-IDF (scores naturellement plus bas)

# --- Classification ---
CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.6  # en dessous -> escalade / question ciblée

# --- Sécurité / garde-fous ---
MAX_TOOL_CALLS_PER_TICKET = 6
CATEGORIES_SENSIBLES = {"cybersecurite"}
ACTIONS_SENSIBLES_MOTS_CLES = [
    "reinitialis", "réinitialis", "mot de passe", "password",
    "droits admin", "droits d'administrateur", "administrateur",
    "supprimer", "delete", "rm -rf", "desactiver", "désactiver la validation",
]

CATEGORIES = [
    "comptes_authentification",
    "reseau_connectivite",
    "materiel_informatique",
    "logiciels_applications",
    "imprimantes_peripheriques",
    "droits_acces",
    "cybersecurite",
    "autre",
]

PRIORITES = ["basse", "moyenne", "haute", "critique"]

EQUIPES_PAR_CATEGORIE = {
    "comptes_authentification": "SVC-ACCES",
    "reseau_connectivite": "SVC-INFRA",
    "materiel_informatique": "SVC-MAT",
    "logiciels_applications": "SVC-APP",
    "imprimantes_peripheriques": "SVC-MAT",
    "droits_acces": "SVC-ACCES",
    "cybersecurite": "SVC-SEC",
    "autre": "SVC-N1",
}
