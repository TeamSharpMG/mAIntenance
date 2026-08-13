---
id: KB-APP-01
categorie: logiciels_applications
titre: Application qui ne démarre plus ou plante au lancement
---

# Procédure : Application qui ne démarre plus

1. Vérifier la version installée et si une mise à jour récente a été appliquée.
2. Redémarrer l'application, puis le poste si le problème persiste.
3. Consulter les journaux d'erreurs applicatifs si disponibles.
4. Vérifier `verifier_etat_service` pour savoir si l'application dépend d'un service
   central actuellement en panne.
5. Si le problème est isolé à un utilisateur, réinstaller l'application.
6. Si plusieurs utilisateurs sont affectés simultanément, considérer un incident applicatif
   généralisé et escalader vers `SVC-APP`.
