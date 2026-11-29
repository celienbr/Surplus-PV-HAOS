# Surplus PV — mise à jour installable 1.0.0-alpha.42

## Pourquoi cette version

Le diagnostic Alpha.41 reçu le 29.11.2026 vers 14:49 montre :

- Production Solarman : **690 W** ; import Pi : **0 W** ; injection Po : **118 W**.
- Consommation totale estimée par le compteur et le PV : **572 W**.
- Puissance boiler **commandée et estimée DAC** : **787 W**.
- Résidu des autres usages : **−215 W**, donc refus `BALANCE_INCONSISTENT`
  maintenu. Cette différence ne prouve pas une erreur matérielle ni une
  puissance réelle de 787 W.

## Nouveauté : diagnostic différentiel passif

En **Affichage : Diagnostic → Bilan PV**, ouvrir « Diagnostic différentiel
DAC / consommation ». Il attend deux périodes où la puissance DAC est stable,
avec au moins deux rapports PV et réseau distincts et de qualité par période.
Il compare **la variation** `PV + Pi − Po` à celle de la **demande DAC estimée**,
en affichant dates, watts, écart, ratio et raisons d'attente. Il ne commande
aucune variation de puissance pour obtenir un résultat.

Pour écarter les situations manifestement ambiguës, seules les transitions
de 200 W ou plus peuvent être comparées, sur 180 s au maximum, avec un PV
et une charge relativement stables dans chaque période. Si les corrections
AUTO sont trop petites ou trop fréquentes, « En attente » est le résultat
normal : **ne pas modifier les rampes pour forcer la mesure**.

**Attention :** les autres appareils de la maison participent à la variation
observée, ainsi que les incertitudes d'horodatage PV/gPlugK. Un ratio de
100 % ne signifie pas que le boiler a été mesuré. Il ne faut pas utiliser ce
diagnostic pour recalibrer automatiquement la courbe DAC ou déroger aux
refus du bilan.

## Mise à jour / retour arrière

1. Effectuer une sauvegarde complète de l'add-on et de ses données `/data`.
2. Dans le dépôt d'applications Surplus PV déjà installé, choisir
   **Mettre à jour** sans désinstallation.
3. Vérifier la version **1.0.0-alpha.42**, la régulation, les rampes et les
   préférences. Laisser les changements de commande se produire naturellement.
4. Après un résultat différentiel, copier « Copier le diagnostic (sans jeton) »
   ou transmettre une capture du bloc. Ne pas partager `/api/status` entier.
5. En cas de problème, restaurer Alpha.41 et les données `/data` sauvegardées.
   Ce retour n'a pas été testé sur HAOS réel dans cette session.

## Preuves et limites

- Source privée : PR #94, commit `b92abdc3e440353948f8a63f34d186e26dc4699a`.
- Base publique : Alpha.41, commit
  `9725bd03b300083f79eeae386aeec564e6cf2d93`.
- Tests hors installation : **53 Python bilan**, **30 AUTO**, rendu JS/copie
  sans jeton, compilation et archive ZIP vérifiés.
- **Statut développé / simulé**, problème de répartition #85 toujours ouvert.
- Aucune sortie DAC/GPIO, simulation de défaut électrique, changement de
  puissance, conforme électrique ou réception matérielle effectué par l'agent.
- Réserves de référence B01–B10 et conformité indépendante ouvertes.
