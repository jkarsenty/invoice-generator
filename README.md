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
- [docs/qonto.md](docs/qonto.md) : piste d'intégration bancaire, non développée

Licence MIT.
