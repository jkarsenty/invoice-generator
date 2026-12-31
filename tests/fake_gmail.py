"""Fausse boîte Gmail : vrai protocole IMAP sur un port local, sans réseau."""

import re
import socketserver
import threading

PASSWORD = "motdepassetest"


class FakeGmail:
    """Une boîte et son serveur ; `commands` garde tout ce que l'outil demande."""

    def __init__(self, account: str):
        self.account, self.mails, self.commands = account, [], []
        self.imap = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Imap)
        self.imap.daemon_threads, self.imap.gmail = True, self
        threading.Thread(target=self.imap.serve_forever, args=(0.02,), daemon=True).start()

    def close(self):
        self.imap.shutdown()
        self.imap.server_close()

    def deliver(self, raw: bytes, labels: tuple[str, ...] = ()) -> None:
        self.mails.append((raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"), labels))


class _Imap(socketserver.StreamRequestHandler):
    def _send(self, line: bytes) -> None:
        self.wfile.write(line + b"\r\n")

    def handle(self):
        gmail = self.server.gmail
        self._send(b"* OK Gimap ready")
        while line := self.rfile.readline():
            tag, command, *rest = line.decode().strip().split(" ", 2)
            rest = rest[0] if rest else ""
            gmail.commands.append(f"{command} {rest}")
            command = command.upper()
            if command == "CAPABILITY":
                self._send(b"* CAPABILITY IMAP4rev1 X-GM-EXT-1")
            elif command == "LOGIN" and rest != f'{gmail.account} "{PASSWORD}"':
                self._send(f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials".encode())
                continue
            elif command == "LIST":
                self._send(b'* LIST (\\HasNoChildren) "/" "INBOX"')
                self._send(b'* LIST (\\All \\HasNoChildren) "/" "[Gmail]/Tous les messages"')
            elif command == "EXAMINE":
                self._send(b"* %d EXISTS" % len(gmail.mails))
            elif command == "UID" and rest.startswith("SEARCH"):
                self._send(b"* SEARCH " + b" ".join(self._search(gmail, rest)))
            elif command == "UID":
                self._fetch(gmail, rest)
            elif command == "LOGOUT":
                self._send(b"* BYE")
                self._send(f"{tag} OK".encode())
                return
            self._send(f"{tag} OK done".encode())

    @staticmethod
    def _search(gmail, rest):
        address, label = re.search(r'X-GM-RAW "\{to:(\S+) label:(\S+)\}', rest).groups()
        for uid, (raw, labels) in enumerate(gmail.mails, start=1):
            head = raw.split(b"\r\n\r\n")[0].decode().lower()
            if re.search(rf"^(to|cc):.*{re.escape(address)}", head, re.MULTILINE) or label in labels:
                yield str(uid).encode()

    def _fetch(self, gmail, rest):
        uid = int(re.search(r"FETCH (\d+)", rest).group(1))
        raw, labels = gmail.mails[uid - 1]
        if "BODY.PEEK" not in rest:
            names = " ".join(f'"\\\\{n[1:]}"' if n.startswith("\\") else n for n in labels)
            self._send(f"* {uid} FETCH (X-GM-MSGID {9000 + uid} X-GM-LABELS ({names}) "
                       f"UID {uid} RFC822.SIZE {len(raw)})".encode())
            return
        if "HEADER" in rest:
            raw = raw.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
        self._send(b"* %d FETCH (UID %d BODY[] {%d}" % (uid, uid, len(raw)))
        self.wfile.write(raw + b")\r\n")
