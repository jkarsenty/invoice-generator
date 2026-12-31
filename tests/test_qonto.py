"""Import dans Qonto : faux programme `qonto` dans le PATH et serveur local, aucun compte."""

import http.client
import http.server
import json
import sys
import threading
from email import message_from_bytes

import pytest

from invoice import qonto
from tests.mails import OCTOBER, SEPTEMBER

TOKEN = "jeton-secret"
NUMBER = "0001-20261031-DEMO-CLIENT"
READ = {"number": NUMBER, "total_amount": {"value": "2385.0", "currency": "EUR"},
        "issue_date": "2026-10-31", "due_date": "2026-11-30"}

# Le faux Qonto : `box.json` tient les factures, les pannes à simuler et les appels reçus.
FAKE = """#!{python}
import json, sys
path = {path!r}
box = json.load(open(path))
args = sys.argv[1:]
box["calls"].append(args)
action = args[1]
code, out = 0, {{}}
if box["fail"].get(action):
    code = box["fail"][action]
    print(box.get("error", "Error: token expired") + "\\nsecret-detail", file=sys.stderr)
elif action == "list":
    out = {{"client_invoices": box["invoices"] if "--exclude-imported=false" in args else []}}
    out = box.get("odd_list", out)
elif action == "token":
    print(box["token"])
    json.dump(box, open(path, "w"))
    sys.exit()
elif action == "get":
    out = {{"client_invoice": next(i for i in box["invoices"] if i["id"] == args[2])}}
json.dump(box, open(path, "w"))
print(json.dumps(out))
sys.exit(code)
"""


class Upload(http.server.BaseHTTPRequestHandler):
    """Point d'import de Qonto : strict, il refuse une demande sans fichier joint."""

    def do_POST(self):
        account = self.server.account
        body = self.rfile.read(int(self.headers["Content-Length"]))
        form = message_from_bytes(f"Content-Type: {self.headers['Content-Type']}\r\n\r\n".encode() + body)
        files = [part for part in form.get_payload() if part.get_filename()
                 and part.get_param("name", header="content-disposition") == "client_invoices"]
        account.uploads.append([(part.get_filename(), part.get_payload(decode=True)) for part in files])
        assert self.path == "/v2/client_invoices/bulk"
        status, answer = account.get("reject") or (200, {})
        if self.headers["Authorization"] != f"Bearer {TOKEN}":
            status, answer = 401, {"errors": [{"code": "unauthorized", "detail": "expired"}]}
        elif len(files) != 1 or not files[0].get_payload(decode=True).startswith(b"%PDF"):
            status, answer = 422, {"errors": [{"code": "no_files", "detail": "missing"}]}
        elif status == 200:
            new = {"id": f"id-{len(account.get('invoices'))}", **account.get("read")}
            account.set(invoices=[*account.get("invoices"), new])
            answer = {"client_invoices": [{"invoice_id": new["id"], "file_name": files[0].get_filename()}]}
            status = 502 if account.get("lose_answer") else 200
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/ailleurs")
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    def log_message(self, *_args):
        pass


class Account:
    """Vue du test sur le faux compte Qonto."""

    def __init__(self, path):
        self.path, self.uploads = path, []
        self.set(invoices=[], read=READ, fail={}, lose_answer=False, calls=[], reject=None, token=TOKEN)

    def get(self, key):
        return json.loads(self.path.read_text())[key]

    def set(self, **values):
        box = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.path.write_text(json.dumps(box | values))

    def actions(self):
        return [call[1] for call in self.get("calls")]


@pytest.fixture
def account(root, tmp_path, monkeypatch):
    folder = tmp_path / "bin"
    folder.mkdir()
    box = Account(tmp_path / "box.json")
    program = folder / "qonto"
    program.write_text(FAKE.format(python=sys.executable, path=str(box.path)))
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(qonto, "READ_DELAY", 0)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Upload)
    server.account = box
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()

    def connect(host, timeout):
        assert host == "thirdparty.qonto.com"
        return http.client.HTTPConnection(*server.server_address, timeout=timeout)

    monkeypatch.setattr(http.client, "HTTPSConnection", connect)
    yield box
    server.shutdown()
    server.server_close()


