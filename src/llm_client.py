"""Client LLM générique : compatible Ollama (local, sans jeton), toute API compatible OpenAI
(OpenAI, Groq, OpenRouter, Together, Azure OpenAI, LM Studio, vLLM, etc.), et Google Gemini
(Generative Language API).

Le fournisseur est entièrement configurable via des variables d'environnement
(fichier .env, généré par le script interactif `run.sh`) :
- LLM_PROVIDER    : "ollama", "openai" ou "gemini"
- LLM_BASE_URL    : URL de base de l'API
- LLM_API_KEY     : jeton d'authentification (vide pour Ollama en local)
- LLM_CHAT_MODEL  : nom du modèle de chat
- LLM_EMBED_MODEL : nom du modèle d'embeddings

Aucun autre module du projet n'a besoin de connaître le fournisseur actif : ce client
normalise toujours la réponse sous la forme
`{"message": {"role":..,"content":..,"tool_calls":[...]}, "_latence_ms": ...}`.

Note sécurité : les jetons d'API (LLM_API_KEY) ne doivent jamais être écrits en dur dans le
code ni committés — ils sont lus depuis `.env` (fichier local, non versionné, droits 600).
"""
from __future__ import annotations

import json
import time
from typing import Any

import requests

from src.config import LLM_API_KEY, LLM_BASE_URL, LLM_CHAT_MODEL, LLM_EMBED_MODEL, LLM_PROVIDER, LLM_TIMEOUT
from src.observability import log_event


class LLMError(RuntimeError):
    pass


# Alias conservés pour compatibilité avec le reste du code (nommage historique "Ollama")
OllamaError = LLMError


def _headers() -> dict:
    headers = {"Content-Type": "application/json"}
    if not LLM_API_KEY:
        return headers
    if LLM_PROVIDER == "gemini":
        headers["X-goog-api-key"] = LLM_API_KEY
    else:
        headers["Authorization"] = f"Bearer {LLM_API_KEY}"
    return headers


def is_llm_disponible() -> bool:
    """Vérifie que le fournisseur LLM configuré (Ollama, Gemini ou compatible OpenAI) répond."""
    try:
        if LLM_PROVIDER == "ollama":
            r = requests.get(f"{LLM_BASE_URL}/api/tags", timeout=3)
        else:
            r = requests.get(f"{LLM_BASE_URL}/models", headers=_headers(), timeout=5)
        return r.status_code == 200
    except requests.RequestException:
        return False


# Alias conservé pour compatibilité avec le reste du code
is_ollama_disponible = is_llm_disponible


def infos_fournisseur() -> dict:
    """Retourne un résumé (sans secret) de la configuration LLM active, pour l'affichage UI."""
    return {
        "provider": LLM_PROVIDER,
        "base_url": LLM_BASE_URL,
        "chat_model": LLM_CHAT_MODEL,
        "embed_model": LLM_EMBED_MODEL,
        "jeton_configure": bool(LLM_API_KEY),
    }


# --- Conversion vers le format Gemini (Generative Language API) ---
# Gemini n'utilise pas le format "messages" OpenAI : les tours de conversation sont des
# `contents` avec un rôle "user" ou "model", le prompt système est un champ séparé
# `systemInstruction`, et les appels d'outils sont des parts `functionCall`/`functionResponse`
# plutôt que des champs `tool_calls` sur le message.

def _messages_vers_gemini(messages: list[dict]) -> tuple[dict | None, list[dict]]:
    system_parts: list[str] = []
    contents: list[dict] = []
    dernier_nom_outil: str | None = None

    for msg in messages:
        role = msg.get("role")
        contenu = msg.get("content") or ""

        if role == "system":
            if contenu:
                system_parts.append(contenu)
        elif role == "user":
            contents.append({"role": "user", "parts": [{"text": contenu}]})
        elif role == "assistant":
            appels = msg.get("tool_calls") or []
            if appels:
                parts = []
                for appel in appels:
                    fonction = appel.get("function", {})
                    arguments = fonction.get("arguments", {})
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except json.JSONDecodeError:
                            arguments = {}
                    dernier_nom_outil = fonction.get("name")
                    parts.append({"functionCall": {"name": dernier_nom_outil, "args": arguments}})
                contents.append({"role": "model", "parts": parts})
            else:
                contents.append({"role": "model", "parts": [{"text": contenu}]})
        elif role == "tool":
            contents.append({
                "role": "user",
                "parts": [{
                    "functionResponse": {
                        "name": dernier_nom_outil or "outil",
                        "response": {"resultat": contenu},
                    }
                }],
            })

    system_instruction = {"parts": [{"text": "\n".join(system_parts)}]} if system_parts else None
    return system_instruction, contents


def _tools_vers_gemini(tools: list[dict]) -> list[dict]:
    declarations = []
    for outil in tools:
        fonction = outil.get("function", outil)
        declarations.append({
            "name": fonction.get("name"),
            "description": fonction.get("description", ""),
            "parameters": fonction.get("parameters") or {"type": "object", "properties": {}},
        })
    return [{"functionDeclarations": declarations}]


def _reponse_gemini_vers_message(data: dict) -> dict:
    candidats = data.get("candidates") or []
    if not candidats:
        return {"role": "assistant", "content": ""}
    parts = ((candidats[0].get("content") or {}).get("parts")) or []
    textes: list[str] = []
    tool_calls: list[dict] = []
    for part in parts:
        if "text" in part:
            textes.append(part["text"])
        elif "functionCall" in part:
            fc = part["functionCall"]
            tool_calls.append({"function": {"name": fc.get("name"), "arguments": fc.get("args", {})}})
    message: dict[str, Any] = {"role": "assistant", "content": "\n".join(textes)}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return message


