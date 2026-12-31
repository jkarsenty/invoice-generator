# ADR-004 : figer l'émetteur et le client dans la facture, ne pas stocker les totaux

Date : 2026-12-30 · Statut : accepté

## Contexte

`invoice pdf` doit redonner une facture passée à l'identique, même après un déménagement ou un changement de tarif.

## Options considérées

- Garder seulement l'identifiant du client : la facture change quand sa fiche change.
- Tout stocker, totaux compris : deux sources pour un même montant.
- Copier l'émetteur et le client, recalculer les totaux.

## Décision

Troisième option. `invoices/<NUMERO>.json` contient les lignes, le taux de TVA, l'échéance et les deux copies.

## Conséquences

- Les règles d'arrondi (ligne au centime, TVA une fois sur le HT) ne doivent plus changer : elles modifieraient les factures passées.
- Le gabarit, lui, peut évoluer : `invoice pdf` applique le gabarit courant.
- Un export futur devra calculer les totaux avec `core.totals`.
