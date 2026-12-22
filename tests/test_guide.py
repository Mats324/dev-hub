"""Configurazione guidata della prima apertura."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog

from conftest import dispose, wait_for
from devhub import guide, links
from devhub.catalog import Catalog
from devhub.node import Node
from devhub.preferences import Preferences


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "casa"
    (home / "Projects" / "sito").mkdir(parents=True)
    (home / "Projects" / "sito" / "package.json").write_text("{}")
    (home / "Projects" / "copia.sh").write_text("ls")
    (home / "Projects" / "copia.bat").write_text("dir")
    monkeypatch.setattr(guide.Path, "home", lambda: home)
    monkeypatch.setattr(links, "folder", lambda place: tmp_path / place)
    return home


@pytest.fixture
def window(tmp_path, home, monkeypatch):
    from devhub import ui
    QApplication.instance() or ui.create_app()
    monkeypatch.setattr(ui, "DATA_DIR", tmp_path)
    catalog = Catalog(tmp_path / "c.db")
    window = ui.Window(catalog, Node())
    window.show()
    yield window
    dispose(window)
    catalog.close()


def test_the_three_steps(window, home):
    dialog = guide.GuideDialog(window)
    dialog.show()
    assert dialog.folders.count() == 1 and not dialog.next.isEnabled()  # nulla scelto da solo
    dialog.folders.item(0).setCheckState(Qt.CheckState.Checked)
    assert dialog.next.isEnabled()
    dialog.next.click()
    assert dialog.pages.currentIndex() == 1
    assert wait_for(lambda: dialog.pages.currentIndex() == 2)
    assert dialog.found_title.text() == "Progetti: 1. Script: 2." and dialog.how.isVisible()
    assert window.catalog.roots() == [str((home / "Projects").resolve())]
    for box in dialog.links.values():
        assert not box.isChecked()
        box.setChecked(True)
    dialog.next.click()
    assert not dialog.isVisible() and all(links.exists(p) for p in links.PLACES)
    assert Preferences.load(window.catalog.setting("interface")).links_offered
    dialog.deleteLater()


def test_empty_folder_sends_back(window, home, tmp_path, monkeypatch):
    (tmp_path / "vuota").mkdir()
    dialog = guide.GuideDialog(window)
    dialog.show()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path / "vuota"))
    dialog.add_button.click()
    dialog.add_button.click()  # la stessa due volte
    assert dialog.folders.count() == 2 and dialog.chosen() == [str(tmp_path / "vuota")]
    dialog.next.click()
    assert wait_for(lambda: dialog.pages.currentIndex() == 2)
    assert dialog.found_title.text() == "Nessun progetto trovato" and not dialog.how.isVisible()
    dialog.back.click()
    assert dialog.pages.currentIndex() == 0
    dialog.reject()
    dialog.deleteLater()


def test_guide_opens_once_and_only_without_folders(window, monkeypatch):
    shown, offered = [], []
    monkeypatch.setattr(guide.GuideDialog, "exec", lambda self: shown.append(1))
    monkeypatch.setattr(window, "offer_links", lambda: offered.append(1))
    window.first_start()
    window.first_start()
    assert shown == [1] and offered == [1]
    window.run_action["guide"]()  # a richiesta sempre
    assert shown == [1, 1]
    window.preferences = Preferences()
    window.catalog.db.execute("INSERT INTO root VALUES ('C:/x')")
    window.first_start()
    assert shown == [1, 1] and offered == [1, 1]


def test_closing_while_reading_keeps_the_scan(window):
    dialog = guide.GuideDialog(window)
    dialog.show()
    dialog.folders.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.next.click()
    dialog.reject()
    dialog.deleteLater()
    assert wait_for(lambda: window.scan_thread is None) and len(window.catalog.entries()) == 3


def test_nested_folders_are_read_once(tmp_path):
    a, b, c = str(tmp_path / "a"), str(tmp_path / "a" / "b"), str(tmp_path / "ab")
    assert guide.without_nested([b, a, c]) == [a, c]


def test_guide_waits_for_a_scan_already_running(window, home):
    window.start_scan([str(home / "Projects")])
    dialog = guide.GuideDialog(window)
    dialog.folders.item(0).setCheckState(Qt.CheckState.Checked)
    assert not dialog.next.isEnabled()
    assert wait_for(dialog.next.isEnabled)
    dialog.deleteLater()
