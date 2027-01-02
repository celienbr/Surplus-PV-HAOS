# 1.1.25 — Diagnostic des index réseau

- Ajoute des indications de lecture, unité, fraîcheur et archivage des index import et injection ; aucune cause terrain n'est présumée.
- Présente la dernière période valorisée et les tarifs appliqués lorsqu'ils sont disponibles. La qualification sur installation reste nécessaire.

# 1.1.24 — Gains et coûts

- Présente les achats réseau, le solde gains/coûts et la facture variable nette comme deux indicateurs distincts, sur des périodes communes qualifiées.
- Réutilise les index cumulés d’import et d’injection, sans rétrovalorisation ; l’import ou le tarif manquant laisse les montants comparatifs indisponibles. Autoconsommation et autonomie restent estimatives et limitées aux périodes couvertes.
- Ajoute un diagnostic borné des sources d’index, sans relevés bruts. Qualification synthétique ; couverture terrain et retour arrière physique restent à vérifier. Frais fixes et taxes non renseignées exclus.

# 1.1.23 — Gains PV et provenance boiler

- Valorisation prospective à partir des index journaliers Solarman et gPlugK lorsque les bornes sont démontrées ; bilan figé compatible en repli estimé, périodes manquantes signalées.
- Restitution des tarifs enregistrés et distinction des tarifs actifs ou programmés. Les segments de commande acquittée conservent leur provenance aux transitions.
- Essais synthétiques ; couverture des index, affichage et retour arrière restent à vérifier sur l’installation. Aucune modification des protections ou du pilotage.

# 1.1.22 — Gains photovoltaïques

- Nouvelle vue Gains PV : valorisation des quarts qualifiés à partir de la configuration choisie, GO distinctes et reprise trimestrielle provisoire ou définitive selon éligibilité confirmée.
- Registre séparé du compteur de surplus existant ; tarif définitif OFEN appliqué sans modifier les kWh. Données absentes et couverture partielle restent signalées.
- Qualification sur données synthétiques ; la disponibilité des archives USB et la couverture réelle restent à vérifier sur l’installation. La valeur calculée n’est pas une facture.

# 1.1.21 — Tarif dynamique et conseil météo

Planification informative sur données locales et tarifs couverts. Le conseil météo reste en repli si la provenance ou la fraîcheur ne sont pas attestées. Confort et économies sont estimatifs. Qualification CI synthétique ARM64, FAT jetable et navigateur mobile en clair et sombre. La simulation complète et les échéances sont testées synthétiquement. Le test physique, le retour arrière terrain et la qualification du conseil météo restent à réaliser.

# 1.1.20 — Qualification de la télémétrie et des archives USB

- Dans Simulation, les tarifs locaux de reprise BKW sont présentés par quart et par heure avec le profil d’achat explicitement choisi ; les lacunes et jours suisses de 23 ou 25 heures restent visibles. Le prix de reprise ne comprend pas les GO ni le minimum légal et le contrat n’est pas présumé. Plein Soleil dynamique n’est pas disponible.

- L’export télémétrique privé existant, lorsqu’il est déjà activé et autorisé, inclut des lots bornés de télémétrie native archivés sur la clé USB associée ; il utilise la même file et le même dépôt privé. Les réglages déjà actifs sont conservés. Les prix BKW, secrets et identités techniques du support sont exclus.
- Le suivi par identifiant permet le rattrapage, avec limites de taille et compteurs de données exclues. Les imports non natifs et données purgées restent hors périmètre ; les fichiers trop volumineux ou invalides exigent une intervention. La limite du dépôt privé peut interrompre l’export.
- Les diagnostics distinguent l’acquisition BKW, son cache et l’archivage USB. Une nouvelle collecte sans USB exige la conservation vérifiée du cache précédent dans l’historique local.
- Tests synthétiques uniquement à ce stade : clé physique, montage HAOS, réseau du Raspberry et retour arrière sur installation réelle restent à qualifier. La régulation et les protections ne sont pas modifiées.

# 1.1.19 — Simulation sur archives locales

- Simulation fondée sur les archives locales et les tarifs BKW disponibles, sans maquette fictive. La comparaison de batteries exige la confirmation volontaire de la topologie ; le boiler et la régulation restent inchangés.
- Profils BKW sélectionnés explicitement : 2026 et 2027 selon l’année suisse. Les redevances locales 2027 suivent la dernière publication connue et restent à confirmer ; la reprise dynamique, les GO et le contrat ne sont pas présumés. Coûts indicatifs, sans frais fixes ni annualisation.
- Les archives sont lues par jour et par pages bornées. Les pages ne sont pas combinées : une journée peut rester partielle, et les périodes manquantes ne sont pas inventées. La restauration complète et le rejeu de plusieurs mois restent à réaliser.
- Tests synthétiques et qualification CI demandés ; essais du montage HAOS, de la clé réelle et retour arrière terrain non réalisés. Les réglages et archives existants ne sont pas migrés ni supprimés.

# 1.1.18 — Simulation BKW expérimentale

- La collecte locale du prix BKW de reprise pour Simulation est désactivée par défaut et peut être activée volontairement. Un réglage d’archivage USB existant est conservé lors de la mise à jour ; les versions locales peuvent être copiées vers un support associé et activé.
- Les prix d’achat contractuels, le réseau, les taxes et les garanties d’origine restent distincts et ne sont pas obtenus par cette collecte ; Plein Soleil Jura n’est pas implémenté. La reprise automatique porte sur sept jours et la jointure sur 31 jours au maximum.
- CI de qualification réussie sur la candidate précédente : paquet ARM64 natif, Chromium mobile 360/390, image FAT jetable et tests synthétiques. L’essai du montage HAOS et de la clé physique reste nécessaire ; aucune qualification terrain n’est revendiquée.
- Le format de configuration compatible 1.1.17 et la conservation de données témoins ont été vérifiés par des tests synthétiques. Un retour arrière complet sur HAOS n’a pas été effectué ; la version 1.1.17 ne relit pas le nouvel historique local.

# 1.1.17 — Simulation expérimentale

- Simulation isolée, cache tarifaire local et archivage USB volontaire désactivé par défaut.
- CI réussie : image ARM64 native, navigateur Chromium mobile, essais lecture/écriture sur image FAT jetable. La clé réelle et le montage HAOS restent à qualifier via le test volontaire avant activation ; la restauration complète de l’historique est à venir.

## 1.1.16

- #137 : Vacances utilise désormais la même ligne et le même panneau Navi que Consigne Auto et Réglages manuels. Dimensions, chevron, icône et présentation des champs harmonisés ; fermeture et saisies cohérentes avec les autres réglages. Aucune modification de la logique de vacances, de la régulation, de la sécurité ou de la télémétrie.

## 1.1.15

- #137 : volet Vacances replié par défaut dans Maison → Boiler, état visible même fermé, dates et actions accessibles à l’ouverture. Aucun changement de la logique de vacances, régulation, protections ou télémétrie.

## 1.1.14

- Mode Vacances : dates locales de départ inclus et retour exclu, dans Maison → Boiler. En AUTO, appoint réseau et Première douche suspendus pendant cette période ; surplus solaire autorisé jusqu’à la consigne Confort existante avec sonde fraîche. Retour automatique au calendrier normal. Arrêt reste Arrêt ; une session MANUEL est interrompue au départ, et MANUEL reste indisponible tant que Vacances est actif.
- #136 : télémétrie opt-in des agrégats de Production photovoltaïque (LIVE/FROZEN) et de Cumul, valeurs estimées et couverture, sans dates d’absence ni modification des archives antérieures.
- Protections thermiques matérielles et logiciel, seuils et heartbeat existants conservés. Le changement de calendrier est pris en compte par la boucle de garde ; ce n’est pas une coupure matérielle synchronisée à la milliseconde.
- Retour arrière : la version précédente ignore le fichier Vacances ; désactiver Vacances et effectuer le retour sous surveillance. Les historiques et réglages existants sont conservés.

