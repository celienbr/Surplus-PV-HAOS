# Surplus PV — Canal de distribution Home Assistant OS

## 1.1.8 • Diagnostic des bilans figés

Les nouveaux bilans figés peuvent conserver les agrégats diagnostiques disponibles lorsque la télémétrie facultative est activée. La part non attribuée distingue un reliquat observé sur des intervalles qualifiés et un motif indéterminé. Les calculs et les anciens bilans restent inchangés.

**Mise à jour** — Sauvegarder l’application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.7 • Diagnostics facultatifs de couverture

La télémétrie facultative ajoute des exemples bornés de prévisions et de relevés PV/réseau, ainsi que les énergies et durées des intervalles de bilan qualifiés. Les périodes inconnues ne sont pas extrapolées. Les calculs de bilan et les commandes restent inchangés.

**Mise à jour** — Sauvegarder l’application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.6 • Diagnostics de prévision et autoconsommation

Le mode Diagnostic distingue les prévisions du jour et du lendemain, leur âge et la couverture horaire. Il précise aussi les motifs et les âges connus lorsque l’autoconsommation instantanée est indisponible. Les données absentes restent distinctes de zéro. Les calculs du bilan et les commandes sont inchangés.

**Mise à jour** — Sauvegarder l’application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.5 • Diagnostic du bilan boiler

Le diagnostic distingue les intervalles acceptés, leurs bornes et la provenance des observations, y compris lorsque la convention comptable PV absente ou périmée s’applique. Les origines non établies restent non attribuées. Le calcul des énergies et les bilans déjà figés sont inchangés.

**Mise à jour** — Sauvegarder l’application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.4 • Jauge et vues par défaut

L’accueil ouvre sur Maintenant. La jauge de demande instantanée reste visible dans Par jour et Maison. Les courbes s’ouvrent empilées avec la température du boiler. Les choix de vue restent conservés dans l’onglet pendant sa session.

**Mise à jour** — Sauvegarder l’application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.3 • Courbe manuelle et demande du boiler

Surplus PV reste expérimental sur Home Assistant OS ARM64.

- La courbe conserve la demande nominale MANUEL et signale les lacunes. Cette demande n'est pas une mesure de puissance ni un compteur d'énergie.
- La jauge de la carte Boiler affiche la demande instantanée sur une échelle de 0 à 6 kW. Une valeur indisponible reste distincte de zéro.
- L'écran Énergie indique le dernier compteur journalier Solarman connu et présente les bilans avec des informations simplifiées. Le diagnostic distingue l'état logique d'un échange I²C effectivement observé.

**Mise à jour** — Sauvegarder l'application et ses données avant de choisir « Mettre à jour » dans Home Assistant. En cas de régression, restaurer la sauvegarde précédente. Les essais sur doubles ne constituent pas une validation sur installation physique.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

## 1.1.2 • Affichage réseau et pictogrammes

Surplus PV reste expérimental sur Home Assistant OS **ARM64**. La configuration et les protections de 1.1.1 sont conservées.

- **Énergie** — Import et injection réseau sont affichés à partir des mesures gPlugK qualifiées, même sans production PV disponible. Un canal non vérifiable reste indisponible.
- **Maison** — Une consigne manuelle acceptée et un acquittement DAC récent sont indiqués séparément. La chauffe physique reste non vérifiée. Les défauts et refus restent visibles.
- **Ergonomie** — Les pictogrammes des entrées sont rétablis, les soleils sont jaunes et le boiler représente l’eau chauffée, en clair et sombre.

**Mise à jour** — Sauvegarder l’application et ses données. Lorsque Supervisor propose 1.1.2, utiliser « Mettre à jour » sur l’application existante. Conserver la configuration et vérifier la version et les alertes dans Système. En cas de régression, restaurer la sauvegarde de 1.1.1. La mise à jour habituelle passe par ce dépôt ; le ZIP joint permet de vérifier les sources.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