@pytest.fixture
def october(account, invoice):
    """Une facture émise, prête à importer."""
    result = invoice("new", "--yes", mail=OCTOBER)
    assert result.exit_code == 0, result.output


def status(number=NUMBER):
    return qonto.load_state().get(number, {}).get("status")


def test_a_confirmed_invoice_is_imported_once_and_checked(root, account, october, invoice):
    before = {p: p.read_bytes() for d in ("invoices", "output") for p in (root / d).iterdir()}
    result = invoice("qonto", answers=[""])
    assert result.exit_code == 0 and "Importée et vérifiée" in result.output, result.output
    assert account.actions() == ["list", "token", "get"]
    pdf = root / "output" / "Facture DEMO-CLIENT 0001-20261031.pdf"
    assert account.uploads == [[(pdf.name, pdf.read_bytes())]]
    assert status() == "importée"
    assert "Aucune facture à importer" in invoice("qonto", answers=[]).output
    assert "déjà dans Qonto" in invoice("qonto", NUMBER, answers=[]).output
    assert len(account.uploads) == 1
    assert before == {p: p.read_bytes() for d in ("invoices", "output") for p in (root / d).iterdir()}


@pytest.mark.parametrize("answers, expected, proposed_again", [
    (["n", "o"], None, True), (["n", "n"], "écartée", False),
])
def test_a_refused_invoice_is_kept_or_dropped(account, october, invoice, answers, expected, proposed_again):
    invoice("qonto", answers=answers)
    assert status() == expected and account.uploads == []
    assert ("Facture 1/1" in invoice("qonto", answers=["n", "o"]).output) is proposed_again
    # Le numéro explicite la propose toujours.
    assert "Facture 1/1" in invoice("qonto", NUMBER, answers=["n", "o"]).output


def test_a_number_already_in_qonto_is_only_linked(account, october, invoice):
    account.set(invoices=[{"id": "manuel", **READ}])
    assert "Déjà dans Qonto" in invoice("qonto", answers=[]).output
    assert status() == "importée" and account.uploads == []


def test_a_manual_deposit_with_a_misread_number_is_flagged(account, october, invoice):
    account.set(invoices=[{"id": "manuel", **READ, "number": "F-1"}])
    result = invoice("qonto", answers=["", ""])
    assert "même total et même date" in result.output and account.uploads == []


@pytest.mark.parametrize("read, message", [
    ({}, "numéro : 0001-20261031-DEMO-CLIENT ici, non lu dans Qonto"),
    (READ | {"total_amount": {"value": "2000.00"}}, "total TTC : 2385.00 ici, 2000.00 dans Qonto"),
    (READ | {"due_date": "2026-12-31"}, "échéance : 2026-11-30 ici, 2026-12-31 dans Qonto"),
])
def test_gaps_are_shown_until_they_are_fixed(account, october, invoice, read, message):
    account.set(read=read)
    result = invoice("qonto", answers=[""])
    assert message in result.output and "1 à vérifier" in result.output
    assert status() == "à vérifier"
    assert message in invoice("qonto", answers=[]).output
    account.set(invoices=[{"id": "id-0", **READ}])
    assert "à vérifier" not in invoice("qonto", answers=[]).output
    assert status() == "importée" and len(account.uploads) == 1


@pytest.mark.parametrize("read, message", [(READ, "Déjà dans Qonto"), ({}, "resté sans réponse")])
def test_a_lost_answer_never_imports_twice_by_itself(account, october, invoice, read, message):
    account.set(lose_answer=True, read=read)
    assert "HTTP 502" in invoice("qonto", answers=[""]).output
    assert status() == "en cours"
    account.set(lose_answer=False)
    assert message in invoice("qonto", answers=["", ""]).output
    assert len(account.uploads) == 1


