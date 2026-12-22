"""Processi avviati da DEV HUB: output, stato e chiusura di tutto l'albero."""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from devhub.i18n import tr
from devhub.launcher import TERMINAL, Launch, LaunchError, child_environment
from devhub.system import WINDOWS, open_path, run_in_terminal

if WINDOWS:
    from devhub.job_windows import spawn
else:
    from devhub.job_posix import spawn

MAX_LINES = 5000
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")


class Run:
    """Un avvio controllato di un profilo."""

    def __init__(self, project_id: int, launch: Launch):
        self.project_id = project_id
        self.started = datetime.now()
        self.exit_code: int | None = None
        self.stopped = False
        self.running = True
        self.lines: deque[str] = deque(maxlen=MAX_LINES)
        self._pending: deque[str] = deque(maxlen=MAX_LINES)
        self._lock = threading.Lock()
        env = child_environment()
        env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8", NO_COLOR="1")
        self.process, self.job = spawn(launch.arguments, launch.cwd, env)
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        tail = b""
        with self.process.stdout as stream:
            while chunk := stream.read1(65536):
                *complete, tail = re.split(rb"\r\n|\n|\r(?!$)", tail + chunk)
                self._append(complete)
        if tail:
            self._append([tail])

    def _append(self, raw: list[bytes]) -> None:
        lines = [ANSI.sub("", _decode(line.rstrip(b"\r"))) for line in raw]
        with self._lock:
            self._pending.extend(lines)

    def drain(self) -> list[str]:
        with self._lock:
            lines = list(self._pending)
            self._pending.clear()
        self.lines.extend(lines)
        return lines

    def poll(self) -> bool:
        """True quando sono finiti il processo e tutti i discendenti."""
        code = self.process.poll()
        remaining = self.job.active()  # sempre: fuori da Windows forza anche la chiusura
        if code is None or remaining:
            return False
        self._reader.join(timeout=0.2)
        self.exit_code = code
        self.running = False
        self.job.close()
        return True

    def stop(self) -> None:
        if self.running:
            self.stopped = True
            self.job.terminate()

    def status(self) -> str:
        if self.running:
            return tr("In esecuzione dalle {0}", f"{self.started:%H:%M}")
        if self.stopped:
            return tr("Fermato")
        return tr("Terminato") if self.exit_code == 0 else tr("Errore, codice {0}", self.exit_code)


def _decode(line: bytes) -> str:
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:
        # Gli strumenti console tradizionali di Windows usano ancora questa codifica.
        return line.decode("oem" if WINDOWS else "utf-8", errors="replace")


class Supervisor(QObject):
    """Tiene l'ultimo avvio di ogni profilo. Un solo timer, nessun blocco della finestra."""

    output = Signal(int, list)  # profilo, righe nuove
    changed = Signal(int)       # profilo avviato o terminato

    def __init__(self, parent=None):
        super().__init__(parent)
        self.runs: dict[int, Run] = {}
        self._timer = QTimer(self, interval=100, timeout=self._tick)

    def start(self, project_id: int, profile_id: int, launch: Launch) -> None:
        if launch.document:
            open_path(launch.document)
            return
        if launch.mode == TERMINAL:
            run_in_terminal(launch)
            return
        current = self.runs.get(profile_id)
        if current and current.running:
            raise LaunchError("Questo profilo è già in esecuzione.")
        self.runs[profile_id] = Run(project_id, launch)
        self._timer.start()
        self.changed.emit(profile_id)

    def stop(self, profile_id: int) -> None:
        if run := self.runs.get(profile_id):
            run.stop()

    def active(self) -> list[Run]:
        return [run for run in self.runs.values() if run.running]

    def clear_finished(self) -> None:
        """Da chiamare quando si eliminano profili: SQLite può riusarne gli id."""
        self.runs = {key: run for key, run in self.runs.items() if run.running}

    def stop_all(self) -> None:
        """Prima di uscire. Windows chiude tutto da solo; altrove si aspetta che finiscano."""
        for run in self.active():
            run.stop()
        end = time.monotonic() + 5
        while not WINDOWS and self.active() and time.monotonic() < end:
            for run in self.active():
                run.poll()
            time.sleep(0.02)

    def _tick(self) -> None:
        for profile_id, run in list(self.runs.items()):
            if not run.running:
                continue
            finished = run.poll()
            if lines := run.drain():
                self.output.emit(profile_id, lines)
            if finished:
                self.changed.emit(profile_id)
        if not self.active():
            self._timer.stop()
