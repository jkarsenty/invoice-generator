# PRD - Invoice Generator V2

Date : 2026-11-03 · Statut : livré le 2026-12-30 · Détail technique : [SPEC-001](specs/SPEC-001-v2-invoice-new.md)

## 1. Pourquoi une V2

La V1 a livré une CLI complète : cycle de vie `draft → issued → paid/cancelled`, 17 commandes, entrées JSON, sorties `--json` pour agent, plugin Claude. Dans les faits, une seule commande a servi : `invoices from-mail`. On colle le mail, la commande pose les questions manquantes, propose la date et le numéro, et sort le PDF. Les factures réelles ont été faites comme ça.

La V2 fait de ce parcours **le** produit et retire le reste.

## 2. Principe directeur

**Une commande, un parcours, des valeurs par défaut.**

- On donne un texte (mail collé) ou on saisit les lignes à la main. Les deux alimentent le même parcours.
- L'outil déduit tout ce qu'il peut, propose une valeur par défaut pour le reste, et `Entrée` l'accepte.
- Il ne pose une question que s'il lui manque une information.
- Il affiche un récapitulatif, demande une confirmation, puis écrit le PDF.
- Sans terminal (agent, script), il ne pose pas de question : il échoue en nommant ce qui manque.

## 3. Périmètre

### Dans la V2

- Créer une facture depuis un mail collé, un fichier texte ou une saisie ligne par ligne.
- Reconnaître le client (SIREN), et le créer à la volée s'il est inconnu.
- Calculer les montants depuis les tarifs du client (heure, jour).
- Proposer la date (fin du mois des prestations) et le numéro (séquence suivante), modifiables.
- Contrôler le total TTC annoncé par le mail.
- Écraser une facture existante de même numéro, après confirmation.
- Générer un PDF A4 d'une seule page : `output/Facture <CLIENT> <NNNN>-<AAAAMMJJ>.pdf`.
- Lister les factures, régénérer un PDF.

### Retiré par rapport à la V1

| Retiré | Pourquoi |
|---|---|
| Statuts `draft`, `issued`, `paid`, `cancelled` | Une facture existe ou non. Le paiement se suit dans la banque (Qonto). La correction se fait par écrasement (avant envoi) ou par avoir (après envoi, hors outil) |
| Brouillon et filigrane `BROUILLON` | Le récapitulatif terminal + la confirmation jouent ce rôle. On peut réécraser |
| `create`, `update`, `validate`, `issue`, `render`, `mark-paid`, `cancel`, `delete` | Remplacés par `invoice new` |
| Entrées `--from-json`, sorties `--json` | L'agent passe le texte du mail à `invoice new`, comme un humain |
| `clients create/update/delete/validate` | Création à la volée dans `invoice new`, modification en éditant le JSON |
| Tarifs nommés (`source_rate_id`, `label`, `default_quantity`) | Les mails donnent heures ou jours explicitement. Un prix par unité suffit |
| Contrôle chronologique de la numérotation | L'utilisateur voit et valide le numéro proposé |
| `id` interne `invoice_<id>.json` | Le numéro de facture est l'identifiant |

## 4. Parcours utilisateur

### 4.1 Depuis un mail

```bash
pbpaste | invoice new
```

1. **Lecture du texte.** Chaque ligne `JJ/MM/AAAA description (1,5h)` ou `(6j)` / `(9jx65€)` devient une ligne de facture. Sont aussi lus : `Total : … € TTC`, `Siren : …`, et le bloc d'adresse s'il existe.
2. **Client.** Trouvé par SIREN. Sinon : liste des clients connus, ou création (§4.3).
3. **Lignes incomplètes.** Une ligne sans quantité reconnue déclenche une question : `Quantité (ex. 1,5h ou 6j)`.
4. **Date de facture.** Proposée : dernier jour du mois de la dernière ligne. `Entrée` accepte.
5. **Récapitulatif.** Tableau des lignes, total HT, TVA, TTC. Si le mail annonce un total différent : arrêt, avec l'écart.
6. **Numéro.** Proposé : séquence suivante. On peut taper `9` ou `0009-20261031-DEMO`.
7. **Numéro déjà pris.** Affiche la facture existante et demande `L'écraser ? (o/n)`.
8. **Confirmation**, puis écriture du PDF et de l'enregistrement JSON. Affiche le chemin du PDF.

### 4.2 Saisie à la main

```bash
invoice new
```

Sans texte en entrée, l'outil demande le client (liste, ou création), puis les lignes une par une :

```text
Description : Dev IA Promo B Live Cours
Date [31/10/2026] :
Quantité (ex. 1,5h, 6j ou 1 forfait) : 3h
Description (Entrée pour terminer) :
```

