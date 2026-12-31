# ADR-005 : déclencher par mail, avec une relève locale et sans IA

Date : 2026-12-31 · Statut : accepté

## Contexte

Il faut pouvoir facturer depuis un téléphone, ou dès la réception de certains mails. Les données (IBAN, clients, factures) sont sur un Mac portable.

## Options considérées

- Piloter une session Claude Code à distance : rien à développer, mais il faut coller le mail et le Mac doit rester allumé.
- Agent IA relié à la boîte : un mail piégé pourrait lui donner des ordres, pour un texte que l'outil sait déjà lire.
- Service hébergé : disponible à toute heure, mais les données de facturation quittent la machine.
- Relève de la boîte par le Mac, en IMAP.

Pour l'adresse : alias `+compta`, libellé posé par un filtre, ou boîte dédiée.

## Décision

Relève locale toutes les 5 minutes. Un mail donne un récapitulatif, la réponse « ok » du propriétaire émet. La version initiale utilise l'alias `+compta`, qui ne demande rien à créer. Le libellé et la boîte dédiée marchent avec le même code.

## Conséquences

- Mac en veille : les mails attendent son réveil.
- Avec l'alias, le mot de passe d'application ouvre toute la boîte principale. La boîte dédiée supprime ce risque, sans développement.
- L'outil dépend de Gmail (recherche, libellés, verdict DMARC). Un autre fournisseur demanderait une autre classe d'accès.
- L'outil n'écrit jamais au client.
