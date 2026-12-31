# SPEC-002 : facturer les mails transférés

- Date : 2026-12-31 · Statut : validée le 2026-12-31 · Complète [SPEC-001](SPEC-001-v2-invoice-new.md)

## Comportement attendu

```text
1. Je transfère le mail du client à mon adresse +compta, depuis n'importe où.
2. Devant l'ordinateur, je lance `invoice inbox`.
3. Chaque facturation pas encore traitée passe dans le terminal, comme avec `invoice new`.
4. Les factures et leurs PDF sont créés sur la machine.
```

Règles :

1. **Toutes les questions se posent dans le terminal.** Aucun mail n'est envoyé.
2. **La boîte est lue, jamais modifiée** : rien n'est déplacé, supprimé ni marqué lu.
3. Rien n'est émis sans confirmation. Il n'y a pas de `--yes`.
4. Aucune IA : le texte suit le même parcours que `invoice new`, sans règle dupliquée.

## Adresse cible

| Option | `address` | Pour | Contre |
|---|---|---|---|
| **A. Alias** (choix actuel) | `moi+compta@gmail.com` | Rien à créer : Gmail livre l'alias dans la boîte principale | Le mot de passe d'application ouvre toute la boîte |
| **B. Libellé** `compta` | au choix | Aucun transfert : un filtre Gmail pose le libellé selon l'expéditeur ou l'objet | Filtre à créer ; même accès que A ou C |
| **C. Boîte dédiée** | `facturation@gmail.com` | L'outil n'a accès qu'aux mails de facturation | Un compte Google de plus |

Elles se cumulent. Passer de A à C ne change que `address` et le mot de passe.

## Contrats

### Commande : `invoice inbox`

Relève la boîte, puis traite les facturations par date de prestation, pour que les numéros se suivent dans le temps. Pour chacune :

- **facture émise** : la facturation est traitée ;
- **refus, erreur ou Ctrl-C** : « La garder pour plus tard ? ». `o` la repropose au prochain lancement, `n` l'écarte définitivement. Un second Ctrl-C arrête la commande, et la facturation reste à traiter.

Code retour : `0`, ou `1` si la boîte est injoignable, la configuration invalide, la commande interrompue ou lancée sans terminal.

### Configuration : `config/inbox.json` (non versionné)

```json
{"address": "moi+compta@gmail.com", "owner": "moi@gmail.com", "label": "compta"}
```

- `address` : alias ou boîte dédiée. Le compte relevé est l'adresse sans son `+…`.
- `owner` : seul expéditeur dont les transferts sont acceptés. Différent de `address`.
- `label` : libellé Gmail, `compta` par défaut.
- Mot de passe d'application : Trousseau, entrée `mac-dev-kit.perso.INVOICE_INBOX_PASSWORD`. Jamais dans un fichier ni un message.

### Mails lus

Ceux des 60 derniers jours adressés à `address` ou portant le libellé. Dans une conversation, sont proposés séparément le mail le plus récent contenant des lignes datées, et chaque mail cité qui annonce un total. Un mail cité sans total (un planning, par exemple) est ignoré.

### Suivi : `inbox/state.json` (non versionné)

Empreinte des facturations traitées (dates, quantités, descriptions, total) et date de traitement, sans contenu. La même facturation, citée dans un autre mail ou transférée deux fois, n'est donc proposée qu'une fois. Un mail sans ligne datée est repéré par son identifiant Gmail. Pour refacturer un mail écarté, le coller dans `invoice new`.

### Module

`invoice/inbox.py` rend les textes à facturer ; `invoice/cli.py` pose les questions et émet.

## Sécurité

- L'adresse d'un expéditeur se falsifie. Un transfert est reconnu s'il est dans les « Messages envoyés » de la boîte relevée (option A), ou si Gmail a inscrit lui-même un verdict DMARC `pass` pour le domaine du propriétaire (options A et C). Le libellé suffit : seul le propriétaire ou son filtre le pose.
- Les autres mails sont comptés à l'écran, jamais lus par le parseur.
- Les caractères de contrôle sont retirés du texte : un mail ne peut pas agir sur le terminal.
- Pièces jointes et liens ne sont jamais ouverts. Le contenu d'un mail de plus de 10 Mo n'est pas téléchargé.

## Cas limites

| Situation | Résultat |
|---|---|
| Quantité, client ou tarif manquant | Question dans le terminal |
| Total différent de celui du mail | Erreur avec l'écart ; la facturation peut être gardée, la suivante est traitée |
| Mail sans ligne datée, illisible ou trop gros | Jamais proposé ; son objet est affiché une seule fois |
| Prestations déjà présentes sur une facture (rectificatif, doublon) | Avertissement, et « non » proposé par défaut (aussi dans `invoice new`) |
| Mail en HTML seul, lignes coupées ou citées (`>`) | Converti et recollé |

## Critères d'acceptation

- **AC-1** — Chaque mail de référence, transféré depuis Gmail et depuis Apple Mail, est lu au bon total.
- **AC-2** — Une seule commande traite toutes les facturations en attente ; un second lancement n'en propose aucune.
- **AC-3** — Une information manquante est demandée dans le terminal.
- **AC-4** — Une facturation refusée revient ou non, selon la réponse ; une facturation bloquée n'empêche pas la suivante.
- **AC-5** — Un expéditeur falsifié est ignoré.
- **AC-6** — La boîte n'est pas modifiée et rien n'est envoyé.
- **AC-7** — Aucun secret dans les fichiers ni les messages d'erreur.

Tests : `tests/test_inbox.py`, sur une fausse boîte qui parle IMAP (`tests/fake_gmail.py`).

## Mise en place

Voir le [README](../../README.md#depuis-les-mails-transférés).

## Non-objectifs

- Répondre par mail ou envoyer la facture au client.
- Relever la boîte automatiquement.
- Lire des pièces jointes ou des photos.
