"""Nodi veri su indirizzi locali diversi: solo Tailscale è sostituito."""
import sys
import ast
import http.client
import json
import socket
import socketserver
import threading
from dataclasses import replace
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PySide6 import QtCore, QtGui
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from devhub import network, node, widgets
from devhub import overview as overview_module
from devhub import ui as ui_module
from devhub.widgets import DATA as network_DATA
from devhub.catalog import Catalog
from devhub.node import (
    ACTIVE, LOCAL_ONLY, MISSES, OFFLINE, ONLINE, PATH, REFUSED, STOPPED, Config, Node, NodeError,
    Peer, Service, Status, parse_service, parse_status, read_service,
)
from conftest import fit, dispose, wait_for, windows_only



class Web(ThreadingHTTPServer):
    def server_bind(self):  # quella originale cerca il nome dell'indirizzo, per secondi
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


PC = Peer("id-pc", "pc", "127.0.0.1", "127.0.0.1", "windows")
DEBIAN = Peer("id-debian", "debian", "127.0.0.2", "127.0.0.2", "linux")
STRANGER = Peer("id-altro", "altro", "127.0.0.3", "127.0.0.3", "linux")
ALL = (PC, DEBIAN, STRANGER)


@pytest.fixture
def port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(node, "TIMEOUT", 0.5)
    monkeypatch.setattr(node, "LANGUAGE", "it")  # i messaggi attesi sono in italiano


@pytest.fixture
def make(port):
    made = []

    def build(me, services=(), trusted=(), file=None):
        status = Status(me, tuple(p for p in ALL if p != me))
        result = Node(file, lambda: status, port=port)
        if file is None:
            result.config = Config(tuple(services), tuple((p.id, p.name) for p in trusted))
        made.append(result)
        return result

    yield build
    for item in made:
        item.stop()


@pytest.fixture
def web():
    """Servizio finto: web(ip, codice) restituisce porta e funzione che lo ferma."""
    servers = []

    def start(ip, code=200, port=0):
        class Reply(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *_):
                pass

        server = Web((ip, port), Reply)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        servers.append(server)

        def stop():
            server.shutdown()
            server.server_close()
            servers.remove(server)
        return server.server_address[1], stop

    yield start
    for server in list(servers):
        server.shutdown()
        server.server_close()


def rows(item):
    return [(o.name, o.node, o.local) for o in item.offers]


def test_each_node_sees_itself_and_the_others(make, web):
    here, _ = web("127.0.0.1")
    there, _ = web("127.0.0.2")
    pc = make(PC, [Service("Immich", "http", here)], [DEBIAN])
    debian = make(DEBIAN, [Service("Immich", "http", there)], [PC])
    for item in (pc, debian, pc):
        item.cycle()
    assert rows(pc) == [("Immich", "pc", True), ("Immich", "debian", False)]
    assert rows(debian) == [("Immich", "debian", True), ("Immich", "pc", False)]
    assert pc.offers[1].url == f"http://127.0.0.2:{there}/"


def test_nodes_tell_their_version_while_they_answer(make):
    mine, other = make(PC, trusted=[DEBIAN]), make(DEBIAN, trusted=[PC])
    other.cycle()
    mine.cycle()
    assert mine.versions == {DEBIAN.id: node.VERSION}
    other.stop()
    for _ in range(node.MISSES):
        mine.cycle()
    assert mine.versions == {}


def test_node_disappears_and_returns(make, web):
    there, _ = web("127.0.0.2")
    changes = []
    pc = make(PC, trusted=[DEBIAN])
    debian = make(DEBIAN, [Service("Immich", "http", there)], [PC])
    debian.cycle()
    pc.cycle()
    pc.changed = lambda: changes.append(rows(pc))
    debian._close_server()
    for _ in range(MISSES - 1):
        pc.cycle()
        assert rows(pc)  # un silenzio isolato non basta
    pc.cycle()
    assert rows(pc) == [] and pc.nodes == {DEBIAN.id: OFFLINE}
    debian.cycle()
    pc.cycle()
    assert len(rows(pc)) == 1
    assert len(changes) == 2


def test_only_the_stopped_service_disappears(make, web):
    first, stop = web("127.0.0.2")
    second, _ = web("127.0.0.2")
    pc = make(PC, trusted=[DEBIAN])
    debian = make(DEBIAN, [Service("Immich", "http", first), Service("Dashy", "http", second)],
                  [PC])
    debian.cycle()
    pc.cycle()
    assert [r[0] for r in rows(pc)] == ["Dashy", "Immich"]
    stop()
    for _ in range(MISSES):
        debian.cycle()
    pc.cycle()
    assert [r[0] for r in rows(pc)] == ["Dashy"]


def test_unapproved_node_gets_nothing(make, web):
    there, _ = web("127.0.0.2")
    debian = make(DEBIAN, [Service("Immich", "http", there)], [PC])
    stranger = make(STRANGER, trusted=[DEBIAN])
    debian.cycle()
    stranger.cycle()
    assert rows(stranger) == [] and stranger.nodes == {DEBIAN.id: REFUSED}


def test_revoking_has_effect_at_the_next_cycle(make, web):
    there, _ = web("127.0.0.2")
    pc = make(PC, trusted=[DEBIAN])
    debian = make(DEBIAN, [Service("Immich", "http", there)], [PC, STRANGER])
    debian.cycle()
    pc.cycle()
    assert rows(pc)
    debian.config = Config(debian.config.services, ((STRANGER.id, STRANGER.name),))
    debian.cycle()
    pc.cycle()
    assert rows(pc) == []  # rifiuto esplicito: nessuna attesa


def test_nothing_listens_without_approved_nodes(make, web, port):
    here, _ = web("127.0.0.1")
    pc = make(PC, [Service("Immich", "http", here)])
    pc.cycle()
    assert rows(pc) == [("Immich", "pc", True)]
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), 0.5)


def test_foreign_host_header_is_refused(make, port):
    debian = make(DEBIAN, trusted=[PC])
    debian.cycle()
    for host, code in ((f"127.0.0.2:{port}", 200), ("sito.example", 403)):
        connection = http.client.HTTPConnection(
            "127.0.0.2", port, timeout=2, source_address=("127.0.0.1", 0))
        connection.request("GET", PATH, headers={"Host": host})
        assert connection.getresponse().status == code
        connection.close()


