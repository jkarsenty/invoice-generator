# SPEC-001 : V2 simple — commande unique `invoice new`

- PRD lié : [PRD.md](../PRD.md) · Date : 2026-11-04 · Statut : validée et livrée le 2026-12-30

## Comportement attendu

Un seul parcours produit une facture PDF d'une page, depuis un mail collé ou une saisie à la main :

```text
texte (stdin | fichier | rien)
  → lignes (mail.parse_mail, ou saisie ligne par ligne)
  → client (SIREN, sinon choix dans la liste, sinon création)
  → lignes complétées (quantité manquante, prix manquant)
  → date de facture (défaut : fin du mois de la dernière ligne)
  → récapitulatif + contrôle du total annoncé par le mail
  → numéro (défaut : séquence suivante) + écrasement éventuel
  → confirmation → PDF + enregistrement JSON → (--open)
```

Règles transverses :

1. **Une question n'est posée que si l'information manque.** Une valeur déduite est affichée, pas demandée, sauf la date et le numéro qui sont toujours proposés (`Entrée` accepte).
2. **Chaque réponse est validée à la saisie.** Réponse invalide : `Erreur: …` puis la même question. Rien n'est vérifié « à la fin » sauf le total.
3. **Rien n'est écrit avant la confirmation finale.** Un abandon (`Ctrl-C`, refus, erreur) ne laisse aucun fichier.
4. **Mode non interactif** (aucun terminal joignable) : une valeur déduite ou proposée est prise telle quelle et affichée ; une information sans valeur par défaut est une erreur qui la nomme ; la confirmation exige `--yes`.

## Contrats (API, événements, entrées/sorties)

### CLI

Point d'entrée inchangé : `bin/invoice` (exécute `python -m invoice.cli`).

```text
invoice new [FICHIER] [--client ID] [--date DATE] [--number N] [--yes] [--open]
invoice list
invoice pdf NUMERO [--open]
```

| Option | Effet |
|---|---|
| `FICHIER` | Texte du mail. Sinon stdin s'il n'est pas un terminal. Sinon saisie à la main |
| `--client ID` | Client imposé, SIREN ignoré. ID inconnu : erreur |
| `--date DATE` | Date de facture imposée (`AAAA-MM-JJ` ou `JJ/MM/AAAA`) |
| `--number N` | Séquence imposée (`9` ou `0009-20261031-DEMO` ; seul `NNNN` est retenu) |
| `--yes` | Pas de confirmation finale. N'écrase jamais : numéro existant = erreur |
| `--open` | Ouvre le PDF produit (`open` sur macOS, `xdg-open` ailleurs) |

Sorties :

- stdout : questions, récapitulatif, puis `PDF : <chemin>` en dernière ligne.
- stderr : `Erreur: <message>` .
- Codes retour : `0` succès, `1` erreur métier ou abandon, `2` usage invalide (Typer).
- Variable `INVOICE_DATA_DIR` : racine des données (défaut : racine du dépôt).

Questions et formats acceptés (une seule ligne chacune) :

| Question | Défaut | Accepté |
|---|---|---|
| `Client` | `nouveau` si le mail donne un SIREN inconnu, sinon le seul client existant, sinon aucun | un id de la liste, ou `nouveau` |
| `Quantité` | celle lue dans le mail | `1,5h`, `1.5 h`, `1h30`, `2 heures`, `6j`, `6 jours`, `1 forfait`, nombre > 0 |
| `Prix unitaire HT` | tarif du client pour l'unité | nombre ≥ 0, virgule ou point |
| `Date de facture` | fin du mois de la dernière ligne, sinon aujourd'hui | `AAAA-MM-JJ`, `JJ/MM/AAAA`, date réelle |
| `Numéro de facture` | séquence suivante (§6.2 PRD) | `N` ou `NNNN-AAAAMMJJ-CLIENT` |
| `L'écraser ?` | non | o/n |
| `Émettre la facture ?` | oui | o/n |

Saisie à la main (pas de texte en entrée), par ligne :

```text
Description :                                (ensuite : « Entrée pour terminer », au moins une ligne)
Date [<date de la ligne précédente, sinon aujourd'hui>] :
Quantité (ex. 1,5h, 6j ou 1 forfait) :
```

