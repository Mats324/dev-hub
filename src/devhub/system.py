"""Differenze tra Windows, macOS e Linux: aprire file, siti e terminali, ambiente dei programmi."""

from __future__ import annotations

import functools
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WINDOWS = sys.platform == "win32"
MACOS = sys.platform == "darwin"
LINUX = not WINDOWS and not MACOS

# Programma del terminale e ciò che precede il comando da eseguire al suo interno.
TERMINALS = (
    ("x-terminal-emulator", ("-e",)), ("ptyxis", ("--",)), ("gnome-terminal", ("--",)),
    ("kgx", ("--",)), ("konsole", ("-e",)), ("xfce4-terminal", ("-x",)), ("mate-terminal", ("-x",)),
    ("kitty", ()), ("alacritty", ("-e",)), ("foot", ()), ("wezterm", ("start", "--")),
    ("xterm", ("-e",)),
)


@functools.cache
def login_path() -> str:
    """PATH della shell dell'utente. Un programma aperto dal menu non lo riceve: senza,
    npm, uv e simili installati con Homebrew o nvm risulterebbero assenti."""
    if WINDOWS or os.environ.get("TERM"):
        return ""  # Windows lo fornisce a tutti; da un terminale c'è già
    from devhub.paths import clean_environment
    mark = "__DEVHUB_PATH__"
    try:
        done = subprocess.run(
            [os.environ.get("SHELL") or "/bin/sh", "-ilc", f'printf "\\n{mark}%s\\n" "$PATH"'],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=5, start_new_session=True, env=clean_environment(dict(os.environ)))
    except (OSError, subprocess.SubprocessError):
        return ""
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    return next((line[len(mark):] for line in lines if line.startswith(mark)), "")


def merged_path(first: str, second: str) -> str:
    """Le due liste senza doppioni; la prima ha la precedenza."""
    return os.pathsep.join(dict.fromkeys(
        p for p in (*first.split(os.pathsep), *second.split(os.pathsep)) if p))


def birth_time(path: str | os.PathLike) -> float:
    """Data di creazione, 0 se il disco non la conserva. Python su Linux non la offre."""
    info = os.stat(path)
    if hasattr(info, "st_birthtime"):
        return info.st_birthtime
    import ctypes
    import struct
    try:
        call = ctypes.CDLL(None).statx  # manca nelle librerie C molto vecchie
    except AttributeError:
        return 0
    call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_uint, ctypes.c_char_p]
    data = ctypes.create_string_buffer(256)
    here, wanted = -100, 0x800  # AT_FDCWD, STATX_BTIME
    if call(here, os.fsencode(path), 0, wanted, data):
        return 0
    if not struct.unpack_from("I", data)[0] & wanted:
        return 0
    seconds, fraction = struct.unpack_from("qI", data, 80)
    return seconds + fraction / 1e9


def _environment() -> dict[str, str]:
    from devhub.launcher import child_environment
    return child_environment()


def open_path(path: str) -> None:
    """File o cartella con il programma predefinito. Solleva OSError se manca."""
    if WINDOWS:
        os.startfile(path)
        return
    _detached(["open" if MACOS else "xdg-open", path])


def open_url(url: str) -> bool:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices

    from devhub.paths import FROZEN
    if LINUX and FROZEN:
        # Il browser avviato da Qt erediterebbe le librerie del pacchetto e potrebbe non partire.
        try:
            _detached(["xdg-open", url])
            return True
        except OSError:
            return False
    return QDesktopServices.openUrl(QUrl(url))


def _detached(command: list[str], cwd: str | None = None) -> None:
    subprocess.Popen(command, cwd=cwd, env=_environment(), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def open_terminal(folder: str) -> None:
    if WINDOWS:
        if terminal := shutil.which("wt"):
            subprocess.Popen([terminal, "-d", "."], cwd=folder, env=_environment())
        else:
            subprocess.Popen(["powershell.exe"], cwd=folder, env=_environment(),
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        return
    _in_terminal(folder, "")


def run_in_terminal(launch) -> None:
    """Comando già approvato, in una finestra che resta aperta con il risultato."""
    if WINDOWS:
        subprocess.Popen(launch.command_line, cwd=launch.cwd, env=_environment(),
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        return
    _in_terminal(launch.cwd, launch.command_line)


def _in_terminal(folder: str, command: str) -> None:
    script = f"cd {shlex.quote(folder)} || exit\n{command}\n" + 'exec "${SHELL:-/bin/sh}"\n'
    if MACOS:
        # Un file .command si apre in Terminale senza chiedere il permesso di controllarlo.
        handle, file = tempfile.mkstemp(".command", "devhub-")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write('#!/bin/sh\nrm -f -- "$0"\n' + script)
        os.chmod(file, 0o700)
        _detached(["open", "-a", "Terminal", file])
        return
    path = _environment().get("PATH")
    for name, before in TERMINALS:
        if program := shutil.which(name, path=path):
            _detached([program, *before, "/bin/sh", "-c", script], folder)
            return
    from devhub.i18n import tr
    raise OSError(tr("Nessun terminale trovato. Installa per esempio gnome-terminal o xterm."))


def open_code(folder: str) -> None:
    from devhub.i18n import tr
    script = shutil.which("code", path=_environment().get("PATH"))
    if WINDOWS:
        # Code.exe diretto: evita il quoting fragile di cmd.exe in code.cmd.
        exe = Path(script).resolve().parent.parent / "Code.exe" if script else None
        if not exe or not exe.is_file():
            raise OSError(tr("VS Code non trovato"))
        subprocess.Popen([str(exe), folder], env=_environment())
        return
    if MACOS and not script:
        for base in ("/Applications", str(Path.home() / "Applications")):
            inside = Path(base, "Visual Studio Code.app/Contents/Resources/app/bin/code")
            if inside.is_file():
                script = str(inside)
    if not script:
        raise OSError(tr("VS Code non trovato"))
    _detached([script, folder])


def animations() -> bool:
    """Falso se l'utente ha disattivato gli effetti di animazione di Windows."""
    if not WINDOWS:
        return True
    import ctypes
    shown = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(shown), 0)  # CLIENTAREAANIMATION
    return bool(shown.value)