def test_service_states(make, web):
    broken, _ = web("127.0.0.2", 502)
    locked, _ = web("127.0.0.2", 401)
    inside, _ = web("127.0.0.1")
    services = [Service("a", "http", broken), Service("b", "http", locked),
                Service("c", "http", inside)]
    debian = make(DEBIAN, services)
    debian.cycle()
    assert [debian.states[s.key] for s in services] == [STOPPED, ACTIVE, LOCAL_ONLY]


def test_without_tailscale_everything_remote_goes_away(make, web):
    there, _ = web("127.0.0.2")
    pc, debian = make(PC, trusted=[DEBIAN]), make(
        DEBIAN, [Service("Immich", "http", there)], [PC])
    debian.cycle()
    pc.cycle()

    def broken():
        raise NodeError("Tailscale non è connesso.")
    pc.read_status = broken
    pc.refresh()
    pc.cycle()
    assert pc.offers == () and pc.problem == "Tailscale non è connesso."


def test_busy_port_is_reported(make, port):
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", port))
        busy.listen()
        pc = make(PC, trusted=[DEBIAN])
        pc.cycle()
        assert "Condivisione non attiva" in pc.problem


@pytest.mark.parametrize("change", [
    {"scheme": "file"}, {"scheme": "javascript"}, {"port": 0}, {"port": True}, {"port": "80"},
    {"path": "@evil.example/"}, {"path": "/a b"}, {"path": "/?x=1"}, {"name": "\n"}, {"name": 3}])
def test_bad_remote_data_is_dropped(change):
    good = {"name": "Immich", "scheme": "http", "port": 2283, "path": "/"}
    assert read_service(good)
    assert read_service({**good, **change}) is None


@pytest.mark.parametrize("body", [b"", b"[]", b"{", b'{"devhub": 2}', b"x" * (node.MAX_BYTES + 5)])
def test_strange_answers_are_ignored(body, port):
    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = Web(("127.0.0.2", port), Reply)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    assert node.ask(DEBIAN, PC, port) == (OFFLINE, (), "")
    server.shutdown()
    server.server_close()


def test_addresses_written_by_the_user():
    me = Peer("x", "pc", "pc.rete.ts.net", "100.64.0.1")
    assert parse_service("A", "2283", me).url("h") == "http://h:2283/"
    assert parse_service("A", "localhost:3000/app", me).url("h") == "http://h:3000/app"
    assert parse_service("A", "https://pc.rete.ts.net", me).url("h") == "https://h/"
    for wrong in ("", "ftp://localhost", "http://altro:80", "http://localhost:99999",
                  "http://u:p@localhost", "http://localhost/?token=1"):
        with pytest.raises(NodeError):
            parse_service("A", wrong, me)


def test_tailscale_status_is_understood():
    data = {"BackendState": "Running", "CurrentTailnet": {"MagicDNSEnabled": True},
            "Self": {"ID": "1", "DNSName": "pc.r.ts.net.", "TailscaleIPs": ["100.0.0.1", "fd::1"]},
            "Peer": {"k": {"ID": "2", "DNSName": "nas.r.ts.net.", "TailscaleIPs": ["100.0.0.2"],
                           "OS": "linux"}, "z": {"ID": "3", "TailscaleIPs": None}}}
    status = parse_status(data)
    assert status.me.name == "pc" and [p.host for p in status.peers] == ["nas.r.ts.net"]
    data["CurrentTailnet"]["MagicDNSEnabled"] = False
    assert parse_status(data).peers[0].host == "100.0.0.2"
    with pytest.raises(NodeError):
        parse_status({"BackendState": "Stopped"})


def test_file_changes_are_read_and_damage_is_kept(make, tmp_path):
    file = tmp_path / "network.json"
    pc = make(PC, file=file)
    config = Config((Service("Immich", "http", 2283),), ((DEBIAN.id, "debian"),))
    node.write_config(file, config)
    pc.cycle()
    assert pc.config == config
    file.write_text("{rotto", encoding="utf-8")
    pc.cycle()
    assert pc.config == config and "non leggibile" in pc.problem
    pc.save(Config())
    assert (tmp_path / "network.json.damaged").read_text(encoding="utf-8") == "{rotto"
    assert json.loads(file.read_text(encoding="utf-8"))["services"] == []


def test_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(node, "tailscale_status", lambda: Status(PC, (DEBIAN,)))
    run = lambda *words: node.command_line(["--config", str(tmp_path / "n.json"), *words])
    assert run("approva", "debian") == 0
    assert run("condividi", "Immich", "http://localhost:1") == 0
    assert node.read_config(tmp_path / "n.json") == Config(
        (Service("Immich", "http", 1),), ((DEBIAN.id, "debian"),))
    assert run("approva", "boh") == 1
    assert run("togli", "immich") == 0 and run("revoca", "debian") == 0
    assert node.read_config(tmp_path / "n.json") == Config()
    assert "fermo" in capsys.readouterr().out


def test_node_runs_alone_on_old_python():
    """Solo libreria standard e sintassi di Python 3.8."""
    import sys
    tree = ast.parse(Path(node.__file__).read_text(encoding="utf-8"), feature_version=(3, 8))
    for item in ast.walk(tree):
        if isinstance(item, (ast.Import, ast.ImportFrom)):
            names = [item.module] if isinstance(item, ast.ImportFrom) else [
                a.name for a in item.names]
            assert all(n.split(".")[0] in sys.stdlib_module_names for n in names)


# Interfaccia

@pytest.fixture
def window(tmp_path, make, web):
    from devhub import ui
    from devhub.scanner import scan

    QApplication.instance() or ui.create_app()
    (tmp_path / "radice" / "Immich tools").mkdir(parents=True)
    (tmp_path / "radice" / "Immich tools" / "package.json").write_text("{}")
    catalog = Catalog(tmp_path / "prova.db")
    catalog.store(str(tmp_path / "radice"), scan(tmp_path / "radice"))
    there, _ = web("127.0.0.2")
    window = ui.Window(catalog, make(PC, trusted=[DEBIAN]))
    window.other = make(DEBIAN, [Service("Immich", "http", there)], [PC])
    window.show()
    yield window
    dispose(window)
    catalog.close()


def tiles(window):
    rows = window.overview.items
    return [(rows.item(r).data(network_DATA).kind, rows.item(r).data(network_DATA).title)
            for r in rows.selectable()]


def headers(window):
    rows = window.overview.items
    return [rows.item(r).data(network_DATA).node for r in range(rows.count())
            if rows.item(r).flags() == Qt.ItemFlag.NoItemFlags]


