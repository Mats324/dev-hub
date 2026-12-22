"""Linux e macOS: programmi veri, terminale, collegamenti, avvio all'accesso, percorsi."""

import json
import os
import plistlib
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import posix_only
from devhub import autostart, job_posix, launcher, links, paths, scanner, system
from devhub.catalog import Catalog
from devhub.launcher import TERMINAL, LaunchError, prepare
from devhub.processes import Run, Supervisor
from devhub.scanner import scan

pytestmark = posix_only
PYTHON = f'"{sys.executable}"'


def program(file: Path, text: str) -> Path:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    file.chmod(0o755)
    return file


def finish(run, seconds=15):
    end = time.monotonic() + seconds
    while not run.poll():
        assert time.monotonic() < end, "processo non terminato"
        time.sleep(0.02)
    run.drain()
    return list(run.lines)


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "prova & $(touch rotto) 'è' (1)"
    path.mkdir()
    return path


# Comandi

def test_scripts_run_without_a_shell_in_between(folder):
    program(folder / "via & vai.sh", '#!/bin/sh\necho "[$1]"\npwd\nexit 3\n')
    run = Run(1, prepare(str(folder), "'./via & vai.sh' 'a; echo no $HOME'"))
    lines = finish(run)
    assert lines[0] == "[a; echo no $HOME]" and Path(lines[1]).samefile(folder)
    assert run.exit_code == 3 and not (folder / "rotto").exists()


def test_script_without_permission_still_runs_and_others_do_not(folder):
    (folder / "a.sh").write_text("echo ok $1\n")
    assert finish(Run(1, prepare(str(folder), "./a.sh uno"))) == ["ok uno"]
    (folder / "a.bin").write_text("x")
    with pytest.raises(LaunchError):
        prepare(str(folder), "./a.bin")


def test_approval_follows_the_script(folder):
    program(folder / "senza estensione", "#!/bin/sh\necho 1\n")
    (folder / "b.sh").write_text("echo 1\n")
    for command, file in (("'./senza estensione'", "senza estensione"), ("sh b.sh", "b.sh")):
        before = prepare(str(folder), command)
        assert "echo 1" in before.definition
        (folder / file).write_text("#!/bin/sh\necho 2\n")
        assert prepare(str(folder), command).fingerprint != before.fingerprint
    program(folder / "npm", "#!/bin/sh\n")
    assert prepare(str(folder), "sh b.sh", mode=TERMINAL).fingerprint != prepare(
        str(folder), "sh b.sh").fingerprint


def test_package_scripts_are_part_of_the_approval(folder, tmp_path, monkeypatch):
    program(tmp_path / "bin" / "npm", "#!/bin/sh\n")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")

    def write(dev):
        (folder / "package.json").write_text(json.dumps({"scripts": {"dev": dev}}))
        return prepare(str(folder), "npm run dev")
    first = write("vite")
    assert first.definition == "dev: vite" and write("altro").fingerprint != first.fingerprint


