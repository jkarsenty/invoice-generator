# ADR-001 : un seul parcours, sans statuts

Date : 2026-11-03 · Statut : accepté

## Contexte

La V1 offrait 17 commandes et un cycle `draft → issued → paid/cancelled`. Dans les faits, seule la création depuis un mail a servi. Le reste coûtait du code, des tests et de la documentation.

## Options considérées

- Garder la V1 et ajouter un raccourci : rien à réécrire, mais deux façons de tout faire.
- Un seul parcours `invoice new`, plus `list` et `pdf`.

## Décision

Un seul parcours. Une facture existe ou n'existe pas. Le récapitulatif et la confirmation remplacent le brouillon.

## Conséquences

- Le paiement se suit dans la banque, les avoirs se font hors de l'outil.
- Une erreur se corrige en réutilisant le numéro, avec confirmation, et seulement avant envoi.
- Un client se modifie en éditant son fichier JSON.
- Plus d'entrée JSON : un agent transmet du texte, comme un humain.
