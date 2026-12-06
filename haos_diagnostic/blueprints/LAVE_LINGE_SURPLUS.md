# Surplus PV : départ différé du lave-linge Home Connect

## Choisir un départ

- **Surplus uniquement** : départ après un surplus net suffisant et stable. Aucun départ forcé. L’attente expire après 4 h par défaut.
- **Fin programmée** : préciser la date et l’heure de fin et la marge ; la durée lue sur Home Connect n’a pas à être saisie. Le script préfère le surplus, puis déclenche le départ même sur le réseau à l’heure limite. Exemple : fin à **18 h**, cycle de **2 h 30**, marge de **15 min** → départ au plus tard vers **15 h 15**, tant que la machine est prête et qu’un départ peut encore viser l’heure voulue. La fin est visée, pas garantie : le programme peut adapter sa durée et la machine ou Home Connect peuvent devenir indisponibles.
- Pour le Bosch vérifié par le propriétaire, le champ « Délai avant la fin » remonte la durée totale du programme sélectionné **lorsqu’aucun départ différé n’est réglé dans Bosch**. Le script le lit en secondes sans jamais l’écrire. Une valeur nulle, non numérique, hors plage, sans unité s, antérieure à la sélection ou provenant d’un autre appareil est refusée. Pour utiliser une autre durée, la renseigner manuellement : elle prend alors la priorité.
- La durée automatique est figée à l’armement. Si elle change ou disparaît avant le départ, la demande est annulée. Pas de départ à heure fixe dans Bosch ni de report silencieux au lendemain.

## Mise en service après mise à jour de Surplus PV

1. Importer le blueprint **script** `lave_linge_surplus.yaml` depuis le lien de la version, puis créer un script nommé **Lave-linge : départ solaire**. En manuel, le dossier HA est `config/blueprints/script/surplus_pv/`.
2. Pointer les champs Home Connect vers le même lave-linge : programme sélectionné, état, connectivité, **Démarrage à distance** et **Contrôle à distance** (distincts de **Contrôle local**). Si ces autorisations sont absentes, les rechercher parmi les entités désactivées de l’appareil ; ne pas substituer un capteur d’une autre fonction. Les noms standards français et anglais sont acceptés. Choisir Pi import et Po injection, tous deux en kW.
3. Préparer le linge, fermer la porte, choisir le **Programme sélectionné** et permettre le départ à distance selon le manuel de l’appareil. Ne pas choisir « Programme actif » pour préparer le lavage : cette action peut le lancer.
4. Lancer le script via sa boîte de dialogue Home Assistant avec **Mode essai** activé (par défaut). Pour une première vérification depuis le tableau de bord, ajouter l’entité du script et ouvrir sa fiche pour saisir les paramètres avant de l’exécuter, ou le lancer depuis Paramètres → Automatisations et scènes → Scripts. Contrôler sa trace et la présence du service `home_connect.start_selected_program` avant de désactiver le mode essai. L’arrêt du script annule l’attente ; il n’interrompt pas un cycle déjà lancé.
5. Les états et la progression restent dans **Surplus PV → Pilotage** ; la programmation se fait dans le script Home Assistant, pas par un bouton qui écrit depuis l’extension.

## Comportement et limites

- Par défaut : **2 200 W nets, 5 minutes** de surplus stable, contrôlé toutes les dix secondes. Les relevés Pi/Po doivent être simultanément valides, récents (30 s max) et proches (15 s max). À l’échéance du mode Fin programmée, ces relevés ne sont plus nécessaires puisque le repli réseau a été choisi.
- Une seule commande Home Connect par demande, sans nouvelle tentative automatique et sans mise sous tension ni bascule du boiler. Un changement de programme constaté pendant l’attente, une perte de connexion ou d’autorisation annule la demande. Ne pas changer le programme près du départ : Home Connect lance celui sélectionné au moment de l’appel.
- Un redémarrage de Home Assistant annule une attente ; rien n’est relancé seul. Le script ne coupe jamais le lavage si le soleil baisse. Un prélèvement réseau reste possible même après un départ solaire.
- Aucun essai sur l’installation physique dans cette livraison. Le mode essai ne contacte pas le service de démarrage.
