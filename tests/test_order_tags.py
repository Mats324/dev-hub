import os
import sqlite3
import time

import pytest

from conftest import windows_only
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from devhub import autostart, theme
from devhub.catalog import Catalog
from devhub.palette import two_lines
from devhub.preferences import ACCENTS, ORDERS, Preferences
from devhub.scanner import scan
from devhub.widgets import DATA, tags
from conftest import fit, dispose

YEAR = 365 * 86400
NOW = time.time()


def project(root, name, *files, language="package.json"):
    """files: (nome, anni fa)."""
    folder = root / name
    folder.mkdir(parents=True)
    for file, years in files or ((language, 0),):
        (folder / file).parent.mkdir(exist_ok=True)
        (folder / file).write_text("{}")
        os.utime(folder / file, (NOW - years * YEAR,) * 2)
    return folder


def close(value, years):
    return abs(value - (NOW - years * YEAR)) < 3600


def test_dates_of_new_copied_and_mixed_projects(tmp_path):
    project(tmp_path, "nuovo", ("package.json", -0.001), ("scaricato.txt", 9))
    project(tmp_path, "copiato", ("package.json", 5), ("note.txt", 3))
    project(tmp_path, "zip", ("package.json", 46))  # data 1980: non attendibile
    project(tmp_path, "profondo", ("package.json", 4), ("src/a.js", 2),
            ("node_modules/x.js", 1))
    found = {p.name: p for p in scan(tmp_path).projects}
    assert close(found["nuovo"].created, 0)
    assert close(found["copiato"].created, 5) and close(found["copiato"].modified, 3)
    assert close(found["zip"].created, 0) and found["zip"].modified == 0
    assert close(found["profondo"].modified, 2)  # src sì, node_modules no


@pytest.fixture
def catalog(tmp_path):
    root = tmp_path / "radice"
    project(root, "beta", ("package.json", 1))
    project(root, "Alfa", ("pyproject.toml", 5), ("x.py", 0.5))
    project(root, "gamma", ("package.json", 3))
    catalog = Catalog(tmp_path / "devhub.db", tmp_path / "copie")
    catalog.store(str(root), scan(root))
    yield catalog
    catalog.close()


def names(entries):
    return [e.name for e in entries]


def test_orders(catalog):
    assert names(catalog.search(order="created")) == ["beta", "gamma", "Alfa"]
    assert names(catalog.search(order="oldest")) == ["Alfa", "gamma", "beta"]
    assert names(catalog.search(order="modified")) == ["Alfa", "beta", "gamma"]
    assert names(catalog.search(order="name")) == ["Alfa", "beta", "gamma"]
    catalog.db.execute("UPDATE project SET created = 0 WHERE name = 'beta'")
    for order in ("created", "oldest"):
        assert names(catalog.search(order=order))[-1] == "beta"  # data ignota in fondo


def test_old_catalog_gets_its_dates(tmp_path, catalog):
    path = tmp_path / "vecchio.db"
    catalog.db.execute("VACUUM INTO ?", (str(path),))
    db = sqlite3.connect(path)
    db.executescript("ALTER TABLE project DROP COLUMN created;"
                     "ALTER TABLE project DROP COLUMN modified; PRAGMA user_version = 3;")
    db.close()
    migrated = Catalog(path)
    assert names(migrated.search(order="created")) == ["beta", "gamma", "Alfa"]
    migrated.close()


@pytest.mark.parametrize("name", list(theme.PALETTES))
def test_language_marks_are_visible(name, monkeypatch):
    for accent in ACCENTS:
        for key, value in theme.colors(name, accent).items():
            monkeypatch.setattr(theme, key, value)
        for language in (*theme.LANGUAGES, "Sconosciuto"):
            color = theme.language_color(language)
            for ground in (theme.SURFACE_HIGH, theme.SELECTION, theme.SIDEBAR):
                assert theme.contrast(color, ground) >= 2.9, (language, ground)


@pytest.fixture
def window(catalog):
    from devhub import ui

    QApplication.instance() or ui.create_app()
    window = ui.Window(catalog)
    window.view = "all"  # questi test riguardano la libreria
    window.refresh()
    fit(window, 1200, 760)
    window.show()
    yield window
    window.palette_window.hide()
    dispose(window)


def listed(window):
    return [window.results.item(i).data(DATA).name for i in range(window.results.count())]


def test_window_uses_and_remembers_the_order(window, catalog):
    assert listed(window) == ["beta", "gamma", "Alfa"]
    window.order_actions["name"].trigger()
    assert listed(window) == ["Alfa", "beta", "gamma"]
    assert Preferences.load(catalog.setting("interface")).order == "name"
    window.run_action["order_oldest"]()
    assert listed(window) == ["Alfa", "gamma", "beta"]
    assert window.order_actions["oldest"].isChecked()
    assert set(window.order_actions) == set(ORDERS)


def test_language_tag_filters(window):
    window._select(next(e.id for e in window.catalog.entries() if e.name == "Alfa"))
    assert [b.text() for b in window.language_buttons] == ["Python"]
    assert window.dates.text().startswith("Creato il ")
    window.language_buttons[0].click()
    assert window.view == "lang:Python" and listed(window) == ["Alfa"]


def test_state_comes_before_languages(catalog):
    entry = catalog.entries()[0]
    assert tags(entry, False)[0][2] is False
    assert tags(entry, True)[0][0] == "In esecuzione"


def test_grid_moves_in_two_directions(window):
    palette = window.palette_window
    palette.toggle()
    palette.show()
    assert palette.items.grid
    columns = palette.items.columns()
    assert columns > 2 and palette.items.count() > columns
    QTest.keyClick(palette.input, Qt.Key.Key_Right)
    QTest.keyClick(palette.input, Qt.Key.Key_Down)
    assert palette.items.currentRow() == 1 + columns
    QTest.keyClick(palette.input, Qt.Key.Key_Up)
    QTest.keyClick(palette.input, Qt.Key.Key_Up)
    assert palette.items.currentRow() == 1
    first, second = palette.items.item(0), palette.items.item(1)
    assert palette.items.visualItemRect(first).y() == palette.items.visualItemRect(second).y()


def test_palette_view_is_switched_and_saved(window, catalog):
    palette = window.palette_window
    palette.toggle()
    QTest.keyClick(palette.input, Qt.Key.Key_G, Qt.KeyboardModifier.ControlModifier)
    assert not palette.items.grid
    assert Preferences.load(catalog.setting("interface")).palette_view == "list"
    palette.input.setText("gamma")
    assert palette.current().entry.name == "gamma"


def test_palette_shows_new_projects_without_recents(window):
    assert [c.title for c in window.commands("")][:3] == ["beta", "gamma", "Alfa"]


def test_two_lines(window):
    metrics = QFontMetrics(window.font())
    width = metrics.horizontalAdvance("Apri la cartella")
    lines = two_lines(metrics, "Apri la cartella del progetto selezionato qui", width)
    assert lines[0] == "Apri la cartella" and len(lines) == 2 and lines[1].endswith("…")
    assert two_lines(metrics, "Esci", width) == ["Esci"] and two_lines(metrics, "", width) == []


@windows_only
def test_start_with_windows(monkeypatch):
    import winreg
    monkeypatch.setattr(autostart, "KEY", r"Software\DevHubTest")
    try:
        assert not autostart.enabled()
        autostart.set_enabled(False)
        autostart.set_enabled(True)
        assert autostart.enabled()
        assert "pythonw.exe" in autostart.command() and "--background" in autostart.command()
        autostart.set_enabled(False)
        assert not autostart.enabled()
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\DevHubTest")