La date par défaut est celle de la ligne précédente. Ensuite, même suite qu'en 4.1 à partir de l'étape 4. Il n'existe qu'un seul parcours : la saisie produit les mêmes lignes que le mail.

### 4.3 Client inconnu

L'outil propose de le créer. Les champs déjà lus dans le mail sont proposés par défaut (nom, adresse, SIREN, TVA). Il demande : nom, adresse, code postal, ville, SIREN, n° TVA, ID facturation électronique, taux de TVA, prix à l'heure, prix au jour. Le client est enregistré dans `clients/<id>.json`, l'`id` étant le nom en minuscules.

### 4.4 Options

```text
invoice new [FICHIER] [--client ID] [--date AAAA-MM-JJ] [--number N] [--yes] [--open]
invoice list
invoice pdf <NUMERO>
```

- `FICHIER` : texte du mail. Sinon stdin. Sinon saisie à la main.
- `--client`, `--date`, `--number` : imposent la valeur, la question n'est pas posée.
- `--yes` : pas de confirmation finale. N'écrase jamais une facture existante.
- `--open` : ouvre le PDF généré (`open` sur macOS). Aussi accepté par `invoice pdf`.
- `invoice list` : numéro, client, date, total TTC.
- `invoice pdf <NUMERO>` : régénère le PDF depuis l'enregistrement (après un changement de gabarit, par exemple).

### 4.5 Mode non interactif (agent, script)

Sans terminal joignable, une valeur proposée (date, numéro) est prise et affichée. Une information sans valeur par défaut devient une erreur explicite, code retour 1, sans rien écrire :

```text
Erreur: client inconnu (SIREN 123456789) : utilisez --client ou créez sa fiche dans clients/
Erreur: ligne 3 sans quantité : "31/10/2026 Suivi Discord"
```

Sans `--yes`, la commande affiche le récapitulatif puis s'arrête : un agent s'en sert d'aperçu avant de demander l'accord de l'utilisateur ([ADR-003](adr/ADR-003-mode-sans-terminal.md)).

## 5. Données

### 5.1 Émetteur : `config/issuer.json`

```json
{
  "company_name": "SASU EXEMPLE",
  "representative": "M. Prénom Nom",
  "address": "1 rue Exemple",
  "postal_code": "75000",
  "city": "Paris",
  "siren": "123456789",
  "vat_number": "FR00123456789",
  "einvoice_id": "123456789",
  "email": "contact@example.com",
  "phone": "+33 6 00 00 00 00",
  "show_contact": false,
  "iban": "FR76 …",
  "bic": "XXXXFRPP",
  "payment_method": "Virement bancaire",
  "payment_terms_days": 30,
  "default_vat_rate": 20,
  "footer": "SASU au capital de … € - RCS … - Pénalités de retard : … - Indemnité forfaitaire de recouvrement : 40 €"
}
```

- Obligatoires : `company_name`, `address`, `postal_code`, `city`, `siren`.
- `show_contact` : affiche représentant, email et téléphone. Défaut `false`.
- `footer` : texte libre des mentions légales, affiché en pied de page. Nouveau.

### 5.2 Client : `clients/<id>.json`

```json
{
  "id": "demo",
  "name": "DEMO",
  "address": "25 AVENUE EXEMPLE",
  "postal_code": "69000",
  "city": "LYON",
  "siren": "987654321",
  "vat_number": "FR11987654321",
  "einvoice_id": "987654321",
  "vat_rate": 0,
  "vat_note": "Exonération de TVA, article … du CGI",
  "rates": {"hour": 75, "day": 65}
}
```

- Obligatoires : `id`, `name`, `address`, `postal_code`, `city`.
- `rates` : un prix HT par unité (`hour`, `day`). Remplace les tarifs nommés de la V1.
- `vat_rate` : défaut `default_vat_rate` de l'émetteur.
- `vat_note` : mention affichée sous les totaux quand la TVA est à 0. Nouveau.

### 5.3 Facture : `invoices/<NUMERO>.json`

Écrit par l'outil, jamais à la main. C'est la trace de ce qui a été émis.

```json
{
  "number": "0010-20261031-DEMO",
  "issue_date": "2026-10-31",
  "due_date": "2026-11-30",
  "vat_rate": 0,
  "items": [
    {"date": "2026-10-07", "description": "Dev IA Promo B Live Mentorat - 12h30 - 14h00", "quantity": 1.5, "unit": "hour", "unit_price_ht": 75}
  ],
  "expected_total_ttc": 2385,
  "issuer": { "…": "copie figée de config/issuer.json" },
  "client": { "…": "copie figée de clients/demo.json" }
}
```

Les totaux ne sont pas stockés, ils se recalculent depuis les lignes. Les copies figées garantissent qu'un changement d'adresse ou de tarif ne modifie pas une facture passée, et que `invoice pdf` la redonne à l'identique.

