# Alpha.40 — avis de mise à jour de la répartition PV/boiler

Cette mise à jour vise les deux refus encore visibles en Alpha.39 :
`COMMAND_CHANGED_AFTER_REPORT` et un décalage PV/gPlugK de **16,1 s**
dépassant de peu la limite historique de 15 s.

- La nouvelle logique de bilan enregistre **la commande DAC confirmée avant**
  la correction AUTO qui suit chaque rapport réseau, puis rapproche ce rapport
  d'une observation PV valide dans une fenêtre historique maximale de 30 s.
- Les 30 s n'affectent ni la régulation ni le calcul instantané de
  l'autoconsommation, qui conserve sa limite de synchronisation de 15 s.
- Les cumuls des périodes couvertes sont **estimés** lorsqu'ils utilisent
  une puissance boiler dérivée de l'ACK DAC, non une mesure de puissance.
- Une source invalide, une synchronisation excessive, une direction ambiguë,
  un ACK absent ou une transition non bornée restent refusés.
- La régulation fine et les valeurs enregistrées des rampes et du confort
  sont inchangées ; aucune modification de commande physique par ce correctif.

**Installer après sauvegarde de l'add-on et de `/data`** : actualiser le dépôt
Surplus PV dans la boutique Home Assistant puis choisir **Mettre à jour** sur
l'application existante, sans désinstallation (`surplus_pv_diagnostic`). Vérifier
`1.0.0-alpha.40`, attendre plusieurs nouveaux relevés gPlugK/PV, puis contrôler
la couverture et les intervalles acceptés dans Diagnostic. Copier uniquement le
diagnostic ciblé sans jeton. Conserver la sauvegarde pour revenir à Alpha.39.

**État : testé en simulation uniquement.** La mise à jour et le retour arrière
réels HAOS aarch64 ne sont pas testés ici, aucun ordre n'a été adressé au Pi.
Les déclarations de sécurité du propriétaire n'annulent pas les justificatifs
indépendants manquants ni les réserves documentaires B01–B10. L'issue
https://github.com/celienbr/Surplus-PV/issues/85 reste ouverte.
