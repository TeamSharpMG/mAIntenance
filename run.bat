@echo off
setlocal enabledelayedexpansion
REM Lance l'application mAIntenance & Assistance (API FastAPI + frontend web).
REM Utilisez "run.bat --configurer" pour (re)definir le fournisseur d'IA (lien + jeton).

cd /d "%~dp0"
set "ENV_FILE=.env"

if "%~1"=="--configurer" goto :configurer
if "%~1"=="--configure" goto :configurer
goto :apres_configuration

:configurer
echo.
echo ==========================================================
echo  Configuration du fournisseur d'IA (LLM)
echo ==========================================================
echo 1) Google Gemini (Generative Language API)
echo 2) Ollama local (gratuit, aucun jeton requis)          [defaut]
echo 3) Autre fournisseur compatible OpenAI
echo    (OpenAI, Groq, OpenRouter, Together, Azure OpenAI,
echo     LM Studio, vLLM, ou tout endpoint /chat/completions)
set /p "choix_provider=Votre choix [1/2/3] (defaut: 1) : "
if "%choix_provider%"=="" set "choix_provider=1"

if "%choix_provider%"=="3" (
    set /p "base_url=Lien (URL de base de l'API, ex: https://api.openai.com/v1) : "
    set /p "api_key=Token / cle d'API : "
    set /p "chat_model=Nom du modele de chat (ex: gpt-4o-mini) : "
    set /p "embed_model=Nom du modele d'embeddings (optionnel, ex: text-embedding-3-small) : "
    set "provider=openai"
) else if "%choix_provider%"=="1" (
    set /p "base_url=Lien (defaut: https://generativelanguage.googleapis.com/v1beta) : "
    if "!base_url!"=="" set "base_url=https://generativelanguage.googleapis.com/v1beta"
    set /p "api_key=Cle d'API Gemini : "
    set /p "chat_model=Nom du modele de chat (defaut: gemini-flash-latest) : "
    if "!chat_model!"=="" set "chat_model=gemini-flash-latest"
    set /p "embed_model=Nom du modele d'embeddings (defaut: text-embedding-004) : "
    if "!embed_model!"=="" set "embed_model=text-embedding-004"
    set "provider=gemini"
) else (
    set /p "base_url=Lien Ollama (defaut: http://localhost:11434) : "
    if "!base_url!"=="" set "base_url=http://localhost:11434"
    set /p "chat_model=Modele de chat Ollama (defaut: qwen2.5:3b) : "
    if "!chat_model!"=="" set "chat_model=qwen2.5:3b"
    set /p "embed_model=Modele d'embeddings Ollama (defaut: nomic-embed-text) : "
    if "!embed_model!"=="" set "embed_model=nomic-embed-text"
    set "api_key="
    set "provider=ollama"
)

(
    echo LLM_PROVIDER=!provider!
    echo LLM_BASE_URL=!base_url!
    echo LLM_API_KEY=!api_key!
    echo LLM_CHAT_MODEL=!chat_model!
    echo LLM_EMBED_MODEL=!embed_model!
) > "%ENV_FILE%"

echo.
echo Configuration enregistree dans %ENV_FILE% (fournisseur: !provider!, modele: !chat_model!).

:apres_configuration
if not exist ".venv\" (
    echo Creation de l'environnement virtuel...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

REM Si aucun .env n'existe encore (premier lancement), on en genere un par defaut
REM (fournisseur Gemini) sans jeton -- l'utilisateur devra le renseigner ensuite via
REM "run.bat --configurer" ou en editant le fichier directement.
if not exist "%ENV_FILE%" (
    (
        echo LLM_PROVIDER=gemini
        echo LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta
        echo LLM_API_KEY=
        echo LLM_CHAT_MODEL=gemini-flash-latest
        echo LLM_EMBED_MODEL=text-embedding-004
    ) > "%ENV_FILE%"
    echo Fichier %ENV_FILE% cree avec les valeurs par defaut (Gemini, sans jeton).
    echo Renseignez votre cle API via "run.bat --configurer" ou en editant %ENV_FILE%.
)

echo.
echo ==========================================================
echo  mAIntenance ^& Assistance -- lancement de l'interface
echo ==========================================================
if exist "%ENV_FILE%" (
    for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
        if not "%%A"=="" set "%%A=%%B"
    )
)
if not defined LLM_PROVIDER set "LLM_PROVIDER=gemini"
if not defined LLM_BASE_URL set "LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta"
if not defined LLM_CHAT_MODEL set "LLM_CHAT_MODEL=gemini-flash-latest"
echo Fournisseur LLM actif : %LLM_PROVIDER%  --  lien : %LLM_BASE_URL%  --  modele : %LLM_CHAT_MODEL%
echo (pour changer de fournisseur/lien/token : run.bat --configurer)
echo.
echo Interface disponible sur : http://localhost:8000
echo.

uvicorn server:app --host 0.0.0.0 --port 8000

endlocal
