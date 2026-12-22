import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from devhub.catalog import Catalog
from devhub.scanner import Project, ScanResult, scan


def put(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "radice"
    put(root, {
        "{AB-12] Sviluppo/.A Progetti/Foto è/pyproject.toml":
            '[project]\nname="foto"\ndescription="Conversione e ridimensionamento di immagini"',
        "{AB-12] Sviluppo/.A Progetti/Foto è/main.py": "",
        "sito/package.json": json.dumps({"scripts": {"dev": "vite"}}),
        "sito/pnpm-lock.yaml": "",
        "sito/packages/ui/package.json": "{}",
        "sito/node_modules/lib/package.json": "{}",
        "sito/vendorizzato/.git/HEAD": "",
        "sito/vendorizzato/package.json": "{}",
        "script sparso/main.py": "print(1)",
        "documenti/note.txt": "ciao",
        "rotto/package.json": "{non json",
    })
    return root


@pytest.fixture
def catalog():
    catalog = Catalog(":memory:")
    yield catalog
    catalog.close()


def rescan(catalog, root):
    catalog.store(str(root), scan(root))


def get(catalog, name, view="all"):
    return next(e for e in catalog.search("", view) if e.name == name)


def names(catalog, text="", view="all"):
    return [e.name for e in catalog.search(text, view)]


# Scanner

def test_scan_boundaries(tree):
    found = {p.name: p for p in scan(tree).projects}
    assert set(found) == {"Foto è", "sito", "vendorizzato", "script sparso", "rotto"}
    assert found["sito"].command == "pnpm run dev"
    assert not found["script sparso"].confirmed
    assert found["Foto è"].confirmed


def test_scan_is_read_only(tree):
    def snapshot():
        return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in tree.rglob("*")}
    before = snapshot()
    scan(tree)
    assert snapshot() == before


def test_root_can_be_the_project(tree):
    assert [p.name for p in scan(tree / "rotto").projects] == ["rotto"]


def test_missing_root_is_an_error(tmp_path):
    with pytest.raises(OSError):
        scan(tmp_path / "assente")


def test_readme_markup_is_removed(tmp_path):
    put(tmp_path, {
        "README.md": "# Titolo\n\nArchivio con <b>filtri</b> e [scadenze](http://x).",
        "requirements.txt": "", "app.py": "",
    })
    assert scan(tmp_path).projects[0].description == "Archivio con filtri e scadenze."


def test_flutter_is_one_project(tmp_path):
    put(tmp_path, {
        "ricette/pubspec.yaml": "name: ricette\ndescription: A new Flutter project.\n",
        "ricette/README.md": "# ricette\n\nA new Flutter project.\n\n- voce\n\nRicettario di famiglia.",
        "ricette/android/build.gradle": "", "ricette/android/gradlew.bat": "",
        "ricette/web/index.html": "",
    })
    [project] = scan(tmp_path).projects
    assert (project.name, project.languages, project.command, project.description) == (
        "ricette", ["Flutter"], "flutter run", "Ricettario di famiglia.")


def test_names_and_commands_from_real_cases(tmp_path):
    put(tmp_path, {
        "studio/client/package.json": "{}", "studio/server/package.json": "{}",
        "zip/README.md": "", "zip/crack.py": "", "zip/UnRAR.exe": "",
    })
    found = {p.name: p for p in scan(tmp_path).projects}
    assert set(found) == {"studio / client", "studio / server", "zip"}
    assert found["zip"].command == ""


def test_template_readme_is_not_a_description(tmp_path):
    put(tmp_path, {
        "package.json": "{}",
        "README.md": "# App\n\nThis template provides a minimal setup to get React working.",
    })
    assert scan(tmp_path).projects[0].description == ""


# Catalogo

def test_search(tree, catalog):
    rescan(catalog, tree)
    assert names(catalog, "programma per convertire immagini")[0] == "Foto è"
    assert names(catalog, "parso")[0] == "script sparso"
    assert len(names(catalog)) == 5
    assert names(catalog, view="lang:Node.js") == ["rotto", "sito", "vendorizzato"]
    for odd in ('"', "a* OR (", "c++", "NEAR(", "%"):
        catalog.search(odd)


def test_exact_name_first(catalog):
    catalog.store("C:/x", ScanResult([
        Project("C:/x/a", "Altro", 60, True, description="usa hub hub hub"),
        Project("C:/x/b", "Hub", 60, True),
    ]))
    assert names(catalog, "hub")[0] == "Hub"


def test_user_data_survives_rescan(tree, catalog):
    rescan(catalog, tree)
    site = get(catalog, "sito")
    catalog.set_favorite(site.id, True)
    catalog.mark_opened(site.id)
    catalog.edit(site.id, "Vetrina", "Portfolio personale")
    catalog.set_review(get(catalog, "script sparso").id, "confirmed")
    catalog.set_review(get(catalog, "rotto").id, "ignored")
    rescan(catalog, tree)
    site = get(catalog, "Vetrina")
    assert site.favorite and site.last_opened_at and site.description == "Portfolio personale"
    assert names(catalog, "portfolio") == ["Vetrina"]
    assert names(catalog, "sito")[0] == "Vetrina"
    assert names(catalog, view="review") == []
    assert names(catalog, view="ignored") == ["rotto"]
    assert "rotto" not in names(catalog)
    catalog.edit(site.id, "", "")
    assert get(catalog, "sito").detected_name == "sito"