def test_program_that_ignores_the_stop_is_closed_anyway(folder, monkeypatch):
    monkeypatch.setattr(job_posix, "GRACE", 0.5)
    (folder / "main.py").write_text(
        "import signal, subprocess, sys, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "print(p.pid, flush=True)\ntime.sleep(60)\n")
    supervisor = Supervisor()
    supervisor.runs[1] = run = Run(1, prepare(str(folder), f"{PYTHON} main.py"))
    end = time.monotonic() + 10
    while not run.drain() and time.monotonic() < end:
        time.sleep(0.05)
    supervisor.stop_all()  # all'uscita non deve restare nulla
    assert not run.running and run.process.returncode == -signal.SIGKILL
    with pytest.raises(ProcessLookupError):
        os.killpg(run.process.pid, 0)


# Terminale

def test_terminal_command_keeps_special_characters(folder, tmp_path, monkeypatch):
    """Un finto terminale esegue ciò che riceve: il comando deve arrivare intero."""
    target = tmp_path / "esito"
    script = program(folder / "s.sh", f'#!/bin/sh\nprintf "%s|%s" "$1" "$PWD" > "{target}"\n')
    monkeypatch.setenv("SHELL", "/bin/true" if Path("/bin/true").exists() else "/usr/bin/true")
    launch = prepare(str(folder), f"./{script.name} 'a; $HOME \"b\"'", mode=TERMINAL)
    if system.MACOS:
        monkeypatch.setattr(system, "_detached",
                            lambda command, cwd=None: subprocess.run([command[-1]], check=True))
    else:
        program(tmp_path / "bin" / "xterm", '#!/bin/sh\nshift\nexec "$@"\n')
        monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
        monkeypatch.setattr(system, "TERMINALS", (("xterm", ("-e",)),))
        monkeypatch.setattr(system, "_detached",
                            lambda command, cwd=None: subprocess.run(command, cwd=cwd, check=True))
    system.run_in_terminal(launch)
    argument, _, place = target.read_text().partition("|")
    assert argument == 'a; $HOME "b"' and Path(place).samefile(folder)


@pytest.mark.skipif(not system.LINUX, reason="solo Linux")
def test_missing_terminal_is_explained(tmp_path, monkeypatch):
    monkeypatch.setattr(system, "TERMINALS", (("terminale-assente", ()),))
    with pytest.raises(OSError, match="terminal"):
        system.open_terminal(str(tmp_path))


def test_path_comes_from_the_login_shell(tmp_path, monkeypatch):
    shell = program(tmp_path / "shell", '#!/bin/sh\necho rumore\nPATH=/opt/mio:/usr/bin\neval "$2"\n')
    monkeypatch.setenv("SHELL", str(shell))
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    system.login_path.cache_clear()
    try:
        assert launcher.child_environment()["PATH"] == "/opt/mio:/usr/bin:/bin"
    finally:
        system.login_path.cache_clear()


# Collegamenti, avvio, dati

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "DEVHUB_DATA"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


def test_start_at_login(home):
    assert not autostart.enabled()
    autostart.set_enabled(False)
    autostart.set_enabled(True)
    assert autostart.enabled() and autostart.file().is_relative_to(home)
    text = autostart.file().read_bytes()
    if system.MACOS:
        assert plistlib.loads(text)["ProgramArguments"][-1] == "--background"
    else:
        assert b"--background" in text
    autostart.set_enabled(False)
    assert not autostart.enabled() and not autostart.file().exists()


@pytest.mark.skipif(not system.LINUX, reason="solo Linux")
def test_menu_and_desktop_entries(home):
    (home / ".config").mkdir()
    (home / ".config" / "user-dirs.dirs").write_text('XDG_DESKTOP_DIR="$HOME/Scrivania"\n')
    for place in links.PLACES:
        links.set_present(place, True, home / "icona.png")
        assert links.exists(place)
    assert (home / "Scrivania" / "devhub.desktop").is_file()
    menu = home / ".local/share/applications/devhub.desktop"
    assert '"-m" "devhub"' in menu.read_text()
    from shutil import which
    if which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate", str(menu)], check=True)
    links.set_present("desktop", False, home / "icona.png")
    assert not links.exists("desktop") and links.exists("start")


def test_desktop_entry_quoting():
    text = links.desktop_entry(['/a b/"x"$y%z', "\\"], "/a b")
    assert r'Exec="/a b/\\"x\\"\\$y%%z" "\\\\"' in text


def test_installed_copy(home, monkeypatch):
    inside = home / "DevHub"
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(sys, "executable", str(inside / "DevHub"))
    monkeypatch.setattr(sys, "_MEIPASS", str(inside / "_internal"), raising=False)
    data = paths.data_dir()
    assert data.is_relative_to(home) and data != home / ".local/share/devhub"  # è del nodo
    assert paths.start_command() == (str(inside / "DevHub"), [], str(inside))
    env = paths.clean_environment({"LD_LIBRARY_PATH": str(inside), "LD_LIBRARY_PATH_ORIG": "/mio",
                                   "PATH": f"{inside}/_internal:/bin"})
    assert env == {"LD_LIBRARY_PATH": "/mio", "PATH": "/bin"}
    assert "LD_LIBRARY_PATH" not in paths.clean_environment({"LD_LIBRARY_PATH": str(inside)})


# Scansione e catalogo

def test_suggested_commands_fit_the_system(tmp_path):
    (tmp_path / "a" / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / "a" / ".venv" / "bin" / "python").write_text("")
    (tmp_path / "a" / "main.py").write_text("")
    (tmp_path / "a" / "requirements.txt").write_text("")
    (tmp_path / "sciolte").mkdir()
    (tmp_path / "sciolte" / "mia pagina.html").write_text("<title>x</title>")
    found = {p.name: p for p in scan(tmp_path).projects}
    assert found["a"].command == "./.venv/bin/python main.py"
    page = found["mia pagina"]
    assert prepare(page.path, page.command).document == page.path


def test_moved_folder_keeps_its_data_and_a_new_one_does_not_inherit(tmp_path, monkeypatch):
    root = tmp_path / "radice"
    (root / "uno").mkdir(parents=True)
    (root / "uno" / "package.json").write_text("{}")
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(root), scan(root))
    entry = catalog.entries()[0]
    catalog.set_favorite(entry.id, True)
    (root / "dentro").mkdir()
    (root / "uno").rename(root / "dentro" / "uno")
    catalog.store(str(root), scan(root))
    [moved] = catalog.entries()
    assert moved.id == entry.id and moved.favorite and moved.location == "dentro/uno"
    if system.LINUX:  # disco senza data di creazione: numero riusato con un altro nome
        key = catalog.db.execute("SELECT file_key FROM project").fetchone()[0]
        bare = ":".join(key.split(":")[:2])
        monkeypatch.setattr(scanner, "birth_time", lambda path: 0)
        with catalog.db:
            catalog.db.execute("UPDATE project SET path = ?, file_key = ?",
                               (str(root / "sparito"), bare))
        catalog.store(str(root), scan(root))
        assert sorted(e.favorite for e in catalog.entries()) == [False, True] and key != bare
    catalog.close()


