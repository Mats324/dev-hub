"""Script singoli per Windows, Linux e macOS: trovarli, descriverli, avviarli."""

import sys
import time

import pytest

from devhub import launcher
from devhub.catalog import Catalog
from devhub.launcher import LaunchError, prepare
from devhub.processes import Run
from devhub.scanner import MAX_SCRIPTS, scan, script_description

WINDOWS = sys.platform == "win32"


def put(root, files):
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())
    return root


def found(root):
    return {p.name: p for p in scan(root).projects}


def finish(run):
    end = time.monotonic() + 20
    while not run.poll():
        assert time.monotonic() < end
        time.sleep(0.02)
    run.drain()
    return list(run.lines)


def test_scripts_of_every_system_are_found_everywhere(tmp_path):
    items = found(put(tmp_path, {
        "attrezzi/copia.bat": "echo", "attrezzi/copia.sh": "echo", "attrezzi/pulisci.PS1": "ls",
        "attrezzi/apri.command": "ls", "attrezzi/x.zsh": "ls", "attrezzi/note.txt": "x",
        "attrezzi/vuoto.sh": "", "attrezzi/gradlew.bat": "x"}))
    assert set(items) == {"copia.bat", "copia.sh", "pulisci.PS1", "apri.command", "x.zsh"}
    assert all(p.confirmed for p in items.values())
    assert items["copia.bat"].languages == ["Batch"] and items["copia.sh"].languages == ["Shell"]
    assert items["pulisci.PS1"].languages == ["PowerShell"] and items["pulisci.PS1"].command
    assert bool(items["copia.bat"].command) == WINDOWS and items["copia.sh"].command
    assert bool(items["apri.command"].command) != WINDOWS


def test_scripts_of_projects_and_environments_are_not_entries(tmp_path):
    assert set(found(put(tmp_path, {
        "sito/package.json": "{}", "sito/scripts/build.sh": "x", "sito/avvia.bat": "x",
        "debole/main.py": "x", "debole/strumenti/a.sh": "x",
        "ambiente/pyvenv.cfg": "x", "ambiente/Scripts/a.bat": "x"}))) == {"sito", "debole"}


def test_scripts_beside_a_downloaded_program_need_a_review(tmp_path):
    items = found(put(tmp_path, {"programma/lib.dll": "x", "programma/installa.bat": "x"}))
    assert list(items) == ["installa.bat"] and not items["installa.bat"].confirmed


def test_many_scripts_are_one_entry(tmp_path):
    items = found(put(tmp_path, {
        f"mucchio/{n}.{'sh' if n % 2 else 'bat'}": "x" for n in range(MAX_SCRIPTS + 1)}))
    assert list(items) == ["mucchio"] and items["mucchio"].languages == ["Batch", "Shell"]


@pytest.mark.parametrize("name, text, expected", [
    ("a.bat", "@echo off\r\nrem Copia le foto sul NAS\r\nREM ogni sera\r\n\r\nrem altro\r\n",
     "Copia le foto sul NAS ogni sera"),
    ("a.cmd", "@ECHO OFF\r\nsetlocal\r\n:: ==========\r\n:: Pulizia cache\r\n:: ==========\r\ndir",
     "Pulizia cache"),
    ("a.bat", "remove.exe x\r\nrem dopo\r\n", ""),
    ("a.bat", "rem perch\xe9 no\r\n".encode("cp1252"), "perché no"),
    ("a.sh", "#!/bin/bash\n# shellcheck disable=SC1\n#\n# Salva il database\nset -e\n# altro\n",
     "Salva il database"),
    ("a.sh", "#!/bin/sh\nls\n# dopo il codice\n", ""),
    ("a.ps1", "<#\n.SYNOPSIS\n    Elenca i dischi\n    di rete\n\n.DESCRIPTION\n  Lunga\n#>\nls",
     "Elenca i dischi di rete"),
    ("a.ps1", "# Riavvia la stampante\nparam($x)\n", "Riavvia la stampante"),
])
def test_description_from_the_first_comment(tmp_path, name, text, expected):
    put(tmp_path, {name: text})
    assert script_description(tmp_path / name) == expected


