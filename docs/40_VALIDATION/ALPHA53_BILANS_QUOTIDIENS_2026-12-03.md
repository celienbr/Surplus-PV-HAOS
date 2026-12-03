# Alpha.53 — gel et historique des bargraphes d’énergie

Base publique Alpha.52 : `78d1a3f7c7d5f44395af2912d7cc582b385be83d`. Périmètre : SW82, affichage et archivage uniquement. La capture survient au premier contrôle serveur où une mesure valide du jour atteint la température de confort ou la dépasse, même si le navigateur est fermé. Un refroidissement ou une relance ne réécrit pas le bilan. Une lecture fraîche déjà au-dessus de la consigne peut constituer le premier bilan du jour. La date locale est celle d’Europe/Zurich. Les valeurs inconnues restent inconnues ; aucun rattrapage des jours non observés. La mesure, la régulation, les seuils, le DAC et les protections ne changent pas.

## Contrôles prépublication

- 82 tests Python réussis sur x86 et sous QEMU avec Python 3.12 de l’image ARM64 officielle utilisée par le Dockerfile ; quatre scripts JavaScript réussis.
- Chromium mobile (390 px), sur données simulées : dernier bilan figé, navigation, jour vide, retour Aujourd’hui.
- Démarrage HTTP et test d’une base SQLite temporaire sur ARM64 émulé : Alpha.52 → Alpha.53 → redémarrage Alpha.53 → retour à Alpha.52. Mesure existante et nouvelle archive conservées ; la version précédente ne présente pas l’archive mais ne la supprime pas. Aucun périphérique, ni connexion à Home Assistant.
- Slug, architecture, permissions et configuration Supervisor inchangés hors version. Archive, manifeste et cohérence des fichiers vérifiés par empreintes.
- Aucun essai par un Supervisor HAOS complet ni sur le Raspberry Pi du propriétaire. Statut expérimental, ticket non clôturé.

## Mise à jour et retour

Sauvegarder l’application et ses données depuis Home Assistant avant l’essai. Pour revenir à Alpha.52, restaurer la sauvegarde Alpha.52. Une sauvegarde réalisée avant Alpha.53 ne contient pas les archives créées par Alpha.53.