Les essais sur doubles et en émulation ARM64 ne constituent pas une validation sur installation physique.

## 1.1.1 • Parcours mobiles

Cette version conserve la configuration de 1.1.0, les droits et les protections. Surplus PV reste expérimental sur Home Assistant OS **ARM64**.

- **Énergie** — Glisser sur le paysage pour changer de jour. « Maintenant » indique les flux en kW. Un bilan figé reste daté et les apports dont l’origine est inconnue restent séparés.
- **Maison** — Les modes du boiler sont accessibles directement. Ouvrir les réglages, Première douche, Confort du soir ou le plan dans un tiroir. La mémorisation ne constitue pas une commande active. Le lave-linge, si configuré, permet de calculer un horaire sans envoyer de commande.
- **Courbes** — La vue initiale superpose 24 h de mesures. Toucher pour lire, pincer pour zoomer, ouvrir Séries ou le tableau. Dans Archives et exports, choisir la période, les données et le format avant d’utiliser « Exporter le CSV ».
- **Système** — Consulter l’état et les entrées, choisir le thème ou activer Diagnostic pour les réglages fins et le journal. Le bouton de diagnostic en haut permet de quitter ce mode.

Pour revenir à l’écran précédent, fermer le tiroir avec la croix, faire glisser sa poignée vers le bas ou utiliser le retour du navigateur.

**Mise à jour** — Sauvegarder l’application et ses données avant de sélectionner « Mettre à jour » dans Supervisor lorsque la version 1.1.1 apparaît. Conserver les réglages, puis vérifier la version et les alertes dans Système. En cas de problème, restaurer la sauvegarde de 1.1.0. La mise à jour habituelle passe par ce dépôt. Le ZIP joint permet de vérifier les sources.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique](haos_diagnostic/CHANGELOG.md)

Les vérifications sur doubles et en émulation ARM64 ne constituent pas une validation physique.

## 1.1.0 • Interface mobile

Surplus PV reste une application expérimentale pour Home Assistant OS sur **ARM64**. La version 1.1.0 réorganise les écrans sans modifier la régulation, les protections, les droits ni les réglages de la version 1.0.0-alpha.80.

- **Énergie** regroupe le bilan solaire et le confort à la date sélectionnée. « Maintenant » garde les flux instantanés séparés. L’import est indiqué en jaune et l’injection en vert, avec des libellés et le signe du réseau sur les courbes.
- **Maison** donne accès au boiler, à Première douche, au confort du soir et au lave-linge si configuré. La carte du lave-linge reste en lecture seule.
- **Courbes** réunit historique, prévisions, archives et téléchargements CSV.
- **Système** regroupe les entrées, l’état de l’application et les préférences. Choisir le thème clair, sombre ardoise ou automatique. Activer Diagnostic pour les détails et les journaux.

**Mise à jour depuis ce dépôt** — Faire une sauvegarde de l’application et de ses données. Une fois la version 1.1.0 proposée par Supervisor, utiliser « Mettre à jour » sur l’application existante. Conserver la configuration. Vérifier ensuite la version et les alertes dans Système. En cas de régression, restaurer la sauvegarde de la version précédente. Le ZIP accompagne le code source. La mise à jour habituelle passe par ce dépôt.

[Guide de l’application](haos_diagnostic/DOCS.md) · [Historique des versions](haos_diagnostic/CHANGELOG.md)

Les essais sur doubles et sous émulation ARM64 ne constituent pas une validation sur installation physique.

## Notes des versions antérieures

**Alpha.54 — télémétrie sortante optionnelle (expérimentale, ARM64).** Aucun changement de réglage de chauffe ou de protection. Les diagnostics peuvent être envoyés au dépôt privé de télémétrie prévu pour ce projet, sans port entrant ni jeton Home Assistant. Tout envoi est désactivé par défaut. Les autres installations doivent garder l’export désactivé. Sauvegarder Surplus PV avant la mise à jour et laisser l’export désactivé pendant le premier essai. Vérification cloud, pas de recette sur l’installation réelle.


