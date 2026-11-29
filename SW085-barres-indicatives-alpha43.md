# SW085 — Alpha.43 : approximation identifiée dans les deux barres d'énergie

Date : 29.11.2026 (Europe/Zurich). Domaine : **logiciel, affichage seul**.
État : **DÉVELOPPÉ / TESTÉ EN SIMULATION** ; pas reçu sur HAOS aarch64.

## Sources et situation constatées

- Bibliothèque : SPV-D00, SPV-D01, SPV-D50 et dossier de référence PDF
  `1.0.0-alpha.1` consultés. La version documentaire ne valide pas la sécurité.
- Issue `celienbr/Surplus-PV#85` ouverte ; base code source PR #94
  `b92abdc3e440353948f8a63f34d186e26dc4699a`, arbre
  `2210199577e41132e826d2d63038570abb245cb9`.
- Distribution Alpha.42 : `celienbr/Surplus-PV-HAOS` main
  `4caa6bbf3337e358ddb21223c067b48139a6456a`, manifeste
  `manifest-1.0.0-alpha.42.json`, archive précédente SHA-256
  `bdfa291fe6ac1581e2a91d79add025f03514435064bbbd939efcdabd39d37ef4`.
- Manifeste documentaire privé `docs/00_PILOTAGE/release-manifest.json`
  historique Alpha.4 ; non utilisé comme manifeste de cette distribution.
- Constat propriétaire Alpha.42 à 15:31:43 : 0 minute / 0 intervalle
  de bilan accepté ; 72 refus, 49 `DAC_COMFORT_BACKUP_NOT_ATTRIBUTABLE`.
  Solarman actuel, Pi actuel, Po périmé de 206 s. Diagnostic différentiel :
  0 point et 0 comparaison. Le propriétaire n'a plus de PV pour des tests
  aujourd'hui et accepte une approximation **dans les barres graphes**.

## Nouvelle lecture indicative (jamais un bilan accepté)

1. Le bilan strict, son historique, ses compteurs de refus, ses conditions
   de synchronisation et sa priorité d'affichage restent inchangés.
2. Les commandes du boiler entre observations de la **même session**
   distantes de `0 < Δt <= 180 s` sont intégrées. Les trous, commandes
   invalides et périodes après redémarrage ne sont pas extrapolés ;
   le résultat est une **demande** partielle, pas une chaleur ni un wattmètre.
3. Le tableau existant `EnergyDashboard` fournit une injection intégrée
   gPlugK sur ses seuls intervalles valides. L'injection inconnue n'est
   jamais supposée nulle et la couverture mesurée est exposée.
4. Solarman fournit le cumul PV du jour à condition que le relevé soit frais.
5. Seulement avec topologie confirmée, export connu et bilan non contradictoire,
   plafond **hypothétique** affectable au boiler :
   `min(demande couverte, max(0, PV total jour − export couvert))`.
   Le PV peut en réalité avoir alimenté d'autres appareils, la commande peut
   ne pas avoir eu de consommation physique : ce chiffre ne mesure **rien**
   au boiler. Le reste n'est jamais qualifié à tort « Réseau mesuré ».
6. S'il manque le PV ou l'injection, ou si injection > PV, la ventilation
   reste « non attribuée ». Les deux barres portent « ≈ » et l'explication.
   Un bilan strict ultérieur prend automatiquement le dessus.

## Vérification sans sortie physique

- `PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_energy_*.py' -q` :
  **63/63 OK**, dont 10 nouveaux tests de bornage, trous, sessions,
  date de minuit et invariants d'affichage.
- `node tests/test_balance_diagnostics_view.js` : **OK**.
- `node tests/test_energy_display_view.js` : **OK** : hypothèse visible,
  non-validation des refus, repli inconnu, priorité aux valeurs strictes.
- `python3 -m compileall -q haos_diagnostic/app` : **OK**.
- `git diff --check` : à exécuter avant livraison.
- Aucune requête à Home Assistant, mesure physique, simulation de
  comportement électrique réel ou activation de sortie effectuée.

## Réserves et retour arrière

- Pas de preuve que `Pi`, `Po`, `Solarman` et les commandes couvrent exactement
  le même périmètre énergétique ni que la puissance demandée soit dissipée.
  L'approximation n'est qu'un scénario borné **pour l'interface**.
- Validation HAOS Supervisor aarch64 et réception utilisateur **à venir** ;
  pas de test terrain avant l'ensoleillement suivant nécessaire au diagnostic.
- Électricité, sécurité indépendante et réserves B01–B10 : **ouvertes**.
- Sauvegarder l'application avec `/data` avant mise à jour. Retour à la
  distribution **Alpha.42** et restauration de `/data` en cas de régression.
- Aucun fichier d'archives `0.7`, « confort » historique ni R6-S3 supprimé.
