# Surplus PV — Alpha.45 — calibrage nocturne supervisé

Date : 30.11.2026 (Europe/Zurich)  
État : **développé / simulé**, non validé pour intégration physique  
Base distribution : `8705dd00141b4e63d6fd0bbcd1adf095f4d85eae` (Alpha.44)

## Périmètre et preuve

Problème déclaré : courbe GP8600 → puissance du boiler non mesurée ; l'essai
passif récent donne une variation observée de 40 W pour une commande de
220,5 W, ratio 18,1 % **indicatif**, non calibrant. Le propriétaire a accepté
un essai nocturne à différents paliers, avec import réseau et maison stable.
La régulation AUTO est considérée comme résolue et n'est pas modifiée.

Nouveau logiciel : machine à états non redémarrable, OFF/ON/OFF pour
10/25/50/75/100 % GP8600, commande positive uniquement après stabilité et
confirmation explicite. L'intégralité de la proposition est un *rapport*,
jamais une nouvelle `power_curve_confirmed`. Aucun nouvel essai physique
n'a été déclenché par l'agent.

## Dispositifs logiciels de repli

| Condition | Comportement |
| --- | --- |
| Mode différent d'ARRÊT au départ, ordre non confirmé | Refus avant tout palier |
| Pi absent, ancien ou ambigu ; Po positif ; PV non nul/périmé | Refus ou arrêt immédiat |
| Sonde boiler non valide ou marge thermique insuffisante | Refus ou arrêt |
| Watchdog GPIO réel non sain / défaut GP8600 | Refus ou arrêt, défaut mémorisé si I²C échoue |
| Navigateur caché/déconnecté >20 s | Arrêt serveur, sans reprendre de palier |
| Fin normale ou interruption | Demande zéro GP8600 et retrait du permis watchdog GPIO (défaut verrouillé si interruption) |
| Charge de la maison instable / base avant-après différente | Rejet de la mesure et arrêt |
| Temps ON >120 s ; séance >35 min ; heure après 05 h | Arrêt sans reprise |
| Redémarrage du programme / retour Alpha.44 | Aucun état calibrage repris, intent ARRÊT conservé |

Une commande à 0 mA et un ACK I²C **ne prouvent pas la désexcitation du
Celduc**. Les protections matérielles indépendantes restent indispensables.

## Validation logicielle (à dater dans la PR)

- `python3 -m unittest discover -s tests -p 'test_*.py' -q`
- `node tests/test_energy_display_view.js`
- `node tests/test_balance_diagnostics_view.js`
- `node --check haos_diagnostic/web/night-calibration.js`
- `node --check haos_diagnostic/web/output.js`
- `python3 -m compileall -q haos_diagnostic/app`
- `git diff --check`

Restent ouverts : essai sur HAOS aarch64, présentation mobile réelle,
mesure au compteur indépendant, vérification arrêt matériel, réserves B01–B10,
acceptation électrique. **La simulation n'est pas un procès-verbal de sécurité.**

## Retour Alpha.44

Sauvegarder la version et `/data` avant installation ; conserver le rapport
`/data/surplus_pv_night_calibration_report.json` après un essai. En cas de
régression, mettre le boiler physiquement à l'arrêt, restaurer l'add-on
Alpha.44 et sa sauvegarde `/data` ; inspecter les journaux et les anomalies.
