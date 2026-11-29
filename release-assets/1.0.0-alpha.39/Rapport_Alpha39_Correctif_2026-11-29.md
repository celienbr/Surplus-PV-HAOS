# SW085 — Livraison Alpha.39, bilan énergétique PV/boiler

Date : 29.11.2026 (Europe/Zurich). État : **développé et simulé** ; correction
testée hors installation, pas d'acceptation matérielle ni électrique.

## Sources et intégrité

- Source privée : `celienbr/Surplus-PV` PR brouillon #91 ; branche
  `fix/85-pv-balance-one-recent-alpha39-20261129`, commit
  `715f276a10d7674231007af838d6be9e27318f52`, arbre
  `b3fc7624797a1a5ec5f06ce8a336c9daadf7cead`.
- Base source Alpha.38 : PR #90 au commit
  `e69b05f9275f25e4c46043abe3867cace31ad476`.
- Base publique Alpha.38 : `celienbr/Surplus-PV-HAOS` commit
  `964ffab368b4452cb537465ad089dde0d5b5015f`.
- Version `1.0.0-alpha.39`, slug `surplus_pv_diagnostic`, `aarch64`.
- ZIP reproductible de 53 fichiers :
  `SurplusPV-HAOS-1.0.0-alpha.39-CORRECTIF-715f276a.zip`.
- SHA-256 : `c122583fdf21feb08ca6a8c1dbf37aec54ff9a590a2c564cebd607650d44e70b`.
- Liste des fichiers, empreintes individuelles et blocages :
  `manifest-1.0.0-alpha.39.json`, `SHA256SUMS`.

## Delta et vérification

- Qualifie `ONE_RECENT` uniquement lorsque l'autre canal directionnel est
  inactif à zéro, et exige un réseau cohérent, une production PV valide et
  une synchronisation des **rapports utiles** de 15 s maximum.
- Conserve la continuité de l'epoch du bilan, sans changer le contrôle
  du boiler ; les 180 s de lacune maximale restent imposées.
- Écarte le pré-ACK lors d'un changement DAC et exige un rapport réseau
  post-ACK avant une interpolation du segment restant ; les transitions
  incertaines sont rejetées.
- Provenance explicite de l'estimation et du zéro déduit ; diagnostic avec
  écarts brut et utile. Pas de migration SQLite ni de changement de `/data`.
- **18/18** tests Python du bilan ; **30/30** tests de régulation hérités ;
  test de rendu JavaScript **OK** ; compilation et `git diff --check` **OK**.
  Archive testée par liste des 53 empreintes + intégrité CRC, reproductible.

## Réserves, recette et retour arrière

Le propriétaire a confirmé la régulation satisfaisante, le boiler raccordé,
ses contrôles de sécurité et le fait que Pi reste à 0 kW à l'export. Ces
observations n'équivalent pas à la validation de conformité électrique
indépendante ; les réserves B01–B10 restent ouvertes.

Essai encore requis : mise à jour HAOS aarch64, progression de la couverture
et des intervalles acceptés, répartition plausible après relevés frais,
maintien des consignes de régulation et du confort, diagnostic daté.
**#85 reste ouvert** jusqu'au retour réel. Faire une sauvegarde complète
avant mise à jour ; restauration de l'application et de `/data` pour revenir
à Alpha.38 en cas d'anomalie. L'essai de retour arrière physique n'a pas été
réalisé dans cette intervention.