def chat(
    messages: list[dict],
    tools: list[dict] | None = None,
    model: str = "",
    json_mode: bool = False,
    temperature: float = 0.2,
    trace_id: str = "",
) -> dict:
    """Appelle le LLM configuré et normalise la réponse.

    Si `trace_id` est fourni, le prompt (messages) et la réponse brute du modèle génératif
    sont journalisés dans l'observabilité (section 5.4 du cahier des charges), afin de
    pouvoir les inspecter depuis la page Observabilité, indépendamment des sorties de
    plus haut niveau (classification, diagnostic...) déjà tracées par le pipeline.
    """
    model = model or LLM_CHAT_MODEL
    start = time.perf_counter()

    if LLM_PROVIDER == "ollama":
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if tools:
            payload["tools"] = tools
        if json_mode:
            payload["format"] = "json"
        try:
            resp = requests.post(f"{LLM_BASE_URL}/api/chat", json=payload, headers=_headers(), timeout=LLM_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as exc:
            if trace_id:
                log_event(trace_id, "llm_appel", {"messages": messages, "modele": model}, erreur=str(exc))
            raise LLMError(f"Erreur d'appel au LLM (Ollama, {LLM_BASE_URL}): {exc}") from exc
        data = resp.json()
        message = data.get("message", {})
    elif LLM_PROVIDER == "gemini":
        systeme, contents = _messages_vers_gemini(messages)
        payload = {
            "contents": contents,
            "generationConfig": {"temperature": temperature, "thinkingConfig": {"thinkingLevel": "MINIMAL"}},
        }
        if systeme:
            payload["systemInstruction"] = systeme
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        if tools:
            payload["tools"] = _tools_vers_gemini(tools)
        url = f"{LLM_BASE_URL}/models/{model}:generateContent"
        try:
            resp = requests.post(url, json=payload, headers=_headers(), timeout=LLM_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as exc:
            if trace_id:
                log_event(trace_id, "llm_appel", {"messages": messages, "modele": model}, erreur=str(exc))
            raise LLMError(f"Erreur d'appel au LLM (Gemini, {LLM_BASE_URL}): {exc}") from exc
        data = resp.json()
        message = _reponse_gemini_vers_message(data)
    else:
        payload = {"model": model, "messages": messages, "temperature": temperature}
        if tools:
            payload["tools"] = tools
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            resp = requests.post(
                f"{LLM_BASE_URL}/chat/completions", json=payload, headers=_headers(), timeout=LLM_TIMEOUT
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            if trace_id:
                log_event(trace_id, "llm_appel", {"messages": messages, "modele": model}, erreur=str(exc))
            raise LLMError(f"Erreur d'appel au LLM ({LLM_BASE_URL}): {exc}") from exc
        data = resp.json()
        choix = (data.get("choices") or [{}])[0]
        message = choix.get("message", {})

    latence_ms = (time.perf_counter() - start) * 1000
    if trace_id:
        log_event(
            trace_id, "llm_appel",
            {"messages": messages, "modele": model, "reponse": message},
            latence_ms=round(latence_ms, 1),
        )
    return {"message": message, "_latence_ms": latence_ms}


def chat_json(
    messages: list[dict], model: str = "", temperature: float = 0.1, trace_id: str = ""
) -> tuple[dict | None, float]:
    """Appelle le chat en mode JSON forcé et parse la réponse. Retourne (json_ou_None, latence_ms)."""
    result = chat(messages, model=model, json_mode=True, temperature=temperature, trace_id=trace_id)
    content = result.get("message", {}).get("content", "")
    latence = result.get("_latence_ms", 0.0)
    try:
        return json.loads(content), latence
    except (json.JSONDecodeError, TypeError):
        return None, latence


def embed(texte: str, model: str = "") -> list[float]:
    model = model or LLM_EMBED_MODEL

    if LLM_PROVIDER == "ollama":
        payload = {"model": model, "input": texte}
        try:
            resp = requests.post(f"{LLM_BASE_URL}/api/embed", json=payload, headers=_headers(), timeout=LLM_TIMEOUT)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LLMError(f"Erreur d'embedding (Ollama, {LLM_BASE_URL}): {exc}") from exc
        data = resp.json()
        embeddings = data.get("embeddings")
        if embeddings:
            return embeddings[0]
        raise LLMError(f"Réponse d'embedding inattendue: {data}")

    if LLM_PROVIDER == "gemini":
        payload = {"content": {"parts": [{"text": texte}]}}
        try:
            resp = requests.post(
                f"{LLM_BASE_URL}/models/{model}:embedContent", json=payload, headers=_headers(), timeout=LLM_TIMEOUT
            )
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise LLMError(f"Erreur d'embedding (Gemini, {LLM_BASE_URL}): {exc}") from exc
        data = resp.json()
        valeurs = (data.get("embedding") or {}).get("values")
        if valeurs:
            return valeurs
        raise LLMError(f"Réponse d'embedding inattendue: {data}")

    payload = {"model": model, "input": texte}
    try:
        resp = requests.post(f"{LLM_BASE_URL}/embeddings", json=payload, headers=_headers(), timeout=LLM_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise LLMError(f"Erreur d'embedding ({LLM_BASE_URL}): {exc}") from exc
    data = resp.json()
    items = data.get("data")
    if items:
        return items[0]["embedding"]
    raise LLMError(f"Réponse d'embedding inattendue: {data}")
