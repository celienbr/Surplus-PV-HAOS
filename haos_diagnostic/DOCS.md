## Alpha.74 — Commande Boiler

En MANUEL, saisir la température puis choisir « Appliquer la consigne active ». La valeur acceptée est affichée séparément. La puissance en cours est conservée sous les conditions thermiques existantes. Une cible atteinte emprunte la transition MANUEL → AUTO après mise à zéro. « Mémoriser » règle séparément les valeurs de préparation.

Après une perte de sonde, l’appoint reste en attente d’une mesure valide. Le dernier point valide sert au diagnostic. La reprise dépend du seuil, de la fenêtre initiale et des sécurités. L’import global et la commande acquittée ne prouvent pas à eux seuls l’origine réseau du boiler.

La télémétrie garde les options existantes de prévisualisation locale et d’envoi privé. Dans le CSV de schéma 2, les lignes de décision portent un objet dans la colonne `decision_v2`. Pi et Po sont en kW, le réseau signé en W (import positif), les courants demandés et acquittés en mA. Les horodatages de traitement convertis du temps monotone sont approximatifs. Une valeur absente reste inconnue. La sélection des événements est limitée par la taille maximale du lot.

## Alpha.67 : index cumulés gPlugK et fin de lavage

Le bilan daté peut utiliser `sensor.gplugk_z_eo` (injection) et, pour le diagnostic, `sensor.gplugk_z_ei` (import). Il faut les entités Pi/Po gPlugK par défaut, un compteur journalier de production Solarman, et une topologie PV déjà confirmée. `gplugk_energy_index_unit: auto` (par défaut) ne reconnaît que les unités HA Wh/kWh. Si HA n’indique aucune unité, n’utiliser la valeur `Wh` ou `kWh` qu’après vérification de l’unité réelle auprès du compteur. Ne rien changer en cas de doute : l’estimation par puissances reste la solution de secours. Les index ne modifient ni la régulation ni la ventilation par appareil lorsque l’origine est inconnue.

Le calcul nécessite un index valide à minuit (ou des valeurs égales qui l’encadrent) et une fin de période commune, avant ou à l’heure de gel. Les bilans déjà figés gardent leur contenu. L’import réseau au compteur du site ne représente pas l’import propre au boiler.