## 1.1.13

- #135 : onglet Énergie → Cumul, registre indépendant persistant des kWh de surplus explicitement attribués aux consommateurs pilotés (boiler à ce stade).
- Économies estimées en CHF, différentiel achat-vente réglable dans Système → Économies, sans réécriture des kWh ou des tarifs passés. Aucun historique inventé.
- Bilan de confort, régulation, protections, heartbeat et DAC inchangés.

# 1.1.12 — Répartition PV estimée

- Présentation estimée du boiler et des autres usages lorsque les données journalières sont suffisamment couvertes et comparables.
- Conservation des bilans précédemment figés et indication des périmètres différents.

# 1.1.11 — Origines boiler estimées

- Répartition estimée du boiler, provenance de surplus acquittée et repli réseau signalé.
- Conservation des bilans précédemment figés et détails du diagnostic facultatif.

# 1.1.10 — Courbe lissée au démarrage

- Choix de conversion monotone, appliqué au prochain démarrage surveillé, et comparaison des courbes dans Régulation.

# 1.1.9 — Diagnostic du secours thermique et autoconsommation

- Ajout de codes de diagnostic bornés pour l’admission du secours thermique, sans changement des conditions de sécurité ou de commande.
- Dans Maintenant, autoconsommation estimée si une seule voie réseau est récente et que la voie opposée a un zéro mémorisé, sous conditions de cohérence.

# 1.1.8 — Diagnostic des bilans figés

- Les nouveaux bilans figés conservent les agrégats diagnostiques qualifiés disponibles lorsque la télémétrie est activée.
- La part non attribuée distingue le reliquat observé sur des intervalles qualifiés et le motif indéterminé.
- Les calculs énergétiques et les anciens bilans restent inchangés.

# 1.1.7 — Diagnostics facultatifs de couverture

- L’export de diagnostic opt-in précise les prévisions et les couples PV/réseau observés, avec exemples bornés.
- Les intervalles de bilan qualifiés fournissent des énergies et durées réellement intégrées ; les périodes inconnues restent distinctes.
- Aucun changement des calculs de bilan, de la commande ou des protections.

# 1.1.6 — Diagnostics de prévision et autoconsommation

- En mode Diagnostic, les prévisions distinguent les états et âges des capteurs du jour et du lendemain, la couverture horaire et l’état A006.
- Le diagnostic de l’autoconsommation précise le motif d’indisponibilité et les âges et écarts de temps connus.
- Les données indisponibles restent distinctes de zéro. Les calculs de bilan et les commandes sont inchangés.

# 1.1.5 — Diagnostic du bilan boiler

- Le diagnostic des intervalles distingue les relevés, leur provenance et la convention comptable PV absente ou périmée.
- Les intervalles acceptés par convention sont comptés comme acceptés ; les relevés du diagnostic restent associés à leur tentative, y compris en cas de concurrence.
- Le calcul d’énergie et les bilans figés sont inchangés. Les origines non établies restent non attribuées.

# 1.1.4 — Jauge et vues par défaut

- Accueil ouvre Maintenant. La jauge de demande instantanée est également visible dans Par jour et Maison, avec un dégradé réparti sur toute l’échelle.
- Courbes ouvre en mode Empilées et inclut la température du boiler. Les choix explicites restent conservés dans l’onglet pendant la session.
- Régulation, configuration, protections et bilans inchangés.

# 1.1.3 — Historique manuel et bilans énergétiques

- Accueil : jauge de la demande instantanée du boiler sur 0–6 kW ; indication indisponible en absence de donnée valide.
- Courbes : consigne MANUEL nominale acceptée représentée dans l'historique, distincte de la puissance mesurée et de l'énergie estimée. Les lacunes et les périodes sans preuve restent inconnues.
- Énergie : dernier compteur journalier Solarman validé de la journée conservé avec son heure si le direct n'est plus exploitable. Bilan figé et barre ventilée inchangés.
- Lecture simplifiée des montants, des couvertures et du boiler hors barre en mode Normal ; les précisions de calcul et de période restent accessibles en Diagnostic.
- Diagnostic : distinguer le motif d'inhibition réseau et le résultat d'un échange I²C corrélé. Un ancien ACK n'est pas une preuve de chauffe ; une absence de preuve corrélée n'est pas un échec I²C.
- Régulation, protections, accès, stockage, options et paramètres inchangés.

# 1.1.2 — Affichage réseau et pictogrammes

- Énergie affiche les mesures réseau gPlugK validées et fraîches indépendamment de Solarman. Un canal périmé ou non vérifiable reste indisponible. Le réseau seul n’établit pas l’autoconsommation.
- Maison distingue l’acceptation de la consigne manuelle et l’acquittement I²C récent, corrélé à la commande. La chauffe physique reste non vérifiée ; les défauts et refus restent visibles.
- Pictogrammes des entrées rétablis, soleils jaunes et boiler représentant l’eau chauffée dans les thèmes clair et sombre.
- Régulation, protections, accès, stockage, configuration et parcours inchangés.

# 1.1.1 — Parcours mobiles et réglages en tiroirs

- Maison regroupe les modes du boiler, les consignes, les rendez-vous et le lave-linge en lecture seule. Les réglages mémorisés restent distincts de la commande active.
- Courbes s’ouvre sur 24 h superposées. Sélection des séries, tableau, archives et exports dans des tiroirs.
- Système rassemble état, diagnostic, apparence et entrées dépliables. Énergie distingue les puissances en kW et les bilans en kWh.
- Régulation, protections, accès, stockage et configuration inchangés.

# 1.1.0 — Énergie, Maison, Courbes et Système

- Navigation mobile à quatre onglets, thème sombre ardoise et bleu glacier, thème clair et choix automatique.
- Bilan solaire et confort du jour sélectionné regroupés. Flux instantanés distincts, import jaune et injection verte avec libellés.
- Commandes du boiler et lave-linge dans Maison. Apparence, entrées et diagnostic dans Système. Historique et exports dans Courbes.
- Aucun changement de régulation, d’accès, de stockage ou de configuration.

# 1.0.0-alpha.80 — Périmètre du bargraphe photovoltaïque (#115)

- Indiquer l’énergie réellement représentée par la barre fondée sur les index réseau, en distinguant l’heure de couverture de celle du compteur Solarman. Ne pas soustraire des totaux de périodes différentes.
- Conserver les enregistrements figés, le correctif #118 et le pilotage sans changement.

# 1.0.0-alpha.79 — Origine réseau du boiler (#118)

- Pour le bilan du boiler seulement, considérer Solarman indisponible ou périmé comme 0 W par convention. Afficher la part réseau estimée à partir des relevés réseau et de la puissance du boiler valides.
- Conserver séparément le bilan PV strict et les anciens bilans figés. L’export lit l’archive avant de demander le bilan en direct.
- Aucun changement du pilotage, du DAC, du thermostat ou du watchdog.

# 1.0.0-alpha.78 — Origine solaire en injection

- Avec topologie PV confirmée sans autre source locale, les fenêtres d’injection réseau prouvées et la puissance boiler acquittée peuvent qualifier une part solaire, sans attribuer la production totale.
- Les périodes non qualifiées restent inconnues ; les anciens bilans figés sont conservés.

