"""Comandi creati dall'utente: siti, file e cartelle, programmi e script."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, fields
from pathlib import Path

from PySide6.QtCore import QUrl

from devhub.actions import Action
from devhub.i18n import tr
from devhub.launcher import (
    MANAGED, TERMINAL, Launch, LaunchError, child_environment, prepare, split_command,
)
from devhub.system import WINDOWS, open_path, run_in_terminal

WEB, FILE, PROGRAM = "web", "file", "program"
KINDS = {WEB: tr("Sito web"), FILE: tr("File o cartella"), PROGRAM: tr("Programma o script")}
ICONS = {WEB: "link", FILE: "folder", PROGRAM: "terminal"}
PREFIX = "my_"
# icone a scelta; vuota: quella del tipo
CHOICES = {
    "": tr("Automatica"), "globe": tr("Mondo"), "link": tr("Collegamento"), "book": tr("Libro"),
    "folder": tr("Cartella"), "image": tr("Immagine"), "terminal": tr("Terminale"), "code": tr("Codice"),
    "database": tr("Database"), "cloud": tr("Nuvola"), "mail": tr("Posta"), "zap": tr("Fulmine"),
    "play": tr("Avvio"), "star": tr("Stella"), "heart": tr("Cuore"), "clock": tr("Orologio"),
}

# Non segnalati da Windows, ma un doppio clic può eseguirli. Gli ultimi sono di Linux e macOS.
ALSO_RUN = {".py", ".pyw", ".ps1", ".jar", ".lnk", ".url", ".sh", ".desktop", ".appimage", ".run",
            ".app", ".command", ".tool", ".terminal", ".workflow", ".action", ".scpt", ".pkg",
            ".mpkg", ".prefpane", ".webloc", ".inetloc", ".fileloc"}


def _runs_code(path: Path) -> bool:
    """Vero se aprirlo può eseguire qualcosa. Su macOS anche una cartella .app è un programma."""
    if path.suffix.lower() in ALSO_RUN:
        return True
    if not path.is_file():
        return False
    if WINDOWS:
        import ctypes
        from ctypes import wintypes
        check = ctypes.WinDLL("shlwapi").AssocIsDangerous
        check.argtypes, check.restype = [wintypes.LPCWSTR], wintypes.BOOL
        return bool(check(path.suffix))
    return os.access(path, os.X_OK)


@dataclass(frozen=True)
class Custom:
    id: str
    name: str
    kind: str
    target: str
    cwd: str = ""
    terminal: bool = True  # solo programmi: mostra la finestra del terminale
    icon: str = ""

    def action(self) -> Action:
        return Action(self.name, self.icon or ICONS[self.kind], words=KINDS[self.kind], featured=True)


def load_customs(saved) -> tuple[Custom, ...]:
    """Comandi salvati, senza quelli illeggibili o con lo stesso identificativo."""
    result: dict[str, Custom] = {}
    for item in saved if isinstance(saved, list) else []:
        if not isinstance(item, dict):
            continue
        values = {f.name: item.get(f.name, f.default) for f in fields(Custom)}
        terminal = values.pop("terminal")
        if not isinstance(values["icon"], str) or values["icon"] not in CHOICES:
            values["icon"] = ""
        if (all(isinstance(v, str) for v in values.values()) and isinstance(terminal, bool)
                and values["id"].startswith(PREFIX) and values["kind"] in KINDS
                and values["name"].strip()):
            result.setdefault(values["id"], Custom(**values, terminal=terminal))
    return tuple(result.values())


def new_id(customs: tuple[Custom, ...]) -> str:
    used = {c.id for c in customs}
    number = 1
    while f"{PREFIX}{number}" in used:
        number += 1
    return f"{PREFIX}{number}"


def web_address(text: str) -> str:
    """Indirizzo completo; LaunchError se non è un sito."""
    text = text.strip()
    if "://" not in text:
        text = f"https://{text}"
    url = QUrl(text, QUrl.ParsingMode.StrictMode)
    if not url.isValid() or url.scheme().lower() not in ("http", "https") or not url.host():
        raise LaunchError(tr("Scrivi un indirizzo web, per esempio https://github.com"))
    return url.toString(QUrl.ComponentFormattingOption.FullyEncoded)


def existing_path(text: str) -> str:
    """Percorso apribile senza eseguire nulla; LaunchError negli altri casi."""
    path = Path(text.strip().strip('"'))
    if not path.is_absolute() or not path.exists():
        raise LaunchError(tr("File o cartella non trovati: {0}", text))
    if _runs_code(path):
        raise LaunchError(tr("{0} può eseguire codice: scegli il tipo Programma o script.", path.name))
    return str(path)


def prepare_program(custom: Custom) -> Launch:
    """Comando pronto da approvare. Senza cartella indicata vale quella del programma."""
    program = Path(split_command(custom.target)[0])
    home = program.parent if program.is_absolute() else Path.home()
    return prepare(str(home), custom.target, custom.cwd, TERMINAL if custom.terminal else MANAGED)


def check(custom: Custom) -> None:
    """Solleva LaunchError se il comando non può funzionare. Non avvia nulla."""
    if not custom.name.strip():
        raise LaunchError(tr("Manca il nome."))
    {WEB: lambda: web_address(custom.target), FILE: lambda: existing_path(custom.target),
     PROGRAM: lambda: prepare_program(custom)}[custom.kind]()


def start_program(launch: Launch) -> None:
    """Avvia e lascia libero: continua anche dopo l'uscita da DEV HUB."""
    if launch.document:
        open_path(launch.document)
    elif launch.mode == TERMINAL:
        run_in_terminal(launch)
    else:
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {
            "start_new_session": True}
        subprocess.Popen(launch.arguments, cwd=launch.cwd, env=child_environment(), **options,
                         **dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL))
