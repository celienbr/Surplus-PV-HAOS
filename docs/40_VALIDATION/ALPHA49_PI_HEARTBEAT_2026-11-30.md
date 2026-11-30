# SPV — Alpha.49 : Pi intermittent sans blocage du heartbeat

- Date de constat : 30.11.2026, 18:48 (Europe/Zurich).
- Preuve : capture propriétaire, calibration « ABORTED — Rapport Pi trop
  ancien pour un palier de calibrage », réseau 267 W, puis « Heartbeat
  GPIO réel sain requis ». Aucune courbe calculée.
- Références projet : SPV-D00, D01, D30, D50 ; manifeste Alpha.48.
- Source de départ : `celienbr/Surplus-PV`, branche
  `feat/97-night-calibration-alpha45-20261130`, PR #98 brouillon, commit
  `ad890e4fcd5c44da6b11e6692b792a8f03d0d626`, arbre
  `c6bf6d8254aa54182d05ee624f7aa3f5aab3d76a`.
- Distribution Alpha.48 : commit public
  `7c0f9cc399c846cd12c2bfc0940511a9e0c4f793`, arbre de base à relever.
- Issue dédiée : #100, liée à #97 et #99.

## Cause vérifiée en code

Alpha.48 testait Pi avec `max_age_seconds` (60 s par défaut) **et** une
nouvelle limite fixe de 45 s dans l'observation et l'acceptation du
calibrage. Après un refus, `_abort_night_calibration` demandait
inconditionnellement un défaut du service heartbeat, même quand le GP8600
acquittait zéro. Une séance réussie demandait également l'arrêt des
impulsions watchdog. Ces deux dispositions expliquent l'absence de
heartbeat après un essai ordinaire et l'impossibilité de recommencer.

## Correction et frontières de sécurité

Le délai de fraîcheur de Pi n'est plus doublé : le calibrage reprend le
`max_age_seconds` de gPlugK (60 s par défaut, option plafonnée à 300 s).
Quand Pi manque en phase OFF, le logiciel **attend à zéro** le prochain
rapport distinct, sans extrapoler la mesure. En phase ON, Pi manquant :
demande immédiate de zéro et interruption. OFF peut attendre au plus 240 s ;
ON reste limité à 120 s ; séance jusqu'à 60 min, navigateur bail 20 s.

Après abandon volontaire, refus de Pi, expiration ou fin normale, le
heartbeat reste normalement actif **uniquement si la demande de zéro GP8600
a réussi**. Aucune reprise AUTO, aucune chauffe persistée ni application
de courbe. Si zéro échoue, le défaut DAC et la coupure du permis watchdog
sont conservés ; une panne réelle des tâches critiques ou du watchdog
ne peut être réarmée automatiquement.

La courbe reste indirecte et ne prouve ni le courant SSR réel ni l'ouverture
du contacteur. Les garanties matérielles indépendantes et B01–B10 restent
hors de la portée du logiciel et ne sont pas validées.

## Résultats simulés

- 85 tests Python réussis : Pi âgé de 50 s accepté dans les 60 s ; Pi
  trop ancien en OFF provoque une attente à zéro ; le retour de deux
  événements frais distincts permet de reprendre ; Pi perdu pendant ON
  déclenche zéro ; abandon puis nouveau départ fonctionne sans relancer
  le heartbeat ; fin normale préserve le heartbeat ; échec I²C de zéro
  entraîne le défaut watchdog.
- 3 contrôles JavaScript (dont diagnostic de visibilité statique) réussis.
- Compilation Python, vérification de syntaxe JavaScript et `git diff --check`
  réussies.
- **Pas de banc matériel ni essai HAOS aarch64 réalisé.** Ces simulations
  ne sont pas des preuves de sécurité électrique.

État : **développé / simulé**. Restent à collecter après installation :
rapport JSON horodaté, séries d'événements Pi, capture état heartbeat avant
et après arrêt volontaire, preuve indépendante de zéro physique et décision
de validation. Sauvegarde obligatoire de l'add-on et `/data` ; rollback vers
Alpha.48 avec restauration `/data` après arrêt et vérification matérielle.
