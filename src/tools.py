"""Outils (consultation + action) utilisables par l'agent (section 3.4).

Chaque outil est une fonction pure qui lit/écrit dans des données JSON simulées.
L'exécution réelle des outils est encadrée par src.agent (validation, logging, garde-fous).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from src.config import DATA_DIR

_USERS = json.loads((DATA_DIR / "utilisateurs.json").read_text(encoding="utf-8"))
_EQUIPEMENTS = json.loads((DATA_DIR / "equipements.json").read_text(encoding="utf-8"))
_SERVICES = json.loads((DATA_DIR / "services.json").read_text(encoding="utf-8"))
_INCIDENTS = json.loads((DATA_DIR / "incidents_actifs.json").read_text(encoding="utf-8"))

_TICKETS_RUNTIME_PATH = DATA_DIR / "tickets_runtime.json"
if _TICKETS_RUNTIME_PATH.exists():
    _TICKETS: dict[str, dict] = json.loads(_TICKETS_RUNTIME_PATH.read_text(encoding="utf-8"))
else:
    _TICKETS = {}


def _persister_tickets():
    _TICKETS_RUNTIME_PATH.write_text(json.dumps(_TICKETS, ensure_ascii=False, indent=2), encoding="utf-8")


class OutilError(Exception):
    pass


# ---------------------------------------------------------------------------
# Outils de consultation
# ---------------------------------------------------------------------------

def rechercher_utilisateur(identifiant: str) -> dict:
    identifiant_norm = identifiant.strip().lower()
    for u in _USERS:
        if (
            u["id"].lower() == identifiant_norm
            or identifiant_norm in u["nom"].lower()
            or u["email"].lower() == identifiant_norm
        ):
            return u
    raise OutilError(f"Utilisateur introuvable pour '{identifiant}'")


def consulter_equipement(equipement_id: str) -> dict:
    for e in _EQUIPEMENTS:
        if e["id"].lower() == equipement_id.strip().lower():
            return e
    raise OutilError(f"Équipement introuvable pour '{equipement_id}'")


def verifier_etat_service(service_id: str) -> dict:
    for s in _SERVICES:
        if s["id"].lower() == service_id.strip().lower():
            return s
    raise OutilError(f"Service introuvable pour '{service_id}'")


def rechercher_incidents_actifs(categorie: str | None = None, mot_cle: str | None = None) -> list[dict]:
    resultats = _INCIDENTS
    if categorie:
        resultats = [i for i in resultats if i["categorie"] == categorie]
    if mot_cle:
        mot_cle_low = mot_cle.lower()
        resultats = [
            i for i in resultats
            if mot_cle_low in i["titre"].lower() or mot_cle_low in i["description"].lower()
        ]
    return resultats


# ---------------------------------------------------------------------------
# Outils d'action
# ---------------------------------------------------------------------------

def creer_ticket(titre: str, description: str, categorie: str, priorite: str, utilisateur_id: str | None = None) -> dict:
    ticket_id = f"TCK-{uuid.uuid4().hex[:8].upper()}"
    ticket = {
        "id": ticket_id,
        "titre": titre,
        "description": description,
        "categorie": categorie,
        "priorite": priorite,
        "utilisateur_id": utilisateur_id,
        "statut": "ouvert",
        "equipe": None,
        "cree_le": datetime.now(timezone.utc).isoformat(),
    }
    _TICKETS[ticket_id] = ticket
    _persister_tickets()
    return ticket


def mettre_a_jour_ticket(ticket_id: str, champs: dict) -> dict:
    if ticket_id not in _TICKETS:
        raise OutilError(f"Ticket '{ticket_id}' introuvable")
    _TICKETS[ticket_id].update(champs)
    _persister_tickets()
    return _TICKETS[ticket_id]


def affecter_ticket(ticket_id: str, equipe_id: str) -> dict:
    if ticket_id not in _TICKETS:
        raise OutilError(f"Ticket '{ticket_id}' introuvable")
    _TICKETS[ticket_id]["equipe"] = equipe_id
    _TICKETS[ticket_id]["statut"] = "affecte"
    _persister_tickets()
    return _TICKETS[ticket_id]


def escalader_vers_technicien(ticket_id: str, motif: str, priorite: str) -> dict:
    if ticket_id not in _TICKETS:
        raise OutilError(f"Ticket '{ticket_id}' introuvable")
    _TICKETS[ticket_id]["statut"] = "escalade"
    _TICKETS[ticket_id]["motif_escalade"] = motif
    _TICKETS[ticket_id]["priorite"] = priorite
    _persister_tickets()
    return _TICKETS[ticket_id]


def lister_tickets() -> list[dict]:
    """Retourne tous les tickets créés en session (les plus récents en premier)."""
    return sorted(_TICKETS.values(), key=lambda t: t.get("cree_le", ""), reverse=True)


def obtenir_ticket(ticket_id: str) -> dict | None:
    return _TICKETS.get(ticket_id)


def valider_action_humaine(ticket_id: str, approuve: bool, commentaire: str = "") -> dict:
    """Enregistre la décision d'un technicien humain sur une action en attente de validation."""
    if ticket_id not in _TICKETS:
        raise OutilError(f"Ticket '{ticket_id}' introuvable")
    _TICKETS[ticket_id]["validation_humaine_requise"] = False
    _TICKETS[ticket_id]["validation_statut"] = "approuve" if approuve else "refuse"
    _TICKETS[ticket_id]["validation_commentaire"] = commentaire
    _TICKETS[ticket_id]["statut"] = "resolu" if approuve else "refuse"
    _persister_tickets()
    return _TICKETS[ticket_id]


OUTILS_DISPONIBLES = {
    "rechercher_utilisateur": rechercher_utilisateur,
    "consulter_equipement": consulter_equipement,
    "verifier_etat_service": verifier_etat_service,
    "rechercher_incidents_actifs": rechercher_incidents_actifs,
    "creer_ticket": creer_ticket,
    "mettre_a_jour_ticket": mettre_a_jour_ticket,
    "affecter_ticket": affecter_ticket,
    "escalader_vers_technicien": escalader_vers_technicien,
}

OUTILS_SENSIBLES = {"mettre_a_jour_ticket", "escalader_vers_technicien"}
