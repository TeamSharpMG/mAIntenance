"""Observabilité : traces structurées de chaque étape du pipeline (section 5.4)."""
from __future__ import annotations

import json
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

from src.config import LOGS_DIR

TRACES_PATH = LOGS_DIR / "traces.jsonl"


def nouvelle_trace_id() -> str:
    return uuid.uuid4().hex[:12]


def log_event(trace_id: str, etape: str, donnees: dict, latence_ms: float | None = None, erreur: str | None = None) -> None:
    entree = {
        "trace_id": trace_id,
        "horodatage": datetime.now(timezone.utc).isoformat(),
        "etape": etape,
        "donnees": donnees,
        "latence_ms": latence_ms,
        "erreur": erreur,
    }
    with open(TRACES_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entree, ensure_ascii=False, default=str) + "\n")


@contextmanager
def mesurer(trace_id: str, etape: str, donnees_entree: dict | None = None):
    """Context manager qui mesure la latence d'une étape et journalise entrée/sortie/erreur."""
    start = time.perf_counter()
    resultat = {"sortie": None}
    try:
        yield resultat
        latence = (time.perf_counter() - start) * 1000
        log_event(trace_id, etape, {"entree": donnees_entree, "sortie": resultat["sortie"]}, latence_ms=round(latence, 1))
    except Exception as exc:  # noqa: BLE001 - on journalise puis on relance
        latence = (time.perf_counter() - start) * 1000
        log_event(trace_id, etape, {"entree": donnees_entree}, latence_ms=round(latence, 1), erreur=str(exc))
        raise


def lire_traces(limite: int = 500) -> list[dict]:
    if not TRACES_PATH.exists():
        return []
    lignes = TRACES_PATH.read_text(encoding="utf-8").splitlines()
    entrees = [json.loads(l) for l in lignes[-limite:] if l.strip()]
    return entrees
