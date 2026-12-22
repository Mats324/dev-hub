"""Collegamenti avviabili di DEV HUB, solo per l'utente corrente.

Windows: file .lnk sul desktop e nel menu Start. Linux: file .desktop negli stessi due posti.
macOS: nessuno, l'app si trascina in Applicazioni.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from devhub.i18n import tr
from devhub.paths import start_command
from devhub.system import MACOS, WINDOWS

NAME = "DEV HUB"
APP_ID = "DevHub.DevHub"
PLACES = {} if MACOS else {
    "desktop": tr("Desktop"), "start": tr("Menu Start") if WINDOWS else tr("Menu delle applicazioni")}


def folder(place: str) -> Path:
    """Desktop vero (anche se spostato in OneDrive) e programmi del menu dell'utente."""
    if not WINDOWS:
        if place == "desktop":
            return _linux_desktop()
        return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share", "applications")
    if place == "desktop":
        import ctypes
        buffer = ctypes.create_unicode_buffer(260)
        # CSIDL_DESKTOPDIRECTORY: rispetta lo spostamento della cartella Desktop
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buffer) == 0:
            return Path(buffer.value)
        return Path.home() / "Desktop"
    return Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _linux_desktop() -> Path:
    """La cartella ha un nome diverso in ogni lingua: sta scritto in user-dirs.dirs."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config", "user-dirs.dirs")
    try:
        found = re.search(r'^XDG_DESKTOP_DIR="([^"]+)"', config.read_text(encoding="utf-8"), re.M)
    except (OSError, ValueError):
        found = None
    return Path(found[1].replace("$HOME", str(Path.home()))) if found else Path.home() / "Desktop"


def path(place: str) -> Path:
    return folder(place) / (f"{NAME}.lnk" if WINDOWS else "devhub.desktop")


def exists(place: str) -> bool:
    return place in PLACES and path(place).is_file()


def target() -> tuple[str, str, str]:
    """Programma, argomenti e cartella di lavoro: la stessa copia che è aperta adesso."""
    program, arguments, folder = start_command()
    return program, " ".join(arguments), folder


def desktop_entry(command: list[str], folder: str, icon: str = "") -> str:
    """Testo di un file .desktop, con le regole di citazione di freedesktop.org."""
    def text(value: str) -> str:
        return value.replace("\\", "\\\\").replace("\n", " ")

    def quoted(value: str) -> str:
        return '"' + re.sub(r'(["`$\\])', r"\\\1", value).replace("%", "%%") + '"'

    lines = ["[Desktop Entry]", "Type=Application", f"Name={NAME}",
             f"Comment={text(tr('Catalogo e avvio dei progetti'))}",
             f"Exec={text(' '.join(map(quoted, command)))}", f"Path={text(folder)}",
             "Terminal=false", "Categories=Development;", "StartupWMClass=devhub"]
    if icon:
        lines.append(f"Icon={text(icon)}")
    return "\n".join(lines) + "\n"


def create(place: str, icon: Path) -> Path:
    """Crea o aggiorna il collegamento. Solleva OSError se il sistema rifiuta."""
    destination = path(place)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        from devhub import links_windows
        return links_windows.create(destination, target(), icon)
    program, arguments, folder = start_command()
    destination.write_text(desktop_entry([program, *arguments], folder, str(icon)), encoding="utf-8")
    destination.chmod(0o755)  # sul desktop, senza, alcuni ambienti non lo avviano
    return destination


def read(place_or_file: str | Path) -> dict[str, str]:
    """Solo Windows: programma, argomenti, cartella e identità salvati nel collegamento."""
    from devhub import links_windows
    return links_windows.read(path(place_or_file) if place_or_file in PLACES else Path(place_or_file))


def remove(place: str) -> None:
    """Toglie solo il collegamento di DEV HUB, mai altri file."""
    try:
        path(place).unlink()
    except FileNotFoundError:
        pass


def set_present(place: str, wanted: bool, icon: Path) -> None:
    if wanted:
        create(place, icon)
    else:
        remove(place)
