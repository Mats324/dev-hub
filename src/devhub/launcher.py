"""Da testo del profilo a comando pronto, con impronta per l'approvazione."""

from __future__ import annotations

import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from devhub.i18n import tr
from devhub.paths import clean_environment
from devhub.system import WINDOWS, login_path, merged_path

MANAGED = "managed"    # output nel registro, Stop disponibile
TERMINAL = "terminal"  # finestra propria, per programmi che chiedono input
SCRIPT_SUFFIXES = {".bat", ".cmd", ".ps1", ".sh", ".bash"}
SHELLS = {"sh", "bash", "zsh", "dash", "fish", "powershell", "pwsh", "cmd"}
SHOWN = 20_000  # caratteri dello script mostrati nella richiesta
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

    @property
    def arguments(self) -> str | list[str]:
        """Come li vuole subprocess: su Linux e macOS nessuna shell li interpreta."""
        return self.command_line if WINDOWS else shlex.split(self.command_line)


def split_command(text: str) -> list[str]:
    """Divide gli argomenti con le regole del sistema: programmi Windows, oppure shell POSIX."""
    text = text.strip().removeprefix("& ").strip()  # forma usata da PowerShell
    if not text:
        raise LaunchError(tr("Il comando è vuoto."))
    if "\n" in text or "\0" in text:
        raise LaunchError(tr("Il comando deve stare su una sola riga."))
    if not WINDOWS:
        try:
            return shlex.split(text)
        except ValueError:
            raise LaunchError(tr("Il comando non è leggibile.")) from None
    import ctypes
    from ctypes import wintypes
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
    if found := login_path():
        env["PATH"] = merged_path(found, env.get("PATH", ""))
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
    elif not WINDOWS:
        command_line = _posix(program, argv[1:])
    elif suffix == ".ps1":
        command_line = subprocess.list2cmdline([
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(program), *argv[1:],
        ])
    elif suffix in {".bat", ".cmd"}:
        command_line = _through_cmd([str(program), *argv[1:]], "/c")
    elif suffix in {".sh", ".bash"}:
        command_line = subprocess.list2cmdline([git_bash(), program.as_posix(), *argv[1:]])
    elif suffix in {".exe", ".com"}:
        command_line = subprocess.list2cmdline([str(program), *argv[1:]])
    else:
        raise LaunchError(tr("Non so come avviare {0}. Indica il programma da usare.", program.name))

    if mode == TERMINAL and command_line and WINDOWS:
        # /k lascia aperta la finestra, così il risultato resta leggibile.
        if suffix in {".bat", ".cmd"}:
            command_line = _through_cmd([str(program), *argv[1:]], "/k")
        else:
            _check_cmd([str(program), *argv[1:]])
            command_line = _wrap_cmd(_quote_specials(split_command(command_line)), "/k")

    digest = hashlib.sha256(
        json.dumps([command_line, document, str(folder), mode, defining_data]).encode()
    ).hexdigest()
    return Launch(command_line, document, str(folder), mode, definition, digest)


def _resolve(name: str, folder: Path) -> Path:
    here = (folder / name).is_file()
    if here and not WINDOWS:
        # Come in un terminale: senza "./" vale il PATH, non un file "npm" messo nel progetto.
        here = Path(name).suffix.lower() in {".html", ".htm"}
    if here or any(sep in name for sep in "\\/"):
        program = Path(os.path.abspath(folder / name))
        if program.is_file():
            return program
        found = shutil.which(str(program))  # consente di omettere l'estensione
    else:
        found = shutil.which(name, path=child_environment().get("PATH"))
    if not found:
        raise LaunchError(tr("Programma non trovato: {0}", name))
    return Path(os.path.abspath(found))


def git_bash() -> str:
    """bash di Git for Windows. Quello in System32 è WSL: altri percorsi, e lo Stop non lo chiude."""
    # Una variabile assente darebbe un percorso relativo, cioè la cartella attuale.
    places = [Path(os.environ[name], *inside) for name, *inside in (
        ("ProgramFiles", "Git"), ("ProgramW6432", "Git"), ("LOCALAPPDATA", "Programs", "Git"))
        if os.environ.get(name)]
    if git := shutil.which("git", path=child_environment().get("PATH")):
        places += Path(git).resolve().parents[1:3]
    for place in places:
        if (place / "bin" / "bash.exe").is_file():
            return str(place / "bin" / "bash.exe")
    raise LaunchError(tr("Per avviare uno script .sh su Windows serve Git for Windows."))


