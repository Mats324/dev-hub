from dataclasses import replace

import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from devhub import hotkey
from devhub.actions import ACTIONS, NOT_IN_PALETTE, problem, readable, shortcuts
from devhub.catalog import Catalog
from devhub.customize import CustomizeDialog
from devhub.preferences import Preferences
from conftest import dispose, windows_only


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
def dialog(window):
    dialog = CustomizeDialog(window.preferences, window, lambda: window.hotkey_error)
    dialog.changed.connect(window.set_preferences)
    dialog.show()
    dialog.tabs.setCurrentIndex(3)
    yield dialog
    dialog.close()


def choose(dialog, name):
    items = dialog.command_list.items
    items.setCurrentRow([k for k, _ in dialog.command_list.parts()].index(name))


def test_defaults():
    chosen = Preferences()
    assert chosen.global_key == "Alt+D"
    assert not hotkey.SUPPORTED or hotkey.native("Alt+D") == (hotkey.ALT, ord("D"))
    assert shortcuts((), "Alt+D") == {name: a.key for name, a in ACTIONS.items()}


@pytest.mark.parametrize("key,good", [
    ("Alt+D", True), ("F8", True), ("Ctrl+Shift+P", True), ("Ctrl+,", True),
    ("D", False), ("Shift+D", False), ("Ctrl+C", False), ("Alt+F4", False), ("", False),
    ("Ctrl+K, Ctrl+B", False), ("boh", False),
])
def test_which_keys_are_allowed(key, good):
    assert (problem(key) == "") is good


def test_names_are_readable():
    assert readable("Ctrl+Return") == ("Cmd+Invio" if sys.platform == "darwin" else "Ctrl+Invio")
    assert readable("Alt+Shift+F1").endswith("Maiusc+F1")
    assert readable("F5") == "F5" and readable("") == ""


def test_the_users_choice_wins_over_defaults():
    keys = shortcuts((("quit", "F5"), ("edit", "Ctrl+C"), ("log", "")), "Ctrl+K")
    assert (keys["quit"], keys["rescan"]) == ("F5", "")
    assert keys["edit"] == "" and keys["log"] == "" and keys["palette"] == ""
    used = [key for key in keys.values() if key]
    assert len(used) == len(set(used))


def test_saved_and_damaged_choices():
    chosen = replace(Preferences(), keys=(("log", "F9"),), global_key="")
    assert Preferences.load(chosen.dump()) == chosen
    loaded = Preferences.load('{"keys": [["log", 3], ["boh", "F9"], 1], "global_key": 4}')
    assert loaded == Preferences()


def test_every_action_works_or_is_known(window):
    assert set(window.run_action) == set(ACTIONS)


def test_recording_a_shortcut(window, dialog):
    choose(dialog, "sidebar")
    dialog.key_field.setFocus()
    QTest.keyClick(dialog.key_field, Qt.Key.Key_F8)
    assert window.keys["sidebar"] == "F8" and "F8" in window.sidebar_toggle.toolTip()
    assert "(F8)" in dialog.command_list.items.currentItem().text()
    QTest.keyClick(dialog.key_field, Qt.Key.Key_Delete)
    assert window.keys["sidebar"] == "" and window.sidebar_toggle.toolTip() == "Barra laterale"
    QTest.keyClick(dialog.key_field, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
    assert window.keys["sidebar"] == "Ctrl+B" and window.preferences.keys == ()


def test_conflicts_are_explained_and_refused(window, dialog):
    choose(dialog, "sidebar")
    for key, words in (("Ctrl+L", "registro"), ("Alt+D", "ogni programma"), ("Ctrl+C", "testo")):
        dialog.set_key(key)
        assert words in dialog.key_message.text()
        assert window.keys["sidebar"] == "Ctrl+B"
    dialog.set_global_key("Ctrl+L")
    assert "registro" in dialog.key_message.text()
    assert window.preferences.global_key == "Alt+D"


def test_new_shortcut_runs_the_command(window):
    window.activateWindow()
    if not QTest.qWaitForWindowActive(window, 3000):
        pytest.skip("un'altra finestra ha il fuoco")
    window.change_preferences(keys=(("sidebar", "F8"),))
    QTest.qWait(50)
    QTest.keyClick(window, Qt.Key.Key_F8)
    assert not window.sidebar.isVisible()
    QTest.keyClick(window, Qt.Key.Key_B, Qt.KeyboardModifier.ControlModifier)
    assert not window.sidebar.isVisible()  # quella vecchia non vale più


def test_palette_follows_order_and_visibility(window):
    window.change_preferences(commands=(("quit", True), ("theme_light", True), ("all", False)))
    titles = [c.title for c in window.commands("")]
    assert titles[:2] == [ACTIONS["quit"].label, ACTIONS["theme_light"].label]
    assert ACTIONS["all"].label not in titles
    assert ACTIONS["all"].label in [c.title for c in window.commands("tutti")]
    window.change_preferences(commands=Preferences().commands)
    every = {c.title for name in ACTIONS for c in window.commands(ACTIONS[name].label)}
    assert {a.label for n, a in ACTIONS.items() if n not in NOT_IN_PALETTE} <= every


@windows_only
def test_global_key_can_change_and_reports_a_conflict(window, dialog):
    busy = hotkey.Hotkey(*hotkey.native("Ctrl+Alt+Shift+F11"))
    assert busy.activate()
    window.background = True
    try:
        dialog.set_global_key("Ctrl+Alt+Shift+F12")
        assert window.hotkey and dialog.key_message.text() == ""
        dialog.set_global_key("Ctrl+Alt+Shift+F11")
        assert window.hotkey is None and "altro programma" in dialog.key_message.text()
        dialog.set_global_key("")
        assert window.hotkey is None and window.hotkey_error == ""
    finally:
        busy.stop()
        if window.hotkey:
            window.hotkey.stop()
