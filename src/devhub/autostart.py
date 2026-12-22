"""Avvio di DEV HUB all'accesso, solo per l'utente corrente.

Windows: voce Run del registro. Linux: file .desktop in autostart. macOS: LaunchAgent.
"""

from __future__ import annotations

import os
import plistlib
import subprocess
from pathlib import Path

from devhub.paths import start_command
from devhub.system import MACOS, WINDOWS

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "DEV HUB"
BACKGROUND = "--background"  # parte nascosto, vicino all'orologio
AGENT = "io.github.mats324.devhub"


def command() -> str:
    program, arguments, _ = start_command()
    return subprocess.list2cmdline([program, *arguments, BACKGROUND])


def file() -> Path:
    """Dove sta l'impostazione su Linux e macOS."""
    if MACOS:
        return Path.home() / "Library" / "LaunchAgents" / f"{AGENT}.plist"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config",
                "autostart", "devhub.desktop")


def _content() -> bytes:
    program, arguments, folder = start_command()
    if MACOS:
        return plistlib.dumps({
            "Label": AGENT, "ProgramArguments": [program, *arguments, BACKGROUND],
            "WorkingDirectory": folder, "RunAtLoad": True, "ProcessType": "Interactive"})
    from devhub.links import desktop_entry
    return desktop_entry([program, *arguments, BACKGROUND], folder).encode()


def enabled() -> bool:
    """Falso anche se la voce porta a una copia spostata: riattivarla la corregge."""
    if not WINDOWS:
        try:
            return file().read_bytes() == _content()
        except OSError:
            return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, NAME)[0] == command()
    except OSError:
        return False


def set_enabled(wanted: bool) -> None:
    if not WINDOWS:
        if wanted:
            file().parent.mkdir(parents=True, exist_ok=True)
            file().write_bytes(_content())
        else:
            file().unlink(missing_ok=True)
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if wanted:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())
            return
        try:
            winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
