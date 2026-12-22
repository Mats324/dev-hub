"""Processi avviati da DEV HUB: output, stato e chiusura di tutto l'albero."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import threading
from collections import deque
from ctypes import wintypes
from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from devhub.i18n import tr
from devhub.launcher import TERMINAL, Launch, LaunchError, child_environment

MAX_LINES = 5000
CREATE_SUSPENDED = 0x4
KILL_ON_JOB_CLOSE = 0x2000
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])")


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
        ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("Basic", _BasicLimits),
        ("IoInfo", ctypes.c_ulonglong * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("TotalUserTime", wintypes.LARGE_INTEGER),
        ("TotalKernelTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalUserTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalKernelTime", wintypes.LARGE_INTEGER),
        ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_kernel.CreateJobObjectW.restype = wintypes.HANDLE
_kernel.SetInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_kernel.QueryInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
_kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel.CloseHandle.argtypes = [wintypes.HANDLE]
_resume = ctypes.WinDLL("ntdll").NtResumeProcess
_resume.argtypes = [wintypes.HANDLE]
_resume.restype = ctypes.c_long


class Job:
    """Windows Job Object: contiene il processo e tutti i suoi discendenti."""

    def __init__(self):
        self.handle = _kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.Basic.LimitFlags = KILL_ON_JOB_CLOSE  # nessun orfano se DEV HUB si interrompe
        if not _kernel.SetInformationJobObject(
            self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)
        ):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def assign(self, process: subprocess.Popen) -> None:
        if not _kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def active(self) -> int:
        info = _Accounting()
        if not _kernel.QueryInformationJobObject(
            self.handle, 1, ctypes.byref(info), ctypes.sizeof(info), None
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return info.ActiveProcesses

    def terminate(self) -> None:
        _kernel.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            _kernel.CloseHandle(self.handle)
            self.handle = None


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
        self.job = Job()
        try:
            # Sospeso finché non è nel Job: così nessun figlio può sfuggire allo Stop.
            self.process = subprocess.Popen(
                launch.command_line, cwd=launch.cwd, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW | CREATE_SUSPENDED,
            )
        except OSError:
            self.job.close()
            raise
        try:
            self.job.assign(self.process)
            if _resume(int(self.process._handle)) < 0:
                raise OSError(tr("Windows non ha avviato il processo"))
        except OSError:
            self.process.kill()
            self.process.wait()
            self.process.stdout.close()
            self.job.close()
            raise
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
        if code is None or self.job.active():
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
        return line.decode("oem", errors="replace")  # strumenti console tradizionali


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
            os.startfile(launch.document)
            return
        if launch.mode == TERMINAL:
            subprocess.Popen(
                launch.command_line, cwd=launch.cwd, env=child_environment(),
                creationflags=subprocess.CREATE_NEW_CONSOLE,
            )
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
        for run in self.active():
            run.stop()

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
