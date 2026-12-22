"""Custodia dei dati e registro degli errori."""

import sqlite3
import sys
import threading
import zipfile
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from conftest import dispose
from devhub import diagnostics, store
from devhub.catalog import Catalog, Profile
from devhub.node import Node
from devhub.scanner import scan


def fill(folder: Path, root: Path) -> None:
    (root / "Demo").mkdir(parents=True, exist_ok=True)
    (root / "Demo" / "package.json").write_text("{}")
    folder.mkdir(exist_ok=True)
    catalog = Catalog(folder / store.DATABASE)
    catalog.store(str(root), scan(root))
    entry = catalog.entries()[0]
    catalog.edit(entry.id, "Nome mio", "")
    catalog.add_image(entry.id, b"immagine")
    catalog.save_profile(Profile(0, entry.id, "Avvio", "npm start", approved="IMPRONTA"))
    catalog.set_setting("approved_commands", '{"my_1": "SEGRETO"}')
    catalog.set_setting("interface", '{"accent": "teal"}')
    catalog.close()


def names(folder: Path) -> list[str]:
    catalog = Catalog(folder / store.DATABASE)
    try:
        return [e.name for e in catalog.entries()]
    finally:
        catalog.close()


@pytest.fixture
def data(tmp_path):
    fill(tmp_path / "data", tmp_path / "root")
    return tmp_path / "data"


# Copie e danni

def test_one_backup_a_day_and_only_the_last_ones(data):
    assert store.backup_if_due(data) and not store.backup_if_due(data)
    place = data / store.BACKUPS
    for day in range(1, 12):
        (place / f"devhub-auto-202001{day:02}.db").write_bytes(b"x")
    today = max(place.glob("devhub-auto-*.db"))
    today.unlink()
    (place / "devhub-v3-20200101-000000.db").write_bytes(b"x")
    assert store.backup_if_due(data)
    kept = sorted(f.name for f in place.glob("devhub-auto-*.db"))
    assert len(kept) == store.KEEP and today.name in kept
    assert (place / "devhub-v3-20200101-000000.db").exists()  # le altre copie non si toccano


def damage(data):
    file = data / store.DATABASE
    raw = bytearray(file.read_bytes())
    raw[4096:len(raw) - 4096] = b"\xff" * (len(raw) - 8192)
    file.write_bytes(raw)


def test_damage_is_found_and_the_newest_good_copy_returns(data):
    assert store.healthy(data / store.DATABASE)
    store.backup_if_due(data)
    bad = data / store.BACKUPS / "devhub-auto-20990101.db"
    bad.write_bytes(b"non un database" * 100)
    empty = data / store.BACKUPS / "devhub-v0-vuoto.db"
    sqlite3.connect(empty).close()
    damage(data)
    before = (data / store.DATABASE).read_bytes()
    assert not store.healthy(data / store.DATABASE)
    good = store.last_backup(data)
    assert good and good.name.startswith("devhub-auto-") and good != bad
    store.restore(data, good)
    assert names(data) == ["Nome mio"] and good.exists()
    kept = list((data / store.BACKUPS).glob("devhub-damaged-*.db"))
    assert len(kept) == 1 and kept[0].read_bytes() == before


def test_busy_database_is_not_called_damaged(data):
    other = sqlite3.connect(data / store.DATABASE)
    other.execute("BEGIN EXCLUSIVE")
    original = sqlite3.connect
    try:
        store.sqlite3.connect = lambda file: original(file, timeout=0.05)
        with pytest.raises(sqlite3.OperationalError):
            store.healthy(data / store.DATABASE)
    finally:
        store.sqlite3.connect = original
        other.close()


@pytest.mark.parametrize("choice", ["restore", "empty", ""])
def test_opening_a_damaged_catalog_asks_first(data, monkeypatch, choice):
    from devhub import ui
    store.backup_if_due(data)
    damage(data)
    before = (data / store.DATABASE).read_bytes()
    monkeypatch.setattr(ui, "ask_damaged", lambda backup: choice)
    catalog = ui.open_catalog(data)
    if not choice:
        assert catalog is None and (data / store.DATABASE).read_bytes() == before
        return
    assert [e.name for e in catalog.entries()] == (["Nome mio"] if choice == "restore" else [])
    catalog.close()


def test_damage_question_leaves_everything_when_closed(data, monkeypatch):
    from devhub import ui
    QApplication.instance() or ui.create_app()
    store.backup_if_due(data)
    seen = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: seen.append(
        ([b.text() for b in box.buttons()], box.defaultButton().text())))
    assert ui.ask_damaged(store.last_backup(data)) == "" and ui.ask_damaged(None) == ""
    assert "Ripristina la copia" == seen[0][1] and "Esci" == seen[1][1]
    assert "Ripristina la copia" not in seen[1][0]


