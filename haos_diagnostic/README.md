# Surplus PV — Home Assistant OS 1.0.0-alpha.52 (courbes historiques et diagnostic)

**Alpha.53 — bilans énergétiques quotidiens.** Au premier relevé valide de la journée à la température de confort ou au-dessus, les bargraphes « Énergie de confort » et « Production photovoltaïque » se figent jusqu’à minuit (Europe/Zurich). Le sélecteur « Jour » retrouve les bilans enregistrés et leur heure de capture. Les jours sans bilan ne sont pas reconstitués. Les mesures et la régulation restent actives.

Alpha.52 (distribution expérimentale ARM64) : courbes historiques avec plages 6/24/48 h, vues empilée et superposée, curseur et zoom. Le diagnostic de répartition indicative explique les données manquantes (#103). La température du boiler s’affiche à partir de nouveaux relevés valides, sans rétrocalcul. Régulation, rampes, DAC, heartbeat et protections inchangés. Démarrage du service et reprise de l’historique vérifiés en ARM64 émulé ; installation par un Supervisor HAOS complet et essais sur matériel non vérifiés. Sauvegarder l’application avant la mise à jour ; retour Alpha.51 avec la sauvegarde.

Alpha.51 — 02.12.2026 : les estimations graphiques du bilan utilisent les périodes communes PV/réseau/demande boiler, y compris arrêt et appoint. Les lacunes restent non attribuées. Demande non mesurée ; priorité PV aux autres usages. Bilan strict, régulation, confort, rampes, DAC, heartbeat et SQLite inchangés. Candidat expérimental : 4 tests ciblés isolés réussis ; CI intégrale, navigateur et installation HAOS ARM64 non vérifiés. Sauvegarder avant mise à jour ; retour Alpha.50. Aucune validation électrique ni autorisation d'activation physique.

## Alpha.50 — courbe manuelle au-delà de 6 kW ; calibrage automatique retiré

La courbe mesurée `power_curve_points` peut couvrir jusqu'à **6 500 W** en
entrée, tout en maintenant **`max_power_w` à 6 000 W maximum**. La commande
AUTO pour un objectif de 6 000 W est interpolée dans la courbe et ne demande
pas 20 mA si la courbe mesurée indique 6 120 W à 20 mA.

Pour les observations du propriétaire du 30.11.2026, après soustraction de
280 W de consommation de fond (une mesure à 286 W indique une variation de
quelques watts), la proposition **manuelle, non appliquée** est :

`[[0,4],[138,5.6],[870,8],[3670,12],[5780,16],[6120,20]]`

La position MANUEL 0 % commande 0 mA ; `[0,4]` est une extrapolation non
mesurée, à vérifier si une commande près de zéro doit être précise.
L'utilisateur doit saisir les couples dans la configuration Supervisor et
confirmer `power_curve_confirmed` séparément après revue indépendante.
Le logiciel ne calibre ni ne valide automatiquement la courbe.

Les commandes, paliers et rapports du calibrage automatique nocturne
introduits en Alpha.45–49 ont été supprimés de cette livraison. L'interface
Diagnostic n'offre plus cette séance ; les API correspondantes répondent
404/405. Le fichier historique de rapport `/data` n'est pas effacé.
Le tableau de diagnostic de courbe et l'historique DAC restent disponibles.

Ne pas modifier les paramètres de heartbeat, de rampe ou de confort lors de
la mise à jour. Faire une sauvegarde de l'add-on et `/data`, puis mettre à
jour sans désinstaller le slug. Retour Alpha.49 avec `/data` sauvegardé si
nécessaire. Ce paquet est **développé / simulé** : aucune validation HAOS
aarch64 ni sécurité électrique B01–B10 n'est revendiquée.

## Mise à jour Alpha.49 — attente Pi sans verrouillage heartbeat

Sur retour du propriétaire du 30.11.2026, Alpha.48 pouvait arrêter les
mesures « Rapport Pi trop ancien » avec une limite supplémentaire de 45 s,
puis verrouillait le heartbeat GPIO sur **tout** abandon, même lorsque le
DAC revenait correctement à zéro. Alpha.49 retire ces deux blocages :

- Pi est exploitable selon le délai **gPlugK déjà configuré** (60 s par
  défaut). S'il tarde pendant une phase OFF, l'outil attend un rapport
  récent sans déclencher de chauffe ; si Pi manque pendant ON, il demande
  immédiatement zéro et termine la séance comme interrompue.
- Un abandon volontaire, une panne de relevé ou une fin normale ne désarme
  plus le heartbeat **si la demande zéro au GP8600 est acquittée**. Il n'y
  a pas de reprise AUTO ni de réarmement implicite du mode de chauffe.
- Le watchdog conserve sa fonction de coupure en défaut matériel : un échec
  I²C de zéro, un problème watchdog ou des tâches critiques défaillantes
  entraînent toujours les protections et une intervention indépendante.
- Délai OFF 240 s et durée totale maximale 60 min, ON toujours 120 s et
  navigateur toujours soumis à son bail de 20 s.

Sauvegarder l'add-on et `/data` avant mise à jour, installer Alpha.49 sans
désinstaller le slug. Aucun essai terrain ni validation électrique B01–B10
n'est apporté par cette livraison ; contrôler le retour à zéro réel avant
de refaire un calibrage. Retour Alpha.48 avec `/data` sauvegardé en cas
de problème.

## Mise à jour Alpha.48 — correctif de diagnostic

Le calibrage de la courbe DAC n'exige désormais **aucun capteur SolarMan** :
la variation d'import gPlugK entre des périodes OFF/ON/OFF fournit la seule
estimation de puissance. Le propriétaire confirme lui-même l'absence de
production solaire pendant toute la séance. Si cette hypothèse est fausse,
la courbe estimée peut être erronée ; elle n'est ni mesurée directement ni
appliquée automatiquement. Sans mesure Pi récente, ou si Po n'est pas nul,
la séance reste refusée ou arrêtée.

En mode Diagnostic, le panneau est placé en tête de « Commande Boiler ».
Une synchronisation renforcée évite que le cadre intégré conserve l'affichage
Normal lorsque le reste de la page passe en Diagnostic, ou inversement.
Ce correctif d'affichage reste à vérifier sur le téléphone du propriétaire.

Tous les contrôles de température, watchdog réel, ARRÊT, confirmation
manuelle, surveillance du navigateur et limites de durée sont inchangés.
AUTO, rampes et confort restent intacts. Faire une sauvegarde de l'add-on et
de `/data` avant installation. Retour Alpha.47 avec sauvegarde de `/data` si
une régression est constatée. Aucun essai électrique matériel n'a été mené.

## Mise à jour Alpha.47 — heure libre (remplace Alpha.46)

Le panneau de calibrage supervisé est désormais **disponible à toute heure**.
La restriction locale 22 h–05 h a été retirée du lancement et du suivi :
franchir 05 h n'arrête plus une séance. En revanche, **la production PV doit
toujours être mesurée nulle**, avec un relevé SolarMan récent et fiable
(tolérance technique : au plus 20 W). Aucun palier n'est lancé si le PV
est actif ou si sa mesure est absente/périmée. Les contrôles Pi/Po,
stabilité des autres charges, température, watchdog réel, ARRÊT préalable,
confirmation manuelle, surveillance du navigateur et limites de 120 s
par palier ON / 35 min par séance restent inchangés.

Sauvegarder l'application et `/data`, puis mettre à jour l'add-on existant.
Le rapport reste indicatif et la courbe proposée n'est pas appliquée. Aucun
essai sur matériel HAOS n'a été fait ; vérification électrique indépendante
et réserves B01–B10 non closes. Retour possible à Alpha.46 avec la sauvegarde
de `/data` après arrêt et vérification matérielle.

## Mise à jour Alpha.46 (remplace Alpha.45)

Même procédure de mise à jour, avec sauvegarde complète de `/data`.
Le démarrage demande maintenant une **séquence watchdog réelle complète**
et des tâches récentes. Un arrêt anticipé met le watchdog externe en défaut ;
une fin normale retire sa permission GPIO. Après contrôle de l'arrêt
matériel, réarmer explicitement le watchdog avant de retourner à AUTO.
La barre d'alerte du pilotage s'efface lorsque la séance se termine.
**Ne pas utiliser Alpha.45 pour un essai terrain : Alpha.46 le remplace.**

## Mise à jour Alpha.45 — calibrage nocturne (historique, optionnel)

Sauvegarder **l'add-on et `/data` avant la mise à jour**, puis sélectionner
« Mettre à jour » dans la boutique Home Assistant OS ; conserver le slug
`surplus_pv_diagnostic`. Vérifier `1.0.0-alpha.45` et les consignes de confort.
La commande AUTO déjà réglée n'est pas modifiée par cette version.

Le nouveau panneau se trouve dans **Commande Boiler → affichage Diagnostic →
Calibrage nocturne automatique de la courbe DAC**. Il est désactivé tant que
l'utilisateur ne choisit pas **ARRÊT**, n'accepte pas l'import du réseau et
ne confirme pas la stabilité des autres usages. Entre 22 h et 05 h (Zurich),
les paliers 10/25/50/75/100 % sont mesurés par comparaison des importations
gPlugK avant/pendant/après. Conserver l'écran au premier plan. Un relevé
Solarman à 0 W récent, une température boiler fiable, un watchdog GPIO réel
et une marge thermique de 8 °C sont obligatoires. Les paliers 100 % demandent
également `max_power_w = 6000` dans la configuration existante. Défaillance ou perte de
surveillance : demande de retour zéro et arrêt ; cela ne prouve pas une
coupure physique. L'outil n'est pas disponible si la configuration empêche
ces vérifications.
La séance coupe également la permission du watchdog externe en fin normale
et la met en défaut si elle est interrompue : réarmer le watchdog selon la
procédure existante après vérification matérielle, avant de relancer AUTO.

Le rapport se télécharge en JSON et reste dans `/data`. Les puissances
obtenues sont **indirectes**, dépendantes de la stabilité du reste de la
maison, et proposées sans application : vérifier indépendamment la courbe
avant de la reporter dans les options de l'add-on. L'ancienne courbe n'est
jamais remplacée et aucune autorisation de sécurité n'est donnée par le
calcul. En cas de régression, arrêter matériellement, sauvegarder les traces
et revenir à Alpha.44 **avec la sauvegarde de `/data`**.

État : **développé et simulé**, non testé sur matériel ni validé pour
intégration électrique. Voir `DOCS.md` et le dossier de validation.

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

**Correctif Alpha.44 :** avec 11 intervalles acceptés mais seulement 1,8 min
couverte le 30.11.2026, Alpha.43 affichait trois segments « 0,0 kWh » alors
que le PV Solarman indiquait 0,8 kWh sur la journée. Désormais, les barres
choisissent le **scénario indicatif journalier** quand un cumul strict complet
n'existe pas, même si quelques intervalles stricts ont été validés. Ces
intervalles restent affichés en diagnostic, sans couvrir le reste du jour.
Pour des parts de moins de 0,1 kWh, l'interface affiche les Wh pour éviter
un arrondi à zéro. La répartition reste explicitement **≈ hypothétique**.
Aucun changement des contrôles AUTO/comfort, de la sécurité, des critères
du bilan ni des données persistantes. Retour Alpha.43 après sauvegarde.

**Nouveauté Alpha.43 :** si la répartition stricte est indisponible,
les deux barres affichent une hypothèse graphique marquée **≈** à partir de
la production journalière Solarman, de l'injection gPlugK intégrée sur les
seuls relevés couverts, et des commandes de chauffe journalisées sans
extrapoler les lacunes. La part « PV vers boiler » est un **plafond
hypothétique**, pas une consommation mesurée ni même une attribution probable.
Le reste de la demande boiler est d'origine inconnue (il n'est pas identifié
comme réseau) ; les autres usages peuvent inclure une part significative du PV.
Lorsque l'export manque ou que les périmètres se contredisent, la partie
concernée reste « non ventilée ». Le compteur de refus, l'historique strict,
les critères de cohérence, les sorties, la régulation, le confort et les
préférences restent inchangés. Alpha.43 est **développée / simulée** ;
vérification HAOS aarch64 à réaliser, avec retour Alpha.42 après sauvegarde.