def test_overview_follows_the_network(window, monkeypatch):
    opened = []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    assert window.view == "home"  # la panoramica è la schermata iniziale
    window.catalog.set_favorite(window.catalog.entries()[0].id, True)
    window.node.cycle()
    window.refresh()
    assert headers(window) == ["pc"]
    assert ("project", "Immich tools") in tiles(window)
    window.other.cycle()
    window.node.cycle()
    QApplication.processEvents()
    assert headers(window) == ["pc", "debian"]
    assert ("service", "Immich") in tiles(window)
    window.overview.items.setCurrentRow(window.overview.items.selectable()[-1])
    window.search.setFocus()
    QTest.keyClick(window.search, Qt.Key.Key_Return)
    assert opened == [window.node.offers[0].url]
    assert any(c.title == "Immich" and c.hint == "debian" for c in window.commands("immich"))
    window.other._close_server()
    for _ in range(MISSES):
        window.node.cycle()
    QApplication.processEvents()
    assert headers(window) == ["pc"]
    window.go("all")
    assert window.selected().name == "Immich tools"


def test_overview_filters(window):
    window.other.cycle()
    window.node.cycle()
    QApplication.processEvents()
    page = window.overview
    assert list(page.node_buttons) == ["", "pc", "debian"]
    page.kind_buttons["service"].click()
    assert [k for k, _ in tiles(window)] == ["service"]
    page.kind_buttons["project"].click()
    assert {k for k, _ in tiles(window)} == {"project"}
    assert headers(window)[-1] == "Tutti i progetti"  # sezione a parte, senza doppioni
    assert len(tiles(window)) == len(window.catalog.search(""))
    page.kind_buttons[""].click()
    page.node_buttons["debian"].click()
    assert headers(window) == ["debian"]
    window.search.setText("nulla di simile")
    assert page.empty.isVisible() and "filtro" in page.empty.text()
    window.search.clear()
    window.other._close_server()
    for _ in range(MISSES):
        window.node.cycle()
    QApplication.processEvents()
    assert not page.nodes and page.node_buttons == {}  # il nodo filtrato si è spento


def test_nodes_can_be_chosen_together(window):
    window.other.cycle()
    window.node.cycle()
    QApplication.processEvents()
    page = window.overview
    every, pc, debian = (page.node_buttons[n] for n in ("", "pc", "debian"))
    assert every.isChecked() and not pc.isChecked()
    debian.click()
    assert headers(window) == ["debian"] and not every.isChecked()
    pc.click()
    assert headers(window) == ["pc", "debian"] and pc.isChecked() and debian.isChecked()
    debian.click()
    assert headers(window) == ["pc"]
    window.search.setText("nulla di simile")
    assert page.nodes == {"pc"} and pc.isChecked()  # cercando la scelta non si perde
    assert page.clear.isVisible()
    page.clear.click()
    assert not page.nodes and every.isChecked()
    window.search.clear()
    pc.click()
    pc.click()  # tolto l'ultimo si torna a tutti
    assert every.isChecked() and headers(window) == ["pc", "debian"]
    pc.click()
    every.click()
    assert not page.nodes and every.isChecked() and not pc.isChecked()
    debian.click()
    window.run_action["favorites"]()  # un comando mostra tutto il suo elenco
    assert not page.nodes and page.kind == "favorites"
    page.kind_buttons[""].click()
    page.kind_buttons["service"].click()
    page.kind_buttons["service"].click()  # un secondo clic toglie il filtro
    assert page.kind == "" and page.kind_buttons[""].isChecked()


def test_two_servers_can_be_told_apart():
    from devhub.overview import mark
    assert mark("casa", []) == 0 and mark("casa", ["casa", "ufficio"]) == 1
    assert mark("server-a", ["server-b"]) == 8 and mark("Nas", ["nas2"]) == 3


@pytest.mark.parametrize("width", [860, 1000, 1300])
def test_names_come_out_without_moving_rows(window, width):
    fit(window, width, 700)
    window.other.cycle()
    window.node.cycle()
    for _ in range(3):
        QApplication.processEvents()
    page = window.overview
    buttons = [w for w in page.focusables() if isinstance(w, widgets.Reveal) and w.isVisible()]
    area = page.bar.geometry()
    rows = [b.y() for b in buttons]
    assert len(buttons) > 14 and all(b.width() == b.base_width() for b in buttons)
    for b in buttons:
        before = b.geometry()
        b.reveal(True)
        assert wait_for(lambda: b.width() == b.base_width() + b.room())
        # Il puntatore che lo ha aperto resta sopra: niente tremolio, neppure a fine riga.
        assert b.geometry().contains(before) and [o.y() for o in buttons] == rows, b.text()
        assert all(o.geometry().right() <= area.right() for o in buttons), b.text()
        b.reveal(False)
        assert wait_for(lambda: b.width() == b.base_width())


def test_name_follows_pointer_and_tab_key(window):
    page = window.overview
    service, link = page.kind_buttons["service"], page.kind_buttons["link"]

    def focus(reason):  # l'evento diretto: il fuoco vero richiede la finestra in primo piano
        QApplication.sendEvent(service, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusIn, reason))
    focus(Qt.FocusReason.MouseFocusReason)
    QTest.qWait(200)
    assert not service.extra  # il clic non lo tiene aperto
    focus(Qt.FocusReason.TabFocusReason)
    assert wait_for(lambda: service.extra == service.room())
    QApplication.sendEvent(link, QtGui.QEnterEvent(*[QtCore.QPointF(5, 5)] * 3))
    assert wait_for(lambda: link.extra == link.room() and not service.extra)
    QApplication.sendEvent(link, QtCore.QEvent(QtCore.QEvent.Type.Leave))
    assert wait_for(lambda: not link.extra)


def test_size_buttons_stop_at_the_limits(window):
    window.change_preferences(card_size=70)
    assert not window.overview.smaller.isEnabled() and window.overview.bigger.isEnabled()
    window.change_preferences(card_size=160)
    assert window.overview.smaller.isEnabled() and not window.size_buttons[1].isEnabled()


def test_links_and_search_in_overview(window):
    from devhub.custom import Custom
    window.change_preferences(**{"custom": (Custom("my_1", "Router", "web", "https://192.168.1.1"),)})
    assert ("link", "Router") in tiles(window)
    window.search.setText("router")
    assert tiles(window) == [("link", "Router")]
    window.search.setText("immich")
    assert tiles(window) == [("project", "Immich tools")]


def test_project_opens_from_palette_while_services_are_shown(window):
    window.go("all")
    entry = window.selected()
    window.go("home")
    seen = []
    window.on_project(entry.id, lambda: seen.append(window.selected().id))
    # Trovato nella Panoramica, aprendo se serve la sezione con tutti i progetti.
    assert seen == [entry.id] and window.view == "home"


