# Surplus PV — mise à jour installable 1.0.0-alpha.41

## Ce que cette version permet de voir

Les captures terrain Alpha.40 (29.11.2026 à 14:27) montrent que l'écart
Solarman/gPlugK est désormais de 9,8 s sous la limite historique de 30 s,
mais que le bilan reste rejeté : 31 `BALANCE_INCONSISTENT` sur 38 refus,
avec 0 min couverte et 0 intervalle accepté.

En **Affichage : Diagnostic**, le sous-panneau « Puissances du dernier bilan
incohérent (W) » montre les nombres exacts du même essai : PV, Pi, Po,
réseau Pi−Po, boiler (mesure ou estimation DAC), autres usages et injection.
Le motif précise si les autres usages deviennent négatifs ou si l'injection
dépasse la production PV. L'horodatage de ce dernier rejet reste indiqué
même après un nouveau contrôle refusé pour une autre raison.

Le bouton « Copier le diagnostic (sans jeton) » inclut ces valeurs ; vous
pouvez nous transmettre le JSON copié ou une capture du sous-panneau.
N'envoyez pas le contenu complet de `/api/status` (jetons possibles).

**Cette livraison ne répare pas encore la répartition :** elle identifie la
cause chiffrée avant une décision de correction. Les conditions de rejet,
équations de puissance, seuils de synchronisation, rampes AUTO, correction
fine, confort et commandes DAC/GPIO sont rigoureusement conservés.

## Installation / retour arrière

1. Faire une sauvegarde complète de l'application et de ses données `/data`
   dans Home Assistant ; conserver une copie indépendante du Raspberry Pi.
2. Dans le dépôt d'applications Surplus PV déjà installé, rechercher les
   mises à jour et choisir **Mettre à jour** (sans désinstallation).
3. Vérifier **1.0.0-alpha.41**, le panneau Diagnostic et les préférences
   antérieures, notamment les rampes enregistrées.
4. Attendre de nouveaux rapports puis copier le diagnostic en watts.
   Communiquer la cause et les sept nombres, même si la couverture reste 0 min.
5. En cas de régression, restaurer Alpha.40 avec la sauvegarde complète `/data`.
   Le retour arrière sur HAOS physique n'a pas été exécuté par l'agent.

## Traçabilité et réserves

- Source privée : PR #93, commit `53bf8d801df7560e82dfe85815f62b3bd3fdee21`.
- Distribution : base Alpha.40 commit
  `4d80374f29b53ba80eaf9f7b8b432c9c9aee4a13`.
- Tests sur doubles : 38 Python bilan, 30 AUTO, rendu JavaScript, compilation
  et contrôle de diff réussis. Aucun test sur sorties physiques ni HAOS réel.
- Statut : **développé / simulé**, Issue #85 toujours ouverte.
- La puissance boiler est une **estimation** sans compteur dédié. Les
  vérifications déclarées par le propriétaire sont documentées ; les réserves
  B01–B10 et la conformité électrique indépendante restent ouvertes.