# 1.0.0-alpha.77 — Bilan solaire du boiler

- Accueil présente séparément la part solaire attribuée au boiler lorsque les périodes ne sont pas comparables, y compris les petites valeurs en Wh.
- Le résumé diagnostique distingue une lecture Confort indisponible d’une réponse invalide et d’une archive indisponible ; aucune valeur manquante n’est inventée.
- L’origine reste inconnue lorsque les mesures PV ne permettent pas de la qualifier. Les anciens bilans ne sont pas réécrits.

# 1.0.0-alpha.76 — Première douche

- Ajouter un premier palier facultatif en AUTO, désactivé par défaut, avec heure, cible de sonde et autorisation réseau propres. Le palier du soir conserve ses réglages.
- Mémoriser l’atteinte de la journée et arrêter le premier appoint à l’atteinte ou à l’échéance. Le surplus peut continuer à servir le confort du soir.
- Distinguer en diagnostic la demande du premier palier et celle du soir sans modifier la mesure physique du boiler.
- Une température à la sonde ne garantit ni volume ni température au robinet. Sans sonde valide, le premier appoint est inhibé ; aucun secours sans sonde n’est ajouté pour ce palier.

# 1.0.0-alpha.75 — Secours Confort borné

- Après une première mesure réelle valide de la session, le secours Confort peut utiliser une référence de deux heures au maximum, sous les gardes existantes et dans la fenêtre prévue.
- La durée théorique à 6 kW tient compte des commandes acquittées depuis le relevé ; ces commandes ne mesurent pas l'énergie ni la température. Un historique insuffisant interdit le secours.
- Le heartbeat ne démarre qu'après une mesure fraîche de la session. Aucun secours sur température supposée.

# 1.0.0-alpha.74 — Confort, consigne MANUEL et diagnostic

- Confort indique la durée du boiler sans origine qualifiée. Un PV absent laisse sa part inconnue même lorsque le site importe.
- « Appliquer la consigne active » modifie la cible de la session MANUEL. « Mémoriser » conserve les valeurs de préparation. La saisie seule ne transmet aucune commande.
- Un cycle d’appoint interrompu par la sonde peut reprendre sur une nouvelle mesure valide avant la fin de sa fenêtre autorisée. Le panneau signale la pause et l’expiration.
- Le diagnostic optionnel enregistre une trace bornée des rapports, décisions, acquittements et changements d’état (schéma 2).

# 1.0.0-alpha.73 — attribution de l’appoint du boiler (#118)

- Le bilan Confort applique en appoint les mêmes contrôles d’attribution que pour les autres modes : estimation issue d’une consigne DAC acquittée et cohérente, relevés PV/réseau synchronisés et cohérents et topologie vérifiée. Un éventuel compteur dédié reste prioritaire.
- En l’absence de données qualifiées, l’origine reste inconnue. Une donnée reçue après le gel ne modifie pas le bilan. Les archives antérieures ne sont pas recalculées.
- Aucun changement des commandes de chauffe, de la régulation, du heartbeat ou des protections.

# 1.0.0-alpha.72 — origine du boiler et copie du bilan figé

- Accueil affiche séparément le solaire du boiler lorsque la barre utilise une autre série. Confort précise la portée de l’import réseau attribué.
- Le bouton de copie du diagnostic en direct conserve uniquement les dates, motifs reconnus et compteurs.
- La copie du bilan figé affiche les valeurs et la couverture du jour sélectionné. La note technique Pi/Po figure en mode Diagnostic.

# 1.0.0-alpha.71 — bilan figé et affichage MANUEL

- Le bilan de confort n’intègre que les données reçues au plus tard au moment du gel, même si une donnée tardive porte un horodatage antérieur. Les archives déjà figées restent inchangées.
- Après rétablissement de la communication, l’alerte de connexion du panneau Boiler disparaît. Les défauts DAC et les refus de commande continuent d’être signalés.
- Aucun changement dans la régulation, les commandes, le heartbeat ou les protections.

# 1.0.0-alpha.70 — bilans et périmètres

- Distingue les périodes qualifiées du total indépendant et du bilan PV du site.
- Préserve les archives existantes et les données non attribuées.

# Alpha.69 : numéro compatible et visible dans Accueil

- #119 : numéro ordonné après Alpha.67 par AwesomeVersion. Le numéro installé est affiché dans Accueil, y compris en mode normal.
- #118 : même calcul, même stockage et mêmes protections qu’Alpha.68.2.

# Alpha.68.2 : énergie du boiler et préparation ARM64

- #118 · Cumul indépendant sur mesure dédiée ou DAC acquitté, couverture explicite et part solaire commune à Accueil et Pilotage.
- Bilans figés au relevé de confort. Les observations temporaires sont enregistrées par lots et conservées 72 heures autour du fonctionnement courant.
- Candidate ARM64 en attente de décision de distribution.

# Alpha.67 : index réseau pour les bilans et fin programmée du lave-linge

