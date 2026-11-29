# Surplus PV Alpha.35 — compte rendu de construction et de recette logicielle

**29 novembre 2026 — statut : candidat expérimental installable, non reçu en chauffe réelle.**

## Références

- Source privée : `celienbr/Surplus-PV`, branche `fix/86-auto-asymmetric-ramps-20261129`,
  commit `25927254511f732af3badd0214fd97d2230286c8`, PR brouillon #87.
- Arbre source : `1732103abda4c39db1f54ba7895cd29076ca77a6`.
- Distribution publique de départ : `celienbr/Surplus-PV-HAOS` `main`,
  commit `7f22d5321c045b5ec46adc4c73ff70b910c64908` (Alpha.34).
- Numéro de version cible : `1.0.0-alpha.35` ; slug inchangé :
  `surplus_pv_diagnostic` ; architecture `aarch64`, canal `experimental`.
- Archive : `SurplusPV-HAOS-1.0.0-alpha.35-RECETTE-25927254.zip`.
- SHA-256 : `15be55788c64c5775c558410e43b314440683bf25c088ffbaf5b04c22cc18cc6`.
- Manifeste : `manifest-1.0.0-alpha.35.json` ; 53 fichiers, 7 fichiers modifiés
  par rapport au manifeste Alpha.34, tous les autres octets inchangés.
- La distribution reprend les deux modules source de la PR #87, avec un ajustement
  explicite de l'identifiant renvoyé par `api/status` (`Alpha.33` hérité de la
  branche privée → `Alpha.35`). Le reste de la logique est inchangé.

## Périmètre logiciel

Issue #86 : limite de montée **1 000 W** et de descente **3 000 W** par
nouvelle mesure gPlugK exploitable en AUTO de surplus ; bande morte ±150 W
autour de la cible réseau, avec réduction prioritaire pour import important.
Conservation de l'inhibition sur mesure non renouvelée, de l'arrêt immédiat
de sécurité et de la rampe d'appoint confort indépendante à 300 W.
Les watts affichés sont des **commandes**, pas une mesure de puissance.

## Essais exécutés (doubles sans sorties physiques)

| Contrôle | Résultat |
| --- | --- |
| 15 tests ciblés de la PR #87 sur la source du paquet | 15/15 OK |
| Compilation Python | OK |
| Vérification JavaScript ciblée | OK |
| Parser YAML du config Supervisor | OK, `1.0.0-alpha.35` |
| Identité Git des deux modules issus du commit source | SHA Git confirmés |
| Concordance manifeste et archive | 53/53 hashes exacts |
| Test de lecture ZIP | OK |
| Reconstruction identique, sans écraser | OK, SHA-256 stable |
| Simulation PV fluctuante à relevés 30 s | 28 → 21 variations, avec import légèrement supérieur |
| Installation HAOS aarch64 / Supervisor / Ingress | **Non exécutée** ; Docker indisponible |
| Test de puissance boiler, mesures DAC physiques | **Non exécutés** |

Une suite élargie précédente sur le même code avait 24 tests sans assertion
en échec et un test de retour arrière inachevé : objet historique Git
`2cb0a60baa4d89575d64ac4a7c50cca46af9b6ab` absent du clone superficiel.
Ce résultat n'est pas une validation du retour arrière HAOS.

## Réserves / décisions

- Les issues #82, #84, #85 et #86 demeurent ouvertes ; #86 n'est pas résolue
  sur des enregistrements de l'installation réelle.
- Aucun essai de sécurité électrique ni conformité B01–B10 n'est établi.
- Aucun accès au Raspberry Pi, aucune installation, aucune commande GPIO/I²C,
  aucun actionnement du CELDUC ou de la puissance boiler depuis cette mission.
- Avant essai sur site : sauvegarder l'add-on et `/data`, conserver l'Alpha.34,
  confirmer l'isolation électrique par une personne compétente ; les ACK DAC
  ne prouvent ni le courant analogique ni la coupure de la puissance.
- Si régulation inattendue : arrêter le test, préserver les journaux et revenir
  au code/paquet Alpha.34 dans la même application, sans désinstaller ni effacer
  la base SQLite et les préférences. Une restauration de sauvegarde peut effacer
  des données plus récentes et doit être réconciliée.

**Statut de validation : développé et testé sur doubles ; recette HAOS et
réception matérielle non réalisées.**
