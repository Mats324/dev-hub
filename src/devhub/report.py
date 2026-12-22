"""Finestra della diagnostica: mostra tutto ciò che verrebbe copiato."""

from __future__ import annotations

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from devhub import diagnostics, theme
from devhub.i18n import tr
from devhub.widgets import button, plain_label

ISSUES = "https://github.com/Mats324/dev-hub/issues/new"  # nessun dato nell'indirizzo


class ErrorBridge(QObject):
    """Un errore può nascere in qualsiasi thread: l'avviso compare in quello dell'interfaccia."""
    failed = Signal()


class ReportDialog(QDialog):
    def __init__(self, extra: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Diagnostica"))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(10)
        box.addWidget(plain_label("status", tr(
            "Nulla viene inviato. Percorsi, indirizzi e testi tra virgolette sono già tolti, ma "
            "rileggi prima di pubblicare.")))
        self.text = QPlainTextEdit(objectName="log", readOnly=True)
        self.text.setAccessibleName(tr("Diagnostica"))
        self.text.setPlainText(diagnostics.report(extra))
        box.addWidget(self.text, 1)
        self.state = plain_label("status")
        box.addWidget(self.state)
        row = QHBoxLayout()
        row.addWidget(button(tr("Apri una segnalazione"),
                             lambda: QDesktopServices.openUrl(QUrl(ISSUES)), "link"))
        row.addStretch(1)
        row.addWidget(button(tr("Chiudi"), self.reject))
        self.copy = button(tr("Copia"), self.copy_text, name="primary")
        self.copy.setDefault(True)
        row.addWidget(self.copy)
        box.addLayout(row)
        area = self.screen().availableGeometry()
        self.resize(min(theme.px(680), area.width() - 60), min(theme.px(480), area.height() - 80))

    def copy_text(self) -> None:
        QGuiApplication.clipboard().setText(self.text.toPlainText())
        self.state.setText(tr("Copiato negli appunti."))
