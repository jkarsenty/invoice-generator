# Suite du projet

Mise à jour : 2026-12-31. L'ordre suit la priorité de l'utilisateur, puis les échéances légales. Chaque lot commence par une SPEC validée.

| Lot | Résultat | Échéance | Prérequis |
|---|---|---|---|
| 1. Mails transférés | Transférer les mails, puis tout facturer avec `invoice inbox` | fait | aucun |
| 2. Import dans Qonto | Retrouver chaque facture dans Qonto, avec le même numéro et le même PDF | fait | aucun |
| 3. Mentions légales | Aucune facture ne sort sans ses mentions obligatoires | prochaine facture | textes validés par le comptable |
| 4. Avoirs | Corriger une facture déjà envoyée | au premier besoin | règles validées par le comptable |
| 5. Facturation électronique | Émettre par une plateforme agréée | 1er septembre 2027 | revue de sécurité, choix de la plateforme |

Les textes du lot 3 peuvent être demandés tout de suite : le gabarit sait déjà les afficher.

## Lot 1 : mails transférés

Développé ([SPEC-002](specs/SPEC-002-facture-par-mail.md)). Essayé sur la vraie boîte : les premières factures sont émises.

Ensuite, selon l'usage : un filtre Gmail pour ne plus transférer, ou une boîte dédiée.

## Lot 2 : import dans Qonto

Fait ([SPEC-003](specs/SPEC-003-import-qonto.md)) : premier import réel réussi le 2026-12-31, champs relus sans écart.

## Lot 3 : mentions légales

Le gabarit affiche déjà `footer` (émetteur) et `vat_note` (client), mais l'outil ne dit rien s'ils sont vides.

Mentions entre professionnels relevées sur la [fiche officielle](https://entreprendre.service-public.gouv.fr/vosdroits/F31808?region=france) (vérifiée par l'administration le 11 août 2026) :

| Mention | Où | État |
|---|---|---|
| numéro, dates, parties, lignes, totaux, échéance | gabarit | fait |
| forme juridique et capital social | `footer` | texte à fournir |
| taux des pénalités de retard | `footer` | texte à fournir |
| indemnité forfaitaire de recouvrement de 40 € | `footer` | texte à fournir |
| conditions d'escompte, ou leur absence | `footer` | texte à fournir |
| motif d'exonération de TVA | `vat_note` | texte à fournir par client exonéré |

À développer (petit) :

- `invoice new` avertit si `footer` est vide, ou si la TVA est à 0 sans `vat_note`.
- À trancher dans la SPEC : simple avertissement, ou refus d'émettre.

Terminé quand : une facture d'exemple porte toutes les mentions, et chaque oubli est signalé avant la confirmation.

## Lot 4 : avoirs

L'outil conseille aujourd'hui de « faire un avoir » sans savoir le produire.

Questions pour la SPEC :

- Numérotation : même suite que les factures, ou suite distincte ?
- Avoir total seulement, ou aussi partiel ?
- Mentions imposées, dont la référence à la facture d'origine.

Piste minimale : `invoice credit NUMERO` crée un avoir total depuis l'enregistrement figé, avec le même récapitulatif et la même confirmation que `new`.

Terminé quand : un avoir reprend exactement les montants de la facture d'origine et les deux restent dans `invoice list`.

## Lot 5 : facturation électronique

Les PME et micro-entreprises devront émettre des factures électroniques à partir du 1er septembre 2027 ([fiche officielle](https://entreprendre.service-public.gouv.fr/vosdroits/F31808?region=france)). La décision actuelle, « l'outil émet, Qonto reçoit », ne couvre pas cette échéance ([qonto.md](qonto.md)).

1. **Revue de sécurité** (préalable décidé, liste dans [qonto.md](qonto.md)).
2. **Choix**, à consigner dans un ADR, idéalement avant fin mars 2027 :
   - la plateforme émet : elle numérote et produit le document, l'outil prépare et contrôle ;
   - l'outil émet : il produit un fichier structuré (Factur-X) et le dépose sur la plateforme.
3. **Nouvelles mentions** : SIREN du client (déjà affiché), nature des opérations, option pour la TVA sur les débits si elle s'applique, adresse de livraison pour des biens.
4. **SPEC, développement, essai** sur une facture réelle avant l'été 2027.

Terminé quand : une facture créée par `invoice new` arrive chez le client par la plateforme, avec un seul numéro et des montants identiques.
