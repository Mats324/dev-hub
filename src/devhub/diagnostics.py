"""Registro locale degli errori. Nulla viene inviato: l'utente legge e copia ciò che vuole."""

from __future__ import annotations

import faulthandler
import platform
import re
import sys
import threading
import traceback
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from devhub import paths
from devhub.i18n import tr
from devhub.node import VERSION

LOG, CRASH = "devhub.log", "devhub-crash.log"  # il secondo lo scrive Python se Qt cade
MAX_SIZE = 500_000

_folder: Path | None = None
_crash = None  # tenuto aperto: faulthandler ne usa il descrittore
notify: Callable[[], None] = lambda: None  # l'interfaccia mostra l'avviso


def start(folder: Path) -> None:
    global _folder, _crash
    folder.mkdir(parents=True, exist_ok=True)
    _folder = folder
    for name in (LOG, CRASH):
        file = folder / name
        try:
            if file.stat().st_size > MAX_SIZE:
                file.replace(file.with_suffix(".old.log"))
        except OSError:
            pass  # manca, oppure è in uso: si continua ad aggiungere in fondo
    try:
        _crash = open(folder / CRASH, "a", encoding="utf-8")
        faulthandler.enable(_crash)
    except OSError:
        pass
    sys.excepthook = _uncaught
    threading.excepthook = lambda args: _uncaught(args.exc_type, args.exc_value, args.exc_traceback)
    write(f"DEV HUB {VERSION}")


def log_file() -> Path | None:
    return _folder / LOG if _folder else None


def write(text: str) -> None:
    """Un registro che non si può scrivere non deve causare altri errori."""
    if _folder:
        try:
            with open(_folder / LOG, "a", encoding="utf-8", errors="replace") as file:
                file.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text.rstrip()}\n")
        except OSError:
            pass


def record(error: BaseException) -> None:
    write("".join(traceback.format_exception(error)))


def _uncaught(kind, error, trace) -> None:
    if not issubclass(kind, Exception):  # interruzione da tastiera o uscita
        sys.__excepthook__(kind, error, trace)
        return
    write("".join(traceback.format_exception(kind, error, trace)))
    if sys.__stderr__:
        sys.__excepthook__(kind, error, trace)
    try:
        notify()
    except Exception as exc:  # l'avviso stesso non funziona: resta il registro
        record(exc)


def clean(text: str) -> str:
    """Toglie ciò che può essere personale: testi citati, percorsi, indirizzi, nomi di rete."""
    lines = []
    for line in text.splitlines():
        frame = re.match(r'(\s*File ")([^"]*)(".*)', line)
        if frame:
            line = frame[1] + re.split(r"[\\/]", frame[2])[-1] + frame[3]
        elif not line.startswith("    "):  # rientrate: righe del nostro codice
            line = re.sub(r"'[^']*'|\"[^\"]*\"", "'...'", line)
            line = re.sub(r"(?:\b[A-Za-z]:[\\/]|\\\\).*", "<path>", line)
            line = re.sub(r"(?<![\w/:.<])/(?=[^\s/]).*", "<path>", line)
            line = re.sub(r"https?://\S+", "<address>", line)
            line = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<ip>", line)
            line = re.sub(r"\b[\w.-]+\.ts\.net\b", "<host>", line)
        lines.append(line)
    text = "\n".join(lines)
    # Anche dove le regole sopra non guardano, come i messaggi su più righe.
    for private in (str(Path.home()), Path.home().name, platform.node()):
        if len(private) > 2:
            text = re.sub(re.escape(private), "<...>", text, flags=re.I)
    return text


def _tail(name: str, size: int) -> str:
    try:
        data = (_folder / name).read_bytes()[-size:] if _folder else b""
    except OSError:
        return ""
    text = data.decode("utf-8", "replace").replace("\r\n", "\n")
    return text.partition("\n")[2] if len(data) == size else text  # la prima riga è a metà


def report(extra: str = "") -> str:
    """Testo pensato per una segnalazione pubblica."""
    from PySide6.QtCore import qVersion

    from devhub import i18n
    head = [
        f"DEV HUB {VERSION} ({'installed' if paths.FROZEN else 'source'}), {i18n.LANGUAGE}",
        f"{platform.system()} {platform.release()} {platform.version()}, "
        f"Python {platform.python_version()}, Qt {qVersion()}",
    ]
    if extra:
        head.append(extra)
    for name, size in ((LOG, 12_000), (CRASH, 4_000)):
        if text := clean(_tail(name, size)).strip():
            head += ["", f"--- {name} ---", text]
    return "\n".join(head)


def startup_error(error: Exception) -> None:
    """DEV HUB non è partito e potrebbe non esserci nemmeno Qt: si usa la finestra di Windows."""
    record(error)
    text = tr("DEV HUB non è partito.\n\n{0}\n\nI dettagli sono nel registro:\n{1}",
              str(error) or type(error).__name__, str(log_file() or paths.data_dir()))
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "DEV HUB", 0x10)
        return
    print(text, file=sys.stderr)
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance() or QApplication(sys.argv[:1])
        QMessageBox.critical(None, "DEV HUB", text)
        del app
    except Exception as exc:  # manca proprio Qt: resta il messaggio nel terminale
        record(exc)
