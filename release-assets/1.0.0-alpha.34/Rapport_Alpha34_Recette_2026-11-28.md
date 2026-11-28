# Surplus PV — Alpha.34, candidat pour recette contrôlée

**Date :** 28 novembre 2026. **Statut :** paquet technique construit et vérifié, **non validé pour chauffe réelle**.

## Référence vérifiable

- Source GitHub privée : `celienbr/Surplus-PV`, `work/alpha34`.
- Commit source exact : `b1ecafdb1041afe4b2c1df79972af1bb6a2fc935`.
- Arbre Git source contrôlé sur GitHub : `93dba56cdea3dda820e8e77633e816dce6a90021` (identité vérifiée).
- Base publique Alpha.33 : `2cb0a60baa4d89575d64ac4a7c50cca46af9b6ab`.
- Arbre de recette après changements de version/documentation : `5d954a9da2cb33a7b1bb2e61eadcc70168855d7a`.
- Archive : `SurplusPV-HAOS-1.0.0-alpha.34-RECETTE-b1ecafdb.zip`, 53 fichiers, format des distributions HAOS précédentes.
- SHA-256 de l'archive : `a00f18c21d2968b7a407c328f7dc9c5e460e2b5c68a6c7177519642c6aae9ab8`.
- `slug` inchangé : `surplus_pv_diagnostic`. Architecture : `aarch64`.
- Aucun commit de recette poussé, aucune publication, aucun téléchargement dans le Pi, aucune commande physique depuis cette session.

## Vérifications effectuées dans cette session

| Contrôle | Résultat |
| --- | --- |
| Arbre Git du commit b1ecafdb… | Identique à GitHub |
| 17 tests unitaires ciblés | Réussis |
| Syntaxe des modules Python | Réussie |
| Syntaxe des modules JavaScript principaux | Réussie |
| Modes/fichiers de distribution et hachages de contenu | Vérifiés |
| Intégrité ZIP | Vérifiée |
| Reconstruction répétée de l'archive | Identique, SHA-256 stable |
| Chromium local | Non effectué : binaire fonctionnel indisponible dans cet environnement ; Codex a rapporté un essai réussi auparavant |
| Installation réelle de l'add-on HAOS, Ingress, migration Supervisor | Non effectués |
| Commandes DAC/SSR et puissance boiler réels | Non effectuées |

## Éléments de preuve transmis par Codex (non reproduits ici)

- 17 tests locaux et 95 tests historiques ciblés réussis.
- Suite historique : 551 tests dont 546 réussis et 5 erreurs liées au constructeur de paquet Alpha.31, non converties en succès Alpha.34.
- 16 tests logiciels ARM64 dans un conteneur isolé, VM HAOS aarch64 démarrée mais Core/Supervisor non prêts à installer l'add-on.
- Retour arrière SQLite/préférences testé sur copie, **pas sur l'add-on sous Supervisor**.
- 28 scénarios synthétiques de régulation : WIP augmente l'import total par rapport à Alpha.33 et dans quatre scénarios individuels.

## Réserves et règles de recette

1. **#85** : le motif réel de couverture « 0 minute » demeure inconnu sans les observations Pi/Po/PV/DAC horodatées du Pi.
2. **#86** : le comportement AUTO reste expérimental ; aucune stratégie n'a été acceptée par un essai matériel ou des mesures synchronisées.
3. **#82** : le repère de confort dépend de données cumulées fiables ; état journalier non validé avec les données réelles indisponibles.
4. **#84** : affichage Solarman testé en navigateur par Codex, mais contrôle intégré HAOS restant.
5. Installation HAOS aarch64, fonctionnement Ingress et retour arrière de l'add-on ne sont pas validés.

Le propriétaire envisage une recette **avec puissance boiler hors tension**, et vérification du DAC côté basse tension. Avant toute manipulation électrique, la mise hors tension effective doit être contrôlée selon les règles professionnelles, y compris les risques de réenclenchement ou de retour d'alimentation. Un disjoncteur déclaré coupé ne suffit pas à qualifier l'installation hors tension. Références : [ESTI, travaux hors tension](https://www.esti.admin.ch/inhalte/ESTI_407_0919_f.pdf) et [Suva, 5+5 règles vitales](https://www.suva.ch/fr-ch/download/regles-et-conseils/5---5-regles-vitales-pour-les-travaux-sur-ou-a-proximite-d-installations-electriques/5---5-regles-vitales-pour-les-travaux-sur-ou-a-proximite-d-installations-electriques--84042.f).

**Aucun protocole de manipulation sous tension n'est autorisé par ce rapport.** Les diagnostics du DAC (ACK I²C, consigne calculée, courbe déclarée) ne prouvent pas le courant physique ni la puissance réellement dissipée. Vérifications instrumentées et qualification électrique : à réaliser par une personne compétente, selon un protocole séparé.

### Plan de contrôle fonctionnel (sans mise sous puissance du boiler)

- Préserver une copie des réglages, `/data` et des historiques Alpha.33, et prévoir le retour arrière.
- Relever version, statut d'alarme, mode logiciel et état ARRÊT avant toute autre vérification.
- Vérifier les affichages Solarman et les horodatages de Pi/Po ; relever les raisons de rejet de la couverture énergétique.
- Contrôler la cohérence des décisions AUTO, des états de sécurité et de l'ACK DAC ; distinguer les commandes et les mesures physiques.
- Observer le comportement en données absentes/périmées et consigner tout état inattendu sans tenter de le contourner.
- Documenter les résultats avec date, version, options concernées et sans jetons/API secrets.
- Interrompre la recette en cas d'état ambigu, de commande inattendue, de défaut DAC/heartbeat/thermique, ou si la séparation du circuit de puissance n'est pas certaine.

**Ce livrable permet une préparation de recette contrôlée ; il ne vaut ni autorisation de raccordement, ni validation d'usage du boiler en puissance, ni acceptation de sécurité.**
