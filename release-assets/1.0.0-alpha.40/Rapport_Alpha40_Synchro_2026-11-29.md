# SW085 — Rapport de livraison Alpha.40, rapprochement énergétique

Date : 29.11.2026 (Europe/Zurich). État **développé / testé en simulation**,
validation réelle sur HAOS et acceptation électrique **non effectuées**.

## Provenance et artefact exact

- Source privée PR brouillon #92 `celienbr/Surplus-PV` : branche
  `fix/85-pv-balance-async-alpha40-20261129`, commit
  `30c06e3ee70f06aa243e2ac8f25637422557ab15`, arbre
  `6e20148c4802219799dad07155db26fc867680b4` ; base Alpha.39 source
  `715f276a10d7674231007af838d6be9e27318f52`.
- Distribution publique précédente Alpha.39 : commit
  `025b83ef516f884ec538a9151198ed1c4c992a07`.
- Version add-on `1.0.0-alpha.40`, architecture `aarch64`, slug préservé
  `surplus_pv_diagnostic`, statut `experimental`.
- ZIP reproductible 53 fichiers :
  `SurplusPV-HAOS-1.0.0-alpha.40-SYNCHRO-30c06e3e.zip`.
- SHA-256 : `0d97526ec24bbca1df6eb9fbd2be45b291d08a1b39051f77fcfd27a9571aa855`.
- Manifeste : `manifest-1.0.0-alpha.40.json`, 9 fichiers installables
  modifiés depuis Alpha.39 ; archive et `SHA256SUMS` vérifiés.

## Cause observée et modification circonscrite

Le propriétaire confirme Alpha.39 installée, avec 0 minute/0 intervalle,
52 refus dont 24 de type `COMMAND_CHANGED_AFTER_REPORT` et un décalage
Solarman/gPlugK de 16,1 s. Le bilan Alpha.39 lisait une consigne DAC qui
avait parfois **déjà été corrigée après** le relevé gPlugK dont il estimait
la consommation. La fenêtre historique stricte de 15 s excluait aussi
certains relevés vraisemblablement utilisables à titre estimatif.

Le moteur Alpha.40 capte le dernier ACK DAC connu **avant** toute nouvelle
commande déclenchée par un rapport réseau, mémorise cet événement pour
l'attribution uniquement, le paire à un rapport PV daté dans une fenêtre de
30 s, et ancre l'intervalle au rapport réseau. Les observations non récentes,
contradictoires ou les transitions non bornées ne produisent aucun kWh.
La provenance de toute synchronisation supérieure à 15 s signale l'estimation.
La régulation AUTO, ses paramètres, le confort, les interverrouillages, le
code de sortie I²C et le runtime historique ne sont pas modifiés.

## Essais et réserves

- **31/31** tests Python énergétiques : 18 hérités et 13 nouveaux (appariement
  temporel, ACK pré-commande, invalidités, epoch, overflow, absence de doublon).
- **30/30** tests AUTO hérités Alpha.37 : réussite, aucun ordre matériel réel.
- Test JavaScript du diagnostic, syntaxe et diff : **OK**.
- Construction archive déterministe, 53 empreintes et CRC ZIP : **OK**.
- Non effectués : mise à jour Supervisor/Ingress sur Pi, vérification des kWh
  réels de la répartition, essai de retour arrière sur HAOS, réception
  indépendante électrique et rapprochement des réserves B01–B10.

## Prochaine preuve et retour arrière

Après sauvegarde complète, mettre à jour l'application existante, vérifier
Alpha.40 et les préférences, laisser passer plusieurs nouveaux relevés
Solarman/gPlugK, noter couverture, intervalles acceptés/refusés et répartition
sur les périodes couvertes. Copier le diagnostic ciblé sans jeton et dater la
capture. #85 reste ouverte tant que cet essai n'est pas confirmé.

Retour arrière : restaurer la version Alpha.39 et la sauvegarde de `/data`
sans désinstaller l'application. Les sources 0.7 et R6-S3 restent conservées.
