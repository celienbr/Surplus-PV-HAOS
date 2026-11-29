# Surplus PV Alpha.37 — avis de publication expérimentale

Alpha.37 ajoute une correction fine autour de la cible d'injection réseau.
Dans l'affichage Diagnostic, trois paramètres sont accessibles : bande morte,
gain de correction et pas fin maximal (défauts 40 W, 50 %, 100 W).

Les deux rampes asymétriques enregistrées avec Alpha.36 sont conservées,
ainsi que le confort, les historiques et les gardes de sécurité. Les valeurs
peuvent être enregistrées sans redémarrer l'add-on.

Avant la mise à jour, effectuer une sauvegarde complète de l'add-on et de /data.
Vérifier ensuite la version Alpha.37 et les dates des nouveaux rapports gPlugK.
Une absence de nouveau rapport peut expliquer une puissance de commande fixe.

Pour retrouver la correction Alpha.36, saisir 150 W de bande morte, 100 % de
gain et 300 W de pas fin. Pour rétrograder, Alpha.36 ignore le fichier annexe
`.auto_fine` ; ne pas désinstaller ni effacer les données. Ce scénario n'a pas
été essayé sur HAOS réel.

**Aucune confirmation de fonctionnement du DAC physique, de la puissance
du boiler ou de sécurité électrique. Ne pas traiter la simulation comme une
autorisation d'alimenter la chauffe en charge. Les réserves B01–B10 restent
ouvertes pour validation indépendante.**
