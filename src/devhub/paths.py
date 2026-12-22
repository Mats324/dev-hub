"""Dove sta DEV HUB: cartella dei sorgenti con il suo Python, oppure programma installato."""

from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))  # vero nel programma creato da PyInstaller


def data_dir() -> Path:
    """Dai sorgenti: data/ accanto al codice. Installato: nel profilo dell'utente, così
    aggiornare o disinstallare il programma non tocca i dati."""
    if chosen := os.environ.get("DEVHUB_DATA"):
        return Path(chosen)
    if FROZEN:
        if sys.platform == "win32":
            return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local",
                        "DEV HUB Data")
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / "DEV HUB"
        # Non "devhub": è la cartella del nodo di rete installato da install.sh.
        return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share", "dev-hub")
    return Path(__file__).resolve().parents[2] / "data"


def start_command() -> tuple[str, list[str], str]:
    """Programma, argomenti e cartella per riaprire questa stessa copia."""
    if FROZEN:
        return sys.executable, [], str(Path(sys.executable).parent)
    program = Path(sys.executable)
    if sys.platform == "win32":
        program = program.with_name("pythonw.exe")
    return (str(program), ["-m", "devhub"],
            str(Path(__file__).resolve().parents[2]))


def clean_environment(env: dict[str, str]) -> dict[str, str]:
    """Toglie ciò che il .exe aggiunge per sé: un programma avviato userebbe le nostre DLL."""
    if not FROZEN:
        return env
    own = os.path.normcase(getattr(sys, "_MEIPASS", str(Path(sys.executable).parent)))
    result = {}
    for name, value in env.items():
        if name.upper().startswith(("_PYI", "_MEI")):
            continue
        if name in ("LD_LIBRARY_PATH", "LD_LIBRARY_PATH_ORIG"):
            continue  # PyInstaller mette la sua e conserva quella dell'utente in _ORIG
        if name.upper() == "PATH":
            value = os.pathsep.join(p for p in value.split(os.pathsep)
                                    if not os.path.normcase(p).startswith(own))
        elif name.upper().startswith(("QT_", "QML")) and own in os.path.normcase(value):
            continue
        result[name] = value
    if original := env.get("LD_LIBRARY_PATH_ORIG"):
        result["LD_LIBRARY_PATH"] = original
    return result


def release_dll_folder() -> None:
    """Il .exe imposta una cartella di DLL che i processi avviati erediterebbero."""
    if FROZEN and sys.platform == "win32":
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
