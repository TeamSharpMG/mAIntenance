---
id: KB-NET-03
categorie: reseau_connectivite
titre: VPN inaccessible ou déconnexions fréquentes
---

# Procédure : VPN inaccessible ou déconnexions fréquentes

1. Vérifier `rechercher_incidents_actifs` pour un incident réseau ou VPN en cours.
2. Demander à l'utilisateur de vérifier sa connexion internet locale (wifi/4G) avant
   d'incriminer le VPN de l'entreprise.
3. Faire redémarrer le client VPN puis, si besoin, redémarrer le poste.
4. Vérifier que le certificat client VPN de l'utilisateur n'a pas expiré via
   `rechercher_equipement`.
5. Si les déconnexions sont répétées (plusieurs fois par jour), transmettre au service
   `SVC-RESEAU` avec priorité **haute**.
6. Si l'utilisateur est en télétravail et bloqué sans accès VPN, considérer une priorité
   **haute** car cela empêche le travail à distance.