La carte lave-linge est un aperçu en lecture seule. Pour autoriser un départ réel, réimporter le [blueprint et suivre son guide](https://github.com/celienbr/Surplus-PV-HAOS/tree/main/haos_diagnostic/blueprints), choisir une fin et confirmer la durée dans le script Home Assistant. Tester d’abord en Mode essai. La mise à jour de l’extension seule ne remplace pas le script ni ne lance de lavage. Aucun délai Bosch n’est utilisé.

## Alpha.66 : lecture de la barre unique

Dans Accueil, « Par jour » donne le bilan daté ; « Maintenant » donne la répartition instantanée, indépendamment du jour choisi. Le compteur Solarman est distinct du total couvert par la barre. La ventilation historique prend les périodes validées par le journal d’attribution lorsqu’elles existent ; les périodes restantes utilisables donnent seulement le site et l’injection. Une même période n’est jamais comptée deux fois. Pas de reprise des archives déjà figées. Pour le boiler, en cas de données partielles, la barre par origine couvre seulement l’énergie attribuable ; la demande estimée peut être supérieure et ne mesure pas l’énergie livrée. Le script lave-linge n’a pas changé.

## Alpha.65 : lecture du bilan photovoltaïque

Le total Solarman et la ventilation estimée couvrent des périodes différentes si les relevés PV/réseau ne permettent pas un bilan complet. La barre indique l’énergie calculée sur les périodes couvertes ; le restant n’est pas extrapolé. Le détail par appareil reste limité aux périodes avec attribution valable. Les snapshots déjà enregistrés ne sont pas recalculés. Le direct conserve ses contrôles de fraîcheur et de synchronisation. Le blueprint lave-linge est identique à celui d’Alpha.64.

# Alpha.64 : fin programmée avec durée automatique

[Guide de mise à jour du script Home Assistant](https://github.com/celienbr/Surplus-PV-HAOS/blob/main/haos_diagnostic/blueprints/LAVE_LINGE_SURPLUS.md). Laisser la durée manuelle vide pour lire « Délai avant la fin ». Réimporter le modèle (et remplacer celui d’Alpha.63 si déjà présent) : la mise à jour de l’extension seule ne met pas à jour le script.

# Alpha.63 : lave-linge avec fin programmée

Voir [le guide et le blueprint](https://github.com/celienbr/Surplus-PV-HAOS/tree/main/haos_diagnostic/blueprints). L’extension affiche le suivi ; le scénario de départ est exécuté séparément par Home Assistant. Aucune configuration ni commande installée automatiquement.

# 1.0.0-alpha.62 : lave-linge Home Connect, lecture seule

Dans la configuration de Surplus PV, renseigner `washer_entity_prefix: lave_linge`. Laisser vide pour ne pas afficher la carte ni interroger Home Assistant. Il s’agit de la partie commune de `sensor.lave_linge_etat`, sans le domaine ni le suffixe. Les autres entités reconnues portent les suffixes `connectivite`, `alimentation`, `programme_selectionne`, `programme_actif`, `progression_du_programme` et `heure_de_fin_de_programme`.

Après enregistrement, le redémarrage de l’extension charge l’option. La carte de Pilotage distingue inactif, déconnecté et lectures indisponibles. Le délai avant la fin est un réglage et n’est pas utilisé comme temps restant. Aucune action sur le lave-linge ni consommation estimée sans mesure.

# 1.0.0-alpha.61 : parcours continu et bilans PV (expérimentale, ARM64)

Le sélecteur Jour dans Accueil ne modifie que les bilans d’énergie : le direct continue, et Pilotage affiche le bilan de confort de la même date. Les détails d’attribution proviennent exclusivement du bilan enregistré ou, pour le jour en cours non figé, des données de la période affichée. Un total connu sans ventilation reste gris. Batterie et voiture de la maquette ne sont ni mesurées ni pilotées par cette version. Sauvegarder avant la mise à jour.

# 1.0.0-alpha.60 : bargraphe PV figé (expérimentale, ARM64)

Dans Pilotage, un total PV conservé est visible en gris même sans répartition fiable. Un total absent reste indisponible ; un total nul reste affiché comme zéro. Le rendu s’applique aussi aux bilans déjà archivés qui contiennent ce total, sans modifier leurs données. L’accueil d’Alpha.59 reste identique. Sauvegarder avant mise à jour.

# 1.0.0-alpha.59 : accueil photovoltaïque (expérimentale, ARM64)

L’accueil utilise les mesures Solarman et le calcul existant PV moins injection uniquement lorsque les relevés sont valides, synchronisés et que la topologie est confirmée. Ne pas déclarer une topologie vérifiée si une batterie ou un autre générateur peut injecter sans être distingué de la production PV. Le cumul du compteur Solarman est séparé des valeurs instantanées. Sans mesure attribuable par appareil, le solaire utilisé sur place reste « Non attribué ». Les détails et commandes du boiler restent dans Pilotage ; les archives et les protections ne changent pas. Sauvegarder avant l’installation.

# 1.0.0-alpha.58 : correction de l’accueil (expérimentale, ARM64)

Corrige les cartes restées en attente malgré des mesures disponibles dans Entrée. Une vraie mesure manquante reste indiquée comme indisponible. Sauvegarder l’application avant mise à jour.

# 1.0.0-alpha.57 : accueil et courbes (expérimentale, ARM64)

L’accueil distingue puissance demandée et mesure disponible. Les données indisponibles apparaissent comme telles. Dans Profil, les courbes gPlugK et Solarman sont légèrement lissées ; le curseur et l’export conservent les mesures brutes. Les vraies lacunes ne sont pas comblées. En mode Diagnostic, les relevés inexploitables sont distingués des périodes sans enregistrement. Créer une sauvegarde avant mise à jour ; revenir à Alpha.56 via une sauvegarde de l’application si nécessaire.

# 1.0.0-alpha.56 : bilan photovoltaïque et courbes (expérimentale, ARM64)

Les titres restent dans le cadre pendant le défilement. Un total PV repris de l’historique est accompagné de l’heure du dernier relevé fiable ; il ne correspond pas nécessairement au total exact à l’heure du gel. Le bilan partiel ne représente que les intervalles couverts. Les bilans déjà enregistrés restent inchangés. Sauvegarder avant la mise à jour ; retour Alpha.55 via la sauvegarde.

# 1.0.0-alpha.55 : affichage des bilans et courbes (expérimentale, ARM64)

Les courbes restent accessibles dans **Profil**. La puissance demandée est en trait continu. Le tracé des mesures Solarman et gPlugK est légèrement lissé ; les valeurs du curseur, du tableau et des exports ne sont pas lissées. En mode Diagnostic, les explications détaillées restent disponibles. Lors d’une erreur de lecture, seule une valeur figée déjà confirmée pour le même jour peut être réutilisée.

Sauvegarder l’application avant la mise à jour. Pour revenir à Alpha.54, restaurer la sauvegarde d’avant mise à jour. Aucune évolution de la régulation, des protections ou des options de télémétrie.

# 1.0.0-alpha.54 : télémétrie optionnelle (expérimentale, ARM64)

`telemetry_preview` permet un aperçu local ; export désactivé par défaut. Le mode export exige en plus `telemetry_export` et `telemetry_private_actions_off_verified`, ainsi qu'un jeton GitHub à portée limitée au dépôt privé, conservé uniquement dans le dossier local protégé de cet add-on. Aucune valeur de secret ne doit figurer dans les options, les journaux ou les sauvegardes distantes. L'API interne du régulateur est seulement lue sur la boucle locale. Le processus de régulation, les périphériques déclarés, les politiques de chauffe et les protections sont inchangés ; ne pas confondre avec une validation sur installation.

Avant mise à jour, sauvegarder le module et conserver Alpha.53. Essayer d’abord seulement `telemetry_preview: true`, avec `telemetry_export: false` et sans jeton, puis observer le journal du module et la régulation. Pour ce projet uniquement, activer l’export après la recette locale, après vérification du dépôt cible privé avec Actions désactivées et de l’accès lecteur. Conserver le jeton GitHub à portée fine du dépôt de télémétrie dans `spv-github-pat` dans le dossier de configuration local protégé de ce module, accessible au seul utilisateur du processus ; exclure ce dossier et les données de télémétrie des sauvegardes ou synchronisations non locales. Ne pas transmettre de jeton via ce dépôt, les options ou un message. Ne pas faire tourner en parallèle le pilote compagnon. Le retour à Alpha.53 est validé sur base SQLite isolée, pas sur un Supervisor réel.


# Surplus PV — Home Assistant OS 1.0.0-alpha.53

Au premier relevé valide de la journée à la température de confort ou au-dessus, les bargraphes « Énergie de confort » et « Production photovoltaïque » se figent jusqu’à minuit (Europe/Zurich). Le sélecteur « Jour » retrouve les bilans enregistrés et leur heure de capture. Les jours sans bilan ne sont pas reconstitués. Les mesures et la régulation restent actives.

Alpha.52 (distribution expérimentale ARM64) : courbes historiques avec plages 6/24/48 h, vues empilée et superposée, curseur et zoom. Le diagnostic de répartition indicative explique les données manquantes (#103). La température du boiler s’affiche à partir de nouveaux relevés valides, sans rétrocalcul. Régulation, rampes, DAC, heartbeat et protections inchangés. Démarrage du service et reprise de l’historique vérifiés en ARM64 émulé ; installation par un Supervisor HAOS complet et essais sur matériel non vérifiés. Sauvegarder l’application avant la mise à jour ; retour Alpha.51 avec la sauvegarde.

Alpha.51 — 02.12.2026 : les estimations graphiques du bilan utilisent les périodes communes PV/réseau/demande boiler, y compris arrêt et appoint. Les lacunes restent non attribuées. Demande non mesurée ; priorité PV aux autres usages. Bilan strict, régulation, confort, rampes, DAC, heartbeat et SQLite inchangés. Candidat expérimental : 4 tests ciblés isolés réussis ; CI intégrale, navigateur et installation HAOS ARM64 non vérifiés. Sauvegarder avant mise à jour ; retour Alpha.50. Aucune validation électrique ni autorisation d'activation physique.

## Alpha.50 — retrait complet des paliers de calibrage et saisie manuelle

Le mécanisme expérimental OFF/ON/OFF des versions Alpha.45–49 est retiré du
runtime, de l'API et de l'interface. Aucune mesure de calibrage n'est
déclenchée par le logiciel. Les rapports historiques déjà présents dans
`/data` sont conservés (non exposés dans le nouveau panneau).

La courbe puissance/courant saisie dans les options de l'add-on accepte une
puissance de **0 à 6 500 W** pour refléter une mesure dépassant la puissance
nominale. Le plafond de demande **AUTO reste limité à 6 000 W** dans le
contrôleur, les options Supervisor et le planificateur confort.

Exemple manuel, non appliqué automatiquement :
`power_curve_points = [[0,4],[138,5.6],[870,8],[3670,12],[5780,16],[6120,20]]`.
Avec cette courbe, 6 000 W se convertit à environ 18,59 mA. Les relevés
gPlugK comprennent un fond de maison supposé à 280 W ; la précision du point
0 W ↔ 4 mA reste extrapolée. Valider cette hypothèse séparément avant de
mettre `power_curve_confirmed = true`.

Un ACK I²C ne certifie pas la puissance réellement dissipée par le CELDUC.
Le calcul n'établit ni validation matériel, ni conformité électrique.
Sauvegarde de l'add-on et de `/data`, possibilité de retour Alpha.49.


## Alpha.49 — Pi intermittent et heartbeat conservé

Le test de calibration conserve l'absence de solaire déclarée par
l'utilisateur, ainsi que Pi import / Po nul sur gPlugK, le watchdog sain,
la température et les limites de commande. Il ne démarre pas de palier ON
sur une valeur Pi périmée. Un rapport Pi absent en phase OFF ne provoque
plus immédiatement une interruption : le panneau indique l'attente, à
sortie zéro, jusqu'au délai de 240 s. L'âge admissible d'un rapport Pi
est celui configuré pour gPlugK (60 s par défaut), pas 45 s indépendants.
Les mesures restent constituées de rapports Pi **distincts** ; elles ne
sont pas dupliquées artificiellement pendant le silence du compteur.

Si un rapport devient inexploitable pendant ON (au plus 120 s), la séance
s'interrompt avec demande de zéro. Après zéro GP8600 acquitté, le heartbeat
doit continuer, y compris après ARRÊT utilisateur ou fin complète. Aucun
retour automatique en AUTO et aucune application de courbe. Si la demande
zéro échoue, la permission watchdog est mise en défaut : vérifier le relais
et les protections indépendantes avant reprise. Un réel défaut watchdog
ne doit jamais être effacé automatiquement.

Conserver une sauvegarde de l'application et de `/data` avant mise à jour ;
si nécessaire revenir à Alpha.48 avec la sauvegarde, après arrêt physique.
Essais logiciels simulés seulement, pas de preuve électrique de sécurité.

## Alpha.48 — correction de l'accès et source des relevés

En Diagnostic → Commande Boiler, ouvrir le panneau de calibrage placé au
début de la section. Le mode Normal doit masquer ce panneau ; le retour
au mode Diagnostic doit le réafficher. Vérification mobile/Ingress à effectuer.

L'heure est choisie librement. Le propriétaire **garantit lui-même** que le
PV ne produit pas pendant toute la séance ; le logiciel n'interroge pas
SolarMan pour cet essai. L'estimation de la puissance du boiler utilise
uniquement des variations d'import Pi de gPlugK, avant, pendant et après
chaque palier DAC, à consommation des autres équipements stable. Po doit
rester nul. Une production PV résiduelle, des appareils qui se déclenchent
ou un changement de phase du réseau biaisent la proposition et doivent
conduire à interrompre le relevé, sans l'utiliser pour calibrer.

Les contrôles thermiques, watchdog, DAC, présence de l'opérateur, durée,
et ARRÊT sont maintenus. Sauvegarder `/data` ; retour Alpha.47 et sa
sauvegarde après vérification de l'arrêt physique si nécessaire. Les
réserves électriques B01–B10 restent ouvertes.

## Alpha.47 — procédure applicable

La période 22 h–05 h n'est **plus** une condition de départ ni de poursuite
d'un calibrage. Choisir librement l'heure, avec les autres usages de la maison
stables, l'import réseau explicitement accepté et une production PV réellement
nulle et récente (capteur SolarMan valide, au plus 20 W). Toutes les autres
conditions décrites pour Alpha.46 ci-dessous restent en vigueur, notamment
les protections indépendantes, le watchdog, le mode ARRÊT, l'arrêt sur perte
de navigateur et les délais maximaux. **Pas de lancement automatique.**

Sauvegarder l'add-on et `/data` avant mise à jour. Cette livraison a été
uniquement testée/simulée sur logiciel, pas sur matériel. Après un arrêt,
contrôler la coupure physique et réarmer le watchdog avant reprise d'AUTO.
Retour Alpha.46 avec sauvegarde de `/data` si régression constatée.

## Renforcement Alpha.46

Alpha.46 remplace Alpha.45 pour les futurs essais. Au démarrage la séquence
watchdog doit avoir déjà produit au moins un cycle complet avec tâches
récentes. En cas d'interruption, l'application demande simultanément zéro
au GP8600 et met le watchdog GPIO en défaut pour retirer la permission
matérielle. En fin normale, elle demande zéro puis arrête les impulsions
GPIO. La coupure physique externe reste à vérifier sur l'installation :
aucun résultat logiciel n'en constitue la preuve. Il faut contrôler le
matériel et réarmer le watchdog avant de reprendre AUTO.

## Diagnostic Alpha.45 — procédure historique et limites de l'époque

L'ajout est **facultatif** : aucun palier ne démarre sans confirmation dans
Diagnostic → Commande Boiler, et aucun essai matériel n'a été fait depuis
la session de développement. Le mode AUTO, les rampes, le confort, la
répartition énergétique et les historiques Alpha.44 sont conservés.

1. Sauvegarder l'application **avec `/data`** et garder Alpha.44 disponible.
   Mettre à jour l'application installée sans désinstaller son slug.
2. Vérifier le watchdog matériel, l'arrêt physique du boiler, les protections
   indépendantes, la sonde et le câblage GP8600–Celduc. La documentation B01–B10
   n'est pas soldée par ce test logiciel.
3. Prévoir une nuit entre 22 h et 05 h (Europe/Zurich), sans PV, avec la
   consommation de la maison stable et sans appoint de chauffage parasite.
   Vérifier que Pi indique l'import en kW, Po zéro et le capteur de puissance
   SolarMan est configuré avec des données récentes, y compris de nuit.
   L'outil de paliers 100 % requiert `max_power_w = 6000` ; sinon il refuse
   la séance afin de ne pas dépasser un maximum logiciel inférieur.
4. Passer en **ARRÊT** avant de cocher les trois confirmations en Diagnostic.
   Démarrer, garder le navigateur visible ; chaque palier commande le GP8600
   par 10/25/50/75/100 % et accepte temporairement l'import réseau.
   Les phases OFF/ON/OFF demandent deux relevés distincts, 12 s de
   stabilisation, une variation interne maximale de 60 W et une dérive des
   deux bases OFF inférieure à 65 W. Des limites empêchent la durée
   d'excéder 35 min, un palier actif 120 s ou la perte du navigateur 20 s.
5. À la fin, **ARRÊT**, télécharger le JSON et vérifier les points proposés.
   Le watchdog externe reçoit une demande d'arrêt ; en cas d'abandon il
   est mis en défaut. Vérifier l'arrêt matériel, puis réarmer explicitement
   le watchdog existant avant de retourner à AUTO.
   Le point `0 W ↔ 4 mA` est une **extrapolation**, non une mesure.
   L'outil ne change pas `power_curve_points` ni `power_curve_confirmed` :
   la validation indépendante de la courbe et la saisie des options restent
   une étape distincte, hors de ce diagnostic.

Une mesure d'import global peut être perturbée par un appareil démarrant
en même temps que le boiler. La variation calculée ne remplace donc pas un
compteur de puissance dédié et n'établit pas la sécurité matérielle. Après
un arrêt ou une panne, aucun état de calibrage ne redémarre ; le dernier
rapport est conservé dans `/data/surplus_pv_night_calibration_report.json`.
Un arrêt logiciel/ACK DAC ne démontre pas l'ouverture du SSR. En cas de doute,
utiliser l'arrêt matériel indépendant et ne pas reprendre le calibrage.

**Retour arrière :** noter la version et le journal, sauvegarder le rapport,
arrêter physiquement, puis restaurer Alpha.44 et sa sauvegarde de `/data`.
Statut : développé / simulé, non essayé HAOS aarch64, non reçu.

Surplus PV utilise les mesures Home Assistant, les prévisions et le planificateur
confort. Le GP8600 peut commander le chauffe-eau après configuration.
La puissance affichée est une demande, non une mesure physique.

## Mise à jour depuis Alpha.43

1. Dans Paramètres → Système → Sauvegardes, sauvegarder l'application et ses
   données ; conserver une copie de la sauvegarde hors du Raspberry Pi.
2. Dans Paramètres → Applications → Boutique, rechercher les mises à jour,
   ouvrir l'application Surplus PV existante et choisir Mettre à jour. Ne pas
   désinstaller l'application : son slug reste `surplus_pv_diagnostic`.
3. Vérifier la version 1.0.0-alpha.44, les réglages de confort et les historiques.
   Les bases SQLite et les préférences restent dans /data.

**Affichage Alpha.44 — règle de priorité corrigée :** les captures du
30.11.2026, 10:47 (Europe/Zurich) montrent 11 intervalles stricts acceptés
sur 1,8 min seulement, et un cumul Solarman du jour de 0,8 kWh. Alpha.43
choisissait automatiquement ces totaux couverts, de l'ordre du centième de
kWh, pour dessiner toutes les barres, avec arrondi trompeur à « 0,0 kWh ».
Le total PV journalier et les observations ne décrivaient pas la même durée.

Un bilan journalier **complet et cohérent** conserve toute priorité. Sinon,
si le scénario indicatif du jour est disponible, il alimente les barres
étiquetées « ≈ » ; les durées et parts **strictement acceptées** sont encore
visibles dans le panneau diagnostic, sans être étendues artificiellement.
Sans estimation journalière disponible, les seuls intervalles stricts restent
affichés avec leur couverture et les quantités de moins de 0,1 kWh sont
exprimées en Wh. Aucune fraction inconnue n'est présumée nulle.

Un calcul « plafond PV vers boiler » demeure une hypothèse de maximum,
pas la mesure du chauffe-eau : autres appareils et alimentation réseau ne
sont pas isolés. Aucun seuil du bilan, journal SQLite, consigne DAC, rampe,
plan confort, sortie physique ni calcul de sûreté n'est modifié. Sauvegarder
`/data` et l'application ; retour Alpha.43 en cas de régression. Vérification
visuelle HAOS aarch64 et validation d'intégration non réalisées par l'agent.

**Barres de répartition Alpha.43 (lecture seule, approximation assumée) :**
le propriétaire ne dispose plus d'ensoleillement pour d'autres essais ce
29.11.2026 et accepte une approximation **dans les barres uniquement**.
En cas de couverture stricte vide, le rendu utilise trois observations
distinctes, sans les fusionner en périodes réputées cohérentes :

- Solarman : production PV totale du jour, si son compteur est récent.
- gPlugK : intégrale d'injection depuis minuit sur les seuls intervalles
  réseau réellement couverts ; elle peut sous-estimer l'injection totale.
- Commande boiler : intégrale de la puissance **demandée** sur les seuls
  intervalles de même session distants d'au plus 180 s. Elle n'est pas la
  mesure de puissance absorbée, particulièrement en appoint confort.

Si la topologie utilisateur est confirmée et que les deux premiers éléments
sont présents sans contradiction, un **plafond** de PV potentiellement
affectable aux commandes boiler est calculé :
`min(commandes couvertes, max(0, PV journalier − injection couverte))`.
Ce chiffre n'est ni une moyenne probable ni un bilan de consommation :
les autres appareils peuvent absorber l'intégralité de ce PV potentiel.
Les segments affichent « hypothétique », « non attribué » ou « partiel » ;
le label « ≈ » évite de confondre ce scénario avec les énergies validées.
Si un élément manque, le segment reste « non ventilé » ; **aucune lacune
ne compte pour zéro** et aucun seuil d'acceptation n'est abaissé.

Les indicateurs de refus et de couverture restent ceux du bilan strict.
Un vrai bilan accepté remplace automatiquement la représentation indicative.
Aucune modification du contrôle boiler, du plan confort, du DAC, des rampes,
de la base SQLite ni de la validation électrique. Réaliser la vérification
visuelle HAOS au prochain ensoleillement, sans ordonner de variation de
puissance pour déclencher le diagnostic. Retour Alpha.42 et sauvegarde `/data`.

**Diagnostic différentiel Alpha.42 (passif et expérimental) :** après
Alpha.41, le propriétaire observe PV 690 W, Pi 0 W, Po 118 W, soit 572 W
de consommation totale, alors que le boiler est annoncé à **787 W par
estimation DAC**. Il en résulte −215 W d'autres usages, impossibles dans
le bilan mesuré. Cette incohérence n'établit ni la valeur réelle du boiler
ni une erreur de la courbe ; périmètre et horaires doivent aussi être examinés.

Dans « Affichage : Diagnostic », ouvrir « Diagnostic différentiel DAC /
consommation ». Le logiciel observe uniquement les événements déjà produits
par la régulation, et compare deux périodes de commande DAC **stable** avec
deux rapports PV/réseau **distincts** par période. La comparaison porte sur :

- Variation de la demande DAC estimée (W).
- Variation simultanément observée de la consommation totale `PV + Pi − Po`
  (W), et écart de ces deux variations.
- Ratio `variation observée / variation commandée`, **indicatif uniquement**.
- Dates, variation de production PV et synchronisation maximale des rapports.

Les filtres du diagnostic seul demandent au moins 200 W de changement DAC,
deux rapports à moins de 90 s par période, charge totale stable à ±80 W
et PV à ±150 W *dans* chaque période, PV entre périodes à 300 W au plus,
et deux périodes séparées de 180 s au plus. Un rapport PV non renouvelé,
des courbes instables ou de petites corrections n'engendrent **pas**
d'estimation : la raison d'attente est affichée. L'observation utilise les
points qui ont passé les gardes de qualité et de synchronisation préexistants,
**même** si le bilan absolu a ensuite rejeté `BALANCE_INCONSISTENT` ; elle ne
les intègre jamais dans la comptabilité énergétique rejetée.

**Limite de causalité :** la consommation totale inclut tous les appareils.
Un autre consommateur peut varier pendant la commande DAC, ou les relevés
Solarman et gPlugK peuvent ne pas être exactement simultanés. Même un ratio
proche de 100 % n'est **pas** une mesure indépendante du boiler. Aucun
réglage de la courbe DAC, du CELDUC, de la rampe ou du bilan n'est adapté
automatiquement ; aucun test électrique n'a été effectué par l'agent.

Après quelques variations naturelles de la commande, consulter le diagnostic
en direct à l’écran. Si le diagnostic reste
« en attente », cela signifie seulement que les conditions conservatrices
ne sont pas réunies : ne pas provoquer artificiellement une variation
de puissance pour obtenir un résultat. Sauvegarder `/data` avant mise à jour ;
retour Alpha.41 avec sauvegarde complète sans désinstallation si nécessaire.

**Diagnostic Alpha.41 (lecture seule) :** le propriétaire constate après
Alpha.40 une synchronisation PV/réseau exploitable (9,8 s pour 30 s) mais
31 refus de bilan incohérent et aucune minute couverte. Dans « Affichage :
Diagnostic », ouvrir « Puissances du dernier bilan incohérent (W) ». Le panneau
montre, avec la date de cet essai, la production PV, Pi, Po, Pi−Po, la puissance
boiler et sa provenance (commande DAC **estimée**, sauf compteur dédié), les
autres usages `PV + Pi − Po − boiler`, et l'injection réseau `max(Po−Pi, 0)`.
Il explique les deux causes vérifiables de refus : autres usages calculés
négatifs, ou injection calculée supérieure à la production PV. Plusieurs
causes peuvent être affichées. Le bilan ne modifie **aucune** de ces valeurs,
n'admet aucun intervalle incohérent et ne change aucun seuil. La dernière
incohérence est conservée en mémoire même si le dernier contrôle échoue ensuite
sur un autre motif ; elle disparaît à un redémarrage.

Laisser fonctionner quelques nouveaux rapports, puis utiliser « Copier le
diagnostic (sans jeton) » ou transmettre une capture du nouveau sous-panneau.
Ne pas transmettre `/api/status` intégralement (jeton possible). Les valeurs
en watts permettront de comparer l'estimation DAC et le périmètre des
mesures Solarman/gPlugK **avant** de décider d'un correctif d'allocation.
L'absence de compteur boiler interdit de traiter un ACK DAC comme une mesure
physique. Aucun ordre au boiler, installation distante, ni approbation de
sécurité n'est réalisé par cette livraison. Retour Alpha.40 via sauvegarde
intégrale add-on et `/data` ; aucun schéma SQLite ni réglage à migrer.

**Correction Alpha.40 :** dans « Affichage : Diagnostic », le panneau
« Bilan PV — diagnostic de répartition » est visible sous « Production
photovoltaïque ». Il indique : couverture depuis minuit (Europe/Zurich),
intervalles acceptés et refusés, écart d'horodatage des rapports PV/Pi/Po
(limite historique bornée à 30 s ; contrôle direct Alpha.39 à 15 s), états et dates des sources, motif dominant et
motifs détaillés de rejet. Les compteurs de refus redémarrent à zéro quand
l'application redémarre, mais les périodes valides restent dans SQLite.
En Alpha.72, « Copier le diagnostic en direct » exporte les horodatages de contrôle et de couverture, les motifs reconnus et leurs compteurs numériques. « Copier le bilan figé affiché »
exporte le jour sélectionné, son heure de gel, ses valeurs et ses durées de couverture.
Le bouton est disponible lorsqu’un bilan figé est affiché.
Ne pas envoyer le résultat intégral de `/api/status`, qui peut contenir un
jeton de commande. Le bouton de copie de ce panneau n'en contient pas.

**Événements réseau Alpha.40 :** la commande DAC utilisée est celle confirmée
*avant* la réaction éventuelle du régulateur au nouveau relevé gPlugK. Le
relevé est ensuite rapproché de la meilleure observation PV disponible à
30 secondes au maximum. Les rapports Pi/Po/PV gardent leurs vrais horodatages
et le bilan est ancré à la date du relevé réseau, jamais projeté jusqu'à la
dernière lecture du navigateur. Les rapports de PV ou de réseau identiques ne
créent pas plusieurs intervalles. Les changements DAC entre deux rapports
bornent au plus tôt l'intervalle par le dernier ACK confirmé.

Une nouvelle mention « synchronisation PV/réseau jusqu’à 30 s (estimation) »
signale que l'attribution utilise cette fenêtre historique au-delà de 15 s.
Une mauvaise source, un changement de sens, un débordement de file, une lacune
supérieure à 180 s ou une puissance DAC inconnue ne sont pas estimés. Le seuil
de 15 s de l'autoconsommation instantanée et les gardes de régulation n'ont
**pas** été élargis. Cette attribution n'est pas une mesure du courant boiler.

Avec Po frais et Pi affiché à zéro mais non republié, la répartition peut
désormais utiliser le zéro de la direction inactive *sous condition* d'un
rapport gPlugK valide. Le panneau affiche l'écart des rapports utiles :
il exclut le vieux zéro déduit ; le JSON copié conserve aussi l'écart brut
`raw_report_spread_seconds`. Avec un changement de commande DAC confirmé au
milieu de l'intervalle, la couverture commence au plus tôt à l'ACK et la
portion antérieure reste perdue ; une transition incertaine reste rejetée.
Ni le zéro déduit ni un ACK DAC ne mesurent physiquement la puissance du
boiler. La provenance indique l'estimation et, si applicable, `ONE_RECENT`.

**À vérifier sur le Pi après mise à jour :** laisser le système produire
quelques intervalles successifs, vérifier que « Intervalles acceptés » augmente,
que « Couverture du jour » progresse, puis que la répartition s'affiche avec
une provenance et des valeurs plausibles. Consulter les motifs dans le panneau Diagnostic.
Si la couverture reste à zéro, relever les motifs de rejet et ne pas désactiver
les gardes. Sans constat terrain, #85 reste ouvert.

**Compatibilité :** aucun réglage ni valeur de puissance ne change par cette
mise à jour. La correction fine Alpha.37 et les rampes enregistrées sont
conservées. Le repli recommandé vers Alpha.39 consiste à restaurer son code
avec une sauvegarde complète de /data, sans désinstaller l'application ; les
nouveaux champs de diagnostic sont volatils et n'exigent aucune migration.
Le propriétaire a signalé le 29.11.2026 ses vérifications de sécurité et le
bon fonctionnement du boiler raccordé. Ce retour est conservé sans prétendre
qu'une validation indépendante de conformité a été reçue ici.

Alpha.40 conserve les limites de rampe par défaut de 1 000 W en montée et
3 000 W en descente par nouveau relevé gPlugK, ainsi que la bande morte fine
réglable héritée d'Alpha.37 (40 W par défaut). Dans **Affichage : Diagnostic**,
le panneau « Rampe AUTO » permet
de saisir séparément une montée de 100 à 3 000 W et une descente de 100 à
6 000 W par *nouveau* rapport de compteur, puis de cliquer sur « Enregistrer ».
Les valeurs des rampes sont conservées au redémarrage et s'appliquent au prochain rapport
valide, sans redémarrage. Exemple exploratoire plus doux : 500 W / 1 500 W ;
ne modifier les valeurs que dans le cadre d'une recette supervisée. Une
importation importante peut imposer une baisse plus rapide que ce réglage.
Le cycle d'appoint confort n'est pas modifié. La validation de conformité
indépendante reste distincte du retour favorable du propriétaire.

**Régulation fine Alpha.37 :** dans le même panneau Diagnostic, trois champs
supplémentaires sont accessibles : bande morte (20 à 150 W), gain de correction
(20 à 100 %) et pas fin maximal (20 à 300 W) par nouveau relevé gPlugK.
Les valeurs initiales sont respectivement **40 W, 50 % et 100 W**. À partir d'un
écart supérieur à 300 W, la correction augmente continûment vers les rampes
classiques. Au-dessous de la bande morte, la demande est maintenue. Le suivi
ne réagit jamais deux fois au même relevé horodaté ; une injection immobile
avec rapports inchangés nécessite un diagnostic du compteur.
Pour reproduire les réglages Alpha.36 : **150 W, 100 %, 300 W**. Il ne faut pas
changer la courbe de calibration DAC pour ces essais.

**Retour à Alpha.36 :** les nouvelles préférences de régulation fine sont
sauvegardées dans un fichier annexe séparé (`<préférences B3>.auto_fine`). Les
préférences historiques et les rampes Alpha.36 ne sont pas modifiées ; Alpha.36
ignore l'annexe et retrouve sa bande morte 150 W et son calcul précédent.
Faire une sauvegarde complète et conserver `/data`. La rétrogradation sur HAOS
réel n'a pas été validée.

**Retour à Alpha.35 :** les rampes Alpha.36 sont sauvegardées dans un fichier
annexe (`<préférences B3>.auto_ramps`) de `/data`. Le fichier B3 historique
n'est pas modifié ; Alpha.35 ignore le fichier annexe et retrouve ses limites
fixes +1 000 / −3 000 W. Effectuer une sauvegarde complète, conserver `/data`,
ne pas désinstaller. Le retour arrière avec données réelles n'a pas encore
été testé sur HAOS.

Au démarrage, AUTO / Prévision est sélectionné et la chauffe reprend après
validation des mesures et sécurités. Un ARRÊT volontaire reste mémorisé.
Avec une provenance des préférences ambiguë, la demande reste à zéro.
L’appoint réseau dépend du réglage grid_backup_enabled. Après le dernier départ
prudent, un cycle autorisé monte progressivement vers la puissance maximale,
puis s’arrête au minimum de confort ou à la fin de la période de grâce.

L’appoint réseau autorisé et dû peut fonctionner sans gPlugK. Le défaut du
compteur reste indiqué. Les limites et la rampe restent actives.

Le tableau de bord indique six diagnostics indépendants. Une estimation de
confort à 35 °C reste indicative et ne peut autoriser la chauffe. Un défaut DAC
dans un mode physique suspend la chauffe et inhibe le heartbeat. Le journal
conserve les transitions de défaut et de récupération.

Le service réessaie la liaison à 0 mA. Trois initialisations acquittées et
espacées de cinq secondes sont requises. Après un échec, le délai augmente
jusqu’à 60 secondes. Une fois le défaut effacé, la reprise vérifie de nouveau
le watchdog, la sonde du boiler et les limites thermiques. AUTO utilise les mesures gPlugK pour le surplus ; l’appoint confort dû et autorisé reste indépendant du compteur. La courbe puissance/courant validée et la rampe restent requises. Pendant la même session, MANUEL peut reprendre la demande explicitement
réglée pour la sélection en cours, sous les mêmes gardes. Une nouvelle sélection
MANUEL repart à 0 %, en conservant les préférences. À la consigne, la demande
MANUEL s’arrête et AUTO / Prévision reprend après de nouvelles vérifications. ARRÊT annule la reprise et
la vérification du DAC peut continuer à zéro.

Un ACK I²C confirme un échange de données. L’identité du DAC, le courant
analogique et la puissance ne sont pas mesurés. Une absence de communication
est détectable au cours d’un échange. Un DAC au repos peut afficher A002 OK
avec la mention « liaison non vérifiée en continu » dans DIAGNOSTIC.

Dans Pilotage, la consigne AUTO utilisateur est bornée par le plafond
`boiler_max_temp_c` des options Supervisor. Le choix Prévision réutilise le
calcul Forecast.Solar ; si les données manquent ou sont périmées, le repli
indiqué à l'écran s'applique. La prévision ne garantit pas le surplus. Les
préférences de confort dans l'interface sont verrouillées si
`use_addon_settings` est activé ; les options Supervisor font alors autorité.

## Configuration réelle

Renseigner l'adresse I²C et `boiler_temperature_entity` de la sonde d'eau.
Pour AUTO réel, saisir les couples
mesurés `[W, mA]` strictement croissants dans `power_curve_points`, couvrant
la plage de puissance configurée, puis confirmer par `power_curve_confirmed`.
Sans courbe validée, AUTO réel reste indisponible. Un accusé I²C ne mesure ni le
courant ni la puissance, et zéro demandé ne prouve pas une coupure physique.

Le diagnostic `api/status` expose `control_timing` : dates des rapports HA,
nombre d'observations validées, intervalle entre les deux dernières, et temps
monotones internes de réception, calcul et écriture. Ces temps internes ne sont
pas des dates civiles ; comparer leurs différences. `telemetry_queue_dropped`
compte les enregistrements perdus en cas de file d'historique saturée. Ces
indications ne mesurent pas la puissance physique ni la cadence du compteur.

Pour démarrer le watchdog avec le service, définir `heartbeat_autostart: true`,
`heartbeat_period_s`, `heartbeat_width_s` et `heartbeat_task_timeout_s`. La période
et la durée d'impulsion sont nulles par défaut : les renseigner avec les valeurs
établies sur l'installation. Le timeout est au moins deux fois l'intervalle
d'échantillonnage. L'impulsion doit durer au moins 50 ms et le repos au moins
100 ms. La coordination avec le temporisateur physique doit être vérifiée séparément.
Si cette option est activée, le heartbeat peut aussi démarrer en ARRÊT,
avec une demande de courant nulle. La récupération exige des tâches critiques
à jour et une impulsion logicielle complète de GPIO17. Un relevé électrique
séparé est nécessaire pour connaître le signal effectivement reçu par
l’Omron et l’état des relais. Sans configuration valide, la demande de chauffe
reste mémorisée et suspendue. Une température supérieure à 83 °C est invalide.

En ARRÊT, la chauffe n'est pas demandée. En AUTO, la demande dépend des mesures
et du plan de confort. En MANUEL, elle dépend du réglage utilisateur et de la
protection thermique. Une mesure absente ou périmée inhibe les commandes qui en
ont besoin ; le watchdog continue si les tâches critiques progressent. La perte
d'impulsions signale une défaillance du logiciel ; le relais Omron ne connaît
ni les prévisions ni l'heure de confort. S1 et K2 ne disposent pas de retour
mesuré dans l'application ; S2 est le secours matériel. Les protections thermiques
indépendantes restent nécessaires.

Les préférences Alpha.18 sont conservées dans le fichier v3 sous `legacy` ;
un premier enregistrement B3 conserve aussi une sauvegarde `.pre-b3.backup`
quand un fichier existait. Sans plafond configuré, la commande réelle reste
inhibée. Le format v3 et la base SQLite sont conservés.

## Retour arrière vers Alpha.30

Demander ARRÊT, arrêter l'application, sauvegarder intégralement /data et conserver les acquisitions récentes. Restaurer le code Alpha.30 de la même application sans désinstallation ; ne pas écraser SQLite ni les préférences récentes. Vérifier ARRÊT et les réglages avant reprise.

## Retour arrière vers Alpha.28

Arrêter l’application et réaliser une sauvegarde complète vérifiée. Démarrer Alpha.28 en ARRÊT avec les préférences B3 et les bases actives dans /data. Ne pas désinstaller l’application ni restaurer d’anciennes bases sur les acquisitions récentes.

## Retour arrière vers Alpha.27

Demander ARRÊT, sauvegarder l'application et tout /data hors du Pi, y compris
SQLite, WAL/SHM et préférences. Conserver les données récentes séparément.
Restaurer la sauvegarde Alpha.27 de la même application sans la désinstaller,
puis vérifier les réglages et réconcilier les données récentes. La restauration
réelle sur le Pi n'a pas été exécutée par cette validation.

## Retour arrière vers Alpha.26

Demander ARRÊT, arrêter l’application et sauvegarder hors du Pi les données
actuelles, dont SQLite, WAL/SHM et préférences. Conserver séparément les
données acquises sous Alpha.27. Restaurer le code Alpha.26 de la même
application sans désinstallation, vérifier ARRÊT et réconcilier les données
récentes avant toute restauration. Le retour arrière réel reste à valider.

Pour revenir d’Alpha.26 à Alpha.25, demander ARRÊT et vérifier qu’il est
enregistré. Arrêter l’application. Sauvegarder l’application et tout
`/data`, dont les préférences, SQLite et ses fichiers WAL/SHM, avec une
copie hors du Pi. Conserver les données récentes séparément avant de
restaurer la version Alpha.25 de la même application sans la désinstaller.
Alpha.25 ignore le marqueur `.stop` utilisé lors d’un échec d’écriture.
Vérifier que le fichier v3 destiné à Alpha.25 indique `requested_mode:
ARRET` avant son redémarrage. Vérifier ensuite les options et l’historique
et réconcilier les données plus récentes. Le retour arrière réel reste à tester.

Pour revenir d'Alpha.25 à Alpha.24, arrêter l’application et conserver une
sauvegarde actuelle de /data, SQLite avec WAL/SHM, préférences et historique,
ainsi qu’une copie hors Pi. Restaurer la sauvegarde Alpha.24 de la même
application sans désinstallation. Une restauration peut remplacer les données
récentes : les conserver et les réconcilier séparément. Vérifier les paramètres
et historiques avant reprise ; retour arrière réel non testé.

Pour revenir d'Alpha.24 à Alpha.23, arrêter l'application, sauvegarder `/data`,
SQLite avec WAL/SHM et les réglages hors Pi, et préserver les données récentes.
Restaurer la même application sans désinstallation ; une sauvegarde restaurée
peut écraser les données plus récentes, à réconcilier séparément. Vérifier les
options et l'historique avant reprise. Ce retour n'a pas été validé sur Pi.

Pour revenir d'Alpha.23 à Alpha.22, arrêter l'application et sauvegarder `/data`
et toutes les données récentes, y compris SQLite et ses fichiers WAL/SHM, avec
une copie hors Pi. Restaurer la version Alpha.22 de la même application sans
désinstallation. Les préférences conservent le même format ; une restauration HA
peut remplacer les données récentes, à préserver et réconcilier séparément.
Vérifier les réglages et l'historique avant la remise en route. Ce retour arrière
n'a pas été exécuté sur une installation réelle.

Pour revenir d'Alpha.22 à Alpha.21, arrêter l'application et sauvegarder tout
`/data`, y compris SQLite et les fichiers WAL/SHM, dans une copie hors du Pi.
Alpha.21 ne comprend pas les champs `requested_mode` et `dac_fault_latched` de
`b3` : conserver une copie intacte du fichier v3 récent, puis, sur une copie
destinée à Alpha.21, retirer uniquement ces deux champs sans modifier `legacy`
ni les autres préférences. Vérifier le JSON et ses droits avant restauration.
Alpha.21 demande AUTO à chaque démarrage : avant de la démarrer, faire désactiver
`heartbeat_autostart` dans Supervisor et assurer une mise en sécurité indépendante
de l'installation par une personne habilitée. Vérifier options, historique et état
des sorties ; une restauration HA peut remplacer les données récentes, à préserver
et réconcilier séparément. Ne pas désinstaller l'application.

Pour un retour supplémentaire vers Alpha.18, arrêter l'application et sauvegarder intégralement
ses données, dont SQLite, options et `/data/surplus_pv_user_settings.json` v3.
Conserver le fichier v3 dans une archive distincte. Alpha.18 ne lit pas v3.

Lire le champ `legacy` du fichier v3 conservé. S'il contient un objet, restaurer
cet objet JSON complet sous le nom `/data/surplus_pv_user_settings.json`, avec
les droits du fichier d'origine, puis vérifier sa lecture par Alpha.18. Si
`legacy` vaut null, ne pas créer de fichier de préférences sous ce nom.
Ne pas restaurer automatiquement `.pre-b3.backup` : cette sauvegarde peut
précéder une réinstallation et contenir des valeurs plus anciennes que `legacy`.
La conserver et la comparer au besoin, sans écraser les copies archivées.

Revenir à Alpha.18 avec la procédure de restauration de la même application,
sans désinstaller ni supprimer `/data`. Une restauration HA peut remplacer les
données acquises depuis la sauvegarde : préserver séparément ces données et
les réconcilier. Vérifier le slug, les options, l'historique et les réglages.
La conservation du fichier v3 ne rend pas Alpha.18 compatible avec son contenu ;
les champs B3 restent archivés pour une reprise ou conversion contrôlée.

Les protections indépendantes TH1/STB1, le watchdog Omron et le secours S2
gardent leur rôle matériel. Le propriétaire a déclaré le 21 novembre 2026 que le boiler et son circuit sont raccordés, que la sonde fonctionne, que la chauffe a été vérifiée et que ses validations matérielles sont terminées sans réserve restante selon sa déclaration. Les anciennes réserves B01–B10 restent traçables ; leur rapprochement documentaire avec les pièces disponibles reste à effectuer. Les essais logiciels ne mesurent ni les contacts, ni le courant analogique, ni la chaîne thermique.

## Bilan photovoltaïque quotidien

La page Principale réunit la puissance demandée, l’énergie de confort et la
production du jour. Le vert représente le même cumul solaire du boiler dans
les deux barres d’énergie. Le calcul utilise la production AC Sofar et le
bilan gPlugK. Activer `pv_self_consumption_topology_verified` seulement après
confirmation de l’absence de batterie et d’autre source ou flux non comptabilisé.

Renseigner `pv_actual_power_entity` et, si disponible, `boiler_actual_power_entity`
pour la puissance active du boiler en W ou kW. Avec cette mesure dédiée,
une perte du capteur rend l’origine indisponible. Sans mesure dédiée,
l’application estime la puissance uniquement à partir d’une commande
acquittée, récente et couverte par une courbe puissance/courant mesurée et
confirmée. Une consigne de secours, un courant hors courbe ou une commande
non confirmée laissent l’origine inconnue.

Le bilan historique accepte aussi un seul canal réseau frais si l'autre sens
est explicitement nul. En Alpha.40, la synchronisation Solarman/gPlugK de ce
seul bilan peut atteindre 30 secondes, avec provenance d'estimation ; le calcul
instantané de l'autoconsommation conserve sa limite de 15 secondes.
Le bilan refuse un export supérieur à la production ou une consommation
négative des autres usages, avec une tolérance supplémentaire de 0 W.
Les intervalles de plus de 180 secondes, les transitions ambiguës et les
lacunes sont exclus. Le cumul utilise les secondes écoulées depuis minuit
en Europe/Zurich et s’arrête au dernier relevé applicable. Le compteur
Solarman du jour peut fournir la production totale indépendamment.
En cas de lacune, les barres montrent le détail et le sous-total sur les
périodes couvertes, avec le total du jour affiché séparément s’il
est disponible. Les parts inconnues s’affichent sous la forme « — ».
En Diagnostic, consulter la couverture et la date du dernier relevé.

## Retour arrière vers Alpha.32

Demander ARRÊT, arrêter l’application et sauvegarder intégralement /data.
Restaurer le code Alpha.32 de la même application sans désinstaller celle-ci.
Conserver les bases et préférences récentes. La table du bilan est additive
et peut rester dans SQLite. Vérifier ARRÊT, les réglages et l’historique avant
toute reprise.
