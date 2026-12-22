"""Aiuti comuni ai test con finestre."""

import sys
import time

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication


def fit(window, width: int, height: int) -> None:
    """Ridimensiona, oppure salta il test se lo schermo non permette una finestra abbastanza grande.

    I runner di CI hanno spesso uno schermo da 1024x768: lì una finestra più grande verrebbe
    stretta da Windows e i controlli sulle misure non avrebbero senso.
    """
    window.resize(width, height)
    QApplication.processEvents()
    # Un po' meno del richiesto va bene: i test misurano le proporzioni sulla misura vera.
    # Sotto i 1200 pixel i minimi dei pannelli prevalgono e le proporzioni non valgono più.
    if window.width() < min(width, 1200) or window.height() < min(height, 700):
        area = QApplication.instance().primaryScreen().availableGeometry()
        pytest.skip(f"finestra {window.width()}x{window.height()} invece di {width}x{height}, "
                    f"schermo {area.width()}x{area.height()}")


def dispose(window) -> None:
    """Chiude e distrugge subito: finestre solo chiuse, liberate più tardi dal garbage
    collector, possono far cadere Qt mentre si costruisce la finestra del test seguente."""
    window.close()
    window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


windows_only = pytest.mark.skipif(sys.platform != "win32", reason="riguarda solo Windows")
posix_only = pytest.mark.skipif(sys.platform == "win32", reason="riguarda solo Linux e macOS")


def wait_for(condition, seconds: float = 10) -> bool:
    """Aspetta il fatto, non un tempo fisso: su una macchina lenta un'attesa fissa non basta."""
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        QTest.qWait(10)
    return True