def test_scripts_are_searched_by_tag(tmp_path):
    root = put(tmp_path / "r", {"a/uno.sh": "x", "a/due.bat": "x", "sito/package.json": "{}"})
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(root), scan(root))
    assert {e.name for e in catalog.search("#script")} == {"uno.sh", "due.bat"}
    assert [e.name for e in catalog.search("#shell")] == ["uno.sh"]
    entry = catalog.search("#shell")[0]
    catalog.set_favorite(entry.id, True)
    (root / "a" / "uno.sh").rename(root / "a" / "rinominato.sh")
    catalog.store(str(root), scan(root))
    assert [(e.id, e.name) for e in catalog.search("#shell")] == [(entry.id, "rinominato.sh")]
    catalog.close()


def test_shell_script_runs_and_its_content_is_approved(tmp_path):
    put(tmp_path, {"con spazi/a b.sh": "#!/bin/bash\n[[ x == x ]] && echo \"ok $1 $(basename \"$PWD\")\"\n"})
    folder = tmp_path / "con spazi"
    command = '".\\a b.sh" "uno due"' if WINDOWS else "'./a b.sh' 'uno due'"
    if WINDOWS:
        try:
            launcher.git_bash()
        except LaunchError:
            pytest.skip("Git for Windows assente")
    first = prepare(str(folder), command)
    assert "basename" in first.definition
    assert finish(Run(1, first)) == ["ok uno due con spazi"]  # senza permesso vale la prima riga
    put(folder, {"a b.sh": "#!/bin/bash\necho altro\n"})
    assert prepare(str(folder), command).fingerprint != first.fingerprint


def test_scripts_that_cannot_run_here_say_why(tmp_path, monkeypatch):
    put(tmp_path, {"a.bat": "x", "a.ps1": "x", "a.sh": "x"})
    if WINDOWS:
        monkeypatch.setattr(launcher.shutil, "which", lambda *a, **k: None)
        for name in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
            monkeypatch.setenv(name, str(tmp_path))
        with pytest.raises(LaunchError, match="Git for Windows"):
            prepare(str(tmp_path), r".\a.sh")
        return
    with pytest.raises(LaunchError, match="Windows"):
        prepare(str(tmp_path), "./a.bat")
    monkeypatch.setattr(launcher.shutil, "which", lambda *a, **k: None)
    with pytest.raises(LaunchError, match="PowerShell"):
        prepare(str(tmp_path), "./a.ps1")


def test_readme_beside_scripts_does_not_hide_them(tmp_path):
    items = found(put(tmp_path, {
        "attrezzi/README.md": "x", "attrezzi/a.sh": "x", "attrezzi/b.bat": "x",
        "attrezzi/rete/c.ps1": "x", "repo/.git/HEAD": "x", "repo/d.sh": "x"}))
    assert set(items) == {"a.sh", "b.bat", "c.ps1", "repo"}


def test_powershell_saved_in_utf16(tmp_path):
    text = "# Riavvia la stampante\r\nls\r\n"
    put(tmp_path, {"a.ps1": b"\xff\xfe" + text.encode("utf-16-le")})
    assert script_description(tmp_path / "a.ps1") == "Riavvia la stampante"
    assert launcher._text((tmp_path / "a.ps1").read_bytes()) == text


def test_long_script_says_it_is_cut():
    shown = launcher._text(b"x" * (launcher.SHOWN + 5))
    assert "5 caratteri" in shown and len(shown) < launcher.SHOWN + 100


