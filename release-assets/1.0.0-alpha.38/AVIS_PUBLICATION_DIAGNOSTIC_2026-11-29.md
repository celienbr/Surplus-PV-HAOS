# Alpha.38 — avis d'installation diagnostique

Alpha.38 ajoute un panneau **Bilan PV — diagnostic de répartition** uniquement
en affichage Diagnostic. Elle **ne corrige pas encore** la cause de la
« Répartition indisponible » : elle aide à identifier les rapports rejetés.

- Ne modifie aucun des paramètres de rampe, de régulation fine ou de confort
  enregistrés en Alpha.37.
- Ne modifie pas les règles de calcul, le contrôle physique du boiler ni le
  schéma de données ; ne demande aucune action sur le DAC ou le CELDUC.
- Le propriétaire confirme ses validations de sécurité et la chauffe correcte
  du boiler ; les justificatifs indépendants associés aux réserves B01–B10 ne
  sont pas recueillis par cette livraison logicielle.
- Faire une sauvegarde, mettre à jour le module existant depuis la boutique
  Home Assistant, vérifier `1.0.0-alpha.38`, puis copier le diagnostic après
  plusieurs relevés. Ne pas partager `/api/status` complet.
- La compatibilité du retour vers Alpha.37 est prévue sans migration ; le test
  de rétrogradation en conditions réelles reste à effectuer.

Issue ouverte : https://github.com/celienbr/Surplus-PV/issues/85.
