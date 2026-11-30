# SPV — Alpha.50 : courbe manuelle et retrait du calibrage automatique

- Date : 30.11.2026 (Europe/Zurich).
- Demande et mesure propriétaire : photographie manuscrite des relevés
  gPlugK (consommation maison 280 W au repos, une mesure à 286 W).
- Source de départ : public `celienbr/Surplus-PV-HAOS`, `main`
  `26e6dfc7eb3eab1a403b2cc3762e067bb2a0f5a2` (Alpha.49).
- Source privée à vérifier : `celienbr/Surplus-PV`, PR #98 brouillon,
  branche `feat/97-night-calibration-alpha45-20261130`, HEAD Alpha.49
  `522c0c38ba1fec9ba1b20ababeedcd69faaeaa3c`, arbre
  `b57bf8102e8e8329b821a952b2b31935c0a9d6b5`.
- Références : SPV-D00/D01/D50, manifeste Alpha.49, issues #97/#99/#100
  et issue dédiée #101.

## Mesures et interprétation

| Manuel | Réseau (W) | Maison estimée (W) | Boiler calculé (W) | DAC commandé (mA) |
| --- | ---: | ---: | ---: | ---: |
| 0 % | 280 | 280 | 0 | 0 (ARRÊT) |
| 10 % | 418 | 280 | 138 | 5,6 |
| 25 % | 1 150 | 280 | 870 | 8 |
| 50 % | 3 950 | 280 | 3 670 | 12 |
| 75 % | 6 060 | 280 | 5 780 | 16 |
| 100 % | 6 400 | 280 | 6 120 | 20 |

Courbe de configuration **proposée, non injectée dans les réglages** :

`[[0,4],[138,5.6],[870,8],[3670,12],[5780,16],[6120,20]]`

Une consommation de fond stable est une hypothèse de mesure, et le point
0 W ↔ 4 mA est extrapolé ; 0 % demande physiquement 0 mA dans le programme.
Les watts ne sont pas une mesure directe de la résistance du boiler.

## Changement logiciel borné

- `PowerCurve` accepte la donnée mesurée jusqu'à 6 500 W, sans augmenter
  les limites `max_power_w=6000` du contrôleur, des options Supervisor,
  du planificateur ni la commande physique maximale autorisée.
- La demande de 6 000 W est interpolée : 18,588235 mA selon ces points.
- Suppression du module automatique : code Python des paliers, accès HTTP
  GET/POST, script JS, panneau Diagnostic, contrôle périodique et état
  `calibration_running`. Le runtime ne peut pas lancer ces paliers.
- Historique du rapport dans `/data` conservé, sans suppression.
  `CalibrationStore` de suivi de relevés DAC demeure pour les mesures
  manuelles et le diagnostic non actionnant.
- Aucun changement prévu au watchdog, aux protections thermiques, aux
  rampes AUTO, à la régulation fine, au bilan PV ou au confort.

## Validation et retour arrière

Les tests de simulation Python, JavaScript, la syntaxe et les empreintes du
paquet doivent être consignés à l'assemblage. L'état matériel réel, la
réception HAOS aarch64 et les réserves B01–B10 restent **non validés**.
Avant installation : sauvegarde des options et de `/data` ; retour possible
sur l'archive Alpha.49 et restauration contrôlée de ces données.

Statut attendu pour la livraison logicielle : **développé / simulé**.
