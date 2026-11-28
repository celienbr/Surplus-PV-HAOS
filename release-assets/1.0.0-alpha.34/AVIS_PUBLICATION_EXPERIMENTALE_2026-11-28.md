# Alpha.34 — avis de publication expérimentale (28.11.2026)

**Attention : distribution de recette, NON validée pour la chauffe réelle.**

Le propriétaire a explicitement autorisé le 28.11.2026 la mise à disposition de l’Alpha.34 comme mise à jour proposée dans Home Assistant. Cette autorisation concerne uniquement la **publication du logiciel** ; elle n'autorise ni installation depuis cette session, ni activation du DAC ou du CELDUC, ni commande de chauffe physique, ni réception électrique.

- Code de référence : `celienbr/Surplus-PV` branche `work/alpha34`, commit `b1ecafdb1041afe4b2c1df79972af1bb6a2fc935`.
- Base publique de distribution : Alpha.33 au commit `dc29427491e51da659bcc0c660abb8939ca9a0b1`.
- Paquet de recette : `SurplusPV-HAOS-1.0.0-alpha.34-RECETTE-b1ecafdb.zip`, SHA-256 `a00f18c21d2968b7a407c328f7dc9c5e460e2b5c68a6c7177519642c6aae9ab8`.
- `config.yaml` affiche `1.0.0-alpha.34`, `stage: experimental`, et conserve le slug `surplus_pv_diagnostic`.
- Contrôles : 17 tests Python ciblés réussis ; archive ZIP et manifeste vérifiés. Validation de l'installation Supervisor HAOS aarch64 et d'Ingress non réalisée.
- #84 : correctif UI local testé, validation HAOS restante.
- #82 : mémorisation quotidienne expérimentale, dépend des données fiables de #85.
- #85 : causes de « 0 minute de couverture » sur le Pi non établies ; aucune répartition artificiellement complétée.
- #86 : répétition du même échantillon corrigée dans les tests, mais import réseau simulé défavorable dans certains scénarios ; aucune qualification AUTO en puissance.

**Avant toute installation d'essai :** désactiver les installations de mises à jour automatiques, effectuer une sauvegarde complète de l'add-on, de `/data`, des options et de l'historique, et prévoir la restauration Alpha.33. L'essai utilisateur annoncé doit se faire avec **puissance du boiler isolée et absence de tension vérifiée par une personne compétente** ; aucune mesure d'ACK I²C ne démontre le courant DAC ni l'état électrique du CELDUC. Arrêter la recette si la commande, le heartbeat ou les diagnostics sont ambigus.

Ce fichier trace une publication expérimentale demandée par l'utilisateur. Les issues #82, #84, #85 et #86 restent ouvertes tant que leur recette/acceptation n'est pas démontrée. La version n'est ni approuvée pour la chauffe réelle ni homologuée ; les réserves B01–B10 documentaires sont maintenues.
