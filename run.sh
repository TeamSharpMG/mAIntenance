#!/usr/bin/env bash
# Lance l'application mAIntenance & Assistance (API FastAPI + frontend web).
# Utilisez "./run.sh --configurer" pour (re)définir le fournisseur d'IA (lien + jeton).
set -e

cd "$(dirname "$0")"
ENV_FILE=".env"

configurer_llm() {
    echo ""
    echo "=========================================================="
    echo " Configuration du fournisseur d'IA (LLM)"
    echo "=========================================================="
    echo "1) Google Gemini (Generative Language API)"
    echo "2) Ollama local (gratuit, aucun jeton requis)          [défaut]"
    echo "3) Autre fournisseur compatible OpenAI"
    echo "   (OpenAI, Groq, OpenRouter, Together, Azure OpenAI,"
    echo "    LM Studio, vLLM, ou tout endpoint /chat/completions)"
    read -rp "Votre choix [1/2/3] (défaut: 1) : " choix_provider
    choix_provider=${choix_provider:-1}

    if [ "$choix_provider" = "3" ]; then
        read -rp "Lien (URL de base de l'API, ex: https://api.openai.com/v1) : " base_url
        read -rsp "Token / clé d'API (saisie masquée) : " api_key
        echo ""
        read -rp "Nom du modèle de chat (ex: gpt-4o-mini) : " chat_model
        read -rp "Nom du modèle d'embeddings (optionnel, ex: text-embedding-3-small) : " embed_model
        provider="openai"
    elif [ "$choix_provider" = "1" ]; then
        read -rp "Lien (défaut: https://generativelanguage.googleapis.com/v1beta) : " base_url
        base_url=${base_url:-https://generativelanguage.googleapis.com/v1beta}
        read -rsp "Clé d'API Gemini (saisie masquée) : " api_key
        echo ""
        read -rp "Nom du modèle de chat (défaut: gemini-flash-latest) : " chat_model
        chat_model=${chat_model:-gemini-flash-latest}
        read -rp "Nom du modèle d'embeddings (défaut: text-embedding-004) : " embed_model
        embed_model=${embed_model:-text-embedding-004}
        provider="gemini"
    else
        read -rp "Lien Ollama (défaut: http://localhost:11434) : " base_url
        base_url=${base_url:-http://localhost:11434}
        read -rp "Modèle de chat Ollama (défaut: qwen2.5:3b) : " chat_model
        chat_model=${chat_model:-qwen2.5:3b}
        read -rp "Modèle d'embeddings Ollama (défaut: nomic-embed-text) : " embed_model
        embed_model=${embed_model:-nomic-embed-text}
        api_key=""
        provider="ollama"
    fi

    cat > "$ENV_FILE" <<EOF
LLM_PROVIDER=$provider
LLM_BASE_URL=$base_url
LLM_API_KEY=$api_key
LLM_CHAT_MODEL=$chat_model
LLM_EMBED_MODEL=$embed_model
EOF
    chmod 600 "$ENV_FILE"
    echo ""
    echo "Configuration enregistrée dans $ENV_FILE (fournisseur: $provider, modèle: $chat_model)."
}

if [ ! -d ".venv" ]; then
    echo "Création de l'environnement virtuel..."
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install -q -r requirements.txt

# Si aucun .env n'existe encore (premier lancement), on en génère un par défaut
# (fournisseur Gemini) sans jeton — l'utilisateur devra le renseigner ensuite via
# "./run.sh --configurer" ou en éditant le fichier directement.
if [ ! -f "$ENV_FILE" ]; then
    cat > "$ENV_FILE" <<EOF
LLM_PROVIDER=gemini
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta
LLM_API_KEY=
LLM_CHAT_MODEL=gemini-flash-latest
LLM_EMBED_MODEL=text-embedding-004
EOF
    chmod 600 "$ENV_FILE"
    echo "Fichier $ENV_FILE créé avec les valeurs par défaut (Gemini, sans jeton)."
    echo "Renseignez votre clé API via ./run.sh --configurer ou en éditant $ENV_FILE."
fi

if [ "$1" = "--configurer" ] || [ "$1" = "--configure" ]; then
    configurer_llm
fi

echo ""
echo "=========================================================="
echo " mAIntenance & Assistance — lancement de l'interface"
echo "=========================================================="
if [ -f "$ENV_FILE" ]; then
    set -a
    source "$ENV_FILE"
    set +a
fi
echo "Fournisseur LLM actif : ${LLM_PROVIDER:-gemini}  —  lien : ${LLM_BASE_URL:-https://generativelanguage.googleapis.com/v1beta}  —  modèle : ${LLM_CHAT_MODEL:-gemini-flash-latest}"
echo "(pour changer de fournisseur/lien/token : ./run.sh --configurer)"
echo ""
echo "Interface disponible sur : http://localhost:8000"
echo ""

uvicorn server:app --host 0.0.0.0 --port 8000