def test_network_dialog(window):
    window.node.cycle()
    dialog = network.NetworkDialog(window.node, window)
    names = [dialog.peers.item(i).text() for i in range(dialog.peers.count())]
    assert names == ["altro, Linux", "debian, Linux, non raggiungibile"]
    dialog.peers.item(0).setCheckState(Qt.CheckState.Checked)
    dialog.peers.item(1).setCheckState(Qt.CheckState.Unchecked)
    dialog.services.append(Service("Dashy", "http", 8080))
    dialog.fill()
    assert dialog.config() == Config((Service("Dashy", "http", 8080),), (("id-altro", "altro"),))
    assert window.node.config.trusted == ((DEBIAN.id, "debian"),)  # vale solo dopo Salva
    dialog.deleteLater()


def test_project_card_and_all_projects_in_overview(window):
    page = window.overview
    assert "Tutti" not in [window.nav.item(i).text() for i in range(window.nav.count())]
    assert ("more", "Mostra tutti i progetti") in tiles(window)
    more = next(r for r in page.items.selectable()
                if page.items.item(r).data(network_DATA).kind == "more")
    page.items.setCurrentRow(more)
    page.click()
    assert headers(window)[-1] == "Tutti i progetti" and page.expanded
    assert ("more", "Nascondi l'elenco completo") in tiles(window)
    project = next(r for r in reversed(page.items.selectable())
                   if page.items.item(r).data(network_DATA).kind == "project")
    page.items.setCurrentRow(project)
    page.click()  # un clic non avvia: mostra la scheda
    entry = window.selected()
    assert entry and window.title.text().replace("\u200b", "") == entry.name and window.launch_button.isVisible()
    assert not window.supervisor.active()
    window.toggle_all_projects()
    assert "Tutti i progetti" not in headers(window)


def test_new_view_appears_in_its_place():
    from devhub.preferences import NAV, Preferences
    saved = json.dumps({"nav": [["recent", True], ["all", True], ["languages", True]]})
    names = [name for name, _ in Preferences.load(saved).nav]
    assert names[0] == "home" and set(names) == set(NAV)


# Docker

def line(name, ports):
    return json.dumps({"Names": name, "Ports": ports, "Image": "x"})


def test_docker_ports_are_understood():
    text = "\n".join((
        line("immich_server", "0.0.0.0:2283->2283/tcp, [::]:2283->2283/tcp"),
        line("postgres", "0.0.0.0:15432->5432/tcp"),  # database: conta la porta interna
        line("redis", "6379/tcp"),  # interna a Docker
        line("portainer", "0.0.0.0:8000->8000/tcp, 0.0.0.0:9443->9443/tcp"),
        line("dns", "0.0.0.0:5300->5300/udp"),
        line("gruppo", "127.0.0.1:7000-7001->80-81/tcp"), "non json", '"testo"'))
    found = {c.service.name: c.service.url("h") for c in node.parse_docker(text)}
    assert found == {
        "immich_server": "http://h:2283/", "portainer 8000": "http://h:8000/",
        "portainer 9443": "https://h:9443/", "gruppo 7000": "http://h:7000/",
        "gruppo 7001": "http://h:7001/"}
    assert all(c.service.docker for c in node.parse_docker(text))


def with_docker(item, *services):
    item.read_docker = lambda: tuple(node.Container(s.name, s) for s in services)
    item.config = node.replace(item.config, docker=True)
    return item


def test_containers_reach_the_other_node_with_their_tag(make, web):
    there, stop = web("127.0.0.2")
    pc = make(PC, trusted=[DEBIAN])
    debian = with_docker(make(DEBIAN, trusted=[PC]), Service("immich", "http", there, "/", True))
    debian.cycle()
    pc.cycle()
    assert [(o.name, o.docker) for o in pc.offers] == [("immich", True)]
    stop()
    for _ in range(MISSES):
        debian.cycle()
    pc.cycle()
    assert pc.offers == ()


def test_docker_is_read_only_when_enabled(make):
    pc = make(PC)
    pc.read_docker = lambda: pytest.fail("non richiesto")
    pc.cycle()
    assert pc.containers == ()


def test_own_entry_replaces_the_container_and_exclusion_hides_it(make, web):
    first, _ = web("127.0.0.2")
    second, _ = web("127.0.0.2")
    debian = with_docker(make(DEBIAN, [Service("Foto", "http", first, "/app")]),
                         Service("immich", "http", first, "/", True),
                         Service("dashy", "http", second, "/", True))
    debian.cycle()
    assert [(o.name, o.docker) for o in debian.offers] == [("dashy", True), ("Foto", True)]
    debian.config = node.replace(debian.config, hidden=("dashy",))
    debian.cycle()
    assert [o.name for o in debian.offers] == ["Foto"]


def test_silent_containers_are_not_hammered(make, monkeypatch):
    tried = []
    monkeypatch.setattr(node, "service_state", lambda s, me, *_: tried.append(s.name) or STOPPED)
    debian = with_docker(make(DEBIAN, [Service("mio", "http", 1)]),
                         Service("muto", "http", 2, "/", True))
    for _ in range(3):
        debian.cycle()
    assert tried.count("mio") == 3 and tried.count("muto") == 1
    debian.refresh()
    debian.cycle()
    assert tried.count("muto") == 2


def test_docker_failure_keeps_answering_services(make, web):
    there, _ = web("127.0.0.2")
    debian = with_docker(make(DEBIAN), Service("immich", "http", there, "/", True))
    debian.cycle()

    def broken():
        raise NodeError("Docker non risponde.")
    debian.read_docker = broken
    debian.refresh()
    debian.cycle()
    assert [o.name for o in debian.offers] == ["immich"]
    assert debian.docker_problem == "Docker non risponde." and not debian.problem


def test_docker_commands_keep_the_other_choices(tmp_path, monkeypatch):
    monkeypatch.setattr(node, "tailscale_status", lambda: Status(PC, (DEBIAN,)))
    monkeypatch.setattr(node, "docker_containers", lambda: ())
    file = tmp_path / "n.json"
    for words in (("docker", "attiva"), ("escludi", "redis-ui"), ("approva", "debian"),
                  ("condividi", "A", "1"), ("togli", "A")):
        assert node.command_line(["--config", str(file), *words]) == 0
    assert node.read_config(file) == Config((), ((DEBIAN.id, "debian"),), True, ("redis-ui",))
    assert node.command_line(["--config", str(file), "includi", "redis-ui"]) == 0
    assert node.read_config(file).hidden == ()


