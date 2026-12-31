# ADR-007 : importer dans Qonto par sa CLI officielle

Date : 2026-12-31 · Statut : accepté

## Contexte

Les factures émises ici doivent se retrouver dans Qonto avec le même numéro et le même PDF. L'étude du 2026-10-13 retenait le connecteur MCP. Depuis, Qonto propose un import qui conserve le PDF, et une CLI. L'utilisateur a un compte de facturation gratuit, sans compte bancaire.

## Options considérées

- CLI officielle `qonto` : droits limités aux factures, session dans le Trousseau, aucun virement possible.
- API avec une clé : la clé lit aussi les transactions.
- Connecteur MCP : passe par un agent IA, donc par le fournisseur du modèle.
- Créer la facture dans Qonto : un second document avec le même numéro.

## Décision

`invoice qonto` s'appuie sur la CLI officielle pour la connexion, la liste et la relecture. Il envoie lui-même le PDF avec le jeton de cette session, car la CLI 0.2.2 ne joint pas le fichier. Il n'envoie rien au client et ne supprime rien. L'outil émet, Qonto reçoit : cette décision d'octobre ne change pas. Le suivi est tenu à part, l'enregistrement de la facture n'est pas modifié (ADR-004).

## Conséquences

- L'outil dépend d'un programme jeune, qui cesse de fonctionner quand sa version est périmée.
- L'outil lit un jeton limité aux factures, en mémoire, le temps d'un envoi.
- Si Qonto corrige la CLI, l'envoi peut lui revenir et cette lecture disparaître.
- Les tests utilisent un faux programme et un serveur local.
- Le contrôle dépend de ce que Qonto lit dans le PDF.
- L'import ne produit pas de Factur-X : l'obligation d'émettre au 1er septembre 2027 reste à traiter.