def _posix(program: Path, arguments: list[str]) -> str:
    suffix = program.suffix.lower()
    if suffix in {".bat", ".cmd"}:
        raise LaunchError(tr("{0} è uno script per Windows: qui non può partire.", program.name))
    if suffix == ".ps1":
        powershell = shutil.which("pwsh", path=child_environment().get("PATH"))
        if not powershell:
            raise LaunchError(tr("Per avviare {0} serve PowerShell (pwsh).", program.name))
        return shlex.join([powershell, "-NoProfile", "-File", str(program), *arguments])
    if os.access(program, os.X_OK):
        return shlex.join([str(program), *arguments])
    if suffix in {".sh", ".bash", ".zsh", ".command", ".shell"}:
        # Scaricato o copiato: ha perso il permesso di esecuzione. Vale la sua prima riga.
        return shlex.join([*_interpreter(program), str(program), *arguments])
    raise LaunchError(tr("Non so come avviare {0}. Indica il programma da usare.", program.name))


def _interpreter(program: Path) -> list[str]:
    try:
        with program.open("rb") as file:
            first = file.readline(200).decode("utf-8", "replace").strip()
        if first.startswith("#!") and (words := shlex.split(first[2:])):
            return words
    except (OSError, ValueError):
        pass
    return ["/bin/sh"]


def _through_cmd(args: list[str], switch: str) -> str:
    # cmd.exe interpreta & | < > % fuori dalle virgolette: si cita sempre ogni argomento.
    if any('"' in a or "%" in a for a in args):
        raise LaunchError(tr('Uno script .bat o .cmd non può ricevere " o % tra percorso e argomenti.'))
    return _wrap_cmd(" ".join(f'"{a}"' for a in args), switch)


def _check_cmd(args: list[str]) -> None:
    if any('"' in a and set(a) & set("&|<>^") for a in args):
        raise LaunchError(tr(
            'In una finestra terminale un argomento non può avere insieme " e uno tra & | < > ^.'))


def _quote_specials(args: list[str]) -> str:
    """list2cmdline cita solo gli spazi: una cartella "R&D" diventerebbe due comandi per cmd.exe."""
    return " ".join(f'"{a}"' if set(a) & set("&|<>^()") and " " not in a and "\t" not in a
                    else subprocess.list2cmdline([a]) for a in args)


def _wrap_cmd(inner: str, switch: str) -> str:
    if switch == "/k" and "%" in inner:
        raise LaunchError(tr("In una finestra terminale il comando non può contenere %."))
    return f'cmd.exe /d /s {switch} "{inner}"'


def _is_script(program: Path) -> bool:
    if program.suffix.lower() in {".sh", ".bash", ".zsh", ".command", ".shell"}:
        return True
    try:
        with program.open("rb") as file:
            return file.read(2) == b"#!"
    except OSError as exc:
        raise LaunchError(tr("Script non leggibile: {0}", program.name)) from exc


def _script_bytes(program: Path) -> bytes:
    try:
        return program.read_bytes()
    except OSError as exc:
        raise LaunchError(tr("Script non leggibile: {0}", program.name)) from exc


def _text(data: bytes) -> str:
    """Contenuto da mostrare. PowerShell salva spesso in UTF-16; se è lungo lo dice."""
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = data.decode(encoding, errors="replace")
    if len(text) <= SHOWN:
        return text
    return text[:SHOWN] + "\n\n" + tr("[Altri {0} caratteri non mostrati: leggi il file.]",
                                      len(text) - SHOWN)


def _definition(program: Path, argv: list[str], folder: Path) -> tuple[str, str]:
    """Testo da mostrare e dati da includere nell'impronta.

    Comando invariato non basta: "npm run dev" può cambiare effetto
    modificando soltanto package.json.
    """
    # Gli script trovati nel PATH, come npm.cmd, cambiano a ogni aggiornamento: esclusi.
    named = any(sep in argv[0] for sep in "\\/") or program.is_relative_to(folder)
    if program.stem.lower() in SHELLS:  # "sh -x avvia.sh": conta lo script
        script = next((folder / a for a in argv[1:] if (folder / a).is_file()), None)
        if script:
            data = _script_bytes(script)
            return _text(data), hashlib.sha256(data).hexdigest()
    if named and (program.suffix.lower() in SCRIPT_SUFFIXES or not WINDOWS and _is_script(program)):
        data = _script_bytes(program)
        return _text(data), hashlib.sha256(data).hexdigest()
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