def test_dialog_excludes_and_renames_containers(window, monkeypatch):
    with_docker(window.node, Service("dashy", "http", 2, "/", True),
                Service("immich", "http", 1, "/", True))
    window.node.cycle()
    dialog = network.NetworkDialog(window.node, window)
    assert [dialog.shared.item(i).text().endswith("Docker") for i in range(2)] == [True, True]
    dialog.shared.setCurrentRow(0)
    assert dialog.remove_button.text() == "Escludi"
    dialog.remove()
    assert dialog.remove_button.text() == "Includi" and not dialog.edit_button.isEnabled()

    class Renamed:
        DialogCode = network.QDialog.DialogCode

        def __init__(self, _node, service, _parent):
            self.service = Service("Foto", service.scheme, service.port)

        def exec(self):
            return network.QDialog.DialogCode.Accepted

        def deleteLater(self):
            pass

    monkeypatch.setattr(network, "ServiceDialog", Renamed)
    dialog.shared.setCurrentRow(1)
    dialog.edit()
    assert dialog.config() == Config(
        (Service("Foto", "http", 1),), ((DEBIAN.id, "debian"),), True, ("dashy",))
    assert [r[0].name for r in dialog.rows] == ["Foto", "dashy"]
    dialog.deleteLater()


def test_card_size_changes_columns_and_is_saved(window):
    fit(window, 1200, 760)
    QApplication.processEvents()
    tiles = window.overview.items
    before = tiles.columns()
    window.overview.bigger.click()
    window.overview.bigger.click()
    assert window.preferences.card_size == 130 and tiles.columns() <= before
    assert window.results.scale == 130
    for _ in range(20):
        window.resize_cards(1)
    large = tiles.columns()
    for _ in range(20):
        window.resize_cards(-1)
    assert window.preferences.card_size == 70 and tiles.columns() > large
    from devhub.preferences import Preferences
    assert Preferences.load(window.catalog.setting("interface")).card_size == 70


@windows_only
def test_application_has_its_own_identity():
    import ctypes
    from ctypes import wintypes
    from devhub import ui
    QApplication.instance() or ui.create_app()
    ui.create_app.__wrapped__ if hasattr(ui.create_app, "__wrapped__") else None
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ui.APP_ID)
    value = wintypes.LPWSTR()
    assert ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(value)) == 0
    assert value.value == "DevHub.DevHub"
    assert not QApplication.windowIcon().isNull()


def test_projects_start_from_everywhere(window, monkeypatch):
    """Avvia, Invio e palette devono avviare, non rimandarsi l'azione all'infinito."""
    from devhub.catalog import Profile
    started = []
    monkeypatch.setattr(window.supervisor, "start", lambda *a: started.append(a[0]))
    monkeypatch.setattr(window, "ask_approval", lambda *a: True)
    entry = window.catalog.entries()[0]
    window.catalog.save_profile(Profile(0, entry.id, "Prova", "echo ciao"))
    window.go("home")
    window.on_project(entry.id, lambda: None)
    assert window.selected().id == entry.id
    window.launch_button.click()  # pulsante della scheda
    window.search.setFocus()
    QTest.keyClick(window.search, Qt.Key.Key_Return)  # Invio dalla ricerca
    window.overview.open()  # Invio o doppio clic sulla scheda
    window.on_project(entry.id, window.launch)  # palette
    window.view = "favorites"
    window.catalog.set_favorite(entry.id, True)
    window.refresh()
    window._select(entry.id)
    window.launch()  # libreria
    assert started == [entry.id] * 5


def click_tag(view, row, tag):
    from PySide6.QtGui import QFontMetrics
    from devhub.widgets import small, tag_places, tags as labels_of
    index = view.model().index(row, 0)
    rect = view.visualRect(index)
    if hasattr(view, "delegates"):
        box, align = view.delegates[view.mode].tag_box(rect)
        labels = labels_of(index.data(network_DATA), index.data(network_DATA + 1))
    else:
        box, align = view.delegate.layout(rect)["tags"], 1
        labels = list(index.data(network_DATA).tags)
    from devhub.widgets import LEFT
    places = tag_places(QFontMetrics(small(view.font())), box, labels,
                        LEFT if align == 1 else align)
    chip = next(c for c, text, _, _ in places if text == tag)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=chip.center())


def test_tags_are_clickable_everywhere(window):
    fit(window, 1200, 760)
    window.catalog.set_favorite(window.catalog.entries()[0].id, True)
    window.go("home")
    QApplication.processEvents()
    rows = window.overview.items.selectable()
    row = next(r for r in rows
               if window.overview.items.item(r).data(network_DATA).kind == "project")
    click_tag(window.overview.items, row, "Node.js")
    assert window.view == "lang:Node.js"
    for mode in ("list", "compact", "grid"):
        window.go("favorites")
        window.set_mode(mode)
        QApplication.processEvents()
        click_tag(window.results, 0, "Node.js")
        assert window.view == "lang:Node.js", mode


def test_cards_fill_each_row_at_any_width(window):
    from devhub.overview import Section, Tile
    page = window.overview
    window.go("home")
    window.show_detail()
    tiles_in = tuple(Tile("service", f"S{n}", "porta 1", "globe", lambda: None) for n in range(12))
    for size in (70, 100, 160):
        window.change_preferences(card_size=size)
        for width in range(760, 1700, 53):
            fit(window, width, 760)
            QApplication.processEvents()
            page.show_sections([Section("pc", "", tiles_in)], "", "")
            QApplication.processEvents()
            tiles = page.items
            rows = tiles.selectable()
            tops = [tiles.visualRect(tiles.model().index(r, 0)).top() for r in rows]
            assert tops.count(tops[0]) == tiles.columns(), (size, width)
            right = max(tiles.visualRect(tiles.model().index(r, 0)).right() for r in rows)
            assert tiles.viewport().width() - right < tiles.tile_width(), (size, width)


def click_part(view, row, part):
    """Clic su stella o pulsante di avvio di una scheda della panoramica."""
    rect = view.visualRect(view.model().index(row, 0))
    point = view.delegate.layout(rect)["star" if part == "star" else "picture"].center()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    QApplication.processEvents()


def row_of(window, title):
    rows = window.overview.items
    return next(r for r in rows.selectable() if rows.item(r).data(network_DATA).title == title)