## 6. Règles

### 6.1 Montants

- Ligne : `quantité × prix unitaire HT`, arrondie au centime (`Decimal`, arrondi au demi supérieur).
- TVA : calculée une fois sur le total HT.
- Un seul taux de TVA par facture : celui du client, sinon celui de l'émetteur.
- Total annoncé par le mail : doit égaler le TTC calculé au centime, sinon arrêt.

### 6.2 Numéro

- Format : `NNNN-AAAAMMJJ-CLIENT`. `NNNN` sur 4 chiffres, date de facture, `id` du client en majuscules.
- Proposition : plus grande séquence de l'année parmi `invoices/`, plus 1.
  - Année 2026 et avant : seules les factures **du même client** comptent (séries par client tenues jusqu'ici).
  - À partir de 2027 : toutes les factures de l'année comptent (séquence globale).
  - S'il n'y en a pas : `first_invoice_numbers[année]` de l'émetteur, sinon 1.
- L'utilisateur peut taper une autre séquence. Date et client restent calculés.
- Séquence déjà prise dans la même série, même à une autre date : écrasement seulement après confirmation explicite (jamais avec `--yes`). La question rappelle : « Si cette facture a déjà été envoyée, faites plutôt un avoir. » L'ancien JSON et l'ancien PDF sont supprimés **après** l'écriture réussie du nouveau PDF.

### 6.3 Lecture du mail

| Motif | Résultat |
|---|---|
| Ligne commençant par `JJ/MM/AAAA` | Une ligne de facture, datée |
| `(1,5h)`, `(1.5h)` en fin de ligne | `hour`, quantité 1,5 |
| `(6j)`, `(9jx65€)` en fin de ligne | `day`, quantité 6 ou 9 |
| `(65€ /j)` | Indication de tarif : retirée de la description, ignorée |
| `Total : 2 385€ TTC` | Total attendu |
| `Siren : 987654321` | Identification du client |

La description garde le texte tel quel, horaires compris, sans les parenthèses de quantité.

Le parseur ne contient aucune règle propre à un client. Les prix viennent toujours de `clients/<id>.json`.

### 6.4 PDF

- Gabarit unique : logo + nom de l'émetteur en en-tête, prestataire à gauche, client à droite (sans titres), même format des deux côtés (majuscules, « SIREN / SIRET », TVA, ID facturation électronique).
- Tableau : date, description, quantité, prix unitaire HT, montant HT. Puis totaux, `vat_note`, paiement, `footer`.
- **Une seule page A4** : si le contenu déborde, la mise en page est réduite par paliers de 5 % jusqu'à 50 %.
- Logo : `assets/logo.png`, sinon le logo d'exemple.
- Nom : `output/Facture <CLIENT> <NNNN>-<AAAAMMJJ>.pdf`.

## 7. Code

Exigences : code minimal (pas de couche à un seul appelant, pas d'option sans usage réel), docstrings et commentaires en français qui disent *pourquoi*, aucune dépendance de plus que Typer, WeasyPrint et Jinja2. Structure des modules, contrats et tests : [SPEC-001](specs/SPEC-001-v2-invoice-new.md).

## 8. Hors périmètre

- Qonto : étude et préalables dans [qonto.md](qonto.md). `invoices/<NUMERO>.json` est la base de l'export futur.
- Avoirs, multi-émetteurs.

La lecture des mails transférés a été ajoutée le 2026-12-31 : [SPEC-002](specs/SPEC-002-facture-par-mail.md).

## 9. Décisions

### 9.1 Prises le 2026-11-03

1. **Séquence proposée** : par client jusqu'au 31/12/2026, globale à partir du 01/01/2027 (§6.2).
2. **Écrasement** : la question d'écrasement affiche un avertissement, sans blocage (§6.2).
3. **`--open`** : ouvre le PDF après génération (§4.4).

### 9.2 Reportées

1. **Textes légaux** : contenu exact de `footer` (capital, RCS, pénalités) et de `vat_note` pour chaque client exonéré, à valider avec le comptable. Les deux champs sont prévus mais restent vides tant que les textes ne sont pas fixés ; rien n'est affiché s'ils sont absents.

## 10. Critères de succès

1. `pbpaste | invoice new` sur chacun des 4 mails de référence produit le bon PDF en appuyant seulement sur `Entrée`.
2. La saisie à la main d'une facture de 2 lignes prend moins d'une minute.
3. Un client inconnu se crée sans quitter le parcours.
4. Un total incohérent, une ligne illisible ou un client inconnu donnent une question en terminal, une erreur nommée sinon. Jamais une facture fausse.
5. Toute facture tient sur une page A4.
6. Le code tient en environ 700 lignes Python hors commentaires, chaque module se lit sans aller-retour.
