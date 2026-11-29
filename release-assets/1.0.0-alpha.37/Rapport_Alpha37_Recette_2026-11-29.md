# Surplus PV Alpha.37 — rapport de construction et recette logicielle

Date : 2026-11-29 (Europe/Zurich). **Paquet expérimental installable, sans recette matérielle.**

## Traçabilité

- Retour utilisateur sur Alpha.36 : rampes asymétriques plus stables, injection fixe trop élevée par rapport aux 100 W visés.
- Issue privée `celienbr/Surplus-PV#86`, PR source brouillon #89. Source commit `7996b56185a27fcca5f2079023b4df4d66d38af6`, arbre `eb6b0fe70cc82954423e5a7ee61c371d5d2e12ca`, base `b4dfa5bf081b35771e1ff4e1c24998b2f3ba4eba`.
- Distribution Alpha.36 de départ `celienbr/Surplus-PV-HAOS` main `7f5dd91032cc92990dd736079101092b23a4f4d4` ; API source historiquement étiquetée Alpha.33, étiquette corrigée à Alpha.37 dans la distribution uniquement.
- Même add-on Home Assistant : `surplus_pv_diagnostic`, architecture `aarch64`, canal `experimental`, `/data` inchangé.
- Archive `SurplusPV-HAOS-1.0.0-alpha.37-RECETTE-7996b561.zip`, SHA-256 `95c8fe6d10a6a70c34e0cab0ce82aa452984171cd99ed314fb606294afef7cbe`, **53 fichiers**, 11 fichiers modifiés depuis Alpha.36. Manifeste `manifest-1.0.0-alpha.37.json` avec 53 empreintes SHA-256.

## Correction logicielle

- Nouvelle régulation fine sous 300 W d'écart à la cible : bande morte ±40 W, gain 50 %, pas maximal 100 W par nouveau rapport gPlugK. Transition continue à la régulation grossière pour les écarts plus grands.
- Trois champs Diagnostic persistants et modifiables (bande 20–150 W, gain 20–100 %, pas fin 20–300 W). Le fichier annexe `<préférences B3>.auto_fine` préserve intégralement le B3 principal et `.auto_ramps` d'Alpha.36.
- Aucun effet sur les coupures thermiques, la perte de données, les défauts DAC, les gardes heartbeat, le raccourcissement prioritaire de la descente sur import important ni sur le cycle d'appoint confort.
- La valeur demandée au DAC reste une consigne/estimation ; la puissance réelle n'est pas mesurée par cette application.

## Résultats sur doubles, non physiques

| Contrôle exécuté | Résultat |
| --- | --- |
| `PYTHONPATH=. python3 -m unittest discover -s tests -p 'test_auto_*.py' -q` | **30/30 OK**, dont 10 tests de régulation fine ; ancien test de bande morte adapté à l'intention Alpha.37 |
| Simulation simple d'une injection stable 200 W visant 100 W | Demande logicielle converge à une injection modélisée 125 W (dans ±40 W) |
| Continuité à 299 / 300 / 301 W d'écart | Commandes 100 / 100 / 101 W, pas de rupture au seuil |
| Persistance, invalidité, échec disque, reprise et compatibilité Alpha.36 | OK, uniquement avec fichiers et doubles |
| `python3 -m compileall -q haos_diagnostic/app tests`, `node --check haos_diagnostic/web/dashboard.js`, `git diff --check` | OK |
| YAML Home Assistant Supervisor | Version Alpha.37, slug et architecture inchangés |
| ZIP 53 fichiers : CRC, entrées, hash SHA-256 / manifeste, reconstruction reproductible | OK |
| HAOS aarch64 réel / Ingress / DAC physique / disjoncteur boiler coupé | **Non exécuté** |
| Banc, conformité électrique, chauffe en charge | **Non exécutés** |

## Réserves et retour arrière

- Des rapports gPlugK non renouvelés ne déclenchent toujours aucune correction, même lorsque l'injection lue reste supérieure à la cible. Le panneau Diagnostic affiche les dates des derniers rapports.
- La précision réelle dépend du rythme des relevés gPlugK et de la calibration CELDUC (courbe puissance/courant) ; pas de preuve de 40 W réels à ce stade.
- Pour retrouver la correction Alpha.36 sans rétrograder : bande 150 W, gain 100 %, pas fin 300 W, en conservant les rampes existantes.
- En cas de rétrogradation : sauvegarder l'add-on et `/data` ; Alpha.36 ignore le nouveau fichier `.auto_fine` et conserve B3 / `.auto_ramps` inchangés. Ne pas désinstaller ni effacer SQLite. Vérification réelle du retour arrière encore ouverte.
- Une erreur d'infrastructure historique subsiste dans la grande suite (ancien SHA Git requis pour `git archive`) ; cette suite complète n'est pas revendiquée comme validée ici.
- Réserves B01–B10 et conformité électrique toujours ouvertes malgré les déclarations de validation matérielle du propriétaire ; aucune sortie physique n'a été activée par cette mission.

**Statut : logiciel développé et simulé, installation HAOS et réception physique non validées.**
