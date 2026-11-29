# Surplus PV — Canal de distribution Home Assistant OS

Version 1.0.0-alpha.35 — candidat expérimental avec rampes AUTO asymétriques,
non validé pour chauffe réelle.
La liaison GP8600–CELDUC a été déclarée validée par le propriétaire ; les autres
essais et l'inhibition matérielle restent à vérifier séparément.
Conserve les acquisitions gPlugK et Sofar optionnelles.
Dépôt : https://github.com/celienbr/Surplus-PV-HAOS

Pour une application déjà installée depuis ce dépôt, utiliser Mettre à jour
après sauvegarde, sans réinstallation. Lire haos_diagnostic/DOCS.md pour la
sauvegarde, les vérifications et le retour arrière. Les anciennes installations
locales ne sont pas à migrer dans le cadre de cette livraison.

Alpha.35 limite le suivi AUTO du surplus à +1 000 W ou −3 000 W par nouveau
relevé gPlugK, avec une bande morte de 150 W. La réduction peut être plus
rapide en cas d'import réseau important. L'appoint confort conserve son cycle.
Cette régulation n'a pas fait l'objet d'une validation sur le boiler en charge.

Ce dépôt ne contient ni schémas, BOM, archives privées, SQLite ou secrets.
