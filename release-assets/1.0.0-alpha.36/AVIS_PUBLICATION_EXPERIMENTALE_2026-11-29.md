# Surplus PV Alpha.36 — avis d'utilisation expérimentale

Le paquet Alpha.36 donne accès à la montée et à la descente AUTO réglables dans
l'affichage Diagnostic. Il conserve les limites Alpha.35 par défaut ; une
modification est un choix volontaire de l'opérateur.

**Le comportement n'a pas été validé sur le Raspberry Pi, Home Assistant OS
Supervisor, le DAC physique ou un boiler en charge. Aucun essai électrique ni
aucune levée des réserves B01–B10.**

Avant la mise à jour : sauvegarder l'application et ses données `/data`.
Après : vérifier la version Alpha.36 et l'absence de défaut, puis ouvrir
« Affichage : Diagnostic » → « Rampe AUTO ». L'essai suggéré de 500 W en montée
et 1 500 W en descente ne constitue pas une consigne de sécurité.

La rétrogradation Alpha.35 conserve le fichier B3 historique intact et ignore
le fichier annexe des rampes. Sauvegarder tout `/data`, puis revenir à la
version précédente sans désinstaller. Ce scénario reste à valider sur HAOS.