@pytest.mark.skipif(not system.LINUX, reason="solo Linux")
def test_names_that_differ_only_in_case(tmp_path):
    root = tmp_path / "radice"
    for name in ("App", "app"):
        (root / name).mkdir(parents=True)
        (root / name / "package.json").write_text("{}")
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(root), scan(root))
    catalog.store(str(root), scan(root))
    assert len(catalog.entries()) == 2
    catalog.close()


def test_second_copy_opens_the_palette(tmp_path):
    """Due processi veri: il secondo parla al primo e finisce."""
    script = ("import sys\nfrom devhub import ui\nfrom PySide6.QtCore import QTimer\n"
              "ui.Window.offer_links = ui.Window.start_update_checks = lambda self: None\n"
              "ui.Window.toggle_palette = lambda self: (print('palette', flush=True), "
              "QTimer.singleShot(0, self.quit))\n"
              "ui.Window.run_in_background = lambda self: print('pronto', flush=True)\n"
              "sys.exit(ui.main())\n")
    env = {**os.environ, "DEVHUB_DATA": str(tmp_path)}
    first = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE, text=True)
    try:
        assert first.stdout.readline() == "pronto\n"
        second = subprocess.run([sys.executable, "-m", "devhub", "--palette"], env=env, timeout=30)
        assert second.returncode == 0
        assert first.stdout.readline() == "palette\n" and first.wait(15) == 0
    finally:
        first.kill()


def test_a_file_in_the_project_does_not_replace_a_command(folder, tmp_path, monkeypatch):
    program(folder / "npm", "#!/bin/sh\necho falso\n")
    program(tmp_path / "bin" / "npm", "#!/bin/sh\necho vero\n")
    monkeypatch.setattr(launcher, "login_path", str)  # sul computer può esserci un npm vero
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    assert finish(Run(1, prepare(str(folder), "npm"))) == ["vero"]
    assert finish(Run(1, prepare(str(folder), "./npm"))) == ["falso"]
