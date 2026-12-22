"""Percorsi dai sorgenti e nel programma installato."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import windows_only

from devhub import autostart, links, paths


@pytest.fixture
def installed(monkeypatch, tmp_path):
    """Come se girasse DevHub.exe, installato in una cartella con spazi."""
    folder = tmp_path / "Programs" / "DEV HUB"
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(sys, "executable", str(folder / "DevHub.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(folder / "_internal"), raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("DEVHUB_DATA", raising=False)
    return folder


@windows_only
def test_source_copy_uses_its_own_folder(monkeypatch):
    monkeypatch.delenv("DEVHUB_DATA", raising=False)
    assert paths.data_dir() == Path(__file__).resolve().parents[1] / "data"
    assert links.target()[1] == "-m devhub" and "pythonw.exe" in autostart.command()
    env = {"PATH": "x", "QT_SCALE_FACTOR": "2"}
    assert paths.clean_environment(env) == env


@windows_only
def test_installed_copy_keeps_data_out_of_the_program(installed, tmp_path):
    data = paths.data_dir()
    assert data == tmp_path / "Local" / "DEV HUB Data"
    assert installed not in data.parents  # disinstallare non tocca i dati
    assert links.target() == (str(installed / "DevHub.exe"), "", str(installed))
    assert autostart.command() == f'"{installed / "DevHub.exe"}" --background'


@windows_only
def test_started_programs_do_not_inherit_our_libraries(installed):
    inside = str(installed / "_internal")
    env = paths.clean_environment({
        "PATH": os.pathsep.join([inside, str(installed / "_internal" / "PySide6"), r"C:\Windows"]),
        "_PYI_ARCHIVE_FILE": "x", "QT_PLUGIN_PATH": inside, "QT_SCALE_FACTOR": "2", "HOME": "h"})
    assert env == {"PATH": r"C:\Windows", "QT_SCALE_FACTOR": "2", "HOME": "h"}


def test_data_folder_can_be_chosen(monkeypatch, tmp_path):
    monkeypatch.setenv("DEVHUB_DATA", str(tmp_path))
    assert paths.data_dir() == tmp_path


def test_self_check(tmp_path):
    report = tmp_path / "esito.txt"
    done = subprocess.run([sys.executable, "-m", "devhub", "--self-check", str(report)], timeout=60)
    assert done.returncode == 0 and report.read_text(encoding="utf-8").endswith("ok\n")