# Esporta e importa

def test_export_and_import_on_another_computer(data, tmp_path):
    (data / "network.json").write_text('{"trusted": {"nodo": "privato"}}')
    archive = tmp_path / "copia.zip"
    store.export(data, archive)
    with zipfile.ZipFile(archive) as file:
        assert {n.split("/")[0] for n in file.namelist()} == {store.DATABASE, store.IMAGES}
        raw = file.read(store.DATABASE)
    assert b"SEGRETO" not in raw and b"IMPRONTA" not in raw  # neanche come resti nel file

    other = tmp_path / "altro"
    other.mkdir()
    Catalog(other / store.DATABASE).close()
    store.prepare_import(other, archive)
    assert names(other) == []  # fino al riavvio non cambia nulla
    assert store.apply_import(other) and not store.apply_import(other)
    catalog = Catalog(other / store.DATABASE)
    entry = catalog.entries()[0]
    assert entry.name == "Nome mio" and Path(entry.images[-1].path).read_bytes() == b"immagine"
    assert catalog.profiles(entry)[0].approved == "" and not catalog.setting("approved_commands")
    assert catalog.setting("interface") == '{"accent": "teal"}'
    catalog.close()
    assert len(list((other / store.BACKUPS).glob("devhub-replaced-*.db"))) == 1
    assert names(data) == ["Nome mio"]  # esportare non cambia l'originale


def test_import_never_brings_approvals_or_foreign_files(data, tmp_path):
    """Un .zip preparato da altri non deve ottenere comandi già approvati né scrivere altrove."""
    database = tmp_path / "x.db"
    database.write_bytes((data / store.DATABASE).read_bytes())
    db = sqlite3.connect(database)
    with db:
        db.execute(r"UPDATE project SET image = '\\cattivo\x\y.png'")
        db.execute("INSERT INTO image (project_id, file, position) VALUES (1, '..\\..\\fuori.png', 9)")
    db.close()
    archive = tmp_path / "cattivo.zip"
    with zipfile.ZipFile(archive, "w") as file:
        file.write(database, store.DATABASE)
        for name in ("../fuori.png", "images/../../fuori.png", "network.json", "images/x.exe"):
            file.writestr(name, "x")
    store.prepare_import(data, archive)
    ready = data / store.PENDING
    assert [p.name for p in ready.rglob("*") if p.is_file()] == [store.DATABASE]
    assert not list(tmp_path.rglob("fuori.png"))
    db = sqlite3.connect(ready / store.DATABASE)
    assert db.execute("SELECT count(*) FROM image").fetchone()[0] == 0
    assert db.execute("SELECT DISTINCT approved FROM profile").fetchall() == [("",)]
    assert not db.execute("SELECT 1 FROM setting WHERE key = 'approved_commands'").fetchone()
    assert db.execute("SELECT DISTINCT image FROM project").fetchall() == [("",)]
    db.close()


def archive_with(path, content):
    with zipfile.ZipFile(path, "w") as file:
        file.writestr(store.DATABASE, content)


@pytest.mark.parametrize("kind", ["text", "no database", "broken", "empty", "newer", "trigger", "huge"])
def test_wrong_files_change_nothing(data, tmp_path, monkeypatch, kind):
    archive = tmp_path / "a.zip"
    good = (data / store.DATABASE).read_bytes()
    if kind == "text":
        archive.write_text("ciao")
    elif kind == "no database":
        zipfile.ZipFile(archive, "w").close()
    elif kind == "broken":
        archive_with(archive, b"x" * 5000)
    elif kind == "huge":
        archive_with(archive, good)
        monkeypatch.setattr(store, "MAX_BYTES", 100)
    else:
        file = tmp_path / "b.db"
        if kind != "empty":
            file.write_bytes(good)
        db = sqlite3.connect(file)
        db.executescript({"empty": "CREATE TABLE a (b);", "newer": "PRAGMA user_version = 99;",
                          "trigger": "CREATE TRIGGER t AFTER DELETE ON setting BEGIN DELETE FROM root; END;"
                          }[kind])
        db.close()
        archive_with(archive, file.read_bytes())
    with pytest.raises(store.StoreError):
        store.prepare_import(data, archive)
    assert not (data / store.PENDING).exists() and not (data / "import.new").exists()
    assert (data / store.DATABASE).read_bytes() == good


def test_interrupted_import_continues(data, tmp_path):
    archive = tmp_path / "copia.zip"
    store.export(data, archive)
    store.prepare_import(data, archive)
    store.set_aside(data, "replaced")  # interrotto qui: il catalogo non c'è più
    assert store.apply_import(data) and names(data) == ["Nome mio"]


# Registro