**Nouveauté Alpha.42 :** panneau de comparaison différentielle purement
passive sous le diagnostic en watts Alpha.41. Il compare deux périodes de
demande DAC stable, à deux relevés PV/réseau distincts chacune : variation
de puissance commandée contre variation de consommation totale `PV + Pi − Po`,
écart, ratio indicatif, horodatages et motifs d'attente. Le code ne commande
pas de changement pour provoquer des données. Il n'en déduit aucune mesure
directe du boiler et ne corrige aucun bilan refusé. Les rampes et le confort
restent inchangés, ainsi que le seuil de cohérence. En cas de régression,
restaurer Alpha.41 et `/data` sauvegardé ; voir DOCS.md.

**Nouveauté Alpha.41 :** sous le bilan PV en affichage Diagnostic, un bloc
« Puissances du dernier bilan incohérent (W) » affiche les watts PV, Pi, Po,
boiler et le calcul explicite des autres usages. Il identifie une valeur
négative pour les autres usages ou une injection supérieure à la production PV
au moment du rejet `BALANCE_INCONSISTENT`. Le bouton de copie sans jeton inclut
ces chiffres pour faciliter l'analyse du périmètre des mesures et du DAC.
Le boiler reste **estimé** si aucun compteur dédié n'est configuré.
Le logiciel conserve exactement les refus Alpha.40 : aucune hausse de
tolérance, aucune commande supplémentaire et aucun réglage modifié.
Consulter DOCS.md pour le retour arrière vers Alpha.40 après sauvegarde /data.

