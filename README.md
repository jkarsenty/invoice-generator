# Invoice Generator

Colle un mail de facturation, relis le récapitulatif, récupère la facture PDF.

```bash
pbpaste | invoice new --open
```

Tout est local : clients et factures sont des fichiers JSON, le PDF tient sur une page A4.

## Installation

Il faut [uv](https://docs.astral.sh/uv/) et, sur macOS, `brew install pango` (rendu PDF).

```bash
uv sync
cp config/issuer.example.json config/issuer.json   # puis y mettre vos informations
ln -s "$PWD/bin/invoice" ~/.local/bin/invoice
```

Votre logo va dans `assets/logo.png`.

## Utilisation

```text
invoice new [FICHIER] [--client ID] [--date DATE] [--number N] [--yes] [--open]
invoice list
invoice pdf NUMERO [--open]
invoice inbox
invoice qonto [NUMERO]
```

`invoice new` lit un fichier, sinon le texte reçu par `|`, sinon demande les lignes une par une. L'outil propose la date (fin du mois de la dernière prestation) et le numéro suivant : `Entrée` accepte. Il ne demande que ce qui manque et n'écrit rien avant la confirmation finale.

### Ce qui est lu dans le mail

| Texte | Résultat |
|---|---|
| `07/10/2026 Cours - 18h30 - 20h30 (3h)` | une ligne de 3 h |
| `09/09/2026 Mentorat - 12h30 - 14h00` | 1,5 h, d'après l'horaire |
| `31/10/2026 Suivi (65€ /j) (6j)` ou `(6jx65€)` | 6 jours ; le prix vient de la fiche client |
| `31/08/2026 Régularisation (1 forfait)` | un forfait ; le prix est demandé s'il n'est pas dans la fiche |
| `Total : 2 385€ TTC` | contrôle : tout écart arrête la création |
| `Siren : 987654321` | reconnaît le client |

Un client inconnu se crée pendant le parcours, prérempli avec les coordonnées du mail.

### Corriger une facture

Avant envoi, relancer `invoice new` et reprendre le même numéro : l'outil demande s'il faut écraser. Après envoi, il faut un avoir, que l'outil ne gère pas.

### Depuis les mails transférés

Transférez les mails du client à `moi+compta@gmail.com`, depuis n'importe où. Devant l'ordinateur, `invoice inbox` traite toutes les facturations en attente, une par une, avec les mêmes questions que `invoice new`. Une facture refusée peut être gardée pour plus tard. L'outil lit la boîte sans la modifier et n'envoie rien.

Mise en place sur macOS, une fois :

1. Dans le compte Google, activer la validation en deux étapes et créer un [mot de passe d'application](https://support.google.com/accounts/answer/185833). Il donne accès à toute la boîte : il va dans le Trousseau, jamais dans un fichier.

   ```bash
   security add-generic-password -U -a "$USER" -s mac-dev-kit.perso.INVOICE_INBOX_PASSWORD -w
   ```

2. Copier `config/inbox.example.json` en `config/inbox.json` et y mettre vos adresses.

Pour ne rien transférer, créez dans Gmail un filtre qui pose le libellé `compta` sur les mails du client. Pour ne pas ouvrir votre boîte principale à l'outil, utilisez une boîte dédiée comme `address`. Comparaison dans la [SPEC-002](docs/specs/SPEC-002-facture-par-mail.md#adresse-cible).

### Import dans Qonto

`invoice qonto` propose une par une les factures absentes de Qonto, importe leur PDF tel quel, puis compare le numéro, le total et les dates avec ce que Qonto a lu. Rien n'est envoyé au client ni supprimé.

Mise en place, une fois, avec la CLI officielle de Qonto :

```bash
curl -fsSL https://install.qonto.com/cli | QONTO_INSTALL_DIR="$HOME/.local/bin" sh
```

```bash
qonto auth login --scopes client_invoice.write,client_invoices.read,offline_access
```

`qonto auth logout` retire l'accès. Limites et sécurité : [SPEC-003](docs/specs/SPEC-003-import-qonto.md).

### Depuis un script ou un agent

Sans terminal, l'outil ne pose pas de question : il prend les valeurs proposées et s'arrête en nommant ce qui manque. Sans `--yes`, il affiche le récapitulatif et n'écrit rien. Avec `--yes`, il n'écrase jamais une facture. Code retour : `0` succès, `1` erreur ou abandon, `2` mauvaise option. La dernière ligne de sortie est `PDF : <chemin>`.

### Depuis Claude Code

Le plugin `invoice-maker` montre l'aperçu, demande votre accord, puis émet.

```bash
claude plugin marketplace add .
claude plugin install invoice-maker@invoice-generator
```

## Données

| Fichier | Contenu |
|---|---|
| `config/issuer.json` | vos informations, dont `footer` (mentions légales) et `show_contact` |
| `clients/<id>.json` | un client ; `rates` donne un prix HT par `hour`, `day` ou `fixed`, `vat_note` la mention d'exonération |
| `invoices/<NUMERO>.json` | une facture émise, écrite par l'outil |
| `output/` | les PDF |
| `qonto/` | factures déjà importées dans Qonto |
| `config/inbox.json`, `inbox/` | réglages de la boîte mail et facturations déjà traitées |

Ces fichiers ne sont pas versionnés ; les `*.example.json` montrent chaque format. Tous les champs sont décrits dans la [SPEC](docs/specs/SPEC-001-v2-invoice-new.md). `INVOICE_DATA_DIR` désigne un autre dossier de données.

## Développement

```bash
uv run pytest
uvx ruff check .
```

Sur macOS, préfixer par `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` pour inclure les tests de rendu PDF.

- [docs/PRD.md](docs/PRD.md) : besoin et périmètre
- [docs/specs/](docs/specs/) : comportement détaillé
- [docs/adr/](docs/adr/) : décisions et leurs raisons
- [docs/ROADMAP.md](docs/ROADMAP.md) : suite du projet
- [docs/qonto.md](docs/qonto.md) : préalables à une intégration plus large

Licence MIT.
