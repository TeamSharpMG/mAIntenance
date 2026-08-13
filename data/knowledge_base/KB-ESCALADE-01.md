---
id: KB-ESCALADE-01
categorie: autre
titre: Règles générales d'escalade et de priorisation
---

# Règles générales d'escalade

## Niveaux de priorité
- **critique** : incident de sécurité, arrêt total d'un service essentiel, plusieurs
  services/utilisateurs bloqués.
- **haute** : activité importante bloquée pour un utilisateur ou une équipe, SLA à risque.
- **moyenne** : gêne significative mais contournement possible.
- **basse** : confort, pas d'impact direct sur l'activité.

## Règles d'escalade
1. Un ticket est escaladé vers un technicien humain si : l'incident est classé critique,
   la confiance de classification est faible (< 0.6), ou l'action demandée est sensible
   (réinitialisation de compte, modification de droits, incident de cybersécurité).
2. Avant d'escalader, vérifier si un incident actif correspondant existe déjà
   (`rechercher_incidents_actifs`) pour éviter les doublons.
3. Toujours citer la ou les sources ayant fondé la décision.
