# SPV — Alpha.47 : calibrage à horaire libre

- Date : 30 novembre 2026, Europe/Zurich.
- Demande : lever la restriction 22 h–05 h du calibrage actif GP8600.
- GitHub source : `celienbr/Surplus-PV`, issue #97, PR #98 (brouillon), branche `feat/97-night-calibration-alpha45-20261130`.
- Point de départ source : commit `194b59ecc36a76ea03ae9a7276ee6c704f6abe28` / arbre `4c4270099741d54f28044505fa37d853d2b7998f`.
- Point de départ distribution : commit `f12fd1228ab1cb131727ac8666891387887f0858` / arbre `c4451e2f03dd74e43cc248769e5a8116b9de70bf`.
- Références : SPV-D00, SPV-D01, SPV-D50, SPV-D30 ; manifeste Alpha.46.

## Portée exacte

La règle horaire Zurich a été retirée de `NightCalibration.begin`, de
`NightCalibration.deadline_failure` et du verrou d'entrée de
`Diagnostic._night_calibration_observation`. Le texte du panneau et sa
confirmation indiquent maintenant l'horaire libre. L'API et les fichiers
historiques conservent le nom `night_calibration` pour compatibilité.

La séance est **toujours déclenchée manuellement**, reste non réactivable
automatiquement après redémarrage et produit seulement une proposition
de courbe non appliquée. Les préconditions demeurent : mesure PV SolarMan
récente et ≤20 W, Pi frais et Po nul, faible variation de consommation
de maison, mode ARRÊT, protections et watchdog matériels requis, température
boiler, confirmation import réseau et écran visible. Les temporisations de
20 s (surveillance), 120 s (ON), 150 s (mesure OFF), 35 min (séance) sont
intactes ; perte de conditions pendant une séance : arrêt demandé.

La régulation AUTO, les rampes, le confort, les historiques, l'affichage
indicatif et les seuils des bilans énergétiques ne changent pas.

## Essais logiciels

- `python3 -m unittest discover -s tests -p 'test_*.py' -v` : **78 succès** ;
  démarrage de 00 h à 23 h testé, franchissement de 05 h testé, refus PV actif,
  reprise interdite et délais inchangés.
- `node tests/test_balance_diagnostics_view.js` : succès.
- `node tests/test_energy_display_view.js` : succès.
- `node --check haos_diagnostic/web/night-calibration.js` : succès.
- `python3 -m compileall -q haos_diagnostic/app` : succès.
- `git diff --check` : succès.

**État : développé / simulé.** Pas de simulation présentée comme essai banc
électrique ; aucun GPIO/I²C réel ni SSR/contacteur commandé par la mission.
Installation HAOS aarch64, arrêt physique effectif et conformité B01–B10
restent à vérifier indépendamment. La validation pour intégration et la
réception ne sont pas acquises.

## Déploiement et retour arrière

Avant toute mise à jour HAOS : sauvegarde de l'add-on et de `/data`, confirmation
des protections indépendantes et arrêt matériel accessible. Après installation,
vérifier la version, le mode ARRÊT et les fonctions confort avant d'initier
une séance surveillée. En cas d'anomalie, demander ARRÊT, contrôler l'arrêt
physique, récupérer le rapport puis restaurer Alpha.46 et sa sauvegarde `/data`.

Compléter après essais terrain : version réellement installée, horodatage,
conditions PV/Pi/Po, rapport JSON, mesure indépendante, anomalies, validation
et décision de réversibilité. Les réserves B01–B10 restent ouvertes.
