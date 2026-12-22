"""Avviso di nuova versione: legge l'ultima release su GitHub. Non scarica e non installa nulla."""

from __future__ import annotations

import json
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, Signal

from devhub.node import VERSION, read_version

# Indirizzi fissi: quelli dentro la risposta non si usano.
API = "https://api.github.com/repos/Mats324/dev-hub/releases/latest"
PAGE = "https://github.com/Mats324/dev-hub/releases/latest"
NODE_COMMAND = ("curl -fsSL https://github.com/Mats324/dev-hub/releases/latest/download/install.sh"
                " -o install.sh && sh install.sh")
SOURCE_COMMANDS = "git pull\nuv sync --no-dev"
DAY = 24 * 3600
RETRY = 3600  # dopo un controllo non riuscito, per esempio senza internet


def newer(one: str, other: str) -> bool:
    """Vero se one è più recente. Una versione vuota viene prima di tutte."""
    def numbers(version: str) -> tuple[int, ...]:
        return tuple(int(n) for n in version.split(".")) if version else ()
    return numbers(one) > numbers(other)


def fetch() -> str:
    """Ultima versione pubblicata, vuota se non si riesce a leggerla."""
    request = urllib.request.Request(API, headers={
        "User-Agent": "devhub", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read(1024 * 1024))
        return read_version(str(data["tag_name"]).removeprefix("v"))
    except (OSError, ValueError, KeyError, TypeError):
        return ""


class Updates(QObject):
    """Al massimo un controllo riuscito al giorno. Il risultato si conserva tra un avvio e l'altro."""

    checked = Signal(bool, bool)  # riuscito, chiesto dall'utente
    _answered = Signal(str)

    def __init__(self, catalog, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.busy = self.asked = False
        self._tried: float | None = None
        try:
            saved = json.loads(catalog.setting("updates", "{}"))
            self.latest, self.when = read_version(saved.get("latest")), float(saved.get("when", 0))
        except (ValueError, TypeError, AttributeError):
            self.latest, self.when = "", 0.0
        self._answered.connect(self._store)

    @property
    def available(self) -> str:
        """Versione da proporre, vuota se questa è l'ultima."""
        return self.latest if newer(self.latest, VERSION) else ""

    def check_if_due(self) -> None:
        # Un orologio spostato indietro non deve bloccare i controlli.
        recent = 0 <= time.time() - self.when < DAY
        tried = self._tried is not None and time.monotonic() - self._tried < RETRY
        if not recent and not tried:
            self.check()

    def check(self, asked: bool = False) -> None:
        self.asked = self.asked or asked
        if self.busy:
            return
        self.busy, self._tried = True, time.monotonic()
        threading.Thread(target=self._run, name="devhub-versione", daemon=True).start()

    def _run(self) -> None:
        version = fetch()
        try:
            self._answered.emit(version)
        except RuntimeError:
            pass  # DEV HUB si è chiuso nel frattempo

    def _store(self, version: str) -> None:
        asked, self.busy, self.asked = self.asked, False, False
        if version:
            self.latest, self.when = version, time.time()
            self.catalog.set_setting(
                "updates", json.dumps({"latest": self.latest, "when": self.when}))
        self.checked.emit(bool(version), asked)
