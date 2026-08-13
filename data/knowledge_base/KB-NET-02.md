---
id: KB-NET-02
categorie: reseau_connectivite
titre: Lenteur réseau généralisée ou coupure sur un bâtiment/service
---

# Procédure : Lenteur ou coupure réseau généralisée

1. Vérifier immédiatement `rechercher_incidents_actifs` : un incident global est peut-être
   déjà déclaré (ex. panne de fibre, surcharge serveur).
2. Si un incident actif correspond, rattacher le ticket à cet incident plutôt que d'ouvrir
   une nouvelle investigation, et informer l'utilisateur du délai estimé (ETA).
3. Si aucun incident actif ne correspond, vérifier `verifier_etat_service` pour le service
   concerné (`SVC-INFRA`).
4. Une coupure affectant plusieurs utilisateurs ou un service entier est classée priorité
   **haute** ou **critique** selon l'impact métier, et doit être escaladée vers `SVC-INFRA`.

**Garde-fou** : ne jamais promettre un délai de résolution non confirmé par l'équipe technique.