def test_star_and_play_on_cards(window, monkeypatch):
    opened, launched = [], []
    monkeypatch.setattr(QtGui.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    # Senza profilo l'avvio chiede di approvarne uno: niente parte da solo.
    monkeypatch.setattr(window, "add_profile", lambda: launched.append(window.selected()))
    fit(window, 1200, 760)
    window.other.cycle()
    window.node.cycle()
    window.toggle_all_projects()  # il progetto di prova non è né preferito né recente
    QApplication.processEvents()
    items = window.overview.items
    # La stella aggiunge il servizio ai preferiti, senza aprirlo.
    click_part(items, row_of(window, "Immich"), "star")
    assert window.preferences.starred == ("servizio:debian/Immich",)
    assert items.item(row_of(window, "Immich")).data(network_DATA).favorite
    assert opened == []
    assert ui_module.Preferences.load(window.catalog.setting("interface")).starred == (
        "servizio:debian/Immich",)  # salvato subito
    click_part(items, row_of(window, "Immich"), "star")
    assert window.preferences.starred == ()
    # Il pulsante sopra l'immagine apre il servizio una volta sola.
    window.overview.items.setCurrentRow(row_of(window, "Immich tools"))
    click_part(items, row_of(window, "Immich"), "play")
    assert opened == [window.node.offers[0].url]
    # Per un progetto: stella nel catalogo, avvio del progetto su cui si è premuto.
    click_part(items, row_of(window, "Immich tools"), "star")
    assert window.catalog.entries()[0].favorite
    tile = items.item(row_of(window, "Immich tools")).data(network_DATA)
    assert tile.favorite and tile.icon == "code"
    items.setCurrentRow(row_of(window, "Immich"))
    click_part(items, row_of(window, "Immich tools"), "play")
    assert [e.name for e in launched] == ["Immich tools"]
    assert len(opened) == 1
    # Da tastiera: Ctrl+D sulla scheda di un servizio.
    items.setCurrentRow(row_of(window, "Immich"))
    window.toggle_favorite()
    assert window.preferences.starred == ("servizio:debian/Immich",)


def test_hover_parts_of_a_card(window):
    from devhub.overview import MORE, Tile
    from PySide6.QtCore import QRect
    delegate = window.overview.items.delegate
    rect = QRect(0, 0, 300, 100)
    parts = delegate.layout(rect)
    service = Tile("service", "S", "porta 1", "globe", lambda: None)
    assert delegate.hit(rect, service, parts["star"].center()) == "star"
    assert delegate.hit(rect, service, parts["picture"].center()) == "play"
    assert delegate.hit(rect, service, parts["detail"].center()) == ""
    assert not parts["title"].intersects(parts["star"])  # il titolo non finisce sotto la stella
    assert delegate.hit(rect, Tile(MORE, "Altri", "", "grid", lambda: None),
                        parts["star"].center()) == ""
    assert Tile("project", "P", "", "code", lambda: None, running=True).action() == (
        "Mostra il registro")


def test_favorites_come_first():
    from devhub.overview import Tile
    tiles = [Tile("service", n, "", "globe", lambda: None, favorite=n == "B") for n in "ABC"]
    assert [t.title for t in ui_module.first_favorites(tiles)] == ["B", "A", "C"]
    saved = json.dumps({"starred": ["servizio:x/A", 3, "servizio:x/A"]})
    assert ui_module.Preferences.load(saved).starred == ("servizio:x/A",)
    chosen = ui_module.Preferences(starred=("a",), links_offered=True, card_size=150).reset()
    assert (chosen.starred, chosen.links_offered, chosen.card_size) == (("a",), True, 100)


@windows_only
def test_desktop_and_start_links(window, tmp_path, monkeypatch):
    from devhub import links
    monkeypatch.setattr(links, "folder", lambda place: tmp_path / place)
    icon = tmp_path / "devhub.ico"
    monkeypatch.setattr(window, "icon_file", lambda: icon)
    asked = []

    def answer(box):
        asked.append(box.text())
        box.clickedButton = lambda: next(
            b for b in box.buttons() if b.text() == "Crea i collegamenti")

    monkeypatch.setattr(ui_module.QMessageBox, "exec", answer)
    window.offer_links()
    assert len(asked) == 1
    for place in links.PLACES:
        saved = links.read(place)
        assert saved["program"].lower().endswith("pythonw.exe")
        assert saved["arguments"] == "-m devhub"
        assert saved["app_id"] == ui_module.APP_ID  # la barra delle applicazioni lo riconosce
        assert Path(saved["workdir"], "src", "devhub").is_dir()
    window.offer_links()  # proposto una volta sola
    assert len(asked) == 1 and window.preferences.links_offered
    links.remove("desktop")
    links.remove("desktop")  # già tolto: nessun errore
    assert not links.exists("desktop") and links.exists("start")
    (tmp_path / "desktop" / "altro.lnk").write_text("")
    links.set_present("desktop", False, icon)
    assert (tmp_path / "desktop" / "altro.lnk").exists()  # tocca solo il proprio file


def test_icon_file_is_a_real_icon(window, tmp_path, monkeypatch):
    from PySide6.QtGui import QImage
    monkeypatch.setattr(ui_module, "DATA_DIR", tmp_path)
    file = window.icon_file()
    assert file.suffix == (".ico" if sys.platform == "win32" else ".png") and not QImage(str(file)).isNull()


def test_overview_lists_favorites_recent_and_review(window):
    entry = window.catalog.entries()[0]
    fit(window, 1200, 760)
    window.other.cycle()
    window.node.cycle()
    for kind in ("favorites", "recent", "review"):
        window.overview.set_kind(kind)
        assert ("project", "Immich tools") not in tiles(window), kind
    window.catalog.set_favorite(entry.id, True)
    window.catalog.mark_opened(entry.id)
    window.preferences = ui_module.replace(window.preferences, starred=("servizio:debian/Immich",))
    window.overview.set_kind("favorites")
    assert tiles(window) == [("project", "Immich tools"), ("service", "Immich")]
    window.overview.set_kind("recent")
    assert tiles(window) == [("project", "Immich tools")]
    window.catalog.db.execute("UPDATE project SET confirmed = 0")
    window.overview.set_kind("review")
    assert tiles(window) == [("project", "Immich tools")]
    tile = window.overview.items.item(window.overview.items.selectable()[0]).data(network_DATA)
    assert tile.tags[0][0] == "Da confermare"  # accanto al linguaggio, finché non si conferma
    window.overview.set_kind("")
    click_tag(window.overview.items, row_of(window, "Immich tools"), "Da confermare")
    assert window.view == "home" and window.overview.kind == "review"
    window.search.setText("#servizio")
    assert tiles(window) == []  # nel filtro Da confermare non ci sono servizi
    window.overview.set_kind("")
    assert ("service", "Immich") in tiles(window) and ("project", "Immich tools") not in tiles(window)


def test_card_views_everywhere(window):
    fit(window, 1300, 760)
    window.other.cycle()
    window.node.cycle()
    window.toggle_all_projects()
    items = window.overview.items
    assert items.mode == "compact" and items.columns() > 1
    window.overview.mode_buttons["list"].click()
    assert items.columns() == 1 and window.catalog.setting("overview_mode") == "list"
    window.overview.mode_buttons["grid"].click()
    QApplication.processEvents()
    rect = items.visualRect(items.model().index(row_of(window, "Immich"), 0))
    parts = items.delegate.layout(rect)
    assert parts["picture"].width() > parts["picture"].height() > 0  # immagine larga in alto
    assert parts["title"].top() > parts["picture"].bottom()
    click_part(items, row_of(window, "Immich"), "star")
    assert window.preferences.starred == ("servizio:debian/Immich",)
    before = items.columns()
    window.resize_cards(3)
    assert items.columns() < before
    # Ctrl+1..3 cambia la vista della schermata aperta; la libreria tiene la sua.
    window.run_action["compact"]()
    assert items.mode == "compact" and window.results.mode == "list"
    window.go("favorites")
    assert not any(b.isVisible() for b in window.size_buttons)
    window.run_action["grid"]()
    assert window.results.mode == "grid" and items.mode == "compact"
    assert all(b.isVisible() for b in window.size_buttons)
    window.size_buttons[0].click()
    assert window.preferences.card_size == 130


def test_shown_names_drop_sorting_prefixes(tmp_path, make):
    from devhub import ui
    from devhub.scanner import scan
    QApplication.instance() or ui.create_app()
    (tmp_path / "r" / "2024. Memo").mkdir(parents=True)
    (tmp_path / "r" / "2024. Memo" / "package.json").write_text("{}")
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(tmp_path / "r"), scan(tmp_path / "r"))
    window = ui.Window(catalog, make(PC))
    try:
        window.go("all")
        assert window.selected().name == "Memo"
        assert window.selected().path.endswith("2024. Memo")  # il percorso resta quello vero
        found = [c.title for c in window.commands("2024") if c.entry]
        assert found == ["Memo"]  # cercando l'anno messo davanti al nome
        assert [c.title for c in window.commands("#node") if c.entry] == ["Memo"]
    finally:
        dispose(window)
        catalog.close()


