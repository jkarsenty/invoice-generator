# SPEC-003 : importer les factures dans Qonto

- PRD lié : [PRD](../PRD.md) (§8, hors périmètre à ce jour) · Statut : validée et développée le 2026-12-31, premier import réel réussi le même jour · Date : 2026-12-31

Documentation Qonto et aide de la CLI 0.2.2 lues le 2026-12-31. L'import a été confirmé sur le compte réel de l'utilisateur.

## Comportement attendu

```text
1. Je crée mes factures avec `invoice new` ou `invoice inbox`.
2. Je lance `invoice qonto`.
3. Pour chaque facture absente de Qonto : numéro, client, total, puis « L'importer ? ».
4. Le PDF part tel quel ; l'outil relit ce que Qonto a enregistré et signale tout écart.
```

Règles :

1. **La facture locale fait foi** : même numéro, même PDF. Qonto ne crée ni numéro ni document.
2. **Rien ne part vers le client.** L'outil n'appelle jamais les fonctions d'envoi de Qonto.
3. Aucun import sans confirmation, facture par facture. Il n'y a pas de `--yes`.
4. Aucune IA dans le parcours. C'est l'utilisateur qui se connecte et lance la commande.

### Compte de facturation gratuit

L'utilisateur a un compte Qonto de facturation, sans compte bancaire. Qonto décrit ce même import avec un compte « Qonto PA » gratuit ([PA as a Service](https://docs.qonto.com/partnerships/plateforme-agreee-as-a-service.md)). Essai du 2026-12-31 par l'utilisateur : la CLI accepte ce compte en lecture (liste vide, sans erreur). Le même jour, une première facture a été importée et vérifiée : ce compte a bien le droit d'importer.

### Envoi du fichier

Premier import réel, le 2026-12-31 : Qonto a répondu `422 no_files`. La CLI 0.2.2, dernière version publiée, envoie le chemin du PDF comme un texte au lieu de joindre le fichier (vérifié sur un serveur local avec un faux jeton). `invoice` envoie donc lui-même le PDF, avec le jeton de la session de la CLI. Validé par l'utilisateur le 2026-12-31.

### Voie retenue

