# Alpha.46 — complément de validation du calibrage nocturne

30.11.2026, Europe/Zurich · Issue privée #97 · branche source
`feat/97-night-calibration-alpha45-20261130`, PR source #98.

**État : développé / simulé.** Aucun GPIO, DAC ni contacteur réel n'a été
activé depuis la session de développement.

La revue du calibrage Alpha.45 a identifié une réserve de repli : l'ACK de
zéro GP8600 ne prouve pas la désexcitation du SSR Celduc. Alpha.46 demande
donc une seconde inhibition indépendante via l'arrêt du heartbeat GPIO :

- **Interruption** : `heartbeat.progress('night_calibration', healthy=False)`
  mémorise un défaut, dont le service watchdog provoque la fermeture GPIO.
  Le DAC reçoit aussi une demande zéro. Les deux effets physiques doivent
  être contrôlés sur l'installation.
- **Fin réussie** : le GP8600 reçoit zéro, puis le service watchdog reçoit
  `stop_for_mode_change()`. Le propriétaire vérifie l'arrêt matériel et
  réarme le watchdog avant de retourner à AUTO.
- **Démarrage** : après confirmation ARRÊT et import nocturne, le heartbeat
  doit être réel, normal, posséder au moins un cycle complet et des preuves
  récentes pour chaque tâche critique.

Tests hors matériel : 76 Python, 2 JS, compilation Python, syntaxe JS,
empreinte ZIP et absence de diff erronée. **Pas de réception électrique ni
preuve de coupure matérielle** ; B01–B10 toujours ouvertes. Retour Alpha.44
et `/data` sauvegardé si l'essai terrain ne confirme pas le comportement.
