# ADR-006 : relever les mails à la demande, questions dans le terminal

Date : 2026-12-31 · Statut : accepté · Remplace l'[ADR-005](ADR-005-facture-par-mail.md)

## Contexte

L'ADR-005 prévoyait une relève toutes les 5 minutes et une confirmation par échange de mails. Au premier essai réel, l'utilisateur a jugé ce parcours trop complexe : il veut transférer depuis n'importe où, puis tout traiter devant l'ordinateur.

## Options considérées

- Garder les échanges par mail : facturer sans ordinateur, mais des codes, des commandes par mail, des envois et une reprise après coupure à maintenir.
- Relever à la demande et poser les questions dans le terminal.

## Décision

`invoice inbox`, lancée à la main, traite les facturations en attente avec le parcours de `invoice new`. L'outil n'envoie plus de mail et la relève automatique est supprimée. Restent valables de l'ADR-005 : lecture IMAP locale, aucune IA, alias `+compta` pour commencer.

## Conséquences

- Aucune facture ne peut être émise à distance.
- Il faut être devant l'ordinateur pour émettre.
- Chaque facturation d'une conversation est proposée séparément, et son suivi repose sur son contenu : l'essai réel a montré qu'un même mail peut en contenir deux.
