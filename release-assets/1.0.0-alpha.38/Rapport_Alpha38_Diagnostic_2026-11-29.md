# Surplus PV HAOS — Alpha.38 : livraison du diagnostic de répartition

Date : 29.11.2026, Europe/Zurich. Statut : **développé et simulé**, paquet
installable expérimental ; cause de #85 encore à identifier sur l'appareil.

## Références exactes

- Source privée : `celienbr/Surplus-PV`, PR brouillon #90, branche
  `fix/85-pv-balance-diagnostic-20261129`, commit
  `e69b05f9275f25e4c46043abe3867cace31ad476` ; base source Alpha.37
  `7996b56185a27fcca5f2079023b4df4d66d38af6`.
- Distribution publique de départ : `celienbr/Surplus-PV-HAOS` Alpha.37,
  commit `7df2be82ed538607de63bf4c4fb976237d321ff8`.
- Version de distribution : `1.0.0-alpha.38`, add-on existant
  `surplus_pv_diagnostic`, `aarch64`, `stage: experimental`.
- Archive ZIP reproductible de **53 fichiers** :
  `SurplusPV-HAOS-1.0.0-alpha.38-DIAGNOSTIC-e69b05f9.zip`.
- Empreinte SHA-256 de l'archive :
  `04b83f1ea2e0bea7e1655d683b60ef90d050f21b267c3318329d355633e3296a`.
- Manifeste : `manifest-1.0.0-alpha.38.json` (10 fichiers modifiés dans
  le contenu installable depuis Alpha.37), `SHA256SUMS` joint.

## Périmètre de changement

Seuls le diagnostic en lecture seule du bilan énergétique et sa présentation
ont été enrichis. Le panneau dédié en mode Diagnostic indique couverture du
jour, nombres d'intervalles, horodatages et âges Solarman/gPlugK Pi/Po/DAC,
écart par rapport à 15 secondes, motifs de rejet et dernier résultat. Le bouton
de copie n'exporte **aucun jeton de commande**.

Les seuils de validation des mesures, règles d'attribution de kWh, historique
SQLite, préférences `/data`, rampes, régulation fine, confort, DAC et watchdog
sont inchangés. Aucun essai ni ordre matériel n'est effectué par le paquet de
recette hors du fonctionnement ordinaire de l'add-on installé.

## Vérifications réalisées

- 6/6 tests Python de diagnostic : **OK**.
- 30/30 tests AUTO hérités de l'Alpha.37 : **OK**, sur le code Alpha.38.
- 1 test de rendu JavaScript et de copie ciblée : **OK**.
- Syntaxe Python/JavaScript, `git diff --check`, YAML version/slug : **OK**.
- Archive ZIP reconstruite de manière déterministe ; contrôle des 53 empreintes
  et des CRC : **OK**.
- **Non exécutés** : essai complet HAOS Supervisor aarch64 / Ingress sur Pi,
  lecture des compteurs réels de refus de #85, validation électrique indépendante.

## Retour propriétaire / réserves

Le propriétaire confirme qu'il utilise Alpha.37, que les oscillations sont
résolues avec ses paramètres, que le boiler est raccordé et fonctionne, et
qu'il a procédé à ses validations de sécurité. Ces faits sont consignés comme
**déclaration utilisateur du 29.11.2026**, sans prétendre disposer des preuves
indépendantes de conformité électrique ni clore B01–B10 sans réconciliation.

## Installation, prochain relevé, retour arrière

Sauvegarder l'add-on et `/data`. Rafraîchir le dépôt dans la boutique HAOS,
puis **Mettre à jour** l'add-on existant sans désinstaller. En mode Diagnostic,
attendre quelques nouveaux relevés avant de copier le diagnostic de répartition.
Analyser le motif dominant avant de corriger les filtres dans une autre étape
de #85. Retour arrière Alpha.37 avec la sauvegarde conservée ; aucun nouveau
format de stockage ni migration de paramètres dans Alpha.38.