def test_script_given_to_a_shell_is_part_of_the_approval(tmp_path):
    shell = "powershell -NoProfile -File" if WINDOWS else "sh -x"
    name = "a.ps1" if WINDOWS else "a.sh"
    put(tmp_path, {name: "echo 1"})
    first = prepare(str(tmp_path), f"{shell} {name}")
    assert first.definition == "echo 1"
    put(tmp_path, {name: "echo 2"})
    assert prepare(str(tmp_path), f"{shell} {name}").fingerprint != first.fingerprint


def test_program_with_its_start_script_stays_one_entry(tmp_path):
    items = found(put(tmp_path, {"Sintesi vocale/motore.exe": "x", "Sintesi vocale/1. avvia.bat": "x"}))
    assert list(items) == ["Sintesi vocale"] and not items["Sintesi vocale"].confirmed


# Nella finestra

@pytest.fixture
def window(tmp_path):
    from conftest import dispose
    from PySide6.QtWidgets import QApplication

    from devhub import ui
    from devhub.node import Node
    QApplication.instance() or ui.create_app()
    own, other = ("sh", "bat") if not WINDOWS else ("bat", "sh")
    root = put(tmp_path / "r", {
        "attrezzi/uno.sh": "ls", "attrezzi/due.bat": "dir", "sito/package.json":
        '{"scripts": {"dev": "vite"}}', f"sito/avvia.{own}": "echo", f"sito/scripts/prova.{own}": "echo",
        "sito/gradlew.bat": "x", f"sito/src/interno.{own}": "echo"})
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(root), scan(root))
    window = ui.Window(catalog, Node())
    window.show()
    window.own = own
    yield window
    dispose(window)
    catalog.close()


def shown(window):
    from devhub.widgets import DATA
    items = window.overview.items
    return [items.item(r).data(DATA).title for r in items.selectable()]


def test_filter_for_scripts(window):
    page = window.overview
    assert not page.kind_buttons["script"].isHidden()
    page.kind_buttons["script"].click()
    assert sorted(shown(window)) == ["due.bat", "uno.sh"]
    window.search.setText("uno")
    assert shown(window) == ["uno.sh"]
    window.search.clear()
    page.kind_buttons["project"].click()
    assert shown(window) == ["sito"]
    window.run_action["scripts"]()
    assert page.kind == "script"
    with window.catalog.db:
        window.catalog.db.execute("DELETE FROM project WHERE path LIKE '%attrezzi%'")
    window.refresh()
    assert page.kind_buttons["script"].isHidden() and page.kind == ""


def test_scripts_of_a_project_are_ways_to_start_it(window, monkeypatch):
    window.go("all")
    entry = next(e for e in window.catalog.entries() if e.name == "sito")
    window._select(entry.id)
    names = [p.name for p in window.profiles]
    inside = f"scripts{chr(92) if WINDOWS else '/'}prova.{window.own}"
    assert names == ["Avvio", f"avvia.{window.own}", inside]
    assert window.profile().command == "npm run dev"  # il comando principale resta il primo
    window.profile_box.setCurrentIndex(1)
    assert window.profile().name == f"avvia.{window.own}" and not window.catalog.db.execute(
        "SELECT 1 FROM profile").fetchone()  # scegliere non salva nulla
    asked, started = [], []
    monkeypatch.setattr(window, "ask_approval", lambda *a: asked.append(a) or True)
    monkeypatch.setattr(window.supervisor, "start", lambda *a: started.append(a[2].cwd))
    window.launch()
    assert len(asked) == len(started) == 1
    saved = window.catalog.profiles(entry)
    assert [(p.name, bool(p.approved)) for p in saved] == [
        ("Avvio", False), (f"avvia.{window.own}", True)]  # quello suggerito non sparisce
    assert [p.name for p in window.profiles] == names and window.profile().name == names[1]


def test_new_version_reads_the_folders_again_once(window):
    from conftest import wait_for
    assert window.outdated_scan()
    window.start_scan([])
    window.rescan()
    assert wait_for(lambda: window.scan_thread is None) and not window.outdated_scan()
    window.catalog.set_setting("scanned", "0.0.1")
    assert window.outdated_scan()
