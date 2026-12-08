# Surplus PV : laver en priorité au solaire

Le lave-linge utilise **un seul plan** : choisir une fin, attendre un surplus suffisant, et démarrer à l’heure limite même si un appoint réseau est nécessaire. Exemple : fin à **18 h**, programme confirmé de **3 h 46** (226 min) et marge de **15 min** → départ limite à **13 h 59**. La fin est visée, pas garantie : le programme peut adapter sa durée et la machine ou Home Connect peuvent être indisponibles.

## Préparer et armer

1. Importer le blueprint **script** `lave_linge_surplus.yaml` depuis le lien de la version, puis créer un script nommé **Lave-linge : départ solaire**. Si un modèle précédent est déjà installé, importer le nouveau lien et remplacer le même fichier ; mettre à jour les appels qui utilisaient `strategy: solar_only`. Le script ne part jamais si une ancienne demande demande explicitement ce mode. En manuel, le dossier HA est `config/blueprints/script/surplus_pv/`.
2. Pointer les champs Home Connect vers le même lave-linge : programme sélectionné, état, connectivité, **Démarrage à distance** et **Contrôle à distance** (distincts de **Contrôle local**). Choisir Pi import et Po injection, tous deux en kW. Le **Mode essai** est activé par défaut.
3. Préparer le linge, fermer la porte, choisir le **Programme sélectionné**, vérifier sa durée et autoriser le départ à distance. Ne pas choisir « Programme actif » pour préparer le lavage : cette action peut le lancer. Aucun délai Bosch ne doit être réglé.
4. Dans **Surplus PV → Pilotage → Lave-linge**, la durée remontée par « Délai avant la fin » est **indicative**. Ce champ peut conserver la durée du programme précédent. Sa lecture n’arme rien et ne remplit pas la durée confirmée. Tu peux vérifier les horaires en entrant la durée confirmée et la fin souhaitée : la marge d’aperçu est de 15 minutes. Vérifie que l’écran et Home Assistant utilisent le même fuseau.
5. **Armer explicitement dans Home Assistant** : Paramètres → Automatisations et scènes → Scripts, ouvrir « Lave-linge : départ solaire », puis saisir la fin, la durée vérifiée du programme en minutes et éventuellement une autre marge. Tester d’abord sans démarrage réel et lire la trace. Arrêter le script annule l’attente, pas un cycle déjà lancé.

## Pendant l’attente

- Par défaut : **2 200 W nets, 5 minutes** de surplus stable, vérifié toutes les dix secondes avec des relevés Pi/Po récents (30 s max) et proches (15 s max). Une baisse de soleil après le démarrage ne coupe pas le cycle.
- Sans surplus à l’heure limite, un seul départ est tenté si le cycle peut encore viser la fin et si la machine est prête et autorisée. Changement de programme, perte de connexion ou d’autorisation : demande annulée. Aucune mise sous tension ni tentative supplémentaire automatique.
- Un redémarrage de Home Assistant annule l’attente. Rien ne redémarre seul. Aucune écriture dans le champ « Délai avant la fin » du Bosch.
