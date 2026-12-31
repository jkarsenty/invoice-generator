"""Rend une facture en PDF A4 avec WeasyPrint, réduite au besoin pour tenir sur une page."""

import os
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from invoice import core

APP_DIR = Path(__file__).resolve().parents[1]
SCALES = [percent / 100 for percent in range(100, 45, -5)]


def render(record: dict, output: Path, logo: Path) -> int:
    """Écrit le PDF et rend son nombre de pages (plus d'une si 50 % ne suffit pas).

    Lève RuntimeError si le rendu échoue ; un PDF existant reste alors intact.
    """
    try:
        # Import tardif : `invoice list` doit marcher sans les bibliothèques système.
        from weasyprint import HTML
    except (ImportError, OSError):
        raise RuntimeError(
            "bibliothèques de WeasyPrint introuvables (macOS : brew install pango, "
            "puis lancer bin/invoice)"
        ) from None

    amounts = core.totals(record["items"], record["vat_rate"])
    environment = Environment(loader=FileSystemLoader(APP_DIR / "templates"), autoescape=True)
    environment.filters |= {"money": core.fmt_money, "number": core.fmt_number, "date": core.fmt_date}
    template = environment.get_template("invoice.html")
    logo = logo if logo.exists() else APP_DIR / "assets" / "logo.example.png"
    temporary = output.with_name(f".{output.name}.tmp")
    try:
        # On compose sur une page plus grande, puis on la ramène à l'échelle A4.
        for scale in SCALES:
            html = template.render(
                invoice=record,
                totals=amounts,
                rows=zip(record["items"], amounts["lines"]),
                quantity=core.fmt_quantity,
                logo_uri=logo.resolve().as_uri(),
                scale=scale,
            )
            document = HTML(string=html, base_url=str(APP_DIR)).render()
            if len(document.pages) == 1:
                break
        output.parent.mkdir(parents=True, exist_ok=True)
        document.write_pdf(temporary, zoom=scale)
        os.replace(temporary, output)
    except Exception as exc:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"échec du rendu PDF : {exc}") from exc
    return len(document.pages)