**Nouveauté Alpha.40 :** le bilan utilise une copie de la commande DAC confirmée
qui était active **avant** la correction AUTO déclenchée par un nouveau relevé
gPlugK. Ces événements réseau sont associés à des relevés PV de Solarman dans
une fenêtre historique de 30 s maximum, avec provenance « estimation » si les
mesures sont séparées de plus de 15 s. Une fenêtre trop éloignée, une commande
non confirmée ou des données incohérentes restent non couvertes. Aucun
changement de consigne, de rampe ou d'appoint confort ; Alpha.39 reste le
retour arrière après sauvegarde complète. Résultat terrain non encore confirmé.

**Nouveauté Alpha.39 :** si Po (injection) est frais, Pi inactif et à zéro
peut conserver un ancien horodatage sans bloquer l'attribution énergétique.
Réciproquement pour un import Pi frais et un Po à zéro. L'interface distingue
ce zéro déduit d'une mesure fraîche. Si la puissance DAC commandée évolue,
l'intervalle n'est utilisé que depuis l'ACK confirmé, s'il peut être borné.
Ce bilan est une estimation, pas un compteur physique du boiler. Consulter
le panneau « Bilan PV — diagnostic de répartition » ; un essai sur le Pi reste
nécessaire. Aucun réglage de rampe, correction fine ou confort n'est modifié.

Alpha.37 conserve, dans le suivi AUTO du surplus, une montée de 1 000 W et
une descente de 3 000 W maximum par nouveau relevé gPlugK et une bande morte
de 150 W. Dans **Affichage : Diagnostic**, le panneau « Rampe AUTO » permet
de saisir séparément une montée de 100 à 3 000 W et une descente de 100 à
6 000 W par *nouveau* rapport de compteur, puis de cliquer sur « Enregistrer ».
Les valeurs des rampes sont conservées au redémarrage et s'appliquent au prochain rapport
valide, sans redémarrage. Exemple exploratoire plus doux : 500 W / 1 500 W ;
ne modifier les valeurs que dans le cadre d'une recette supervisée. Une
importation importante peut imposer une baisse plus rapide que ce réglage.
Le cycle d'appoint confort n'est pas modifié. **Cette version reste
expérimentale : pas de chauffe réelle avant validation indépendante.**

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

Les deux canaux réseau et tous les capteurs associés doivent être récents,
avec au plus 15 secondes entre le plus ancien rapport et le plus récent.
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
