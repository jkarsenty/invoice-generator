# ADR-003 : sans terminal, prendre les valeurs proposées mais exiger `--yes`

Date : 2026-12-30 · Statut : accepté

## Contexte

Un agent ou un script ne peut pas répondre aux questions. Le PRD voulait que chaque question devienne une erreur, date et numéro compris.

## Options considérées

- Tout exiger en options : l'agent devrait calculer lui-même la date et le numéro.
- Tout accepter : une facture pourrait partir sans que personne ne l'ait lue.
- Accepter les valeurs proposées, exiger `--yes` pour écrire.

## Décision

Troisième option. Une information sans valeur proposée (client, quantité, prix) est une erreur qui la nomme.

## Conséquences

- La commande sans `--yes` sert d'aperçu : récapitulatif complet, rien d'écrit, code retour 1.
- `--yes` n'écrase jamais une facture ; l'écrasement demande un humain devant un terminal.
- Le plugin Claude ne contient aucune règle métier.
