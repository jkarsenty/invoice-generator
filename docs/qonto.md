# Qonto : étude et préalables

L'import de nos PDF est développé ([SPEC-003](specs/SPEC-003-import-qonto.md)). Ce document garde l'étude du 2026-10-13 pour une intégration plus large, où Qonto créerait la facture. À revérifier avant tout code.

## Constat

- Serveur MCP officiel : `https://mcp.qonto.com/mcp` (OAuth, une organisation par autorisation). Il gère clients, factures, devis et avoirs. Voir la [présentation](https://docs.qonto.com/mcp/overview) et les [capacités](https://docs.qonto.com/mcp/capabilities).
- Alternative : la [Business API](https://docs.qonto.com/api-reference/business-api/expense-management/client-quotes-notes/client-invoices/create-a-client-invoice), avec une clé ou OAuth (`client_invoice.write`).
- Par défaut, Qonto attribue le numéro et génère son propre PDF Factur-X à la finalisation. On peut fournir `number` (unique, 40 caractères au plus).
- La Business API accepte notre PDF (`upload_id`) ; non confirmé côté MCP.

## Décisions du 2026-10-13

1. **L'outil émet, Qonto reçoit.** Numéro et PDF locaux font foi ; le document généré par Qonto n'est jamais envoyé au client.
2. Connecteur MCP : remplacé par la CLI officielle ([ADR-007](adr/ADR-007-import-qonto-par-cli.md)).

À réexaminer si Qonto permet une mise en page suffisante, ou à l'approche de l'obligation d'émettre des factures électroniques : 1er septembre 2027 pour les PME, TPE et micro-entreprises, date à confirmer sur impots.gouv.fr. Un PDF simple ne suffira plus à cette échéance.

## Correspondance des champs

| Local | Qonto | Règle |
|---|---|---|
| `number`, `issue_date`, `due_date` | identiques | |
| identifiant Qonto du client (à ajouter à la fiche) | `client_id` | |
| `issuer.iban` | `payment_methods.iban` | doit être un IBAN Qonto |
| `description` | `title` + `description` | `title` : 40 caractères au plus |
| `quantity` | `quantity` | chaîne |
| `unit_price_ht` | `unit_price` | `{value, currency}`, 2 décimales |
| `vat_rate` | `vat_rate` | fraction : 20 devient `"0.2"` |
| motif d'exonération (à ajouter) | `vat_exemption_reason` | si la TVA est à 0 |

Garde-fou prévu : créer en `draft`, comparer numéro, lignes et totaux avec la facture locale, puis seulement finaliser.

## À vérifier sur le connecteur réel

- Le numéro fourni sur un brouillon est-il conservé à la finalisation ?
- Peut-on joindre notre PDF, et Qonto génère-t-il quand même le sien ?

## Préalable : revue de sécurité

**Aucun usage au-delà de l'import avant cette revue.** Ce que ses outils renvoient (soldes, transactions, IBAN) part chez le fournisseur du modèle. À passer en revue :

1. permissions de Claude Code accordées sans demande ;
2. connecteurs MCP, plugins, skills et hooks déjà installés ;
3. ce qui quitte la machine, et la conservation des données du compte ;
4. fichiers sensibles lisibles par l'agent (`privacy/`, `config/issuer.json`, `clients/`, `invoices/`) ;
5. mémoire persistante et contenus non fiables (mails, libellés de transactions) ;
6. côté Qonto : rôle, droits accordés, approbations, révocation, journal des accès.

Livrables : état des lieux, réglages à appliquer, règle d'usage (permis, à confirmer, interdit).
