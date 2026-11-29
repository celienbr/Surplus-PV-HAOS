# Alpha.39 — avis de mise à jour du bilan PV/boiler

Alpha.39 corrige **une cause identifiée** de l'indisponibilité de la
répartition : gPlugK laisse Pi à zéro sans nouveau rapport pendant qu'il
publie l'injection Po. La correction utilise ce zéro explicite comme direction
inactive sous gardes de cohérence. Elle ne prétend pas rendre un zéro stale
récent et ne supprime pas la synchronisation de 15 secondes.

- La régulation fine, les rampes, le confort et les protections sont inchangés.
- En cas de changement DAC, la couverture peut être réduite à la portion
  postérieure à l'ACK ; les données ambiguës restent écartées.
- Lorsque le boiler n'a pas de compteur dédié, sa puissance reste estimée
  via la commande DAC calibrée, **non mesurée**.
- Sauvegarder l'application et `/data`, actualiser le dépôt Home Assistant,
  utiliser **Mettre à jour** sur le module existant (slug inchangé).
- Vérifier `1.0.0-alpha.39`, puis contrôler le panneau Diagnostic après plusieurs
  relevés. Noter couverture, intervalles acceptés, motifs restants et valeurs
  de répartition. Transmettre le diagnostic ciblé sans jeton, pas `/api/status`.
- Retour arrière : restaurer la sauvegarde pré-Alpha.39 ; procédure HAOS en
  conditions réelles non éprouvée dans cette livraison.

**État : développé/simulé**, essai sur le Raspberry Pi et acceptation physique
non effectués par cette livraison. Déclaration utilisateur de sécurité du
29.11.2026 conservée, mais conformité indépendante et B01–B10 encore ouvertes.
Issue : https://github.com/celienbr/Surplus-PV/issues/85.
