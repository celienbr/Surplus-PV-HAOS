# Avis — Alpha.35 : mise à jour expérimentale proposée par Home Assistant

La mise à jour vers `1.0.0-alpha.35` porte uniquement le correctif de rampe
AUTO de l'issue #86 au-dessus de la distribution Alpha.34.

La publication sur le dépôt HAOS rend la version **proposable** par la boutique
Home Assistant après actualisation ; elle ne réalise aucune installation sur
le Raspberry Pi et n'actionne aucune sortie.

Cette version ne constitue pas une autorisation de chauffe du boiler. Les
validations HAOS aarch64, électrique, thermique et les anomalies #82/#84/#85/#86
restent ouvertes. Les essais initialement prévus avec le circuit de puissance
du boiler hors tension exigent de contrôler réellement cette isolation et
d'éviter toute réactivation involontaire ; une simple position de disjoncteur
ne prouve pas l'absence de tension.

Pour tester : sauvegarder réglages et `/data`, relever la version Alpha.34
et les paramètres, actualiser la boutique HAOS, puis utiliser **Mettre à jour**
dans l'add-on déjà installé. Ne pas le désinstaller. Vérifier le comportement
des consignes et les diagnostics en distinguant commandes DAC et puissance
réellement mesurée. En cas d'anomalie, arrêter et utiliser la procédure de
retour arrière avec conservation des historiques.
