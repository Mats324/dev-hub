"""Da testo del profilo a comando Windows pronto, con impronta per l'approvazione."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from devhub.i18n import tr
from devhub.paths import clean_environment

MANAGED = "managed"    # output nel registro, Stop disponibile
TERMINAL = "terminal"  # finestra propria, per programmi che chiedono input
SCRIPT_SUFFIXES = {".bat", ".cmd", ".ps1"}
PACKAGE_MANAGERS = {"npm", "pnpm", "yarn"}


class LaunchError(Exception):
    """Motivo, leggibile dall'utente, per cui un comando non può partire."""


@dataclass(frozen=True)
class Launch:
    command_line: str  # vuota per i documenti, aperti con il programma predefinito
    document: str
    cwd: str
    mode: str
    definition: str    # contenuto dello script che il comando eseguirà
    fingerprint: str


def split_command(text: str) -> list[str]:
    """Divide gli argomenti con le stesse regole dei programmi Windows."""
    text = text.strip().removeprefix("& ").strip()  # forma usata da PowerShell
    if not text:
        raise LaunchError(tr("Il comando è vuoto."))
    if "\n" in text or "\0" in text:
        raise LaunchError(tr("Il comando deve stare su una sola riga."))
    parse = ctypes.WinDLL("shell32").CommandLineToArgvW
    parse.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    parse.restype = ctypes.POINTER(wintypes.LPWSTR)
    count = ctypes.c_int()
    result = parse(text, ctypes.byref(count))
    if not result:
        raise LaunchError(tr("Il comando non è leggibile."))
    try:
        return [result[i] for i in range(count.value)]
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(result, ctypes.c_void_p))


def child_environment() -> dict[str, str]:
    """Ambiente dell'utente senza tracce dell'ambiente Python di DEV HUB."""
    env = clean_environment(dict(os.environ))
    for name in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH", "__PYVENV_LAUNCHER__"):
        env.pop(name, None)
    if sys.prefix != sys.base_prefix:
        own = os.path.normcase(sys.prefix)
        env["PATH"] = os.pathsep.join(
            p for p in env.get("PATH", "").split(os.pathsep)
            if not os.path.normcase(p).startswith(own)
        )
    return env


def prepare(project_path: str, command: str, cwd: str = "", mode: str = MANAGED) -> Launch:
    if os.path.isfile(project_path):
        project_path = os.path.dirname(project_path)  # pagina singola: lavora nella sua cartella
    folder = Path(os.path.abspath(os.path.join(project_path, cwd)))
    if not folder.is_dir():
        raise LaunchError(tr("La cartella di lavoro non esiste: {0}", folder))
    argv = split_command(command)
    program = _resolve(argv[0], folder)
    suffix = program.suffix.lower()
    definition, defining_data = _definition(program, argv, folder)

    command_line = document = ""
    if suffix in {".html", ".htm"}:
        document = str(program)
    elif suffix == ".ps1":
        command_line = subprocess.list2cmdline([
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(program), *argv[1:],
        ])
    elif suffix in {".bat", ".cmd"}:
        command_line = _through_cmd([str(program), *argv[1:]], "/c")
    elif suffix in {".exe", ".com"}:
        command_line = subprocess.list2cmdline([str(program), *argv[1:]])
    else:
        raise LaunchError(tr("Non so come avviare {0}. Indica il programma da usare.", program.name))

    if mode == TERMINAL and command_line:
        # /k lascia aperta la finestra, così il risultato resta leggibile.
        if suffix in {".bat", ".cmd"}:
            command_line = _through_cmd([str(program), *argv[1:]], "/k")
        else:
            command_line = _wrap_cmd(command_line, "/k")

    digest = hashlib.sha256(
        json.dumps([command_line, document, str(folder), mode, defining_data]).encode()
    ).hexdigest()
    return Launch(command_line, document, str(folder), mode, definition, digest)


def _resolve(name: str, folder: Path) -> Path:
    if any(sep in name for sep in "\\/") or (folder / name).is_file():
        program = Path(os.path.abspath(folder / name))
        if program.is_file():
            return program
        found = shutil.which(str(program))  # consente di omettere l'estensione
    else:
        found = shutil.which(name, path=child_environment().get("PATH"))
    if not found:
        raise LaunchError(tr("Programma non trovato: {0}", name))
    return Path(os.path.abspath(found))


def _through_cmd(args: list[str], switch: str) -> str:
    # cmd.exe interpreta & | < > % fuori dalle virgolette: si cita sempre ogni argomento.
    if any('"' in a or "%" in a for a in args):
        raise LaunchError(tr('Uno script .bat o .cmd non può ricevere " o % tra percorso e argomenti.'))
    return _wrap_cmd(" ".join(f'"{a}"' for a in args), switch)


def _wrap_cmd(inner: str, switch: str) -> str:
    if switch == "/k" and "%" in inner:
        raise LaunchError(tr("In una finestra terminale il comando non può contenere %."))
    return f'cmd.exe /d /s {switch} "{inner}"'


def _definition(program: Path, argv: list[str], folder: Path) -> tuple[str, str]:
    """Testo da mostrare e dati da includere nell'impronta.

    Comando invariato non basta: "npm run dev" può cambiare effetto
    modificando soltanto package.json.
    """
    # Gli script trovati nel PATH, come npm.cmd, cambiano a ogni aggiornamento: esclusi.
    named = any(sep in argv[0] for sep in "\\/") or program.is_relative_to(folder)
    if program.suffix.lower() in SCRIPT_SUFFIXES and named:
        try:
            data = program.read_bytes()
        except OSError as exc:
            raise LaunchError(tr("Script non leggibile: {0}", program.name)) from exc
        return data.decode("utf-8", errors="replace")[:20_000], hashlib.sha256(data).hexdigest()
    if program.stem.lower() in PACKAGE_MANAGERS:
        try:
            package = json.loads((folder / "package.json").read_text(encoding="utf-8-sig"))
            scripts = package["scripts"]
            names = [a for a in argv[1:] if a != "run" and a in scripts][:1]
        except (OSError, ValueError, KeyError, TypeError):
            return "", ""
        shown = [n for name in names for n in (f"pre{name}", name, f"post{name}") if n in scripts]
        return "\n".join(f"{n}: {scripts[n]}" for n in shown), json.dumps(scripts, sort_keys=True)
    return "", ""
