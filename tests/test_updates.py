"""Avviso di nuova versione: controllo al più giornaliero, nessuna rete vera nei test."""

import io
import json
import time
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from conftest import dispose
from devhub import network, node, updates
from devhub.catalog import Catalog
from devhub.node import ONLINE, VERSION, Config, Node, Peer, Status

NEW = "99.0.0"


@pytest.fixture
def catalog(tmp_path):
    from devhub import ui
    QApplication.instance() or ui.create_app()
    catalog = Catalog(tmp_path / "prova.db")
    yield catalog
    catalog.close()


@pytest.fixture
def calls(monkeypatch):
    """Risposte di GitHub finte: l'ultima resta valida per le chiamate seguenti."""
    answers = [NEW]
    made = []

    def fetch():
        made.append(1)
        return answers[0]

    monkeypatch.setattr(updates, "fetch", fetch)
    return SimpleNamespace(made=made, answers=answers)


def finish(item):
    end = time.monotonic() + 5
    while item.busy and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.005)
    assert not item.busy


def test_versions_are_compared_as_numbers():
    assert updates.newer("0.10.0", "0.9.9") and not updates.newer("0.4.0", "0.4.0")
    assert updates.newer("0.4.0", "") and not updates.newer("", "0.4.0")
    for bad in (None, 4, "1.2", "1.2.3-rc1", "1.2.3\n", "x" * 99, "1.2.99999"):
        assert node.read_version(bad) == ""


@pytest.mark.parametrize("body, expected", [
    (b'{"tag_name": "v1.2.3"}', "1.2.3"), (b'{"tag_name": "v1.2.3; rm"}', ""),
    (b"[]", ""), (b"{}", ""), (b"<html>", ""), (b"\xff", ""), (OSError(), ""),
])
def test_answer_from_github(monkeypatch, body, expected):
    def urlopen(request, timeout):
        assert request.full_url == updates.API and request.get_header("User-agent") == "devhub"
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)

    monkeypatch.setattr(updates.urllib.request, "urlopen", urlopen)
    assert updates.fetch() == expected


def test_one_check_a_day_kept_between_starts(catalog, calls):
    item = updates.Updates(catalog)
    item.check_if_due()
    finish(item)
    item.check_if_due()
    again = updates.Updates(catalog)
    again.check_if_due()
    assert len(calls.made) == 1 and again.available == NEW
    again.when -= updates.DAY + 1
    again.check_if_due()
    finish(again)
    assert len(calls.made) == 2
    again.when = time.time() + 10 * updates.DAY  # orologio spostato indietro
    again._tried = None
    again.check_if_due()
    finish(again)
    assert len(calls.made) == 3


def test_failed_check_keeps_the_known_version_and_waits(catalog, calls):
    catalog.set_setting("updates", json.dumps({"latest": NEW, "when": 0}))
    calls.answers[0] = ""
    item = updates.Updates(catalog)
    item.check_if_due()
    finish(item)
    item.check_if_due()
    assert len(calls.made) == 1 and item.available == NEW and item.when == 0


@pytest.mark.parametrize("saved", ["[]", "x", "", '{"latest": 3, "when": "x"}', "null"])
def test_damaged_saved_result_is_ignored(catalog, saved):
    catalog.set_setting("updates", saved)
    assert updates.Updates(catalog).available == ""


@pytest.fixture
def window(catalog, calls):
    from devhub import ui

    window = ui.Window(catalog, Node(read_status=lambda: Status(
        Peer("me", "pc", "127.0.0.1", "127.0.0.1", "windows"))))
    window.show()
    yield window
    dispose(window)


def test_notice_appears_only_for_a_newer_version(window, calls):
    assert window.update_button.isHidden() and not calls.made  # la finestra da sola non chiede
    calls.answers[0] = VERSION
    window.check_updates()
    finish(window.updates)
    assert window.update_button.isHidden() and VERSION in window.status.text()
    calls.answers[0] = ""
    window.check_updates()
    finish(window.updates)
    assert "non riuscito" in window.status.text()
    window.updates.when, window.updates._tried, calls.answers[0] = 0, None, NEW
    window.check_if_due()  # nessuna finestra: solo il pulsante
    finish(window.updates)
    assert not window.update_button.isHidden() and NEW in window.update_button.text()


def test_notice_can_be_turned_off(window, calls):
    window.updates._store(NEW)
    window.change_preferences(update_check=False)
    assert window.update_button.isHidden()
    window.updates.when, window.updates._tried = 0, None
    window.check_if_due()
    assert not calls.made
    window.change_preferences(update_check=True)
    assert not window.update_button.isHidden()


def test_asking_opens_the_explanation(window, calls, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(box.informativeText()))
    window.run_action["update"]()
    finish(window.updates)
    assert len(shown) == 1 and "uv sync" in shown[0]


def test_old_nodes_are_marked_with_the_command_to_copy(window, monkeypatch):
    peers = (Peer("a", "server", "s", "127.0.0.2", "linux"),
             Peer("b", "nuovo", "n", "127.0.0.3", "linux"),
             Peer("c", "ufficio", "u", "127.0.0.4", "windows"))
    item = window.node
    item.config = Config(trusted=(("a", "server"), ("b", "nuovo"), ("c", "ufficio")))
    item.status = Status(Peer("me", "pc", "127.0.0.1", "127.0.0.1", "windows"), peers)
    item.nodes = dict.fromkeys("abc", ONLINE)
    item.versions = {"a": "", "b": NEW, "c": "0.4.0"}  # la 0.3.0 non dice la sua versione
    dialog = network.NetworkDialog(item, window, NEW)
    assert [dialog.peers.item(i).text() for i in range(3)] == [
        f"nuovo, Linux, attivo, versione {NEW}", "server, Linux, attivo, da aggiornare",
        "ufficio, Windows, attivo, versione 0.4.0, da aggiornare"]
    assert not dialog.old_nodes.isHidden()
    assert "server" in dialog.old_text.text() and "ufficio" not in dialog.old_text.text()
    copied = []  # gli appunti veri sono dell'utente
    monkeypatch.setattr(network, "QGuiApplication", SimpleNamespace(
        clipboard=lambda: SimpleNamespace(setText=copied.append)))
    dialog.copy_button.click()
    assert copied == [updates.NODE_COMMAND]
    item.versions = dict.fromkeys("abc", NEW)
    dialog.fill()
    assert dialog.old_nodes.isHidden()
    dialog.deleteLater()