- Accueil (#116) : un bilan par index gPlugK peut couvrir des trous de puissance si la mesure de production et les index sont exploitables sur la même période. Les parts connues sont conservées sur la couverture commune ; aucune énergie non mesurée n’est inventée. La barre précédente reste disponible en secours. Les instantanés déjà figés ne sont pas recalculés.
- Pilotage (#117) : programme sélectionné, durée, état et aperçu compact de la fin de lavage. Le blueprint actualisé applique une seule stratégie : priorité au surplus puis départ à l’heure limite avec appoint possible.
- Pour le départ réel, réimporter le modèle et lancer explicitement le script dans Home Assistant. La durée doit être confirmée (#114), même si la carte affiche une indication de Home Connect ; aucun délai Bosch n’est écrit.
- Version expérimentale ARM64. Ni commande du boiler, ni protections, ni régulation modifiées.

# Alpha.66 : une barre photovoltaïque et l’origine de l’énergie du boiler

- Accueil : une seule carte Production photovoltaïque, avec le direct et le bilan par jour. Boiler, autres usages, autoconsommation non attribuée et injection partagent la même barre.
- Les périodes d’attribution validées sont comptées une seule fois. Sur les autres périodes exploitables, l’autoconsommation reste non attribuée.
- Boiler : même quand la demande est estimée, les parts solaire et réseau vérifiables restent visibles avec leur couverture. Les anciens bilans ne sont pas modifiés. Pilotage et protections inchangés.

# Alpha.65 : bilan photovoltaïque indépendant du boiler

- Estime séparément l’autoconsommation et l’injection sur les périodes PV/réseau exploitables, même si la part du boiler est inconnue (#85).
- Affiche l’énergie réellement ventilée à côté du total Solarman distinct (#115). Aucun comblement des lacunes ni réécriture des journées figées.
- Régulation, protections et modèle de script lave-linge inchangés.

# Alpha.64 : durée automatique du programme de lavage

Le script Home Assistant lit la durée avant départ depuis Home Connect, sans écrire de délai chez Bosch. Pour un script Alpha.63 déjà installé, réimporter son modèle.

# 1.0.0-alpha.63 : lavage au surplus ou fin programmée

- Blueprint Home Assistant à importer séparément, en simulation par défaut. Le pilotage du boiler et la lecture Home Connect d’Alpha.62 ne changent pas.

# 1.0.0-alpha.62 : suivi Home Connect du lave-linge

- Nouvelle carte en lecture seule dans Pilotage. Aucun service Home Connect appelé et pas de changement à la régulation, aux protections ni aux bilans.

# 1.0.0-alpha.61 — accueil et bilans photovoltaïques par jour (#113)

Défilement continu, état de l’application compact dans Accueil, sélecteur de jour et bargraphes journaliers dans Accueil. Autoconsommation bleue, injection orange. Les bilans distinguent le boiler des autres usages quand le détail est enregistré, sans déduire de part par appareil. Préserve la barre grise d’Alpha.60.

# 1.0.0-alpha.60 — total photovoltaïque dans le bilan figé (#109)

Conserve l’accueil photovoltaïque d’Alpha.59 (#113). Dans Pilotage, un total PV connu mais non ventilable est affiché en gris dans le bargraphe, sans estimation de répartition. Le gel au confort et l’historique sont inchangés.

# 1.0.0-alpha.59 — accueil photovoltaïque (#113)

Nouvel accueil : production Solarman instantanée et compteur du jour, autoconsommation et injection synchronisées, solde non attribué. Pilotage, Entrée et Profil restent dans la navigation. Pas de régulation ni de pilotage de nouveaux appareils.

# 1.0.0-alpha.58 — correction de l’accueil (#112)

Le serveur fournit le script des cartes de l’accueil. Les cartes Pilotage utilisent à nouveau les mêmes mesures que la rubrique Entrée. Aucun changement de régulation ni de protection.

# 1.0.0-alpha.57 — accueil et courbes historiques

- Accueil : injection ou import réseau, état du boiler et température de confort d’un coup d’œil (#111).
- gPlugK : jaune pour l’import, vert pour l’injection. Lissage visuel sans modification des mesures ni interpolation des lacunes (#110).
- Le mode Diagnostic distingue les relevés inexploitables des interruptions d’archivage. La régulation et les protections restent inchangées.

# 1.0.0-alpha.56 — titres compacts et total PV au gel

Titres fixes dans les panneaux historiques ; axe gauche réduit (#108). Si le compteur PV est indisponible au gel, le dernier relevé journalier validé et horodaté avant le gel (maximum deux heures, même journée) peut être affiché séparément (#109). Aucune extrapolation, aucune modification des anciens bilans. Régulation et télémétrie inchangées.

# 1.0.0-alpha.55 — courbes et affichage des bilans

- Bilan figé : garder la dernière valeur confirmée du jour si sa lecture échoue (#104).
- Courbes : puissance demandée en trait continu, libellés fixes, lissage léger de Solarman et gPlugK ; valeurs brutes au curseur, dans le tableau et dans les exports (#108).
- Mode normal allégé dans Boiler et Profil ; détails techniques en diagnostic. Volet graphique de Commande Boiler retiré, Profil conservé.

Distribution expérimentale ARM64. Régulation, protections, historique enregistré et réglages de télémétrie inchangés. Sauvegarder l’application avant la mise à jour.

# 1.0.0-alpha.54 — télémétrie sortante optionnelle

Expéditeur optionnel séparé dans le module, désactivé par défaut. Lecture de trois routes HTTP internes autorisées, liste fermée de champs, publication par lots HTTPS uniquement vers le dépôt privé de télémétrie. Aucun changement de régulation, DAC, heartbeat ou protections. Aucun port additionnel, aucun jeton Home Assistant, pas de déploiement automatique. Tests cloud ; validation terrain requise.

# 1.0.0-alpha.53 — bilans énergétiques quotidiens

Au premier relevé valide de la journée à la température de confort ou au-dessus, les bargraphes « Énergie de confort » et « Production photovoltaïque » se figent jusqu’à minuit (Europe/Zurich). Le sélecteur « Jour » retrouve les bilans enregistrés et leur heure de capture. Les jours sans bilan ne sont pas reconstitués. Les mesures et la régulation restent actives.

# 1.0.0-alpha.52 — courbes historiques et diagnostic #103

Alpha.52 (distribution expérimentale ARM64) : courbes historiques avec plages 6/24/48 h, vues empilée et superposée, curseur et zoom. Le diagnostic de répartition indicative explique les données manquantes (#103). La température du boiler s’affiche à partir de nouveaux relevés valides, sans rétrocalcul. Régulation, rampes, DAC, heartbeat et protections inchangés. Démarrage du service et reprise de l’historique vérifiés en ARM64 émulé ; installation par un Supervisor HAOS complet et essais sur matériel non vérifiés. Sauvegarder l’application avant la mise à jour ; retour Alpha.51 avec la sauvegarde.

# 1.0.0-alpha.51 — estimation énergétique par intervalles

Alpha.51 — 02.12.2026 : les estimations graphiques du bilan utilisent les périodes communes PV/réseau/demande boiler, y compris arrêt et appoint. Les lacunes restent non attribuées. Demande non mesurée ; priorité PV aux autres usages. Bilan strict, régulation, confort, rampes, DAC, heartbeat et SQLite inchangés. Candidat expérimental : 4 tests ciblés isolés réussis ; CI intégrale, navigateur et installation HAOS ARM64 non vérifiés. Sauvegarder avant mise à jour ; retour Alpha.50. Aucune validation électrique ni autorisation d'activation physique.

# 1.0.0-alpha.50 — courbe manuelle jusqu'à 6 500 W, retrait calibrage automatique

- `PowerCurve` accepte jusqu'à 6 500 W **dans les points mesurés seulement** ;
  limite de consigne AUTO/appoint maintenue à 6 000 W, conversion interpolée.
- Retrait de l'interface des paliers nocturnes, de son script et de l'API
  `/api/night-calibration`, du moteur, des actions DAC et du téléchargement
  de rapport. Aucune reprise automatique ni nouvelle fonction de chauffe.
- Historique de rapports sur `/data` non supprimé ; outils de saisie manuelle,
  consultation des anciens relevés DAC, confort et heartbeat conservés.
- Tests logiciels simulés ; pas de recette matérielle ou de validation B01–B10.
  Sauvegarde préalable, retour Alpha.49 avec restauration `/data`.

# 1.0.0-alpha.49 — rapport Pi intermittent et maintien du heartbeat

- #100 : les deux délais de fraîcheur Pi (60 s gPlugK, 45 s calibrage)
  étaient incohérents et interrompaient la mesure. La calibration utilise
  désormais le seuil gPlugK configuré et attend le prochain événement
  réel en OFF, sans fabriquer un échantillon ni chauffer en attente.
- En ON, perte Pi : demande de zéro immédiate. Limites OFF 240 s, séance
  totale 60 min ; ON 120 s et bail navigateur 20 s conservés.
- Un arrêt normal ou un abandon avec commande DAC à zéro acquittée ne met
  plus le heartbeat en défaut et ne le désarme pas. En cas de zéro I²C
  non confirmé, le défaut watchdog reste verrouillé. Pas de reprise AUTO.
- Régulation, confort, rampes, bilans PV et courbe de puissance inchangés.
  Tests logiciels et doubles GPIO/I²C uniquement ; B01–B10 ouverts.
  Retour Alpha.48 avec sauvegarde `/data`.

# 1.0.0-alpha.48 — gPlugK seul pour la calibration, visibilité Diagnostic

- Issues source #97/#99 : suppression du contrôle SolarMan uniquement dans
  le calibrage supervisé. L'opérateur confirme l'absence de PV ; l'outil ne
  prétend pas la mesurer. Puissance déduite des variations gPlugK Pi.
- Vérifications Pi récent, Po nul, stabilité des autres charges, sonde,
  watchdog et délai de surveillance inchangées ; aucun démarrage automatique.
- Panneau déplacé au début de Commande Boiler en Diagnostic ; mode de l'iframe
  synchronisé au chargement et aux bascules Normal/Diagnostic.
- 79 tests Python simulés et 3 tests JavaScript (dont contrôle statique du
  panneau), syntaxe JS et compilation Python vérifiées. Aucune recette
  d'affichage sur Android/HAOS ni validation électrique effectuée.
- Aucune modification régulation AUTO, confort, rampes ou bilan PV ; retour
  Alpha.47 avec sauvegarde `/data`.

# 1.0.0-alpha.47 — calibrage supervisé sans horaire imposé

- Suppression du contrôle Zurich 22 h–05 h dans l'autorisation de démarrage,
  la surveillance serveur et l'échéance de la séance. Une séance commencée
  avant 05 h peut désormais se terminer après 05 h.
- **Aucun assouplissement** de l'exigence PV SolarMan récent et réellement
  nul (≤ 20 W), ni des contrôles gPlugK Pi/Po, de stabilité de maison,
  de température, du watchdog complet, du navigateur et des délais maximaux.
- Clarification de l'écran de diagnostic et de sa confirmation ; API et
  rapport JSON historiques conservés. Aucune modification AUTO, confort,
  rampes, estimations ou courbe appliquée.
- Statut développé/simulé ; pas de test HAOS aarch64 ni de vérification
  électrique B01–B10. Retour Alpha.46 avec sauvegarde `/data`.

# 1.0.0-alpha.46 — arrêt du permis watchdog au terme du calibrage

- Fin réussie : zéro GP8600 acquitté puis arrêt des impulsions GPIO qui
  autorisent le contacteur de sécurité externe ; reprise AUTO seulement
  après contrôle matériel et réarmement explicite du watchdog.
- Abandon/perte de mesure : zéro GP8600 demandé et faute watchdog latched,
  indépendamment de l'ACK I²C. Le début exige un cycle de heartbeat réel
  terminé et des tâches récentes. Aucun essai matériel de ces protections
  n'a été réalisé ; la coupure physique reste non vérifiée.
- Effacement de l'avis de séance après la fin ; tous les essais de régression
  logiciels refaits. Alpha.45 est supplantée pour l'installation.

# 1.0.0-alpha.45 — calibrage nocturne supervisé de la courbe (expérimental)

- Nouveau panneau Diagnostic dans Commande Boiler et API Ingress avec jeton
  de session. Démarrage uniquement sur confirmation explicite en ARRÊT,
  22 h–05 h Zurich, température valide/marge 8 °C, watchdog réel, Pi récent,
  Po nul et PV SolarMan récent à zéro.
- Cinq paliers commandés GP8600 à 10/25/50/75/100 %, avec base OFF avant,
  palier ON, base OFF après, stabilité de la maison contrôlée et deux rapports
  indépendants par phase. Au plus 120 s par palier ON, 35 min par séance.
- Contrôle serveur toutes les 250 ms : perte de navigateur 20 s, relevé
  périmé, erreur DAC, température, watchdog ou heure hors plage provoquent
  une demande d'arrêt à zéro. Pas de reprise au démarrage, pas de préférence
  MANUEL persistée, modes concurrents verrouillés, attribution d'énergie
  expérimentale exclue des estimations de confort.
- Rapport JSON conservé dans `/data`, points candidats non appliqués et non
  validés. La correspondance 0 W/4 mA est extrapolée, non mesurée. Aucune
  modification des rampes AUTO, plan confort et barres Alpha.44.
- Essais Python purs et banc simulé GP8600 ; aucune activation physique,
  vérification HAOS aarch64 ni validation électrique. Retour Alpha.44.

# 1.0.0-alpha.44 — priorité du scénario journalier et affichage Wh

- #85 : captures Alpha.43 (30.11.2026 10:47) : **11 intervalles acceptés,
  1,8 min** couverte, alors que Solarman affiche **0,8 kWh** au jour. Le
  rendu préférait systématiquement la répartition strictement partielle,
  dont les trois composantes s'arrondissaient à « 0,0 kWh ».
- Les deux barres choisissent désormais une vue **journalière indicative**
  lorsque le bilan strict complet manque, sans masquer ni modifier la
  couverture réellement validée du diagnostic. Si la vue journalière manque,
  les parts strictement couvertes restent disponibles et leur durée précisée.
- Quantités positives inférieures à 0,1 kWh affichées en Wh ; aucune
  interpolation ou acceptation supplémentaire. Mesure réelle du boiler
  et calibration du DAC non déduites de la comparaison différentielle 18,1 %.
- Modification JavaScript de présentation, version et documentation : ni
  régulation, ni confort, ni sorties, ni SQLite, ni contrôle de sécurité.
  Statut développé/simulé ; vérification HAOS aarch64 et retour Alpha.43 à
  confirmer. Réserves électriques indépendantes B01–B10 ouvertes.

# 1.0.0-alpha.43 — répartition indicative des barres sans validation du bilan

- #85 : captures propriétaire Alpha.42 (29.11.2026 15:31) : 0 min et
  0 intervalle strict accepté, 72 refus dont 49 appoints confort non
  attribuables à la commande DAC. Pi récent, Po 206 s ancien ; aucune
  comparaison différentielle disponible. Pas d'autre essai PV ce jour.
- Fallback **visuel uniquement** lorsque les deux barres strictes sont
  indisponibles : production PV Solarman de la journée, injection observée
  sur périodes réseau couvertes, puissance demandée boiler sur intervalles
  journalisés, sans extrapolation des lacunes ni présomption d'export nul.
- Un éventuel segment « boiler sur PV » est un **plafond hypothétique**,
  pas une attribution effective. Une différence de périmètre ou l'absence
  de sources supprime l'hypothèse et conserve « non ventilé ».
- Couverture, motifs de refus, exigences du bilan, objectifs validés,
  régulation et sorties inchangés. État développé/simulé, installation HAOS
  aarch64 et réversibilité Alpha.42 à tester, conformité B01–B10 ouverte.

# 1.0.0-alpha.42 — comparaison différentielle passive DAC / consommation

- #85 : preuves Alpha.41 du propriétaire (29.11.2026 vers 14:49) : PV
  690 W, Pi 0 W, Po 118 W, boiler **787 W estimés DAC**, consommation
  totale 572 W et autres usages −215 W. Ce refus de cohérence est justifié,
  mais ne prouve pas la puissance réelle du boiler.
- Nouveau diagnostic **lecture seule** : recherche deux plateaux de commande
  DAC stable, chacun avec deux rapports PV/réseau distincts et exploitables.
  Compare `Δ(PV + Pi − Po)` à `Δ(puissance DAC estimée)`, montre écart, ratio,
  dates et raisons d'attente/rejet d'une comparaison.
- Filtre observatoire : écart de commande >=200 W, deux rapports d'un plateau
  <=90 s d'écart, variation de consommation <=80 W et PV <=150 W à
  l'intérieur, PV entre plateaux <=300 W, comparaison <=180 s. Ces seuils
  limitent **uniquement le diagnostic différentiel** ; ils n'influencent
  aucun intervalle du bilan ni la régulation.
- Le calcul demeure **indicatif** : une variation d'un autre appareil ou un
  décalage PV/gPlugK peuvent fausser l'attribution. Ni compteur boiler, ni
  recalibrage automatique, ni nouvelle commande DAC/GPIO, ni adaptation des
  rampes, correction fine, sécurité, confort, SQLite ou `/data`.
- Statut : **développé / simulé** ; installation HAOS aarch64, comparaison
  sur installation réelle et retour arrière Alpha.41 à vérifier. Réserves
  B01–B10 et conformité électrique indépendante non clôturées.

# 1.0.0-alpha.41 — diagnostic chiffré des bilans énergétiques incohérents

- #85 : constat propriétaire Alpha.40 du 29.11.2026 à 14:27:16 : 0 min / 0
  intervalle accepté, 31 rejets `BALANCE_INCONSISTENT` sur 38 ; écart utile
  PV/réseau 9,8 s sous la limite historique de 30 s ; Pi inactif stale à 0,
  Po frais et puissance boiler estimée par ACK DAC.
- Le moteur enregistre **en lecture seule** les opérandes du dernier refus
  de bilan incohérent, avec heure : PV, import Pi, injection Po, réseau signé,
  boiler mesuré/estimé par DAC, consommation des autres usages et injection
  calculée (watts). Les comparaisons « autres usages négatifs » et « injection
  supérieure à la production » identifient les inégalités réelles.
- Le panneau Diagnostic affiche le dernier essai incohérent même lorsqu'un
  contrôle plus récent échoue pour une autre raison ; « Copier le diagnostic
  (sans jeton) » inclut les puissances et leur provenance.
- Aucun changement des conditions de validation, équations d'allocation,
  bornes temporelles, historique SQLite, rampes, correction fine, confort ou
  commandes de puissance. Aucun relevé physique ni mesure réelle de boiler
  effectué par cette version. Retour arrière Alpha.40 après sauvegarde /data.
- État : **développé et simulé**, validation terrain à effectuer ; réserves
  documentaires B01–B10 et conformité électrique indépendante ouvertes.

# 1.0.0-alpha.40 — rapprochement asynchrone PV/gPlugK/DAC pour le bilan

- #85 : nouvelle preuve du propriétaire sur Alpha.39 à 14:00:10 : 0 min,
  52 refus, dont 24 `COMMAND_CHANGED_AFTER_REPORT` ; PV/Po séparés de 16,1 s
  pour une ancienne limite historique de 15 s.
- Le contrôle observe en lecture seule la puissance DAC **avant** l'éventuel
  nouvel ACK commandé à la suite d'un rapport gPlugK. Aucun ordre supplémentaire.
- Les événements réseau nouveaux sont associés une seule fois à des rapports
  PV proches, au plus 30 s, et ancrés au temps du rapport réseau. Les événements
  perdus, les PV invalides, les temps trop éloignés et les ACK non vérifiés
  excluent l'attribution au lieu d'inventer de la puissance.
- Le bilan garde ses limites 180 s, interpolation après dernier ACK, gardes
  de cohérence, et marque les segments de synchronisation élargie comme
  **estimés**. Le calcul instantané et la régulation gardent leur limite 15 s.
- Affichage Diagnostic de la tolérance effectivement employée, tests de
  synchronisation et de capture pré-commande, aucun réglage de rampe,
  correction fine, confort, DAC ou sécurité modifié.
- État **développé et simulé** : compatibilité HAOS aarch64 et réponse réelle
  du système après mise à jour à confirmer ; réserves B01–B10 non levées.

# 1.0.0-alpha.39 — correction prudente du bilan énergétique PV/boiler

- #85 : couvre les périodes avec `ONE_RECENT` lorsque le canal Pi ou Po inactif
  est explicitement à 0 kW et que le sens actif, récent, est cohérent ; pas de
  simulation d'un nouvel horodatage sur le canal inactif.
- Évite de réinitialiser la période du seul historique de bilan sur un
  `ONE_RECENT` valide. Le contrôle de régulation conserve ses propres gardes.
- Après un changement de consigne DAC confirmé, coupe l'intervalle à l'ACK,
  et n'attribue que la partie postérieure, interpolée, si les bornes sont
  cohérentes ; sinon le motif de rejet reste explicite.
- Les périodes couvertes distinguent estimation DAC et zéro réseau déduit ;
  le diagnostic présente l'écart temporel utile et conserve l'écart brut.
- Tests automatisés et revue en simulation seulement ; aucun essai matériel
  exécuté, aucune modification de consigne, rampe, confort ou interverrouillage.
  La validation HAOS aarch64 et les réserves documentaires restent ouvertes.

# 1.0.0-alpha.38 — diagnostic de répartition PV, sans changement de régulation

- Issue #85 : panneau visible seulement en mode Diagnostic, sous les deux
  barres d'énergie, avec couverture du jour, nombre d'intervalles acceptés
  et rejetés, motif dominant, dernier résultat et dates des sources Solarman,
  gPlugK Pi/Po et puissance boiler (mesurée ou estimée via DAC).
- Les motifs détaillés depuis le démarrage sont déjà comptés dans le moteur ;
  Alpha.38 expose aussi les horodatages du dernier essai et leur écart, sans
  relâcher la synchronisation de 15 s ni modifier les cumuls historiques.
- Bouton de copie du seul diagnostic de bilan, sans jeton de commande.
- Six tests Python nouveaux, test de rendu JavaScript et trente régressions de
  régulation Alpha.37 réussis en simulation. Résultat sur HAOS réel à recueillir.
- Le propriétaire a confirmé le 29.11.2026 que la régulation était satisfaisante,
  le boiler raccordé et ses contrôles de sécurité effectués. Les justificatifs
  de conformité et réserves historiques restent à documenter séparément.

# 1.0.0-alpha.37 — régulation fine AUTO (recette expérimentale)

- Lorsque l'écart à la cible réseau est inférieur à 300 W, correction progressive
  avec bande morte réduite à ±40 W, gain 50 % et pas maximal 100 W par nouveau
  relevé gPlugK. Transition continue avec la rampe asymétrique au-delà de 300 W.
- Trois réglages persistants dans Diagnostic (bande morte, gain, pas fin). Les
  rampes Alpha.36 et préférences de confort sont conservées sans modification.
- Les réglages fins sont dans un fichier annexe de /data que l'Alpha.36 ignore,
  afin de conserver son retour arrière. Les coupures sur défaut et la limitation
  prioritaire d'import ne sont pas ralenties.
- Réserve : pas de preuve d'amélioration sur la mesure gPlugK réelle ou le DAC
  physique ; test sur doubles seulement. L'appoint confort reste inchangé.

# 1.0.0-alpha.36 — réglage des rampes AUTO en mode Diagnostic (expérimental)

- Montée et descente AUTO ajustables dans l'affichage Diagnostic, en watts par
  nouveau rapport gPlugK valide ; préférences sauvegardées et conservées au
  redémarrage, appliquées dès le prochain rapport sans commande directe.
- Par défaut, les rampes Alpha.35 de +1 000 W / −3 000 W restent inchangées.
  Exemple d'essai plus doux : +500 W / −1 500 W ; réglage volontaire uniquement.
- Import réseau important et défauts thermiques / DAC / watchdog gardent la
  priorité ; appoint de confort et bande morte 150 W inchangés.
- Préférences de rampe dans un fichier annexe : les options B3 historiques
  restent intactes pour le retour Alpha.35 ; voir DOCS.
- Tests sur doubles, pas de validation HAOS ni de chauffe physique. #86 / PR #88.

# 1.0.0-alpha.35 — rampes AUTO asymétriques (recette expérimentale)

- Issue #86 / PR #87 : montée de +1 000 W et descente de −3 000 W maximum
  par nouveau rapport réseau gPlugK valide ; tolérance de ±150 W autour
  de la cible d'export. Un import au-delà de cette bande peut commander
  une baisse plus rapide.
- Une mesure identique sans nouvel horodatage ne peut déclencher une deuxième
  correction ; limites thermiques et arrêt pour défaut restent immédiats.
- L'appoint réseau de confort conserve sa rampe indépendante et son cycle.
- Tests ciblés et simulations isolées ; résultat sur HAOS réel et comportement
  électrique non validés. Usage limité à la recette contrôlée hors charge boiler.

# 1.0.0-alpha.34 — candidat de recette, sans acceptation d'installation en charge

- Résumé Solarman synchronisé et valeurs journalières périmées rejetées à minuit suisse.
- Jauge de confort journalier mémorisée à partir de bilans énergétiques complets vérifiés.
- Diagnostics supplémentaires des rejets de bilan, du DAC et du heartbeat.
- Commande AUTO corrigée pour ne pas réagir plusieurs fois au même rapport réseau.
- Étude de stratégies de régulation et scénarios synthétiques supplémentaires.
- **Réserves ouvertes :** cause réelle de la couverture à 0 minute inconnue ; AUTO
  peut augmenter l'import simulé ; recette d'installation/Ingress sur Supervisor HAOS
  incomplète ; pas de validation de chauffe physique.
- **Usage : essai contrôlé uniquement ; ne pas alimenter la puissance du boiler.**

# 1.0.0-alpha.33

- Barre photovoltaïque visible avec une répartition indisponible.
- Bilan des périodes couvertes conservé après lacune ou redémarrage, avec
  sous-totaux affichés séparément des cumuls de la journée.

# 1.0.0-alpha.32

- Page Principale à trois barres, température fraîche dans la carte Boiler.
- Bilan AC quotidien depuis minuit avec origine du chauffage si les relevés le permettent.

# 1.0.0-alpha.31

- Barre de confort en lecture seule, estimation de commande et indication des données indisponibles.
- Suivi rapide du surplus PV à chaque nouveau relevé ; appoint confort toujours temporisé.

# 1.0.0-alpha.30

- AUTO / Prévision au démarrage, avec reprise sous conditions et persistance de l’ARRÊT volontaire.
- Retour à AUTO après la consigne MANUEL, avec demande nulle pendant la transition et conservation des réglages.
- Appoint confort explicite avec rampe et cycle borné, indépendant du recalcul du dernier départ prudent.

# 1.0.0-alpha.28 — candidat non validé

Interface de supervision, jauge de commande et graphique 48 h. Les puissances demandées restent des consignes, non des mesures physiques.

# 1.0.0-alpha.27 — appoint confort AUTO

L’appoint réseau autorisé et dû est indépendant de la disponibilité gPlugK.
La rampe utilise l’horloge monotone et les sécurités restent requises.

# 1.0.0-alpha.26 — récupération automatique

- A002 inhibe les modes physiques et le heartbeat sur erreur I²C. Trois essais
  espacés à 0 mA et l’enregistrement du rétablissement permettent de rouvrir
  les vérifications. Les essais en échec sont temporisés jusqu’à 60 s.
- AUTO repart après un cycle watchdog complet, une nouvelle température
  et de nouvelles mesures gPlugK. La demande est recalculée avec la calibration
  validée et les limites de puissance existantes.
- MANUEL restaure le pourcentage et la cible mémorisés. La chauffe attend une
  nouvelle mesure sous la cible et le plafond. ARRÊT annule la reprise.
- Le journal conserve le défaut et le rétablissement. Un ACK I²C ne mesure
  pas le courant réel. Les risques matériels B01–B10 restent ouverts.

# 1.0.0-alpha.25 — candidat en validation

Autotest DAC au démarrage uniquement à zéro ; état non sollicité distinct,
prévisions météo évaluées selon les fonctions actives et affichage NORMAL /
DIAGNOSTIC. Aucun courant analogique ou état électrique n’est mesuré.

# 1.0.0-alpha.24 — candidat expérimental

Diagnostic DAC et âge du dernier ACK améliorés ; en AUTO une commande stable
est revérifiée lorsqu'une mesure nouvelle et valide le permet. Une erreur I²C
inhibe la commande, mémorise le défaut et exige une reprise explicite à zéro.
L'affichage heartbeat et les reconnexions SSE exigent une impulsion logicielle
récente. La détection dépend d'une transaction I²C : dix secondes sont un seuil
d'éligibilité, pas un délai garanti. Un ACK ne mesure ni l'identité du composant
ni le courant analogique ; l'interface ne mesure pas électriquement GPIO17.
Aucun essai physique nouveau ; B01–B10 restent ouvertes.

# 1.0.0-alpha.23 — candidat en validation

Démarrage du heartbeat configuré sans mode AUTO mémorisé, après préparation DAC à zéro. Aucun ancien ordre de chauffe n'est restauré par cette opération. Contrôles sur doubles ; validation matérielle et publication en attente.

# 1.0.0-alpha.21 — candidat en validation

Diagnostics A001–A006, hypothèse de confort à 35 °C sans autorisation de chauffe, et correction de la chaîne logicielle DAC/heartbeat. Validation matérielle non effectuée.

# 1.0.0-alpha.20 — candidat en validation

Correction des prévisions PV partielles et interface Boiler en revue ; non publié.

# 1.0.0-alpha.19 — candidat en validation

Interface B3 v6.1 et réglages utilisateur persistants ; publication et validation HAOS réelles en attente.

# Historique des versions de l'application Surplus PV

## 1.0.0-alpha.17 — candidat en validation

- Réveil de la régulation sur les observations HA, historique asynchrone borné et instrumentation des cycles.
- Bouton ARRÊT rouge visible hors diagnostic. Mesures réelles sur site en attente.

## 1.0.0-alpha.16 — publiée

- Options uniquement dans Home Assistant ; commandes Boiler et battement de cœur regroupés dans Sorties.
- Pilote GP8600 réel ; mesures manquantes restent inconnues et interverrouillages conservés.
- Migration du plafond : relever la valeur Alpha.15, puis la saisir dans `boiler_max_temp_c` ; sans plafond connu, chauffe inhibée.
- Historique préservé : anciennes valeurs virtuelles identifiées, nouvelles demandes non mesurées enregistrées séparément.
- Prévisions maison et batterie indisponibles ; le confort conserve un départ prudent sans crédit solaire fictif.

## 1.0.0-alpha.15 — candidat

AUTO demandé au démarrage sous conditions de sécurité, protection sonde > 83 °C et interface simplifiée.

## 1.0.0-alpha.14 — candidat

Supervision de la progression logicielle indépendante des mesures ; acquisitions
HA isolées, reprise AUTO après une nouvelle mesure valide et démarrage watchdog
configurable. La commande réelle reste conditionnée aux paramètres et à la
calibration applicables. Les états des contacts et les protections physiques ne
sont pas mesurés par l'application.

## 1.0.0-alpha.13 — candidat

Courbe mesurée obligatoire pour AUTO réel, surveillance de la régulation et temporisations watchdog explicites. Aucun redémarrage automatique de commande.

## 1.0.0-alpha.12 — lecture thermique et jauge de consigne

- Lecture de la température, unité et date de rapport via le modèle HA vivant ; échec fermé si la réponse est indisponible ou invalide. Les droits et la sonde doivent être vérifiés sur l’installation.
- Jauge informative de la puissance demandée, avec identification simulation et banc ; état physique non vérifié.
- Conservation des limites thermiques, du heartbeat, des options et des données.

## 1.0.0-alpha.11 — correctif de surveillance thermique, 08.11.2026

- Une seule mesure horodatée validée par la boucle thermique est réutilisée par le calcul
  de confort et la régulation ; suppression du second GET pouvant diverger.
- Périmée (>60 s), future (<-2 s), indisponible ou hors plage : inhibition
  maintenue ; le heartbeat thermique garde son défaut mémorisé.
- Diagnostic visible sur Boiler : entité, état, âge du rapport HA, horodatage,
  résultat du service HA update_entity et raison de rejet.
- Correction de la limite d'âge affichée dans Boiler : celle de la sonde,
  et non celle du compteur réseau. Journal : température réelle au lieu de « demo 45 ».
- Aucune extension du délai, aucun GPIO ou DAC activé, aucun accès 1-Wire direct.
- Essais logiciel CI et HAOS/ARM64 requis ; absence de mesure HA lors d'une
  panne d'intégration 1-Wire reste une cause d'inhibition légitime.

## 1.0.0-alpha.10 — candidat de publication, 08.11.2026

- Surplus PV peut demander lui-même le rafraîchissement de l'entité
  `sensor.temperature_boiler` via l'action HA `homeassistant.update_entity`.
- Fonction facultative, désactivée par défaut ; interrogation bornée à
  15 secondes par défaut (10–120 s configurables), sans répétition en rafale.
- Le résultat de l'action ne remplace jamais la validation de la température :
  `last_reported`/`last_updated`, unité °C, âge maximal et limite thermique
  restent surveillés. Un défaut heartbeat antérieur reste mémorisé.
- Aucun accès direct nouveau au bus 1-Wire, aucun privilège supplémentaire,
  aucune commande de sortie déclenchée par le rafraîchissement.
- Conservation du slug, de la planification de confort historique, de SQLite,
  des modes MANUEL/AUTO et de l'inhibition matérielle.
- Tests logiciels et CI requis avant publication ; mise à jour sur Raspberry Pi
  et validation électrique indépendantes.

## 1.0.0-alpha.9 — candidat

- Heartbeat conditionné aux boucles thermiques et de garde DAC indépendantes
  de l'acquisition gPlugK ; une consigne AUTO expirée est inhibée.
- Fraîcheur de la température boiler séparée du compteur, 60 s par défaut.
- Sélecteur mobile SW-011 : interaction préservée pendant le polling.
- Simulations uniquement ; temporisation et protections matérielles non validées.

## 1.0.0-alpha.8 — candidat non publié

- Diagnostic de communication gPlugK séparé des erreurs thermiques et de régulation.
- DAC non initialisé indiqué comme inactif ; erreurs et refus explicités.
- Interface Boiler simplifiée pour le raccordement configuré `boiler`.

## 1.0.0-alpha.7 — candidat non publié

- Configuration technique distincte pour le watchdog ; commande Boiler accessible depuis l'accueil.
- Carte Boiler dans les entrées, avec distinction des demandes et de l'état physique inconnu.
- Sonde hors boiler retirée de l'interface ; historique conservé.
- MANUEL logiciel indépendant du watchdog ; la sélection matérielle reste à vérifier.

## 1.0.0-alpha.5 — candidat SW-006

- Retrait des pages Énergie et diagnostic ; acquisitions, prévisions et historiques conservés.
- Graphiques simplifiés, sélection préservée au rafraîchissement et séries denses prises en charge.
- Sonde 1-Wire hors boiler via entité HA : état, rapports horodatés et historique SQLite additif.
- AUTO demeure virtuel ; MANUEL réel exige une température d'eau valide, indépendante de la sonde à l'air.
- Slug, Ingress, réglages, historiques et arbitre de sortie conservés. Accès GPIO4/owserver à vérifier sur le Pi.

## 1.0.0-alpha.4 — 04.11.2026

- Pilote GP8600 I²C réel 16 bits 0–20 mA, adresse configurable et simulateur par défaut.
- Page Boiler : modes exclusifs AUTO / MANUEL / BANC DAC ; curseurs immédiats,
  garde thermique et retour AUTO à cible atteinte ; aucune reprise au redémarrage.
- Banc isolé : relevés multimètre persistants, écarts et calibration linéaire proposée,
  sans correction appliquée ni mesure physique inventée.
- AUTO conserve la régulation virtuelle, le confort et les projections 48 h.
- Même slug, réglages et historiques préservés ; seul accès matériel ajouté : /dev/i2c-1.
- Publication logicielle ; essais banc et réception réelle Pi/CELDUC non réalisés.
  Conserver dac_driver=simulated jusqu’à validation physique distincte.

## 1.0.0-alpha.3 — 31.10.2026

- Acquisition optionnelle Sofar via Home Assistant : puissance AC, production du jour et index total, avec contrôle des unités et de la fraîcheur.
- Courbes PV et bilans jour/mois/année dans la page Énergie existante ; couverture partielle et anomalies explicites.
- Autoconsommation et consommation maison calculées uniquement après confirmation de topologie et synchronisation des mesures.
- Historique PV SQLite additif, uniquement si configuré ; données antérieures et réglages conservés. Aucun passé inventé.
- Mise à jour en place depuis alpha.2 ; même slug, ARM64, Ingress et permissions. Sauvegarde préalable requise ; voir DOCS.md.
- Validation logicielle en simulation et construction ARM64 ; réception réelle sur Raspberry Pi non effectuée. Aucune commande de puissance.

## 1.0.0-alpha.2 — publiée le 29.10.2026

- Nouvelle page Énergie : puissance réseau signée, fraîcheur HA et historique jour/mois/année en Europe/Zurich.
- Bilans import/export estimés par intégration des puissances couvertes ; lacunes et couverture partielle explicites.
- Production PV réelle et autoconsommation indisponibles tant que Sofar et la topologie ne sont pas validés ; options PV facultatives préparées.
- Réutilisation de SQLite et de son archivage permanent, sans migration, purge ou réinitialisation des préférences.
- Planification de confort et prévisions 48 h conservées ; aucune commande physique.
- Mise à jour en place depuis 1.0.0-alpha.1 dans la même application et le même dépôt, après sauvegarde ; aucune réinstallation ni migration d'une ancienne application locale.
- Publication et essai sur Raspberry Pi soumis à autorisations distinctes. Voir DOCS.md du paquet pour la sauvegarde et le retour arrière.

## 1.0.0-alpha.1 — version initiale publiée le 28.10.2026

- Reprise fonctionnelle de `0.7.0-comfort-test1` : lecture gPlugK, confort automatique simulé, prévisions Forecast.Solar et PAC, graphique de trajectoire 48 h.
- Synchronisation des versions `config.yaml`, API et Dockerfile.
- Essais automatisés Python, JavaScript, navigateur et construction ARM64 sur la Pull Request SW-001.
- **Aucune commande de chauffe matérielle :** `physical_outputs=NOT_IMPLEMENTED`.
- La migration depuis la version locale doit préserver les réglages et SQLite. Le changement de canal d'installation n'est pas automatique : consulter `docs/20_LOGICIEL/MISES_A_JOUR_HOME_ASSISTANT_SW003.md` dans le dépôt source.

## 0.7.0-comfort-test1 — socle antérieur
- Planification de confort Europe/Zurich, échéance horaire, appoint réseau simulé seulement sur autorisation, repli prudent, trajectoire 48 h.
- Version historique conservée pour le retour arrière.
# 1.0.0-alpha.6 — candidat

- Heartbeat GPIO17 sélectionnable et surveillance des tâches, arrêt par défaut.
- Modes DAC AUTO/MANUEL réels sélectionnables, sans reprise de consigne.
- Conversion de puissance provisoire et inhibition matérielle non qualifiée.
