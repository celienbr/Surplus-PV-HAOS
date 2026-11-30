# SPV — Alpha.48 : calibrage gPlugK et affichages Normal/Diagnostic

- Date : 30.11.2026, Europe/Zurich.
- Retour propriétaire : Alpha.47 contient un défaut visuel en mode Normal ;
  l'accès au calibrage semble absent en mode Diagnostic. Le propriétaire
  garantit lui-même une période sans production solaire, à heure libre.
- GitHub : `celienbr/Surplus-PV`, issues #97 / #99, PR source #98 (brouillon),
  branche `feat/97-night-calibration-alpha45-20261130`.
- Source de départ : commit Alpha.47 `16538b058a2293836b3e3cb5ce9e9947d73c28bd`, arbre
  `7c7da8f93c2810494abaa22d4c8f80064e4ae854`.
- Distribution de départ : Alpha.47 fusionnée `ff5004ae4d730d145b17b8263b1b13cbd8d2e35b`.
- Références relues : SPV-D00, D01, D30, D50 ; manifeste Alpha.47.

## Correction ciblée

La calibration ne consulte plus le capteur SolarMan. L'unique mesure de
puissance pour les paliers provient de l'import **Pi gPlugK**, avant,
pendant et après chaque commande. Injection Po nulle et Pi frais restent
obligatoires ; dispersion des échantillons et dérive entre deux bases OFF
restent contrôlées. La production PV nulle **n'est plus certifiée par le
logiciel** : elle est attestée explicitement par le propriétaire dans le
panneau, de même que les autres consommations stables.

Le panneau est déplacé au début de Commande Boiler en mode Diagnostic.
La page parente synchronise désormais aussi l'iframe au chargement et aux
basculements Normal/Diagnostic, en conservant les règles existantes de
masquage des diagnostics en mode Normal. Une capture avant/après du défaut
précis n'a pas encore été fournie : l'origine visuelle demeure à confirmer
sur l'appareil réel.

Le code de régulation, les rampes AUTO, le confort, les calculs des barres,
les seuils de mesure de répartition et la courbe appliquée restent intacts.
Les contrôles matériels/thermiques, watchdog externe, ARRÊT, navigateur,
timeouts et absence de reprise automatique sont préservés.

## Vérifications exécutées sans matériel

- 79 tests Python, dont indépendance SolarMan, perte Pi en cours de palier,
  watchdog, températures et maintien de l'ARRÊT.
- Tests JavaScript : bilans de diagnostic et affichage indicatif ; test
  statique du panneau calibrage unique et de la synchronisation d'iframe.
- `node --check` des scripts modifiés, `python3 -m compileall` et
  `git diff --check`.
- Tentative de test Chromium mobile : binaire Chromium local absent ; ce test
  visuel n'a **pas** été exécuté. Test mobile/HAOS réel requis.

**État : développé / simulé.** Pas de commande sur GPIO/I²C réel dans cette
mission, ni de validation électrique B01–B10 ou de puissance électrique
réellement dissipée. Aucune courbe n'est appliquée par le diagnostic.

## Retour arrière et validation à recueillir

Avant mise à jour, sauvegarder l'add-on et `/data`. Après installation,
vérifier version, modes Normal et Diagnostic, présence du panneau, cohérence
des fonctions de confort, sans lancer le calibrage pour la recette visuelle.
En cas de régression, demander ARRÊT, vérifier la coupure physique et
restaurer Alpha.47 avec sa sauvegarde `/data`.

Pour lever le statut « à tester » : capture datée du bug Normal avant/après,
capture panneau Diagnostic, logs éventuels, relevés Pi/Po, rapport JSON de
calibrage, preuves séparées de coupure physique, décision de réception et
anomalies éventuelles.