def test_sidebar_drops_what_the_overview_filters(window):
    from devhub.preferences import Preferences
    hidden = {"favorites", "recent", "review"}
    assert all(not visible for name, visible in Preferences().nav if name in hidden)
    # Scelte salvate prima: nascoste una volta sola, poi decide l'utente.
    old = Preferences.load(json.dumps({"nav": [["home", True], ["favorites", True]]}))
    assert dict(old.nav)["favorites"] is False and old.nav_merged
    again = Preferences.load(json.dumps({"nav": [["favorites", True]], "nav_merged": True}))
    assert dict(again.nav)["favorites"] is True
    shown = {window.nav.item(r).data(network_DATA)[0] for r in range(window.nav.count())
             if window.nav.item(r).data(network_DATA)}
    assert not shown & hidden
    window.run_action["favorites"]()
    assert window.view == "home" and window.overview.kind == "favorites"
    window.catalog.db.execute("UPDATE project SET confirmed = 0")
    window.go("all")
    click_tag(window.results, 0, "Da confermare")
    assert window.view == "home" and window.overview.kind == "review"


def test_overview_tools_are_grouped(window):
    page = window.overview
    assert all(not b.icon().isNull() for b in page.kind_buttons.values())
    fit(window, 820, 600)
    QApplication.processEvents()
    for group in page.tools:  # a finestra stretta vanno a capo interi
        assert all(b.isVisible() for b in group) and len({b.y() for b in group}) == 1


# Impostazioni del nodo e scansione

