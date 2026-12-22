"""Avvio di DEV HUB insieme a Windows, solo per l'utente corrente."""

from __future__ import annotations

import subprocess
import sys
import winreg
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "DEV HUB"
BACKGROUND = "--background"  # parte nascosto, vicino all'orologio


def command() -> str:
    python = Path(sys.executable).with_name("pythonw.exe")
    return subprocess.list2cmdline([str(python), "-m", "devhub", BACKGROUND])


def enabled() -> bool:
    """Falso anche se la voce porta a una copia spostata: riattivarla la corregge."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, NAME)[0] == command()
    except OSError:
        return False


def set_enabled(wanted: bool) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if wanted:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
            return
        try:
            winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