def test_moved_folder_keeps_identity(tree, catalog):
    rescan(catalog, tree)
    site = get(catalog, "sito")
    catalog.set_favorite(site.id, True)
    (tree / "archivio").mkdir()
    (tree / "sito").rename(tree / "archivio" / "sito nuovo")
    rescan(catalog, tree)
    moved = get(catalog, "sito nuovo")
    assert moved.id == site.id and moved.favorite and not moved.missing


def test_missing_then_relinked(tree, catalog):
    rescan(catalog, tree)
    site = get(catalog, "sito")
    catalog.set_favorite(site.id, True)
    shutil.copytree(tree / "sito", tree / "copia")
    shutil.rmtree(tree / "sito")
    rescan(catalog, tree)
    assert get(catalog, "sito", "missing").id == site.id
    assert catalog.relink(site.id, str(tree / "copia"))
    rescan(catalog, tree)
    assert get(catalog, "copia").id == site.id and get(catalog, "copia").favorite


def test_relink_refuses_to_overwrite_user_data(tree, catalog):
    rescan(catalog, tree)
    catalog.set_favorite(get(catalog, "rotto").id, True)
    assert not catalog.relink(get(catalog, "sito").id, str(tree / "rotto"))
    assert len(names(catalog)) == 5


def test_unreadable_folder_is_not_marked_missing(catalog):
    catalog.store("C:/x", ScanResult([Project("C:/x/a/b", "B", 60, True)]))
    catalog.store("C:/x", ScanResult([], errors=[("C:/x/a", "Accesso negato")]))
    assert not get(catalog, "B").missing


def test_overlapping_roots(tree, catalog):
    rescan(catalog, tree)
    rescan(catalog, tree / "rotto")
    rescan(catalog, tree)
    catalog.remove_root(str(tree))
    assert names(catalog) == ["rotto"]


def test_migration_keeps_projects_and_makes_backup(tmp_path):
    path = tmp_path / "devhub.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE root (path TEXT PRIMARY KEY COLLATE NOCASE);
        CREATE TABLE project (id INTEGER PRIMARY KEY,
            root TEXT NOT NULL REFERENCES root(path) ON DELETE CASCADE,
            path TEXT NOT NULL UNIQUE, name TEXT NOT NULL, score INTEGER NOT NULL,
            confirmed INTEGER NOT NULL, languages TEXT NOT NULL, description TEXT NOT NULL,
            command TEXT NOT NULL, evidence TEXT NOT NULL);
        CREATE VIRTUAL TABLE project_fts USING fts5(name, description, languages, path);
        INSERT INTO root VALUES ('C:/x');
        INSERT INTO project VALUES (7, 'C:/x', 'C:/x/a', 'Alfa', 60, 1, '["Go"]', '', '', '[]');
    """)
    old.close()
    for _ in range(2):
        catalog = Catalog(path)
        assert [(e.id, e.name) for e in catalog.search("alfa")] == [(7, "Alfa")]
        assert catalog.roots() == ["C:/x"]
        catalog.close()
    assert len(list((tmp_path / "backups").glob("*.db"))) == 1


def test_single_html_pages_become_projects(tmp_path):
    from devhub.launcher import prepare
    root = tmp_path / "radice"
    (root / "progetto").mkdir(parents=True)
    (root / "progetto" / "package.json").write_text("{}")
    (root / "progetto" / "guida.html").write_text("<title>Interna</title>")  # parte del progetto
    (root / "Lab Studio.html").write_text(
        '<html><head><title>Lab &amp; prova</title>'
        '<meta name="description" content="Allenamento sui subtest"></head></html>')
    (root / "salvata.html").write_text("<title>Pagina salvata</title>")
    (root / "salvata_files").mkdir()
    (root / "index.html").write_text("<title>Indice</title>")
    (root / "documentazione").mkdir()
    for number in range(8):
        (root / "documentazione" / f"capitolo{number}.html").write_text("x")
    found = {Path(p.path).name: p for p in scan(root).projects}
    assert set(found) == {"progetto", "Lab Studio.html"}
    page = found["Lab Studio.html"]
    assert page.confirmed and page.languages == ["Web"] and page.name == "Lab Studio"
    assert page.description == "Allenamento sui subtest" and page.modified > 0
    launch = prepare(page.path, page.command)
    assert launch.document == page.path and launch.cwd == str(root)


def test_renamed_page_keeps_identity(tmp_path):
    root = tmp_path / "radice"
    root.mkdir()
    (root / "pagina.html").write_text("<title>Uno</title>")
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(root), scan(root))
    page = catalog.entries()[0]
    catalog.set_favorite(page.id, True)
    (root / "pagina.html").rename(root / "nuovo nome.html")
    catalog.store(str(root), scan(root))
    entries = catalog.entries()
    assert len(entries) == 1 and entries[0].id == page.id and entries[0].favorite
    assert entries[0].name == "nuovo nome" and not entries[0].missing
    catalog.close()


def test_page_details_and_saved_pages(tmp_path):
    from devhub.scanner import page_description
    (tmp_path / "vecchia.html").write_bytes("<title>Prova – più</title>".encode("cp1252"))
    assert page_description(tmp_path / "vecchia.html") == "Prova – più"
    (tmp_path / "negozio.htm").write_text("<!-- saved from url=(0040)https://x -->")
    (tmp_path / "copia.html").write_text("<title>x</title>")
    (tmp_path / "copia_file").mkdir()
    (tmp_path / "mia.html").write_text("<title>Mia</title>")
    assert [Path(p.path).name for p in scan(tmp_path).projects] == ["mia.html", "vecchia.html"]
