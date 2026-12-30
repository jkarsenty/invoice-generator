"""Dossier de données temporaire et CLI lancée sans terminal réel."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from invoice import cli as cli_module

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def issuer() -> dict:
    return json.loads((REPO / "config" / "issuer.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def client() -> dict:
    return json.loads((REPO / "clients" / "client.example.json").read_text(encoding="utf-8"))


@pytest.fixture
def root(tmp_path, monkeypatch) -> Path:
    """Données : l'émetteur d'exemple et le client d'exemple (demo-client, SIREN 987654321)."""
    (tmp_path / "config").mkdir()
    (tmp_path / "clients").mkdir()
    shutil.copy(REPO / "config" / "issuer.example.json", tmp_path / "config" / "issuer.json")
    shutil.copy(REPO / "clients" / "client.example.json", tmp_path / "clients" / "demo-client.json")
    monkeypatch.setenv("INVOICE_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def fake_pdf(monkeypatch) -> list[dict]:
    """Remplace WeasyPrint par un fichier factice et garde les factures rendues."""
    rendered = []

    def render(record, output, logo):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"%PDF-stub")
        rendered.append(record)
        return 1

    monkeypatch.setattr(cli_module.pdf, "render", render)
    return rendered


@pytest.fixture
def invoice(root, fake_pdf, monkeypatch):
    """Lance `invoice ...` ; `answers` simule un terminal, `None` son absence."""

    def run(*args, mail: str | None = None, answers: list[str] | None = None):
        monkeypatch.setattr(cli_module, "_has_terminal", lambda: answers is not None)
        args = [str(a) for a in args]
        if mail is not None and answers is not None:
            path = root / "mail.txt"
            path.write_text(mail, encoding="utf-8")
            args.append(str(path))
            mail = None
        stdin = mail if answers is None else "".join(f"{a}\n" for a in answers)
        return CliRunner().invoke(cli_module.app, args, input=stdin)

    return run
