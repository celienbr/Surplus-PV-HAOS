# Alpha.52 — historique et diagnostic de répartition

Base distribution Alpha.51 : `9a98c722ebc2a78a2e9c7a2132e10729c94b42d0`.
Courbes historiques 6/24/48 h, empilage/superposition, navigation, zoom,
curseur horodaté et historisation additive de la température réelle.
Le diagnostic de la répartition explicite la durée commune et les causes
d’indisponibilité ; le bilan strict et les règles de calcul sont inchangés.

- 79 tests Python réussis localement puis en ARM64 émulé.
- 3 tests JavaScript et essais Chromium mobile et bureau sur données simulées.
- Schémas officiels du Supervisor App/Repository vérifiés ; le service a démarré sur
  l’image ARM64 officielle émulée, sans dispositifs ni accès à Home Assistant.
- Interface HTTP, lecture de la base Alpha.51 après démarrage et retour en lecture
  avec Alpha.51 vérifiés sur une base de test.
- Aucun essai d’installation par un Supervisor HAOS complet, sur Pi propriétaire
  ou sur matériel ; livraison expérimentale. Régulation et protections inchangées.
- Sauvegarder l’application et ses données avant essai. Retour : Alpha.51 et la sauvegarde.

Le manifeste de la version contient le détail des empreintes et de l’archive.