| Option | Pour | Contre |
|---|---|---|
| **A. CLI officielle `qonto`, import** (retenue) | PDF conservé, droits limités aux factures, session dans le Trousseau, virements impossibles, pas de connexion à programmer | Un programme de plus, encore jeune ; l'envoi du fichier est à notre charge |
| B. API avec une clé | Aucun programme de plus | La clé ne se limite pas aux factures : elle lit aussi les transactions |
| C. Connecteur MCP (choix d'octobre) | Déjà étudié | Demande un agent IA : les données passent par le fournisseur du modèle |
| D. Créer la facture dans Qonto | Factur-X produit par Qonto | Un second document avec le même numéro ; clients à créer dans Qonto |

Décision consignée dans l'[ADR-007](../adr/ADR-007-import-qonto-par-cli.md).

## Contrats (API, événements, entrées/sorties)

### Commande

```text
invoice qonto [NUMERO]
```

Sans numéro : toutes les factures pas encore traitées, de la plus ancienne à la plus récente. Avec un numéro : celle-là seulement, même si elle avait été écartée.

```text
=== Facture 1/2 : 0012-20260731-DEMO | Demo Client | 697,50 € TTC
L'importer dans Qonto ? (o/n) [o] :
Importée et vérifiée.

1 facture(s) dans Qonto, 0 à vérifier, 1 gardée(s) pour plus tard.
```

- Refus : « La garder pour plus tard ? ». `n` l'écarte ; utile pour les factures déjà saisies à la main dans Qonto.
- Code retour : `0`, ou `1` si `qonto` est absent, la session expirée, la commande interrompue ou lancée sans terminal. Un refus sur une facture n'arrête pas les suivantes.

### Appels à Qonto

| Étape | Commande | Point d'accès |
|---|---|---|
| Chercher un doublon | `qonto client-invoices list --all --per-page 100 --exclude-imported=false` | `GET /v2/client_invoices?exclude_imported=false` |
| Importer | `qonto auth token`, puis envoi du PDF en HTTPS par `invoice`, un par appel | `POST /v2/client_invoices/bulk` |
| Vérifier | `qonto client-invoices get <id>` | `GET /v2/client_invoices/{id}` |

- CLI lancée sans interpréteur de commandes, arguments en liste, sortie JSON, délai maximal de 60 secondes.
- Les factures importées sont exclues de la liste par défaut : l'option qui les inclut est indispensable au contrôle des doublons.
- `import_clients` reste désactivé : aucun client n'est créé dans Qonto.
- Qonto lit le PDF après l'import : la vérification est retentée pendant 12 secondes, puis à chaque lancement suivant.

### Connexion (par l'utilisateur, une fois)

```bash
qonto auth login --scopes client_invoice.write,client_invoices.read,offline_access
```

Pour envoyer un PDF, `invoice` lit le jeton en mémoire, le temps d'une requête vers `thirdparty.qonto.com`, sans suivre de redirection. Il ne l'affiche ni ne l'enregistre. Sans session valide, il affiche cette commande et s'arrête.

### Module

`invoice/qonto.py` : appels à la CLI, comparaison, suivi. `cli.py` pose les questions. C'est le seul module qui lance `qonto` ou contacte Qonto.

## Modèle de données

`qonto/state.json` (non versionné). L'enregistrement `invoices/<NUMERO>.json` ne change pas ([ADR-004](../adr/ADR-004-copies-figees.md)).

```json
{
  "0012-20260731-DEMO": {
    "status": "importée",
    "qonto_id": "019c688e-4adc-795b-b0fb-c9be149262dd",
    "fingerprint": "empreinte de l'enregistrement importé"
  }
}
```

| `status` | Sens |
|---|---|
| `en cours` | écrit avant l'envoi ; la réponse n'a pas été reçue |
| `importée` | Qonto a la facture, contrôlée sans écart |
| `à vérifier` | Qonto a la facture, avec un écart ou un champ non lu |
| `écartée` | ne plus proposer |

Contrôle après import :

| Local | Qonto |
|---|---|
| `number` | `number` |
| total TTC recalculé | `total_amount` |
| `issue_date`, `due_date` | `issue_date`, `due_date` |

## Cas limites et erreurs

| Situation | Résultat |
|---|---|
| Numéro déjà dans Qonto | Pas d'import ; l'identifiant est retenu et le contrôle est fait |
| Réponse perdue (réseau, Ctrl-C) | Au lancement suivant, une facture de même numéro est reliée. Sinon, avertissement et « non » proposé par défaut. La documentation en ligne dit que l'import crée des doublons, l'aide de la CLI dit l'inverse : l'outil suppose le pire |
| Déposée à la main, numéro mal lu par Qonto | Reconnue au même total et à la même date : avertissement et « non » proposé par défaut |
| Qonto n'a pas lu un champ, ou l'a mal lu | `à vérifier`, avec les deux valeurs. Rien n'est corrigé ni supprimé à distance |
| PDF absent de `output/` | Régénéré depuis l'enregistrement |
| PDF de plus de 5 Mo (limite Qonto) | Erreur avant l'envoi |
| Facture remplacée après son import | L'empreinte diffère : avertir que Qonto garde l'ancienne version, à supprimer dans Qonto avant de réimporter |
| Remplacement d'une facture importée dans `invoice new` | Avertissement avant la question d'écrasement |
| `qonto` absent ou périmé (code 3), session expirée, droits insuffisants | Erreur avec la commande à lancer |
| Facture retirée ici, encore dans Qonto (date changée, par exemple) | Signalée à chaque lancement |
| Refus de Qonto sur une facture | Première ligne du message affichée ; un rejet net (HTTP 4xx) ne laisse pas la facture « en cours » ; la facture est gardée, la suivante est traitée |

## Sécurité

Revue réduite à la voie A, à relire par l'utilisateur **avant le premier import réel** :

1. **Droits.** Seulement les factures clients. La CLI ne peut pas faire de virement. À savoir : `client_invoice.write` permet aussi d'envoyer ou de supprimer des factures ; seul le code de `invoice` l'interdit.
2. **Installation.** Le script officiel vérifie la somme de contrôle. Version 0.2.2 installée le 2026-12-31, signature Apple de Qonto vérifiée.
3. **Agent IA.** La session est utilisable par tout programme lancé par l'utilisateur, donc par Claude Code. `invoice qonto` refuse de tourner sans terminal ; interdire `qonto` dans les permissions de l'agent.
4. **Données envoyées.** Le PDF de la facture : identité, IBAN, client, prestations. Rien d'autre.
5. **Affichage.** Ni jeton, ni lien de téléchargement, ni réponse brute de Qonto.
6. **Révocation.** `qonto auth logout`, puis « applications connectées » dans Qonto.

## Critères d'acceptation (testables)

- **AC-1** — Une facture confirmée donne un seul appel d'import, avec le PDF de `output/`, et le statut `importée`.
- **AC-2** — Un second lancement ne propose plus une facture importée ou écartée.
- **AC-3** — Un numéro déjà présent dans Qonto n'est pas importé une seconde fois.
- **AC-4** — Après une réponse perdue, aucun renvoi n'a lieu sans accord.
- **AC-5** — Un total, un numéro ou une date différents ou absents donnent `à vérifier` et affichent l'écart.
- **AC-6** — Sans terminal, sans `qonto` ou sans session : code 1, message utile, aucun import.
- **AC-7** — Seuls les appels du tableau sont faits. Aucun envoi au client, aucune suppression.
- **AC-8** — Une facture modifiée après son import est signalée.
- **AC-9** — `invoices/*.json` et les PDF déjà présents ne sont jamais modifiés.
- **AC-10** — Le PDF est joint comme fichier, à l'octet près. Le jeton n'apparaît ni à l'écran, ni dans un fichier, ni dans une erreur.

## Plan de test

- **Automatique** : un faux programme `qonto` placé dans le PATH, qui note ses arguments et rend des réponses JSON d'exemple, et un serveur local qui refuse une demande sans fichier joint. Un test par critère et par cas limite. Aucun accès à Qonto.
- **Vraie CLI, en local** : `QONTO_CLI_BASE_URL` vers un serveur local, avec un faux jeton. Jamais avec la session réelle.
- **Premier essai réel, par l'utilisateur** : une seule facture, contrôlée dans Qonto. Une facture importée se supprime tant qu'elle n'est ni comptabilisée, ni liée à un lien de paiement actif, ni transmise en facture électronique.

## Non-objectifs

- Envoyer la facture au client, par mail ou en facture électronique.
- Produire du Factur-X. Qonto ne convertit pas un PDF simple : l'obligation du 1er septembre 2027 reste à traiter ([feuille de route](../ROADMAP.md)). La même voie d'import servira si l'outil produit un jour ce format.
- Suivre les paiements, rapprocher les virements, créer des clients ou des avoirs dans Qonto.
- Importer automatiquement à la fin de `invoice new`.

## Questions ouvertes

Réponses de l'utilisateur, le 2026-12-31 :

1. Il s'agit d'enregistrer les factures dans Qonto, comme il le ferait en les déposant à la main.
2. La voie A convient si elle marche avec son compte.
3. Il n'a pas de compte bancaire Qonto : les paiements n'y apparaîtront pas, et une facture payée devra y être marquée à la main.

Constaté au premier import réel :

4. Qonto a lu le numéro, le total TTC, la date et l'échéance de notre PDF, sans écart, pendant les 12 secondes de contrôle.
5. Le compte gratuit et les trois droits demandés suffisent.

Reste ouvert, sans effet sur l'outil : le statut que Qonto donne à une facture importée (à payer, ou autre).

## Sources

- [Import de factures](https://docs.qonto.com/api-reference/business-api/invoicing/client-invoices/bulk-import-client-invoices.md), [suppression](https://docs.qonto.com/api-reference/business-api/invoicing/client-invoices/delete-a-client-invoice.md), [Factur-X](https://docs.qonto.com/guides/invoicing/factur-x.md)
- CLI : [connexion](https://docs.qonto.com/cli/authentication.md), [sécurité](https://docs.qonto.com/cli/security.md), [facturation](https://docs.qonto.com/cli/commands/invoicing.md)
- [Clé API](https://docs.qonto.com/guides/authentication/api-key.md), [droits par point d'accès](https://docs.qonto.com/api-reference/business-api/introduction/authentication/scopes.md)
