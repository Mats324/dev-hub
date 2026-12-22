from dataclasses import replace

import sys
from pathlib import Path

import pytest
from PySide6 import QtGui
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from devhub.catalog import Catalog
from devhub.custom import (
    FILE, PROGRAM, WEB, Custom, check, existing_path, load_customs, new_id, prepare_program,
    web_address,
)
from devhub.customize import CustomDialog, CustomizeDialog
from devhub.launcher import LaunchError
from devhub.preferences import Preferences
from conftest import dispose

SITE = Custom("my_1", "Documentazione", WEB, "https://example.com/")


@pytest.fixture
def window(tmp_path):
    from devhub import ui

    QApplication.instance() or ui.create_app()
    catalog = Catalog(tmp_path / "devhub.db", tmp_path / "copie")
    window = ui.Window(catalog)
    window.view = "all"  # questi test riguardano la libreria
    window.refresh()
    window.show()
    yield window
    dispose(window)
    catalog.close()


@pytest.fixture
def script(tmp_path):
    path = tmp_path / "con spazi" / ("prova.bat" if sys.platform == "win32" else "prova.sh")
    path.parent.mkdir()
    path.write_text("@echo off\necho %1> esito.txt\n" if sys.platform == "win32"
                    else "echo $1 > esito.txt\n")
    return path


def test_web_addresses():
    assert web_address("github.com") == "https://github.com"
    for bad in ("", "javascript:alert(1)", "file:///C:/Windows", "ftp://x.y", "https://"):
        with pytest.raises(LaunchError):
            web_address(bad)


def test_opening_a_file_never_runs_code(tmp_path):
    (tmp_path / "note.txt").write_text("x")
    assert existing_path(f'"{tmp_path / "note.txt"}"') == str(tmp_path / "note.txt")
    assert existing_path(str(tmp_path)) == str(tmp_path)
    names = ("a.exe", "a.bat", "a.lnk", "a.py", "a.vbs", "a.ps1") if sys.platform == "win32" else (
        "a.sh", "a.desktop", "a.command", "eseguibile", "A.app")
    for name in names:
        (tmp_path / name).write_text("x")
        (tmp_path / name).chmod(0o755 if name == "eseguibile" else 0o644)
        with pytest.raises(LaunchError, match="eseguire codice"):
            existing_path(str(tmp_path / name))
    for missing in ("note.txt", str(tmp_path / "manca.txt")):
        with pytest.raises(LaunchError):
            existing_path(missing)


def test_changing_the_script_changes_the_approval(script):
    custom = Custom("my_1", "Prova", PROGRAM, f'"{script}" ciao', cwd=str(Path.home()))
    first = prepare_program(custom)
    assert "esito.txt" in first.definition  # anche fuori dalla cartella di lavoro
    script.write_text("@echo off\nrem altro\n")
    assert prepare_program(custom).fingerprint != first.fingerprint


def test_saved_with_preferences():
    chosen = replace(Preferences().with_custom(SITE), keys=(("my_1", "F9"),))
    loaded = Preferences.load(chosen.dump())
    assert loaded == chosen and loaded.commands[0] == ("my_1", True)
    assert loaded.shortcuts()["my_1"] == "F9"
    assert loaded.without_custom("my_1") == Preferences()
    assert loaded.reset() == Preferences().with_custom(SITE)  # il ripristino non li perde
    assert new_id(loaded.custom) == "my_2"


def test_damaged_commands_are_ignored():
    good = {"id": "my_1", "name": "a", "kind": "web", "target": "x.y"}
    broken = [good, good, 3, {"id": "quit", "name": "a", "kind": "web", "target": "x"},
              {**good, "id": "my_2", "kind": "boh"}, {**good, "id": "my_3", "target": 5}]
    assert [c.id for c in load_customs(broken)] == ["my_1"]
    assert load_customs("x") == ()


def test_palette_opens_a_site(window, monkeypatch):
    from devhub import ui

    opened = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl",
                        lambda url: opened.append(url.toString()) or True)
    window.change_preferences(**vars(Preferences().with_custom(SITE)))
    command = window.commands("")[0]
    assert command.title == "Documentazione"
    command.run()
    assert opened == ["https://example.com/"]


def test_program_needs_approval_once(window, script):
    custom = Custom("my_1", "Prova", PROGRAM, f'"{script}" ciao', terminal=False)
    window.set_preferences(Preferences().with_custom(custom))
    asked = []
    window.ask_approval = lambda title, launch, changed: asked.append(changed) or answer
    result = script.parent / "esito.txt"

    answer = False
    window.run_custom("my_1")
    QTest.qWait(300)
    assert asked == [False] and not result.exists()

    answer = True
    window.run_custom("my_1")
    for _ in range(300):
        QTest.qWait(50)
        if result.exists() and result.read_text().strip():
            break
    assert result.read_text().strip().strip('"') == "ciao"
    window.run_custom("my_1")
    assert asked == [False, False]  # già approvato

    script.write_text("@echo off\n")
    answer = False
    window.run_custom("my_1")
    assert asked[-1] is True and len(asked) == 3


def test_missing_target_is_reported(window, tmp_path):
    custom = Custom("my_1", "Note", FILE, str(tmp_path / "manca.txt"))
    window.set_preferences(Preferences().with_custom(custom))
    window.run_custom("my_1")
    assert "non riuscito" in window.status.text()


def test_dialog_creates_changes_and_deletes(window):
    dialog = CustomizeDialog(window.preferences, window)
    dialog.changed.connect(window.set_preferences)
    dialog.show()
    assert not dialog.edit_custom.isEnabled()

    def fill():
        form = QApplication.activeModalWidget()
        assert isinstance(form, CustomDialog)
        form.name.setText("Sito")
        form.target.setText("javascript:alert(1)")
        form.save()
        assert "indirizzo web" in form.message.text()
        form.target.setText("example.com")
        form.save()

    QTimer.singleShot(50, fill)
    dialog.add_custom()
    assert window.preferences.custom == (Custom("my_1", "Sito", WEB, "https://example.com"),)
    assert dialog.command_list.current() == "my_1" and dialog.edit_custom.isEnabled()
    dialog.set_key("F9")
    assert window.shortcuts["my_1"].key().toString() == "F9"
    dialog.remove_custom()
    assert window.preferences == Preferences() and "my_1" not in window.shortcuts
    dialog.close()


@pytest.mark.parametrize("custom", [
    Custom("my_1", " ", WEB, "x.y"), Custom("my_1", "a", PROGRAM, "programma-che-non-esiste"),
    Custom("my_1", "a", PROGRAM, ""), Custom("my_1", "a", PROGRAM, "cmd.exe", cwd="C:\\cartella-che-manca"),
])
def test_wrong_commands_are_not_saved(custom):
    with pytest.raises(LaunchError):
        check(custom)