### Modules Python

| Module | Rôle | Dépend de |
|---|---|---|
| `invoice/mail.py` | Texte → lignes, total, SIREN, coordonnées du client. Sans entrée/sortie | — |
| `invoice/core.py` | Montants (`Decimal`), dates, numéros, enregistrement, formats d'affichage. Sans entrée/sortie | — |
| `invoice/data.py` | Lecture, validation et écriture atomique des JSON ; `InvoiceError`, seule exception métier | `core` |
| `invoice/pdf.py` | Rendu WeasyPrint, mise à l'échelle sur une page | `core` |
| `invoice/cli.py` | Typer, questions, récapitulatif, enchaînement | tous |

Une fonction `parse_*` lève `ValueError` avec un message affichable : la CLI repose la question, ou s'arrête si la valeur vient d'une option.

## Modèle de données

### `config/issuer.json`

| Champ | Requis | Type | Note |
|---|---|---|---|
| `company_name`, `address`, `postal_code`, `city`, `siren` | oui | str | |
| `country` | non | str | défaut `France`, affiché seulement s'il diffère |
| `vat_number`, `einvoice_id`, `iban`, `bic`, `payment_method` | non | str | |
| `representative`, `email`, `phone` | non | str | affichés seulement si `show_contact` |
| `show_contact` | non | bool | défaut `false` |
| `payment_terms_days` | non | int ≥ 0 | défaut 30 |
| `default_vat_rate` | non | nombre 0–100 | défaut 20 |
| `first_invoice_numbers` | non | `{"AAAA": int ≥ 1}` | défaut `{}` |
| `footer` | non | str | mentions légales, pied de page ; rien si absent |

### `clients/<id>.json`

| Champ | Requis | Type | Note |
|---|---|---|---|
| `id` | oui | `[a-z0-9][a-z0-9_-]*` | égal au nom du fichier |
| `name`, `address`, `postal_code`, `city` | oui | str | |
| `country`, `siren`, `vat_number`, `einvoice_id`, `email` | non | str | |
| `vat_rate` | non | nombre 0–100 | défaut : celui de l'émetteur |
| `payment_terms_days` | non | int ≥ 0 | défaut : celui de l'émetteur |
| `vat_note` | non | str | affichée sous les totaux si TVA = 0 ; rien si absent |
| `rates` | non | `{"hour"?: n, "day"?: n, "fixed"?: n}` | prix HT par unité |

Création à la volée : `id` = nom en minuscules, caractères hors `[a-z0-9]` remplacés par `-`. Id déjà pris : question `Identifiant`.

### `invoices/<NUMERO>.json`

```json
{
  "number": "0010-20261031-DEMO",
  "issue_date": "2026-10-31",
  "due_date": "2026-11-30",
  "vat_rate": 0,
  "items": [{"date": "2026-10-07", "description": "…", "quantity": 1.5, "unit": "hour", "unit_price_ht": 75}],
  "expected_total_ttc": 2385,
  "issuer": {"…": "copie de config/issuer.json au moment de l'émission"},
  "client": {"…": "copie de clients/<id>.json sans rates"}
}
```

- Clés exactes ci-dessus ; `expected_total_ttc` seulement si le mail en donnait un.
- Les totaux ne sont pas stockés : ils se recalculent depuis `items` et `vat_rate` (source unique).
- `due_date` = `issue_date` + `payment_terms_days` (client, sinon émetteur).
- `unit` ∈ `hour`, `day`, `fixed`.

### PDF

`output/Facture <CLIENT> <NNNN>-<AAAAMMJJ>.pdf`, `<CLIENT>` = id client en majuscules. Gabarit actuel (`templates/invoice.html`, `invoice.css`), plus `footer` et `vat_note`. Logo `assets/logo.png`, sinon `assets/logo.example.png`. Mise à l'échelle par paliers de 5 % de 100 % à 50 % jusqu'à tenir sur une page.

## Cas limites et erreurs