def test_a_replaced_invoice_is_reported(account, october, invoice):
    invoice("qonto", answers=[""])
    result = invoice("new", mail=OCTOBER.replace("Promo B", "Promo C"), answers=["", "1", "o", "o"])
    assert "supprimer l'ancienne version" in result.output and result.exit_code == 0, result.output
    assert "a changé depuis son import" in invoice("qonto", answers=[]).output
    # Supprimée dans Qonto, elle peut être réimportée.
    account.set(invoices=[])
    invoice("qonto", NUMBER, answers=[""])
    assert len(account.uploads) == 2


def test_an_invoice_renumbered_by_its_date_is_reported(account, october, invoice):
    invoice("qonto", answers=[""])
    invoice("new", mail=OCTOBER, answers=["15/11/2026", "1", "o", "o"])
    assert f"{NUMBER} n'existe plus ici" in invoice("qonto", answers=["n", "o"]).output


def test_one_refusal_does_not_block_the_next(account, october, invoice):
    invoice("new", "--yes", mail=SEPTEMBER)
    account.set(reject=(422, {}))
    result = invoice("qonto", answers=["", ""])
    assert "Facture 2/2" in result.output and "2 gardée(s)" in result.output


@pytest.mark.parametrize("code, relogin", [(422, False), (403, True)])
def test_a_clear_refusal_leaves_no_doubt(account, october, invoice, code, relogin):
    account.set(reject=(code, {"errors": [{"code": "raison", "detail": "pas\x1b[2J possible"}]}))
    result = invoice("qonto", answers=[""])
    assert f"HTTP {code} raison" in result.output and "\x1b" not in result.output
    assert ("auth login" in result.output) is relogin
    assert status() is None


def test_a_redirection_is_not_followed(account, october, invoice):
    account.set(reject=(302, {}))
    assert "HTTP 302" in invoice("qonto", answers=[""]).output
    assert len(account.uploads) == 1 and status() == "en cours"


@pytest.mark.parametrize("token", ["", "deux lignes\nsecret", "jetoné-secret", "perime-secret"])
def test_the_token_never_shows(root, account, october, invoice, token):
    account.set(token=token)
    result = invoice("qonto", answers=[""])
    assert "auth login" in result.output and status() is None
    files = [p.read_bytes() for p in root.rglob("*") if p.is_file() and p != account.path]
    assert not token or token not in result.output and not any(token.encode() in f for f in files)


def test_a_missing_pdf_is_rendered_again(root, account, october, invoice):
    pdf = root / "output" / "Facture DEMO-CLIENT 0001-20261031.pdf"
    pdf.unlink()
    invoice("qonto", answers=[""])
    assert pdf.exists() and status() == "importée"


def test_an_oversized_pdf_is_not_sent(account, october, invoice, monkeypatch):
    monkeypatch.setattr(qonto, "MAX_SIZE", 1)
    assert "dépasse 5 Mo" in invoice("qonto", answers=[""]).output
    assert account.uploads == [] and status() is None


@pytest.mark.parametrize("code, message", [(1, "qonto auth login"), (3, "périmée")])
def test_an_unusable_session_stops_before_any_question(account, october, invoice, code, message):
    account.set(fail={"list": code})
    result = invoice("qonto", answers=[])
    assert result.exit_code == 1 and message in result.stderr
    assert "secret-detail" not in result.output and account.actions() == ["list"]


def test_an_unexpected_list_is_not_taken_for_an_empty_account(account, october, invoice):
    account.set(odd_list={"meta": {}})
    result = invoice("qonto", answers=[])
    assert result.exit_code == 1 and "illisible" in result.stderr


def test_an_import_that_cannot_be_read_back_is_not_a_failure(account, october, invoice):
    account.set(fail={"get": 1})
    assert "1 à vérifier" in invoice("qonto", answers=[""]).output and status() == "à vérifier"
    account.set(fail={})
    invoice("qonto", answers=[])
    assert status() == "importée"


def test_a_missing_program_is_named(account, october, invoice, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path / "vide"))
    result = invoice("qonto", answers=[])
    assert result.exit_code == 1 and "introuvable" in result.stderr


def test_a_terminal_is_required(account, october, invoice):
    result = invoice("qonto")
    assert result.exit_code == 1 and "terminal" in result.stderr and account.actions() == []
