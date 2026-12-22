"""Lingua dell'interfaccia: italiano (testo originale nel codice) o inglese.

I testi sono scritti in italiano e passano da tr(). La lingua si sceglie prima di importare
l'interfaccia, perché molte etichette nascono quando i moduli vengono caricati: cambiarla
vale dal prossimo avvio.
"""

from __future__ import annotations

import json
import locale
import os
import sqlite3
from pathlib import Path

LANGUAGES = {"": "Come il sistema / System", "it": "Italiano", "en": "English"}
LANGUAGE = "it"


def system_language() -> str:
    chosen = os.environ.get("DEVHUB_LANG", "")
    if not chosen:
        try:
            chosen = locale.getlocale()[0] or ""
        except ValueError:
            chosen = ""
    if not chosen and os.name == "nt":
        import ctypes
        buffer = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, 85):
            chosen = buffer.value
    return "it" if chosen.lower().startswith(("it", "italian")) else "en"


def choose(code: str) -> str:
    """Imposta la lingua dell'app e del nodo di rete. Vuota: quella del sistema."""
    global LANGUAGE
    LANGUAGE = code if code in ("it", "en") else system_language()
    from devhub import node
    node.LANGUAGE = LANGUAGE
    return LANGUAGE


def saved(database: Path) -> str:
    """Lingua scelta in Personalizza, letta senza aprire il catalogo; vuota se manca."""
    if not database.is_file():
        return ""
    try:
        connection = sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)
        try:
            row = connection.execute(
                "SELECT value FROM setting WHERE key = 'interface'").fetchone()
        finally:
            connection.close()
        value = json.loads(row[0]).get("language", "") if row else ""
    except (sqlite3.Error, ValueError, AttributeError, TypeError):
        return ""
    return value if value in LANGUAGES else ""


def tr(text: str, *values) -> str:
    """Testo nella lingua scelta; i valori riempiono {0}, {1}... come in str.format."""
    if LANGUAGE == "en":
        from devhub.i18n_en import ENGLISH
        text = ENGLISH.get(text, text)
    return text.format(*values) if values else text


def qt_locale():
    from PySide6.QtCore import QLocale
    return QLocale(QLocale.Language.English if LANGUAGE == "en" else QLocale.Language.Italian)