| Situation | Interactif | Non interactif |
|---|---|---|
| Texte vide ou sans ligne datée | `0 ligne détectée` puis saisie à la main | Erreur `aucune ligne datée dans le texte` |
| Ligne sans quantité ni plage horaire | Question `Quantité` pour cette ligne | Erreur `ligne N sans quantité : "<ligne>"` |
| `(3 unité)` sans indication `(… €/j)` | Question `Quantité` | Erreur, idem |
| Plage horaire `12h30 - 14h00` sans quantité | 1,5 h, affiché | idem |
| Plage et quantité `(4h)` | la quantité gagne | idem |
| Plage invalide (`20h00 - 18h00`) | ignorée → question | erreur |
| SIREN absent ou inconnu | Choix du client ou `nouveau` | Erreur `client inconnu (SIREN …) : utilisez --client` |
| `--client` inconnu | Erreur | Erreur |
| Pas de tarif pour l'unité | Question `Prix unitaire HT` | Erreur `pas de tarif <unit> pour <client>` |
| Total mail ≠ TTC calculé | Arrêt : `total annoncé X ≠ calculé Y (écart Z)` | idem |
| Séquence déjà prise dans la série (même à une autre date) | Avertissement + `L'écraser ? [o/N]` ; non → nouvelle question numéro | Erreur `numéro … déjà utilisé` |
| Numéro existant avec `--yes` | Erreur | Erreur |
| Séquence prise par un autre client (série globale) | Erreur, nouvelle question ; jamais d'écrasement | Erreur |
| PDF du même nom sans facture enregistrée | Même question d'écrasement | Erreur |
| Date impossible dans le mail (`31/13/2026`) | Question `Date` pour cette ligne | Erreur `ligne N sans date valide` |
| Facture illisible dans `invoices/` | `new` s'arrête (la séquence serait fausse) ; `list` avertit et continue | idem |
| Total annoncé HT | Ignoré, non comparable au TTC | idem |
| Date future | Acceptée (pas de blocage) | idem |
| `config/issuer.json` absent ou invalide | Erreur nommant le fichier et le champ | idem |
| Client JSON invalide | Ignoré dans la liste, avertissement stderr ; erreur s'il est choisi | idem |
| Échec du rendu PDF | Erreur ; aucun JSON écrit, ancien PDF intact | idem |
| Contenu au-delà de 50 % d'échelle | PDF de plusieurs pages + avertissement | idem |
| `Ctrl-C` | Sortie code 1, rien d'écrit | — |

Prestation (date et quantité) déjà présente sur une facture du client : avertissement, et « non » proposé par défaut à la confirmation.

Écrasement accepté : le PDF puis le JSON sont écrits atomiquement ; si la date a changé, l'ancienne facture et son PDF sont ensuite supprimés.

## Critères d'acceptation (testables)

- **AC-1** — Les 4 mails de référence (§Plan de test) donnent, sans autre saisie que `Entrée`, le nombre de lignes et le total TTC attendus, et un PDF d'une page.
- **AC-2** — `printf … | invoice new --client demo --yes` sur un mail complet, sans terminal joignable, écrit le PDF et le JSON et finit par `PDF : <chemin>`, code 0.
- **AC-3** — Sans terminal joignable, une ligne sans quantité, un client inconnu, un numéro déjà pris ou l'absence de `--yes` donnent code 1, un message nommant l'information, et aucun fichier écrit.
- **AC-4** — Une réponse invalide (`3`, `hour`, `31/13/2026`, `abc`, client inconnu) affiche `Erreur:` et repose la même question ; la réponse valide suivante est prise.
- **AC-5** — Saisie à la main de 2 lignes (`3h` et `6j`) pour `demo` : total = 3×75 + 6×65 = 615,00 €.
- **AC-6** — Client inconnu + `nouveau` : les champs lus dans le mail sont proposés par défaut ; `clients/<id>.json` est écrit à la confirmation finale seulement.
- **AC-7** — Séquence proposée : 2026 → max de la série du client + 1 ; 2027 → max de l'année tous clients + 1 ; aucune facture → `first_invoice_numbers[année]`, sinon 1.
- **AC-8** — Écrasement : l'ancien JSON est remplacé, le PDF régénéré ; refus → nouvelle question du numéro ; jamais d'écrasement avec `--yes`.
- **AC-9** — Total du mail différent : code 1, écart affiché, rien d'écrit.
- **AC-10** — `invoice list` affiche numéro, client, date, TTC, trié par date puis numéro ; un JSON illisible est signalé sur stderr sans bloquer.
- **AC-11** — `invoice pdf <NUMERO>` régénère un PDF identique en contenu depuis les copies figées, même si `clients/` ou `config/` ont changé depuis.
- **AC-12** — Montants : ligne arrondie au centime (demi supérieur), TVA calculée une fois sur le HT.
- **AC-13** — Le PDF n'affiche ni représentant, ni email, ni téléphone si `show_contact` est absent ; affiche `footer` et `vat_note` seulement s'ils existent.
- **AC-14** — Le code V1 n'existe plus ; `ruff check` passe ; le paquet `invoice/` fait environ 700 lignes de code hors commentaires et docstrings.

