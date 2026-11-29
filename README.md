# Surplus PV — Canal de distribution Home Assistant OS

Version 1.0.0-alpha.36 — candidat expérimental avec rampes AUTO réglables,
non validé pour chauffe réelle.
La liaison GP8600–CELDUC a été déclarée validée par le propriétaire ; les autres
essais et l'inhibition matérielle restent à vérifier séparément.
Conserve les acquisitions gPlugK et Sofar optionnelles.
Dépôt : https://github.com/celienbr/Surplus-PV-HAOS

Pour une application déjà installée depuis ce dépôt, utiliser Mettre à jour
après sauvegarde, sans réinstallation. Lire haos_diagnostic/DOCS.md pour la
sauvegarde, les vérifications et le retour arrière. Les anciennes installations
locales ne sont pas à migrer dans le cadre de cette livraison.

Alpha.36 conserve +1 000 W et −3 000 W par nouveau relevé gPlugK, mais expose
ces deux limites dans l'affichage Diagnostic avec sauvegarde persistante.
Un essai à +500 W / −1 500 W peut être envisagé pour adoucir la régulation.
La réduction peut rester plus rapide en cas d'import réseau important ; la
bande morte de 150 W et le cycle de confort ne changent pas.
Cette régulation n'a pas fait l'objet d'une validation sur le boiler en charge.

Ce dépôt ne contient ni schémas, BOM, archives privées, SQLite ou secrets.
