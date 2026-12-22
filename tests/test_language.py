"""Lingua inglese: ogni testo ha la traduzione, e la finestra si apre in inglese."""

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

from devhub import i18n, node
from devhub.i18n_en import ENGLISH

SOURCE = Path(i18n.__file__).parent


def texts():
    for file in SOURCE.glob("*.py"):
        for item in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(item, ast.Call) and getattr(item.func, "id", "") == "tr" and item.args:
                first = item.args[0]
                if isinstance(first, ast.Constant):  # le etichette arrivano già come testo
                    yield file.name, item.lineno, first.value


def test_every_text_has_an_english_version():
    missing = [f"{name}:{line} {text!r}" for name, line, text in texts() if text not in ENGLISH]
    assert not missing, "\n".join(missing)


def test_tags_have_english_names():
    for tag in ("In esecuzione", "Non trovato", "Da confermare", "Docker", "Trovato"):
        assert tag in ENGLISH


def test_placeholders_match():
    for italian, english in ENGLISH.items():
        assert sorted(re.findall(r"\{\d[^}]*\}", italian)) == sorted(
            re.findall(r"\{\d[^}]*\}", english)), italian


def test_tr_and_language_choice(monkeypatch, tmp_path):
    monkeypatch.setattr(i18n, "LANGUAGE", "en")
    assert i18n.tr("Ferma {0}", "x") == "Stop x" and i18n.tr("sconosciuto") == "sconosciuto"
    monkeypatch.setattr(i18n, "LANGUAGE", "it")
    assert i18n.tr("Ferma {0}", "x") == "Ferma x"
    monkeypatch.setenv("DEVHUB_LANG", "it")
    previous = node.LANGUAGE
    try:
        assert i18n.choose("") == "it" and node.LANGUAGE == "it"
        assert i18n.choose("en") == "en" and node.LANGUAGE == "en"
    finally:
        i18n.choose("it")
        node.LANGUAGE = previous
    assert i18n.saved(tmp_path / "manca.db") == ""


def test_window_in_english(tmp_path):
    """In un processo a parte: le etichette nascono quando i moduli vengono importati."""
    (tmp_path / "root" / "2024. Demo").mkdir(parents=True)
    (tmp_path / "root" / "2024. Demo" / "package.json").write_text("{}")
    script = f"""
import sys
from devhub import i18n
i18n.choose("en")
from PySide6.QtWidgets import QApplication, QPushButton
from devhub import ui
from devhub.catalog import Catalog
from devhub.node import Node
from devhub.scanner import scan
app = ui.create_app()
catalog = Catalog(r"{tmp_path / 'c.db'}")
catalog.store(r"{tmp_path / 'root'}", scan(r"{tmp_path / 'root'}"))
window = ui.Window(catalog, Node(read_status=lambda: (_ for _ in ()).throw(OSError())))
window.show()
app.processEvents()
words = [b.text().strip() for b in window.findChildren(QPushButton) if b.text().strip()]
words += [window.search.placeholderText(), window.heading.text()]
window.go("all")
words.append(window.selected().name)
print("|".join(words))
window.close()
catalog.close()
"""
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                          encoding="utf-8", timeout=120,
                          env={**__import__("os").environ, "QT_QPA_PLATFORM": "offscreen"})
    assert done.returncode == 0, done.stderr
    shown = done.stdout.strip().split("|")
    for word in ("Projects", "Favorites", "To review", "Network", "Rescan", "Add folder"):
        assert word in shown, (word, shown)
    assert "Demo" in shown and not {"Progetti", "Preferiti", "Riscansiona"} & set(shown)
