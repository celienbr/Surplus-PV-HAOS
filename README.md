# Surplus PV — Canal de distribution Home Assistant OS

Version 1.0.0-alpha.37 — candidat expérimental avec régulation AUTO fine réglable,
non validé pour chauffe réelle.
La liaison GP8600–CELDUC a été déclarée validée par le propriétaire ; les autres
essais et l'inhibition matérielle restent à vérifier séparément.
Conserve les acquisitions gPlugK et Sofar optionnelles.
Dépôt : https://github.com/celienbr/Surplus-PV-HAOS

Pour une application déjà installée depuis ce dépôt, utiliser Mettre à jour
après sauvegarde, sans réinstallation. Lire haos_diagnostic/DOCS.md pour la
sauvegarde, les vérifications et le retour arrière. Les anciennes installations
locales ne sont pas à migrer dans le cadre de cette livraison.

Alpha.37 conserve les rampes asymétriques réglées en Alpha.36 et ajoute une
correction fine près de la cible d'injection réseau (40 W de bande morte,
gain 50 %, pas fin 100 W par nouveau relevé gPlugK par défaut).
Les trois paramètres sont réglables en affichage Diagnostic, avec mémorisation
indépendante dans /data. Le cycle de confort et les protections restent inchangés.
Une importation importante peut toujours forcer une baisse plus rapide.
Cette régulation n'a pas fait l'objet d'une validation sur le boiler en charge.

Ce dépôt ne contient ni schémas, BOM, archives privées, SQLite ou secrets.
