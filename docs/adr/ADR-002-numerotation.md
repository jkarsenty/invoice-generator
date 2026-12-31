# ADR-002 : série par client jusqu'en 2026, globale ensuite

Date : 2026-11-03 · Statut : accepté

## Contexte

Les séries de 2026 étaient tenues par client, hors de l'outil. Une séquence unique et continue par année est plus simple à justifier.

## Options considérées

- Série globale tout de suite : casse la continuité des séries en cours.
- Série par client pour toujours : plusieurs suites à surveiller.
- Bascule au 1er janvier 2027.

## Décision

Bascule en 2027, d'après l'année de la date de facture. Le numéro reste `NNNN-AAAAMMJJ-CLIENT`. L'outil propose la séquence suivante, l'utilisateur peut la changer.

Deux factures sont en conflit si elles ont la même séquence dans la même série, même si leurs dates, donc leurs numéros complets, diffèrent.

## Conséquences

- `new` refuse de travailler si une facture enregistrée est illisible : la séquence proposée serait fausse.
- À partir de 2027, la séquence d'un autre client ne peut pas être écrasée.
- L'ordre chronologique n'est pas contrôlé : l'utilisateur valide le numéro.
- `first_invoice_numbers` de l'émetteur sert à reprendre une série commencée ailleurs.
