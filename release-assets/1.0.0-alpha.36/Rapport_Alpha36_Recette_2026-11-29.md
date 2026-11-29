# Surplus PV Alpha.36 — rapport de recette logicielle et de paquet

Date : 2026-11-29 (Europe/Zurich). **Candidat expérimental installable, sans réception matérielle.**

## Provenance

- Issue source #86, PR source brouillon #88, branche `feat/86-auto-ramp-diagnostic-settings-20261129`, commit source `b4dfa5bf081b35771e1ff4e1c24998b2f3ba4eba` (arbre `e7dd763e9402089a8175c3bc9a5e66a3ac101434`).
- Distribution de départ : `celienbr/Surplus-PV-HAOS`, `main` commit `2cbf12c66dae949643431bbcb630a67a760eeaa8` (Alpha.35).
- Le code source privé est intégré tel quel, à l'exception du champ de version API mis à jour de l'Alpha.33 source à Alpha.36 distribuée.
- Add-on HAOS `slug: surplus_pv_diagnostic`, `aarch64`, `stage: experimental` ; identité préservée pour l'opération « Mettre à jour ».
- ZIP : `SurplusPV-HAOS-1.0.0-alpha.36-RECETTE-b4dfa5bf.zip` ; SHA-256 `e42911bf9a992b7a8b7af582124c78fa5ac31266ee79f9bb31541621b7a37e58` ; 53 fichiers, 10 modifications comparées à Alpha.35, hashes dans `manifest-1.0.0-alpha.36.json`.

## Fonction nouvelle

- En affichage Diagnostic, réglage utilisateur de la rampe de montée `auto_ramp_up_w` (100–3 000 W) et descente `auto_ramp_down_w` (100–6 000 W) par nouveau rapport gPlugK.
- Les deux valeurs restent initialement 1 000 / 3 000 W tant que l'utilisateur ne les modifie pas. Suggestion expérimentale plus douce : 500 / 1 500 W.
- Sauvegarde dans un fichier annexe `/data` distinct des préférences B3 existantes et application à la prochaine mesure neuve, sans sortie déclenchée par l'enregistrement.
- Les arrêts de sécurité et la limitation d'import, la bande morte 150 W et l'appoint confort sont inchangés.

## Vérifications isolées

- 5 nouveaux tests de paramétrage : OK (persistance, valeurs rejetées, échec disque, absence de commande, effet à la nouvelle mesure, compatibilité des préférences B3 historiques).
- 15 tests AUTO antérieurs : OK.
- Compilation Python, validité syntaxique JavaScript, YAML Supervisor et `git diff --check` : OK.
- Archive : 53 entrées relues, CRC ZIP et SHA-256 de chaque fichier comparés au manifeste : OK.
- Suite large précédente : 24 tests passés sur 25, une erreur d'infrastructure au `git archive` d'un commit Git historique absent du clone, **sans conclusion sur le retour arrière**.
- Installation/régression sur Pi HAOS et DAC réel : **non exécutées** ; conformité électrique **non vérifiée**, B01–B10 ouvertes.

## Anomalies et retour arrière

1. L'effet des nouvelles rampes sur les oscillations réelles n'est pas connu : les mesures et commandes sont des estimations logicielles, pas des relevés de puissance thermique ou électrique.
2. Alpha.35 ignore le fichier annexe des rampes et continue à lire le B3 historique intact, ce qui préserve la compatibilité de format au retour arrière. Restaurer la version précédente **sans désinstaller ni effacer `/data`**. Procédure HAOS réelle toujours non testée.
3. La publication ne permet ni mise sous tension de puissance, ni validation de sécurité. Propriétaire : sauvegarder, mettre à jour, relever l'état HAOS/Ingress et confirmer séparément la réception.

Statut strict : **logiciel développé et simulé ; intégration HAOS, banc et réception bloqués faute de preuves**.