## Plan de test

| Fichier | Couvre | Rendu |
|---|---|---|
| `tests/test_mail.py` | `parse_quantity`, `parse_line`, `parse_mail` : 4 mails de référence, bruit de copier-coller, plages horaires, `(3 unité)`, `client_hint` | — |
| `tests/test_core.py` | `totals` (arrondis), `vat_rate`, `default_issue_date`, `suggest_sequence` (2026 par client, 2027 global, `first_invoice_numbers`), `parse_number`, `pdf_name`, `build_record` (`due_date`, copies figées) | — |
| `tests/test_cli.py` | AC-2 à AC-10 via `CliRunner` sur un dossier temporaire (`INVOICE_DATA_DIR`) ; terminal simulé (interactif) et non joignable | PDF factice (fixture) |
| `tests/test_pdf.py` | AC-1 (une page sur 1, 13 et 39 lignes), AC-13 | WeasyPrint réel, ignoré si indisponible |

Jeux de référence anonymisés (`tests/mails.py`) :

| Mail | Lignes | Particularité | TTC |
|---|---|---|---|
| Septembre | 1 | `(1.5h)` | 112,50 € |
| Août | 3 | `(65€ /j) (6j)` | 615,00 € |
| Octobre | 13 | `(1,5h)`, `(9jx65€)` | 2 385,00 € |
| Relance septembre | 6 | plages horaires seules, `(3 unité)` | 945,00 € |

Vérification manuelle avant validation : `pbpaste | bin/invoice new --open` sur chaque mail, lecture du PDF.

## Migration depuis la V1

Faite le 2026-12-30 par un script jetable. Les factures émises ont été converties en `invoices/<NUMERO>.json`, totaux contrôlés. Les originaux, essais, brouillons et documents V1 sont dans `privacy/archive_v1/`, non versionné. Le code V1 reste dans l'historique git.

## Non-objectifs

- Statuts, brouillons, paiement, annulation, avoirs.
- Entrées `--from-json`, sorties `--json`, commandes de gestion des clients (édition = fichier JSON).
- Tarifs nommés, quantités par défaut, règles propres à un client dans le parseur.
- Contrôle chronologique des numéros.
- Multi-émetteurs. Le mail est traité par la [SPEC-002](SPEC-002-facture-par-mail.md), Qonto par la [SPEC-003](SPEC-003-import-qonto.md).
- Contenu des textes légaux (`footer`, `vat_note`) : champs prévus, textes à fournir plus tard.

## Décisions prises à la validation

1. Sans terminal, la date et le numéro proposés sont acceptés et affichés ; `--yes` reste obligatoire ([ADR-003](../adr/ADR-003-mode-sans-terminal.md)).
2. Le total attendu n'est pas demandé quand le mail n'en donne pas.
3. Les totaux ne sont pas stockés ([ADR-004](../adr/ADR-004-copies-figees.md)).
4. `docs/` est versionné, sans donnée client réelle.
5. Messages accentués, réponses `o`/`n`.

Écarts assumés par rapport au brouillon : la limite de 700 lignes ne compte ni commentaires ni docstrings (environ 1 000 lignes au total) ; la description est demandée avant la date en saisie manuelle, pour finir d'un seul `Entrée`.
