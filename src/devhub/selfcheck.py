"""Prova del programma installato: DevHub.exe --self-check RISULTATO.txt

Apre una finestra su dati temporanei e controlla ciò che un pacchetto incompleto romperebbe:
icone SVG, file .ico, immagini, ricerca, traduzioni, HTTPS, avvio di un programma.
Non legge né scrive i dati dell'utente. Codice 0 se tutto funziona.
"""

from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path


def run() -> int:
    try:
        lines, code = _check(), 0
    except Exception:
        lines, code = [traceback.format_exc()], 1
    report = "\n".join(lines) + "\n"
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(report, encoding="utf-8")
    elif sys.stdout:
        print(report)
    return code


def _check() -> list[str]:
    from devhub import i18n, paths
    i18n.choose("en")
    import ssl
    import subprocess

    from PySide6.QtGui import QImage, QImageReader

    from devhub import theme, ui
    from devhub.catalog import Catalog
    from devhub.launcher import child_environment
    from devhub.node import VERSION, Node, Peer, Status
    from devhub.scanner import scan
    from devhub.system import WINDOWS

    paths.release_dll_folder()
    done = [f"DEV HUB {VERSION}, frozen={paths.FROZEN}, data={paths.data_dir()}"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        base = Path(folder)
        (base / "root" / "2024. Demo").mkdir(parents=True)
        (base / "root" / "2024. Demo" / "package.json").write_text("{}")
        app = ui.create_app()
        catalog = Catalog(base / "check.db")
        catalog.store(str(base / "root"), scan(base / "root"))
        me = Peer("1", "check", "127.0.0.1", "127.0.0.1", "windows")
        window = ui.Window(catalog, Node(base / "network.json", read_status=lambda: Status(me)))
        window.show()
        app.processEvents()
        _need([e.name for e in catalog.search("#node 2024")] == ["Demo"], "search")
        _need(window.overview.kind_buttons["project"].text().strip() == "Projects", "English")
        icon = theme.icon("command", theme.ACCENT).pixmap(64, 64).toImage()
        _need(any(icon.pixelColor(x, y).alpha() for x in range(64) for y in range(64)), "SVG icons")
        _need(theme.icon("command").pixmap(256, 256).save(str(base / "a.ico"), "ICO")
              and not QImage(str(base / "a.ico")).isNull(), "ICO")
        formats = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
        _need({"png", "jpg", "webp", "gif"} <= formats, f"image formats: {sorted(formats)}")
        _need(Path(ui.__file__).with_name("chevron.svg").is_file(), "style files")
        ssl.create_default_context()
        command = ["cmd.exe", "/c", "echo started"] if WINDOWS else ["/bin/sh", "-c", "echo started"]
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
        output = subprocess.run(command, env=child_environment(), capture_output=True, text=True,
                                timeout=30, **options).stdout
        _need("started" in output, "start a program")
        window.close()
        window.node.stop()
        catalog.close()
    done.append("ok")
    return done


def _need(condition: bool, what: str) -> None:
    if not condition:
        raise RuntimeError(f"self-check failed: {what}")
