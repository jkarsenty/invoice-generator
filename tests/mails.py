"""Mails de référence, anonymisés : même forme que ceux reçus chaque mois."""

SIGNATURE = """
Ta facture devra être adressée à  :
DEMO CLIENT - 25 AVENUE EXEMPLE - 69000 LYON
Siren : 987654321
N° TVA : FR11987654321
"""

SEPTEMBER = f"""Bonjour,

Détails :
02/09/2026 Dev IA Promo A Live Mentorat - 12h30 - 14h00 (1.5h)

Total : 112.50 € TTC
{SIGNATURE}"""

AUGUST = f"""Détails :
05/08/2026 Dev IA Promo A Live Mentorat - 12h30 - 14h00 (1.5h)
26/08/2026 Dev IA Promo A Live Mentorat - 12h30 - 14h00 (1.5h)
31/08/2026 Dev IA Promo A Suivi Q&R Discord (65€ /j) (6j)

Total : 615,00 € TTC
{SIGNATURE}"""

OCTOBER = f"""Détails :
07/10/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00 (1,5h)
13/10/2026 Dev IA Promo B Live présentation RNCP - 18h30-19h30  (1h)
14/10/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00  (1,5h)
14/10/2026 Dev IA Promo B Live Cours - 18h30 - 20h30  (3h)
15/10/2026 Dev IA Promo B Live Q&R - 18h30 - 20h30  (2h)
20/10/2026 Dev IA Promo B Live Cours - 18h30 - 20h30  (3h)
21/10/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00  (1,5h)
21/10/2026 Dev IA Promo B Live Q&R - 18h30 - 20h30  (2h)
22/10/2026 Dev IA Promo B Live Q&R - 18h30 - 20h30  (2h)
28/10/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00  (1,5h)
28/10/2026 Dev IA Promo B Live Cours - 18h30 - 20h30  (3h)
29/10/2026 Dev IA Promo B Live Q&R - 18h30 - 20h30  (2h)
31/10/2026 Dev IA Promo B Suivi Q&R Discord (65€ /j)   (9jx65€)

Total : 2 385€ TTC
{SIGNATURE}"""

REMINDER = f"""Bonjour,

Sauf erreur de notre part, nous n'avons pas reçu la facture des interventions suivantes :

Détails :
09/09/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00
16/09/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00
22/09/2026 Consult IA / Dev IA Promo B Live Cours - 18h30 - 21h30 (4h)
23/09/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00
30/09/2026 Dev IA Promo B Live Mentorat - 12h30 - 14h00
30/09/2026 Dev IA Promo B Suivi Q&R Discord (65€ /j) (3 unité)

Total : 945 € TTC
{SIGNATURE}"""

# mail, nombre de lignes, total TTC, date de facture proposée
REFERENCES = [
    (SEPTEMBER, 1, 112.5, "2026-09-30"),
    (AUGUST, 3, 615, "2026-08-31"),
    (OCTOBER, 13, 2385, "2026-10-31"),
    (REMINDER, 6, 945, "2026-09-30"),
]
