---
id: KB-NET-01
categorie: reseau_connectivite
titre: Perte de connexion réseau sur un poste individuel
---

# Procédure : Perte de connexion (poste isolé)

1. Demander si d'autres postes du même service sont également affectés.
   Si oui, consulter `rechercher_incidents_actifs` avant de continuer (possible incident global).
2. Vérifier le câble Ethernet ou la connexion Wi-Fi du poste.
3. Redémarrer l'adaptateur réseau : Paramètres réseau > Désactiver/Réactiver.
4. Vérifier l'adresse IP obtenue (DHCP) : `ipconfig /all` ou `ip a`.
5. Si le problème persiste après ces étapes, escalader vers l'équipe Infrastructure (`SVC-INFRA`).

Source liée : KB-NET-02 (lenteur / incident réseau généralisé).
