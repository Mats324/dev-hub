"""Avvio: comandi, approvazione e processi veri."""

import json
import os
import subprocess
import sys
import time
from dataclasses import replace

import pytest

from conftest import windows_only

from devhub.catalog import Catalog, Profile
from devhub.launcher import TERMINAL, LaunchError, prepare, split_command
from devhub.processes import Run
from devhub.scanner import Project, ScanResult

PYTHON = f'"{sys.executable}"'


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "prova & {AB-12] è (1)"  # caratteri delicati per cmd.exe
    path.mkdir()
    return path


def finish(run, seconds=15):
    end = time.monotonic() + seconds
    while not run.poll():
        assert time.monotonic() < end, "processo non terminato"
        time.sleep(0.02)
    run.drain()
    return list(run.lines)


def alive(pid):
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True
    output = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
    ).stdout
    return str(pid) in output.split()


def test_split_command():
    if sys.platform != "win32":
        assert split_command('./uno "due tre" quat\\ tro') == ["./uno", "due tre", "quat tro"]
        with pytest.raises(LaunchError):
            split_command('uno "due')
    else:
        assert split_command(r'& ".\con spazi.bat" uno "due tre"') == [
            r".\con spazi.bat", "uno", "due tre"]
    for bad in ("", "   ", "a\nb"):
        with pytest.raises(LaunchError):
            split_command(bad)


@windows_only
def test_batch_in_difficult_folder(folder):
    (folder / "via & vai.bat").write_text('@echo off\necho [%1]\necho "%CD%"\nexit /b 3\n')
    run = Run(1, prepare(str(folder), r'".\via & vai.bat" "a & echo no"'))
    lines = finish(run)
    assert lines[0] == '["a & echo no"]'
    assert lines[1] == f'"{folder}"'.encode("oem", "replace").decode("oem")
    assert run.exit_code == 3 and run.status() == "Errore, codice 3"


@windows_only
def test_batch_rejects_expansion(folder):
    (folder / "a.bat").write_text("")
    with pytest.raises(LaunchError):
        prepare(str(folder), "a.bat %PATH%")


def test_python_output_and_environment(folder):
    (folder / "main.py").write_text(
        "import os, sys\nprint('perché ✓')\nprint('\\x1b[31mrosso\\x1b[0m', file=sys.stderr)\n"
        "print(os.environ.get('VIRTUAL_ENV'))\nprint(sys.stdin.read() == '')\n",
        encoding="utf-8")
    run = Run(1, prepare(str(folder), f"{PYTHON} main.py"))
    assert finish(run) == ["perché ✓", "rosso", "None", "True"]
    assert run.status() == "Terminato"


@windows_only
def test_powershell_script(folder):
    (folder / "a.ps1").write_text("param($x) Write-Output \"ok $x\"")
    assert finish(Run(1, prepare(str(folder), r".\a.ps1 uno")))[0] == "ok uno"


def test_stop_kills_descendants(folder):
    (folder / "main.py").write_text(
        "import subprocess, sys, time\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "print(p.pid)\ntime.sleep(60)\n")
    run = Run(1, prepare(str(folder), f"{PYTHON} main.py"))
    end = time.monotonic() + 10
    while not run.drain() and time.monotonic() < end:
        time.sleep(0.05)
    child = int(run.lines[0])
    assert alive(child)
    run.stop()
    finish(run)
    assert run.status() == "Fermato"
    assert not alive(child)


def test_running_until_last_child_ends(folder):
    (folder / "main.py").write_text(
        "import subprocess, sys\n"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1.5)'])\n")
    run = Run(1, prepare(str(folder), f"{PYTHON} main.py"))
    run.process.wait(10)
    assert not run.poll()
    finish(run)


def test_heavy_output_is_bounded(folder):
    (folder / "main.py").write_text("for i in range(200000): print(i)\n")
    lines = finish(Run(1, prepare(str(folder), f"{PYTHON} main.py")), 30)
    assert len(lines) <= 5000 and lines[-1] == "199999"


@windows_only
def test_fingerprint_follows_script_content(folder):
    (folder / "npm.exe").write_bytes(b"")
    package = folder / "package.json"

    def write(**scripts):
        package.write_text(json.dumps({"scripts": scripts}))
        return prepare(str(folder), r".\npm run dev")

    first = write(dev="vite", build="tsc")
    assert first.definition == "dev: vite"
    assert write(dev="vite", build="tsc").fingerprint == first.fingerprint
    assert write(dev="altro", build="tsc").fingerprint != first.fingerprint
    (folder / "a.bat").write_text("echo 1")
    before = prepare(str(folder), "a.bat")
    (folder / "a.bat").write_text("echo 2")
    assert prepare(str(folder), "a.bat").fingerprint != before.fingerprint
    assert prepare(str(folder), "a.bat", mode=TERMINAL).fingerprint != before.fingerprint


def test_clear_errors(folder):
    (folder / "main.py").write_text("")
    for command, cwd in (("assente-xyz", ""), ("main.py", ""), (PYTHON, "assente")):
        with pytest.raises(LaunchError):
            prepare(str(folder), command, cwd)


def test_html_is_a_document(folder):
    (folder / "index.html").write_text("")
    launch = prepare(str(folder), "index.html")
    assert launch.document.endswith("index.html") and not launch.command_line


def test_profiles_survive_rescan(tmp_path):
    catalog = Catalog(":memory:")
    path = os.path.join(tmp_path, "a")
    os.mkdir(path)
    found = ScanResult([Project(path, "A", 60, True, command="npm run dev")])
    catalog.store(str(tmp_path), found)
    [entry] = catalog.search()
    [suggested] = catalog.profiles(entry)
    assert suggested.id == 0 and suggested.command == "npm run dev" and not suggested.approved
    saved = catalog.save_profile(replace(suggested, approved="x"))
    catalog.save_profile(Profile(0, entry.id, "Test", "npm test", mode=TERMINAL))
    catalog.store(str(tmp_path), ScanResult([]))  # non più rilevato, ma ha profili
    [entry] = catalog.search()
    assert [p.name for p in catalog.profiles(entry)] == ["Avvio", "Test"]
    assert catalog.profiles(entry)[0] == saved
    catalog.forget(entry.id)
    assert catalog.db.execute("SELECT count(*) FROM profile").fetchone()[0] == 0
    catalog.close()


@windows_only
def test_terminal_window_with_an_ampersand_in_the_path(tmp_path):
    """Senza virgolette cmd.exe eseguirebbe "D" come secondo comando."""
    folder = tmp_path / "R&D"
    folder.mkdir()
    import shutil
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe"), folder / "chi.exe")
    launch = prepare(str(folder), r".\chi.exe", mode=TERMINAL)
    done = subprocess.run(launch.command_line.replace(" /k ", " /c ", 1), cwd=folder,
                          capture_output=True, text=True, timeout=20)
    assert done.returncode == 0 and "\\" in done.stdout and not done.stderr
    with pytest.raises(LaunchError):
        prepare(str(folder), r'.\chi.exe "a\"&b"', mode=TERMINAL)
