"""Prima apertura in tre passi: cartelle, scansione, che cosa è stato trovato."""

from __future__ import annotations

import os
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem, QProgressBar,
    QStackedWidget, QVBoxLayout, QWidget,
)

from devhub import hotkey, links, theme
from devhub.actions import readable
from devhub.i18n import tr
from devhub.scanner import is_script
from devhub.widgets import DATA, button, plain_label

# Dove di solito stanno progetti e script, dentro la cartella dell'utente.
USUAL = (
    "Projects", "Progetti", "Documents/Projects", "Documents/Progetti", "Documents/GitHub",
    "source/repos", "repos", "git", "code", "dev", "src", "workspace", "IdeaProjects",
    "PycharmProjects", "StudioProjects", "AndroidStudioProjects", "scripts", "bin", ".local/bin",
)


def usual_folders(home: Path, known: list[str]) -> list[Path]:
    """Solo quelle che esistono, senza doppioni: su Windows "dev" e "Dev" sono la stessa."""
    found: list[Path] = []
    for name in USUAL:
        path = home / name
        try:
            if path.is_dir() and str(path) not in known and not any(
                    path.samefile(other) for other in found):
                found.append(path)
        except OSError:
            continue
    return found


def without_nested(folders: list[str]) -> list[str]:
    """Una cartella dentro un'altra scelta verrebbe letta due volte."""
    return [f for f in folders
            if not any(f != other and Path(f).is_relative_to(other) for other in folders)]


class GuideDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle(tr("Configurazione guidata"))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 16)
        box.setSpacing(12)
        self.pages = QStackedWidget()
        box.addWidget(self.pages, 1)
        for page in (self._folders(), self._reading(), self._found()):
            self.pages.addWidget(page)
        row = QHBoxLayout()
        self.back = button(tr("Indietro"), lambda: self.show_page(0))
        row.addWidget(self.back)
        row.addStretch(1)
        self.later = button(tr("Più tardi"), self.reject)
        row.addWidget(self.later)
        self.next = button("", self.advance, name="primary")
        self.next.setDefault(True)
        row.addWidget(self.next)
        box.addLayout(row)
        window.scan_ended.connect(self.scan_ended)
        self.show_page(0)
        area = self.screen().availableGeometry()
        self.resize(min(theme.px(580), area.width() - 60), min(theme.px(460), area.height() - 80))

    def _page(self, title: str, text: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(plain_label("heading", title))
        box.addWidget(plain_label("status", text))
        return page, box

    def _folders(self) -> QWidget:
        page, box = self._page(tr("Dove tieni progetti e script?"), tr(
            "Scegli una o più cartelle. DEV HUB le legge soltanto: non modifica i file e non esegue "
            "ciò che trova."))
        self.folders = QListWidget(objectName="parts")
        self.folders.setAccessibleName(tr("Cartelle da leggere"))
        self.folders.setAccessibleDescription(tr("Spazio sceglie o toglie"))
        self.folders.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for path in usual_folders(Path.home(), self.window_.catalog.roots()):
            self._add(str(path), False)
        self.folders.itemChanged.connect(lambda _: self.update_buttons())
        box.addWidget(self.folders, 1)
        self.add_button = button(tr("Scegli un'altra cartella"), self.choose, "folder-plus")
        box.addWidget(self.add_button, 0, Qt.AlignmentFlag.AlignLeft)
        return page

    def _reading(self) -> QWidget:
        page, box = self._page(tr("Lettura delle cartelle"), tr(
            "Puoi chiudere questa finestra: la lettura continua."))
        bar = QProgressBar()
        bar.setRange(0, 0)  # quante cartelle ci siano si sa solo alla fine
        bar.setTextVisible(False)
        bar.setAccessibleName(tr("Lettura delle cartelle"))
        box.addWidget(bar)
        box.addStretch(1)
        return page

    def _found(self) -> QWidget:
        page, box = self._page("", "")
        self.found_title, self.found_text = (box.itemAt(i).widget() for i in range(2))
        self.how = plain_label("", tr(
            "Per avviare qualcosa selezionalo e premi Avvia. La prima volta DEV HUB mostra il comando "
            "e chiede la tua approvazione; se poi il comando o lo script cambia, la chiede di nuovo."))
        box.addWidget(self.how)
        self.palette = plain_label("status")
        box.addWidget(self.palette)
        box.addStretch(1)
        names = {"desktop": tr("Collegamento sul desktop"),
                 "start": tr("Collegamento nel menu delle applicazioni")}
        self.links = {}
        for place in links.PLACES:
            if not links.exists(place):
                self.links[place] = QCheckBox(names[place])
                box.addWidget(self.links[place])
        return page

    # Passi

    def show_page(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        self.back.setVisible(index == 2)
        self.later.setVisible(index < 2)
        self.later.setText(tr("Più tardi") if index == 0 else tr("Chiudi"))
        self.next.setVisible(index != 1)
        self.next.setText(tr("Leggi le cartelle") if index == 0 else tr("Ho finito"))
        self.update_buttons()
        (self.folders if index == 0 else self.next).setFocus()

    def update_buttons(self) -> None:
        # Una lettura alla volta: se ce n'è già una il pulsante si riaccende quando finisce.
        self.next.setEnabled(self.pages.currentIndex() != 0 or (
            bool(self.chosen()) and self.window_.scan_thread is None))

    def _add(self, path: str, checked: bool) -> None:
        item = QListWidgetItem(path, self.folders)
        item.setData(DATA, path)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)

    def choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Scegli la cartella dei progetti"))
        if not folder:
            return
        path = os.path.normpath(folder)
        for row in range(self.folders.count()):
            if self.folders.item(row).data(DATA) == path:
                self.folders.item(row).setCheckState(Qt.CheckState.Checked)
                return
        self._add(path, True)
        self.update_buttons()

    def chosen(self) -> list[str]:
        items = (self.folders.item(i) for i in range(self.folders.count()))
        return [i.data(DATA) for i in items if i.checkState() == Qt.CheckState.Checked]

    def advance(self) -> None:
        if self.pages.currentIndex() == 0:
            roots = without_nested(list(dict.fromkeys(
                str(Path(f).resolve()) for f in self.chosen())))
            if roots:
                self.show_page(1)
                self.window_.start_scan(roots)
            return
        self.window_.create_links(tuple(p for p, box in self.links.items() if box.isChecked()))
        self.accept()

    def scan_ended(self) -> None:
        if self.pages.currentIndex() != 1:
            self.update_buttons()
            return
        entries = [e for e in self.window_.catalog.entries() if not e.ignored]
        scripts = sum(is_script(e.path) for e in entries)
        doubts = sum(e.in_view("review") for e in entries)
        if entries:
            title = tr("Progetti: {0}. Script: {1}.", len(entries) - scripts, scripts)
            text = tr("Sono nella Panoramica. Da confermare: {0}, con il filtro dallo stesso nome.",
                      doubts) if doubts else tr("Sono nella Panoramica, tutti già confermati.")
        else:
            title = tr("Nessun progetto trovato")
            text = tr("In queste cartelle non ci sono progetti, pagine o script riconoscibili. Torna "
                      "indietro e scegline altre.")
        self.found_title.setText(title)
        # Le cartelle lette senza problemi non servono qui; quelle non lette sì.
        read = tr("{0} cartelle lette.", r"\d+")
        problems = [m for m in self.window_.messages if not re.fullmatch(read, m)]
        self.found_text.setText("\n".join([text, *problems]))
        self.how.setVisible(bool(entries))
        self.palette.setText(tr(
            "{0} apre la ricerca da qualsiasi programma, {1} dentro DEV HUB.",
            readable(self.window_.preferences.global_key), readable(self.window_.keys["palette"]))
            if hotkey.SUPPORTED and self.window_.preferences.global_key else tr(
            "{0} apre la ricerca dei comandi.", readable(self.window_.keys["palette"])))
        self.show_page(2)