@pytest.fixture
def log(tmp_path, monkeypatch):
    """Il registro vero, senza lasciare agganci agli altri test."""
    hooks = sys.excepthook, threading.excepthook
    monkeypatch.setattr(diagnostics.faulthandler, "enable", lambda file: None)
    folder = tmp_path / "log"
    diagnostics.start(folder)
    yield folder / diagnostics.LOG
    sys.excepthook, threading.excepthook = hooks
    diagnostics._crash.close()
    monkeypatch.setattr(diagnostics, "_folder", None)
    diagnostics.notify = lambda: None


def fail(message):
    raise ValueError(message)


def test_errors_from_every_thread_are_recorded(log):
    seen = []
    diagnostics.notify = lambda: seen.append(1)
    try:
        fail("principale")
    except ValueError:
        sys.excepthook(*sys.exc_info())
    thread = threading.Thread(target=fail, args=("secondo",))
    thread.start()
    thread.join()
    text = log.read_text(encoding="utf-8")
    assert "principale" in text and "secondo" in text and len(seen) == 2


def test_report_hides_personal_text(log):
    home = r"C:\Users\Rossi\Progetti segreti\app.py"
    diagnostics.write("\n".join([
        "Traceback (most recent call last):", f'  File "{home}", line 3, in run', "    self.go()",
        f"FileNotFoundError: [WinError 2] non trovato: '{home}'",
        f"OSError: {home}", r"OSError: \\server\Rossi", "a 100.64.0.7 casa.tail1234.ts.net",
        "url https://casa.example/x?token=1"]))
    text = diagnostics.report("projects: 3")
    for private in ("Rossi", "segreti", "100.64.0.7", "tail1234", "token", "casa"):
        assert private not in text, private
    several = "ValueError: x\n    altra riga " + str(Path.home()) + "/segreta"
    assert Path.home().name not in diagnostics.clean(several)
    assert 'File "app.py", line 3, in run' in text and "self.go()" in text and "projects: 3" in text


def test_log_does_not_grow_forever(log):
    log.write_text("x" * (diagnostics.MAX_SIZE + 1))
    diagnostics._crash.close()
    diagnostics.start(log.parent)
    assert log.stat().st_size < 200 and log.with_suffix(".old.log").exists()


def test_startup_error_is_shown(log, monkeypatch):
    from devhub import __main__ as start
    from devhub import ui
    shown = []
    monkeypatch.setattr(sys, "argv", ["devhub"])
    monkeypatch.setattr(start.i18n, "choose", lambda code: "it")
    monkeypatch.setattr(start.paths, "data_dir", lambda: log.parent)
    monkeypatch.setattr(ui, "main", lambda: fail("catalogo occupato"))
    monkeypatch.setattr(diagnostics, "startup_error", lambda exc: shown.append(str(exc)))
    assert start.main() == 1 and shown == ["catalogo occupato"]


# Interfaccia

@pytest.fixture
def window(data):
    from devhub import ui
    QApplication.instance() or ui.create_app()
    catalog = Catalog(data / store.DATABASE)
    window = ui.Window(catalog, Node())
    window.show()
    yield window
    dispose(window)
    catalog.close()


def test_window_exports_and_imports(window, data, tmp_path, monkeypatch):
    archive = str(tmp_path / "dalla finestra.zip")
    messages = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (archive, ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (archive, ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *a: messages.append(a[2]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: messages.append(a[2]))
    window.run_action["export"]()
    assert Path(archive).exists() and archive in messages[0]
    monkeypatch.setattr(window, "confirm", lambda *a: False)
    window.run_action["import"]()
    assert not (data / store.PENDING).exists() and not window.restart
    monkeypatch.setattr(window, "confirm", lambda *a: True)
    monkeypatch.setattr(window, "quit", lambda: None)  # l'utente ci ripensa all'uscita
    window.import_data()
    assert not (data / store.PENDING).exists() and not window.restart
    monkeypatch.setattr(window, "quit", lambda: setattr(window, "quitting", True))
    window.import_data()
    assert (data / store.PENDING).exists() and window.restart
    store.cancel_import(data)


def test_error_notice_appears_once(window, log, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(box.text()))
    diagnostics.notify = window.errors.failed.emit
    for _ in range(3):
        thread = threading.Thread(target=fail, args=("x",))
        thread.start()
        thread.join()
    QApplication.processEvents()
    assert len(shown) == 1


def test_customize_offers_the_data_tools(window):
    from PySide6.QtWidgets import QPushButton
    from devhub.customize import CustomizeDialog
    used = []
    dialog = CustomizeDialog(window.preferences, window, str, (("Esporta", lambda: used.append(1)),))
    next(b for b in dialog.findChildren(QPushButton) if b.text() == "Esporta").click()
    assert used == [1]
    dialog.deleteLater()