def page(ip, text=b"<html><head><title>Pannello &amp; NAS</title></head></html>"):
    class Reply(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

        def log_message(self, *_):
            pass

    server = Web((ip, 0), Reply)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    return server


def test_settings_are_checked_one_by_one():
    from devhub.node import Settings, read_settings
    wrong = read_settings({"port": 80, "every": "x", "timeout": 999, "misses": True,
                           "tags": ["server", "TAG:Casa", "no spazi!", "server"],
                           "scan_ports": [8080, 3306, 0, 8080, 70000, 443],
                           "tailscale": "/usr/bin/tailscale\nrm", "scan": "sì"})
    assert (wrong.port, wrong.every, wrong.timeout, wrong.misses) == (1024, 5.0, 30.0, 3)
    assert wrong.tags == ("tag:server", "tag:casa")
    assert wrong.scan_ports == (8080, 443)  # 3306 è MySQL: mai provata
    assert wrong.tailscale == "" and wrong.scan is False
    assert read_settings(None) == Settings()
    config = Config(settings=Settings(port=47900, tags=("tag:casa",), scan=True),
                    scanned=(("id-nas", "nas"),))
    assert Config.load(config.dump()) == config
    old = json.dumps({"version": 1, "services": [], "trusted": {}})
    assert Config.load(old).settings == Settings()  # file delle versioni precedenti


def test_tags_and_names_choose_the_peers():
    from devhub.node import Settings, adjust
    server = Peer("s", "server", "server.ts.net", "100.0.0.5", "linux", ("tag:casa",))
    phone = Peer("p", "telefono", "telefono.ts.net", "100.0.0.6", "android")
    status = Status(PC, (server, phone))
    assert adjust(status, Settings()).peers == (server, phone)
    only = adjust(status, Settings(tags=("tag:casa",), names=False))
    assert [(p.name, p.host) for p in only.peers] == [("server", "100.0.0.5")]
    data = {"BackendState": "Running", "Self": {"ID": "1", "DNSName": "pc.r.ts.net.",
                                                "TailscaleIPs": ["100.0.0.1"]},
            "Peer": {"k": {"ID": "2", "DNSName": "nas.r.ts.net.", "TailscaleIPs": ["100.0.0.2"],
                           "Tags": ["tag:casa"], "Online": False}}}
    nas = parse_status(data).peers[0]
    assert nas.tags == ("tag:casa",) and nas.online is False


def test_scan_finds_pages_and_their_titles(web):
    from devhub.node import scan
    server = page("127.0.0.2")
    silent, stop = web("127.0.0.2", 503)
    try:
        port = server.server_address[1]
        found = scan("127.0.0.2", "127.0.0.2", (port, silent, 1))
        assert [(s.name, s.port) for s in found] == [("Pannello & NAS", port)]
    finally:
        server.shutdown()
        server.server_close()
        stop()


def test_scanned_node_without_devhub(make, tmp_path):
    from devhub.node import Settings
    server = page("127.0.0.3")
    try:
        port = server.server_address[1]
        pc = make(PC)
        pc.config = Config(settings=Settings(scan=True, scan_ports=(port,)),
                           scanned=((STRANGER.id, STRANGER.name),))
        deadline = time.monotonic() + 10
        while not pc.found.get(STRANGER.id) and time.monotonic() < deadline:
            pc.cycle()
            time.sleep(0.05)
        pc.cycle()
        found = [o for o in pc.offers if o.found]
        assert [(o.name, o.node, o.url) for o in found] == [
            ("Pannello & NAS", "altro", "http://127.0.0.3:%d/" % port)]
        pc.config = Config(settings=Settings(scan=False), scanned=pc.config.scanned)
        pc.cycle()
        assert not any(o.found for o in pc.offers) and pc.found == {}
    finally:
        server.shutdown()
        server.server_close()


def test_settings_change_the_node(make, web):
    from devhub.node import Settings
    there, _stop = web("127.0.0.2")
    pc = make(PC, trusted=[DEBIAN])
    pc._port = None  # vale la porta delle impostazioni
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    pc.config = replace(pc.config, settings=Settings(port=free, misses=1))
    pc.cycle()
    assert pc._server.server_address[1] == free
    assert pc.every == Settings().every


def test_command_line_settings_and_scan(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(node, "tailscale_status", lambda *a: Status(PC, (DEBIAN, STRANGER)))
    run = lambda *words: node.command_line(["--config", str(tmp_path / "n.json"), *words])
    assert run("scansione", "aggiungi", "altro") == 0
    assert run("imposta", "porta", "48000") == 0
    assert run("set", "tags", "casa,server") == 0
    assert run("scansione", "aggiungi", "altro") == 1  # ora solo i nodi con quelle etichette
    assert run("imposta", "scansione", "sì") == 0
    assert run("imposta", "porte", "8080 3306 443") == 0
    assert run("imposta", "intervallo", "1") == 0  # sotto il minimo: portato a 2
    assert run("imposta", "colore", "blu") == 1
    assert run("imposta", "nomi", "forse") == 1
    settings = node.read_config(tmp_path / "n.json").settings
    assert (settings.port, settings.tags, settings.scan, settings.scan_ports, settings.every) == (
        48000, ("tag:casa", "tag:server"), True, (8080, 443), 2.0)
    assert node.read_config(tmp_path / "n.json").scanned == ((STRANGER.id, "altro"),)
    assert run("impostazioni") == 0
    out = capsys.readouterr()
    assert "porta (port): 48000" in out.out and "intervallo portato a 2.0" in out.err


def test_messages_in_english(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(node, "LANGUAGE", "en")
    monkeypatch.setattr(node, "tailscale_status", lambda *a: Status(PC, (DEBIAN,)))
    run = lambda *words: node.command_line(["--config", str(tmp_path / "n.json"), *words])
    assert run("approve", "debian") == 0 and run("revoke", "nobody") == 1
    out = capsys.readouterr()
    assert "debian approved." in out.out and "Node not approved: nobody" in out.err
    with pytest.raises(NodeError, match="The name is missing"):
        parse_service(" ", "80")


def test_network_dialog_settings_and_scan(window):
    from devhub.node import Settings
    window.node.cycle()
    window.node.found = {"": (Service("Pannello", "http", 8123),)}
    window.node.scanned_at = time.time()
    dialog = network.NetworkDialog(window.node, window)
    try:
        assert [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())] == [
            "Condivisione", "Impostazioni", "Scansione"]
        dialog.port.setValue(48001)
        dialog.tags.setText("casa, tag:server, no!")
        dialog.scan.setChecked(True)
        dialog.ports.setText("8080, 3306, x, 443")
        dialog.scan_every.setValue(10)
        targets = {dialog.targets.item(r).text(): dialog.targets.item(r)
                   for r in range(dialog.targets.count())}
        assert "debian" not in targets  # approvato: ha già DEV HUB
        targets["altro"].setCheckState(Qt.CheckState.Checked)
        assert dialog.local_found.count() == 1
        dialog.share_found.click()
        assert dialog.local_found.count() == 0  # ora è tra i condivisi
        config = dialog.config()
        assert config.settings == replace(Settings(), port=48001, tags=("tag:casa", "tag:server"),
                                          scan=True, scan_ports=(8080, 443), scan_every=600.0,
                                          timeout=config.settings.timeout)
        assert config.scanned == ((STRANGER.id, "altro"),)
        assert Service("Pannello", "http", 8123) in config.services
    finally:
        dialog.deleteLater()


def test_found_services_have_their_tag(window):
    from devhub.node import Offer
    window.node.offers = (Offer("NAS", "altro", "http://127.0.0.3:5000/", False, False, True),)
    window.fill_results()
    tile = next(window.overview.items.item(r).data(network_DATA)
                for r in window.overview.items.selectable()
                if window.overview.items.item(r).data(network_DATA).title == "NAS")
    assert tile.tags[0][0] == "Trovato" and "scansione" in tile.about
    window.search.setText("#trovato")
    assert tiles(window) == [("service", "NAS")]
    assert [c.title for c in network.service_commands(window.node.offers, "#found")] == ["NAS"]


def test_list_as_json_for_other_programs(tmp_path, monkeypatch, capsys, web):
    there, _stop = web("127.0.0.1")
    config = Config((Service("Pannello", "http", there),))
    node.write_config(tmp_path / "n.json", config)
    monkeypatch.setattr(node, "tailscale_status", lambda *a: Status(PC, ()))
    monkeypatch.setattr(node.Node, "__init__", _quick_init(node.Node.__init__))
    assert node.command_line(["--config", str(tmp_path / "n.json"), "elenco", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["devhub"] == 1 and data["node"] == "pc"
    assert [(s["name"], s["local"], s["found"]) for s in data["services"]] == [
        ("Pannello", True, False)]


def _quick_init(original):
    def init(self, *args, **kwargs):
        kwargs.setdefault("read_status", lambda: Status(PC, ()))
        original(self, *args, **kwargs)
    return init
