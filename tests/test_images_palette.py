import sqlite3

import pytest

from conftest import windows_only
from PySide6.QtGui import QColor, QImage

from devhub.catalog import Catalog
from devhub.hotkey import CTRL, SHIFT, ALT, Hotkey
from devhub.images import STORED, load, to_png
from devhub.palette import Command, arrange
from devhub.scanner import scan


def picture(path, width=300, height=200):
    path.parent.mkdir(parents=True, exist_ok=True)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    # Ogni punto va scritto: QImage non azzera la memoria, e con righe nere il file scenderebbe
    # sotto la misura minima che la scansione accetta.
    for x in range(width):
        for y in range(height):
            image.setPixelColor(x, y, QColor((x * 7) % 256, (y * 5) % 256, (x * y) % 256))
    assert image.save(str(path))
    return path


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "radice" / "app"
    folder.mkdir(parents=True)
    (folder / "package.json").write_text("{}")
    return folder


@pytest.fixture
def catalog(tmp_path):
    catalog = Catalog(":memory:", tmp_path / "copie")
    yield catalog
    catalog.close()


def found(folder):
    return scan(folder.parent).projects[0].image


def test_readme_image_wins(project):
    picture(project / "docs" / "screenshot.png")
    shown = picture(project / "media" / "prima vista.png")
    (project / "README.md").write_text(
        "![badge](https://x.y/z.png)\n![vista](media/prima%20vista.png)")
    assert found(project) == str(shown)


def test_readme_cannot_point_outside(project):
    picture(project.parent / "segreto.png")
    (project / "README.md").write_text(
        "![a](../segreto.png) ![b](//server/share/x.png) ![c](C:/Windows/x.png)"
        "<img src='file:///C:/x.png'>")
    assert found(project) == ""


def test_names_and_templates(project):
    picture(project / "web" / "icons" / "Icon-192.png")
    picture(project / "foto" / "vacanze.png")
    picture(project / "node_modules" / "x" / "screenshot.png")
    assert found(project) == ""
    logo = picture(project / "logo.png")
    assert found(project) == str(logo)
    shot = picture(project / "docs" / "screenshots" / "1.png")
    assert found(project) == str(shot)


def test_images_belong_to_the_user(project, catalog, tmp_path):
    root = project.parent
    detected = picture(project / "logo.png")
    catalog.store(str(root), scan(root))
    [entry] = catalog.entries()
    assert [i.path for i in entry.images] == [str(detected)]

    for _ in range(2):
        catalog.add_image(entry.id, detected.read_bytes())
    first, second, own = catalog.entries()[0].images
    assert own.id == 0
    catalog.set_cover(second.id)
    assert [i.id for i in catalog.entries()[0].images] == [second.id, first.id, 0]
    catalog.remove_image(entry.id, own)
    catalog.remove_image(entry.id, first)
    catalog.store(str(root), scan(root))
    assert [i.id for i in catalog.entries()[0].images] == [second.id]
    assert len(list((tmp_path / "copie").iterdir())) == 1
    assert detected.exists()

    catalog.forget(entry.id)
    assert not list((tmp_path / "copie").iterdir())
    assert detected.exists()


def test_stored_images_are_limited(tmp_path):
    big = QImage(4000, 1000, QImage.Format.Format_RGB32)
    big.fill(QColor("red"))
    assert QImage.fromData(to_png(big)).width() == STORED
    (tmp_path / "falsa.png").write_text("non è un'immagine")
    assert to_png(load(str(tmp_path / "falsa.png"), STORED)) == b""


def test_version_2_is_migrated(tmp_path):
    path = tmp_path / "devhub.db"
    Catalog(path).close()
    db = sqlite3.connect(path)
    db.executescript("""
        DROP TABLE image; DROP TABLE setting;
        ALTER TABLE project DROP COLUMN image; ALTER TABLE project DROP COLUMN hide_image;
        ALTER TABLE project DROP COLUMN created; ALTER TABLE project DROP COLUMN modified;
        INSERT INTO project (path, name, score, confirmed, languages, description, command,
            evidence, favorite) VALUES ('C:/x/a', 'Alfa', 60, 1, '[]', '', '', '[]', 1);
        INSERT INTO profile (project_id, name, command, mode) VALUES (1, 'P', 'x', 'managed');
        PRAGMA user_version = 2;
    """)
    db.close()
    catalog = Catalog(path)
    [entry] = catalog.entries()
    assert entry.favorite and entry.images == () and len(catalog.profiles(entry)) == 1
    catalog.set_setting("mode", "grid")
    assert catalog.setting("mode") == "grid"
    catalog.close()
    assert len(list((tmp_path / "backups").glob("*-v2-*.db"))) == 1


def test_palette_order():
    def command(title, words=""):
        return Command("x", title, lambda: None, words=words)
    projects = [command("Simile"), command("Preferenze")]
    actions = [command("Mostra preferiti"), command("Esci", "chiudi")]
    assert [c.title for c in arrange("pref", projects, actions)] == [
        "Preferenze", "Mostra preferiti", "Simile"]
    assert [c.title for c in arrange("chiu", [], actions)] == ["Esci"]


@windows_only
def test_hotkey_conflict_is_reported():
    unusual = CTRL | SHIFT | ALT
    first, second = Hotkey(unusual), Hotkey(unusual)
    try:
        assert first.activate()
        assert not second.activate()
    finally:
        first.stop()
        second.wait()
    third = Hotkey(unusual)
    assert third.activate()  # stop() la libera davvero
    third.stop()
