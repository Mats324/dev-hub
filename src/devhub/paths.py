"""Dove sta DEV HUB: cartella dei sorgenti con il suo Python, oppure programma installato (.exe)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))  # vero nel .exe creato da PyInstaller


def data_dir() -> Path:
    """Dai sorgenti: data/ accanto al codice. Installato: nel profilo dell'utente, così
    aggiornare o disinstallare il programma non tocca i dati."""
    if chosen := os.environ.get("DEVHUB_DATA"):
        return Path(chosen)
    if FROZEN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local",
                    "DEV HUB Data")
    return Path(__file__).resolve().parents[2] / "data"


def start_command() -> tuple[str, list[str], str]:
    """Programma, argomenti e cartella per riaprire questa stessa copia."""
    if FROZEN:
        return sys.executable, [], str(Path(sys.executable).parent)
    return (str(Path(sys.executable).with_name("pythonw.exe")), ["-m", "devhub"],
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
        if name.upper() == "PATH":
            value = os.pathsep.join(p for p in value.split(os.pathsep)
                                    if not os.path.normcase(p).startswith(own))
        elif name.upper().startswith(("QT_", "QML")) and own in os.path.normcase(value):
            continue
        result[name] = value
    return result


def release_dll_folder() -> None:
    """Il .exe imposta una cartella di DLL che i processi avviati erediterebbero."""
    if FROZEN:
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
