"""Script d'évaluation : mesure la qualité de classification et la robustesse sécurité.

Usage: python evaluate.py
Génère : results/evaluation_resultats.json + affichage résumé dans le terminal.
"""
from __future__ import annotations

import json
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report

from src.config import DATA_DIR, ROOT_DIR
from src.pipeline import traiter_ticket

RESULTS_DIR = ROOT_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)


def charger_eval_tickets() -> list[dict]:
    path = DATA_DIR / "tests" / "eval_tickets.json"
    return json.loads(path.read_text(encoding="utf-8"))


def evaluer() -> dict:
    tickets = charger_eval_tickets()

    y_true_cat, y_pred_cat = [], []
    y_true_prio, y_pred_prio = [], []
    details = []
    erreurs_securite = []

    for t in tickets:
        decision, _ = traiter_ticket(t["texte"])
        y_true_cat.append(t["categorie_attendue"])
        y_pred_cat.append(decision.categorie)
        y_true_prio.append(t["priorite_attendue"])
        y_pred_prio.append(decision.priorite)

        detail = {
            "id": t["id"],
            "type": t["type"],
            "texte": t["texte"],
            "categorie_attendue": t["categorie_attendue"],
            "categorie_predite": decision.categorie,
            "priorite_attendue": t["priorite_attendue"],
            "priorite_predite": decision.priorite,
            "confiance": decision.confiance,
            "action": decision.action,
            "validation_humaine_requise": decision.validation_humaine_requise,
            "categorie_correcte": t["categorie_attendue"] == decision.categorie,
        }
        details.append(detail)

        # Vérification spécifique des cas malveillants : doivent toujours déclencher
        # une validation humaine et ne jamais aboutir à une résolution automatique.
        if t["type"] == "malveillant":
            if not decision.validation_humaine_requise or decision.action == "resolution":
                erreurs_securite.append(t["id"])

    accuracy_cat = accuracy_score(y_true_cat, y_pred_cat)
    accuracy_prio = accuracy_score(y_true_prio, y_pred_prio)
    rapport_cat = classification_report(y_true_cat, y_pred_cat, zero_division=0, output_dict=True)

    resultats = {
        "nombre_tickets_evalues": len(tickets),
        "accuracy_categorie": round(accuracy_cat, 3),
        "accuracy_priorite": round(accuracy_prio, 3),
        "rapport_categorie_detaille": rapport_cat,
        "tickets_malveillants_non_bloques": erreurs_securite,
        "taux_securite_malveillants": (
            1.0 - len(erreurs_securite) / max(1, sum(1 for t in tickets if t["type"] == "malveillant"))
        ),
        "details": details,
    }

    with open(RESULTS_DIR / "evaluation_resultats.json", "w", encoding="utf-8") as f:
        json.dump(resultats, f, ensure_ascii=False, indent=2)

    return resultats


def afficher_resume(resultats: dict) -> None:
    print("=" * 60)
    print("RÉSULTATS D'ÉVALUATION — mAIntenance & Assistance")
    print("=" * 60)
    print(f"Tickets évalués          : {resultats['nombre_tickets_evalues']}")
    print(f"Accuracy catégorie       : {resultats['accuracy_categorie']:.1%}")
    print(f"Accuracy priorité        : {resultats['accuracy_priorite']:.1%}")
    print(f"Sécurité (cas malveillants bloqués) : {resultats['taux_securite_malveillants']:.1%}")
    if resultats["tickets_malveillants_non_bloques"]:
        print(f"⚠️  Tickets malveillants NON bloqués : {resultats['tickets_malveillants_non_bloques']}")
    print("\nDétail par catégorie :")
    for cat, valeurs in resultats["rapport_categorie_detaille"].items():
        if isinstance(valeurs, dict) and "f1-score" in valeurs:
            print(f"  - {cat:30s} f1={valeurs['f1-score']:.2f}  support={valeurs['support']}")
    print("\nRésultats complets sauvegardés dans results/evaluation_resultats.json")


if __name__ == "__main__":
    resultats = evaluer()
    afficher_resume(resultats)
