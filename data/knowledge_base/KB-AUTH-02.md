---
id: KB-AUTH-02
categorie: comptes_authentification
titre: Compte verrouillé après échecs de connexion
---

# Procédure : Compte verrouillé

1. Un compte se verrouille automatiquement après 5 tentatives de connexion échouées.
2. Vérifier avec l'utilisateur si une tentative d'accès non autorisée a pu avoir lieu
   (indice possible de cybersécurité — si suspicion, escalader vers `SVC-SEC`).
3. Vérifier le statut via `rechercher_utilisateur`.
4. Le déverrouillage nécessite une validation humaine avant toute action.
5. Une fois validé, informer l'utilisateur et recommander un changement de mot de passe.

**Garde-fou** : ne jamais déverrouiller automatiquement sans confirmation humaine.
