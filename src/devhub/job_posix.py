"""Processo con i suoi discendenti su Linux e macOS: un gruppo di processi.

Diversamente dal Job di Windows, un programma che crea una propria sessione esce dal gruppo, e
se DEV HUB si interrompe di colpo i programmi avviati restano attivi.
"""

from __future__ import annotations

import os
import signal
import subprocess
import time

GRACE = 3.0  # secondi per chiudersi da soli prima della chiusura forzata


class Job:
    def __init__(self, group: int):
        self.group = group
        self.deadline: float | None = None

    def active(self) -> int:
        """Da chiamare spesso: dopo GRACE secondi dallo Stop forza la chiusura."""
        late = self.deadline is not None and time.monotonic() > self.deadline
        return int(self._send(signal.SIGKILL if late else 0))

    def terminate(self) -> None:
        if self.deadline is None and self._send(signal.SIGTERM):
            self.deadline = time.monotonic() + GRACE

    def _send(self, number: int) -> bool:
        try:
            os.killpg(self.group, number)
        except ProcessLookupError:
            return False
        except PermissionError:
            pass  # macOS: restano solo processi già finiti, che il sistema sta per togliere
        return True

    def close(self) -> None:
        pass


def spawn(command: list[str], cwd: str, env: dict[str, str]) -> tuple[subprocess.Popen, Job]:
    process = subprocess.Popen(
        command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, start_new_session=True)
    return process, Job(process.pid)
