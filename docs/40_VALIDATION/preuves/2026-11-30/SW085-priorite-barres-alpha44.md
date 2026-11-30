# SW085 — Alpha.44 : priorité de la vue quotidienne sur un strict partiel

Date : 30.11.2026 (Europe/Zurich). Domaine : logiciel / affichage.
Statut : **DÉVELOPPÉ / TESTÉ EN SIMULATION** ; HAOS aarch64 à recevoir.

## Références obligatoires

- SPV-D00/D01/D50 (révision documentaire 1.0.0-alpha.1) et dossier PDF
  consultés. Ces références ne certifient ni câblage ni conformité.
- Issue privée `celienbr/Surplus-PV#85`, PR source #95 brouillon,
  base `e53fcb02ac9aec81d7095fef32737120a5a88dc6`, tree
  `b7a19b0cdc657d4efc34a18935fee62f8909901a`.
- Base distribution publique Alpha.43, commit fusionné
  `7719f4fcaab69c7987ea7bf61d503aa6d7f52018`, tree
  `893f1855e82b33565a858e8ef3804c4e9590924b`, manifeste
  `manifest-1.0.0-alpha.43.json` ; archive SHA-256
  `ffe9d35d5ab7c93d3aabd73621aaa5f23dd5bcc47f492a19b2b29010cbb5b033`.
- Manifeste privé documentaire historique Alpha.4 non synchronisé au canal
  de distribution ; gardé comme référence historique, sans réécriture.

## Preuve de terrain (captures propriétaire 30.11.2026)

- 10:47 : 11 intervalles acceptés sur 1,8 min ; 1426 refus depuis
  démarrage, principalement PV invalidé ou périmé (817), AUTO suspendu
  (293) et bilan énergétique incohérent (245). Solarman frais ; Pi à
  zéro périmé, Po récent ; dernier refus `BALANCE_INCONSISTENT`.
- Dernier refus chiffré : PV 460 W, Pi 0 W, Po 99 W et boiler **657 W
  estimé DAC** ; autres usages `460 − 99 − 657 = −296 W`. Ce résultat
  refuse à juste titre l'attribution réelle ; il ne mesure pas le boiler.
- Comparaison différentielle passive : variation de commande +220,5 W,
  variation observée de consommation totale +40 W, ratio indicatif 18,1 %.
  Impossible d'en déduire la puissance électrique réelle du boiler.
- Le haut de page montre une production Solarman de **0,8 kWh** du jour,
  mais trois parts du bargraphe couvrant seulement 1,8 min, affichées
  « 0,0 kWh ». L'écart provient de la **priorité d'affichage** Alpha.43 :
  les totaux partiels cohérents supplantent systématiquement le scénario
  journalier indicatif, même lorsque leur énergie est très petite.

## Correction Alpha.44

1. Une attribution journalière stricte complète reste prioritaire.
2. À défaut, une vue journalière indicative **≈** disponible remplace la
   lecture des seules minutes strictes *dans les deux barres uniquement*.
   L'API et le diagnostic conservent les minutes et fractions strictes.
3. Si la vue indicative manque, les minutes strictes sont encore représentées,
   avec des nombres en Wh pour les énergies de moins de 0,1 kWh. Les valeurs
   au jour n'ont pas été projetées depuis les minutes acceptées.
4. Toutes les hypothèses Alpha.43 demeurent : projection PV→boiler = plafond
   possible, autres consommations inconnues, commande DAC non wattmètre.
5. Aucun changement de régulation, de bilan accepté, des sorties physiques,
   de la table SQLite, de la température de confort ni des préférences.

## Essais hors matériel

- 63 tests Python bilan et estimation : OK.
- 2 scripts JavaScript : OK, dont reproduction Alpha.43 de 1,8 min/0,8 kWh,
  conservation des 11 acceptations, repli sans estimation et priorité du
  bilan strict complet.
- `node --check` JS et `git diff --check` : OK.
- Pas de pilotage physique, d'installation HAOS, d'essai électrique ou
  de vérification de conformité.

## Réversibilité et réception

- Sauvegarde application et données `/data` avant mise à jour ; retour
  Alpha.43 + sauvegarde en cas de régression.
- Validation HAOS Supervisor aarch64 **à effectuer sur l'installation**.
- Le propriétaire confirme la régulation comme résolue ; les réserves
  historiques B01–B10 et la preuve de conformité électrique indépendante
  restent ouvertes dans ce référentiel et ne sont pas clôturées ici.
- Les sources historiques 0.7 et R6-S3 sont intégralement conservées.