**Alpha.53 — bilans énergétiques quotidiens.** Au premier relevé valide de la journée à la température de confort ou au-dessus, les bargraphes « Énergie de confort » et « Production photovoltaïque » se figent jusqu’à minuit (Europe/Zurich). Le sélecteur « Jour » retrouve les bilans enregistrés et leur heure de capture. Les jours sans bilan ne sont pas reconstitués. Les mesures et la régulation restent actives.

Alpha.52 (distribution expérimentale ARM64) : courbes historiques avec plages 6/24/48 h, vues empilée et superposée, curseur et zoom. Le diagnostic de répartition indicative explique les données manquantes (#103). La température du boiler s’affiche à partir de nouveaux relevés valides, sans rétrocalcul. Régulation, rampes, DAC, heartbeat et protections inchangés. Démarrage du service et reprise de l’historique vérifiés en ARM64 émulé ; installation par un Supervisor HAOS complet et essais sur matériel non vérifiés. Sauvegarder l’application avant la mise à jour ; retour Alpha.51 avec la sauvegarde.

Alpha.51 — 02.12.2026 : les estimations graphiques du bilan utilisent les périodes communes PV/réseau/demande boiler, y compris arrêt et appoint. Les lacunes restent non attribuées. Demande non mesurée ; priorité PV aux autres usages. Bilan strict, régulation, confort, rampes, DAC, heartbeat et SQLite inchangés. Candidat expérimental : 4 tests ciblés isolés réussis ; CI intégrale, navigateur et installation HAOS ARM64 non vérifiés. Sauvegarder avant mise à jour ; retour Alpha.50. Aucune validation électrique ni autorisation d'activation physique.

Version **1.0.0-alpha.50** — la saisie MANUELLE d'une courbe puissance/courant
accepte désormais des points mesurés jusqu'à **6 500 W**. Le plafond des
consignes AUTO demeure **6 000 W** : une courbe se terminant à 6 120 W donne
une consigne interpolée d'environ 18,59 mA pour 6 000 W. Aucun watt au-delà
de 6 000 W n'est demandé automatiquement ; les mesures/estimations peuvent
dépasser ce plafond nominal.

Le module de **calibration automatique supervisée** est entièrement retiré :
interface, script navigateur, routes HTTP, moteur de paliers et génération de
rapports. La saisie `power_curve_points` et sa confirmation manuelle restent
disponibles dans la configuration du module. Historique `/data` antérieur
conservé sans suppression ; anciennes versions/documentations préservées.
Pas de changement des protections DAC/watchdog, rampe, régulation fine ou
confort. Sauvegarder `/data` avant la mise à jour ; retour Alpha.49 possible.

Version 1.0.0-alpha.49 — issue source #100 : ne plus arrêter le heartbeat
après un abandon ordinaire du calibrage. Après commande DAC à zéro acquittée,
le watchdog reste actif, sans redémarrage de l'application ni reprise AUTO.
Une erreur de zéro I²C reste un défaut verrouillé. La fraîcheur Pi s'aligne
sur le seuil gPlugK configuré (60 s par défaut, au lieu de 45 s imposées) ;
un Pi tardif en phase OFF conduit à patienter sans chauffer. Pendant ON,
la perte de Pi impose l'arrêt de la chauffe. Attente OFF jusqu'à 240 s,
séance jusqu'à 60 min ; palier actif limité à 120 s et navigateur surveillé
toutes les 20 s. Les autres modes et calculs ne changent pas. Sauvegarder
`/data` avant mise à jour ; retour Alpha.48 + sauvegarde si nécessaire.

Version 1.0.0-alpha.48 — correctif de diagnostic lié aux issues source #97
et #99 : calibrage supervisé **sans dépendance au compteur SolarMan**. Le
propriétaire confirme personnellement l'absence de production solaire ;
les fluctuations d'import du compteur gPlugK servent seules au calcul des
paliers OFF/ON/OFF. Le panneau est accessible en haut de « Commande Boiler »
en mode Diagnostic et l'affichage de son cadre suit explicitement le mode
Normal/Diagnostic. Le watchdog, la sonde, Pi récent, Po nul, les commandes
ARRÊT et les délais restent contrôlés. La courbe reste indicative, sans
application automatique. Le test visuel HAOS/mobile et la sécurité électrique
réelle restent à valider ; sauvegarder `/data` et conserver Alpha.47 pour un
retour arrière.

Version 1.0.0-alpha.47 — le calibrage de la courbe DAC peut être lancé **à
toute heure**, sans blocage entre 05 h et 22 h. Le capteur SolarMan doit
toujours fournir une mesure récente de production PV nulle (tolérance 20 W).
La confirmation explicite, l'import réseau accepté, la stabilité de la maison,
le watchdog matériel, la surveillance navigateur, la sonde boiler et toutes
les limites de durée restent exigés. Il ne s'agit pas d'une validation de
sécurité électrique ; aucun essai matériel n'a été exécuté. Retour Alpha.46
avec sauvegarde de `/data` si nécessaire.

Version 1.0.0-alpha.46 — finalisation de l'arrêt physique demandé à la fin
du calibrage Alpha.45. Un abandon met désormais le watchdog externe en
défaut ; une fin normale demande également l'arrêt des impulsions GPIO.
Le démarrage attend une séquence watchdog complète, avec tâches récentes.
Réarmer explicitement le watchdog après contrôle matériel avant de revenir
à AUTO. **Alpha.45 est remplacée par Alpha.46 pour les essais terrain.**
Les essais restent seulement logiciels et simulés, sans preuve de coupure
électrique réelle ni réception B01–B10.

Version 1.0.0-alpha.45 — **calibrage nocturne supervisé et expérimental**
dans Diagnostic → Commande Boiler. Sur demande explicite, l'outil compare
l'import gPlugK avant, pendant et après cinq paliers GP8600. Une surveillance
active du navigateur, le watchdog réel, un relevé de température valide et
un relevé SolarMan nul sont requis ; ARRÊT/manuel/AUTO demeurent exclusifs.
La proposition de courbe est enregistrée dans `/data`, mais n'est **jamais
appliquée automatiquement**. Le calcul reste une estimation indirecte, pas
une mesure du courant SSR ni une réception électrique. La régulation AUTO,
le confort et les barres Alpha.44 demeurent inchangés. Développé et simulé,
pas testé sur le Raspberry Pi de l'utilisateur ; sauvegarde et retour à
Alpha.44 prévus avant tout essai. Voir `docs/40_VALIDATION/ALPHA45_CALIBRAGE_NOCTURNE.md`.

Version 1.0.0-alpha.44 — priorité des estimations journalières face à des
intervalles stricts trop partiels, sur la base d'Alpha.43. Aucune sortie physique, valeur de régulation ou
condition d'acceptation du bilan n'est modifiée par cette version.
Le propriétaire a confirmé le 29.11.2026 que la régulation fonctionnait, que le
boiler était raccordé et que ses vérifications de sécurité avaient été effectuées.
Ce retour d'exploitation ne remplace pas les justificatifs de conformité à
rapprocher des réserves documentaires B01–B10.
Conserve les acquisitions gPlugK et Sofar optionnelles.
Dépôt : https://github.com/celienbr/Surplus-PV-HAOS

Pour une application déjà installée depuis ce dépôt, utiliser Mettre à jour
après sauvegarde, sans réinstallation. Lire haos_diagnostic/DOCS.md pour la
sauvegarde, les vérifications et le retour arrière. Les anciennes installations
locales ne sont pas à migrer dans le cadre de cette livraison.

Alpha.44 conserve les **intervalles stricts acceptés dans le diagnostic**,
mais affiche le scénario journalier indicatif dans les deux barres lorsqu'un
cumul strict complet est indisponible. Une poignée de minutes couvertes ne
masque donc plus la production PV du jour. Les valeurs inférieures à
0,1 kWh sont présentées en Wh pour éviter plusieurs « 0,0 » trompeurs.
Le scénario reste hypothétique (≈), et la régulation demeure inchangée.
Retour Alpha.43 avec sauvegarde de `/data` en cas de régression.

Alpha.43 propose une répartition **graphique approximative et explicitement
hypothétique** lorsque le bilan strict est vide : cumul des demandes boiler
sur les seuls intervalles journalisés, injection gPlugK sur les seuls
intervalles couverts, production journalière Solarman. La part PV vers le
boiler, si elle est chiffrable, est un **plafond possible** calculé après
injection, jamais une attribution mesurée ; les autres charges ne sont pas
identifiables. Les barres strictes priment sur cette estimation et les refus
restent affichés tels quels. Aucun essai PV supplémentaire n'est requis pour
installer ou vérifier l'interface. Retour Alpha.42 + sauvegarde de `/data`.

Alpha.42 ajoute en Diagnostic une comparaison indicative entre deux plateaux
de commande DAC stables, chacun appuyé sur deux relevés distincts et
valides PV/réseau. Elle montre les variations de commande, de consommation
totale `PV + Pi − Po`, leur écart et les conditions d'attente. L'outil ne
déclenche aucune transition DAC et ne prétend pas mesurer la puissance réelle
du boiler. Le logiciel et les préférences Alpha.41 sont conservés ; retour
Alpha.41 et `/data` via sauvegarde. Vérification propriétaire HAOS nécessaire.

Alpha.41 ajoute dans le panneau Diagnostic les watts PV, Pi, Po, réseau signé,
boiler (estimé DAC ou mesuré), autres usages et injection du dernier refus
`BALANCE_INCONSISTENT`, avec la date et l'inégalité observée. L'affichage et
la copie sans jeton n'assouplissent aucun garde du bilan. Avec le constat
terrain Alpha.40 (31 rejets de cohérence sur 38, synchronisation 9,8 s/30 s),
ces mesures permettront d'isoler la cause avant tout correctif. Statut
**développé / simulé**, vérification HAOS aarch64 nécessaire ; retour Alpha.40
par sauvegarde complète de `/data`.

Alpha.40 conserve les rampes asymétriques réglées en Alpha.36 et la
correction fine près de la cible d'injection réseau (40 W de bande morte,
gain 50 %, pas fin 100 W par nouveau relevé gPlugK par défaut).
Les trois paramètres sont réglables en affichage Diagnostic, avec mémorisation
indépendante dans /data. Le cycle de confort et les protections restent inchangés.
Une importation importante peut toujours forcer une baisse plus rapide.
Le panneau « Bilan PV — diagnostic de répartition » affiche la durée
couverte aujourd'hui, les horodatages Solarman/Pi/Po/DAC, les motifs de rejet
et leurs comptes depuis le démarrage ; copier le diagnostic n'inclut aucun jeton.
Alpha.39 admet le zéro non republié du sens de réseau inactif lorsque l'autre
sens est récent et le bilan réseau reste cohérent ; l'hypothèse apparaît dans
la provenance. Après un changement de consigne DAC confirmée, seule la portion
de temps postérieure à l'ACK peut être intégrée. Les lacunes et transitions
ambiguës restent exclues, et les énergies couvertes sont des estimations lorsque
la puissance boiler provient du DAC. Alpha.40 conserve la commande confirmée
**avant** chaque nouveau relevé gPlugK pour ce seul historique, puis rapproche
Solarman dans une fenêtre bornée à 30 s (15 s pour la mesure synchrone directe).
Les périodes de commande ambiguës restent exclues ; l'affichage précise qu'il
s'agit d'une estimation asynchrone. #85 reste à vérifier sur HAOS réel.

Ce dépôt ne contient ni schémas, BOM, archives privées, SQLite ou secrets.
