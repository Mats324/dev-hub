"""Palette dei comandi: progetti e azioni in una finestra richiamabile ovunque."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLineEdit, QListView, QListWidget, QListWidgetItem, QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout, QWidget,
)

from devhub import theme
from devhub.catalog import Entry
from devhub.i18n import tr
from devhub.images import Thumbnails, draw_image
from devhub.widgets import (
    DATA, RIGHT, button, draw_background, draw_tags, draw_text, plain_label, set_icon, small,
)

TILE_WIDTH = 118  # larghezza minima, testo al 100%
SCROLLBAR = 14
CENTER = Qt.AlignmentFlag.AlignCenter


@dataclass(frozen=True)
class Command:
    icon: str
    title: str
    run: Callable[[], None]
    hint: str = ""  # testo a destra
    detail: str = ""
    words: str = ""  # sinonimi per la ricerca
    folder: Callable[[], None] | None = None  # Ctrl+Invio
    show: Callable[[], None] | None = None  # Maiusc+Invio
    entry: Entry | None = None  # solo progetti: copertina e colore del linguaggio

    tag: str = ""  # etichetta accanto al nome
    language: str = ""  # comandi che riguardano un linguaggio

    def color(self) -> str:
        if self.language:
            return theme.language_color(self.language)
        if self.entry and self.entry.languages:
            return theme.language_color(self.entry.languages[0])
        return theme.TEXT_SECONDARY


def matches(command: Command, text: str) -> bool:
    """Ogni parola scritta deve iniziare una parola del comando."""
    known = re.findall(r"\w+", f"{command.title} {command.words}".lower())
    return all(any(k.startswith(w) for k in known) for w in re.findall(r"\w+", text.lower()))


def arrange(text: str, projects: list[Command], actions: list[Command]) -> list[Command]:
    """Progetti con quel nome, poi azioni, poi progetti simili."""
    text = text.strip().lower()
    exact = [p for p in projects if text in p.title.lower()]
    similar = [p for p in projects if p not in exact]
    return [*exact, *(a for a in actions if matches(a, text)), *similar]


class PaletteDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(200, theme.px(22) + theme.pad(20))

    def paint(self, painter: QPainter, option, index) -> None:
        command: Command = index.data(DATA)
        painter.save()
        box = option.rect.adjusted(1, 1, -2, -1)
        draw_background(painter, option, box)
        inner = box.adjusted(12, 0, -12, 0)
        size = theme.px(16)
        painter.drawPixmap(inner.left(), inner.center().y() - size // 2 + 1,
                           theme.pixmap(command.icon, command.color(), size))
        painter.setFont(small(option.font))
        limit = inner.right() - painter.fontMetrics().horizontalAdvance(command.hint) - 14
        draw_text(painter, inner, command.hint, theme.TEXT_SECONDARY, RIGHT)
        painter.setFont(QFont(option.font))
        left = inner.left() + size + 12
        width = min(painter.fontMetrics().horizontalAdvance(command.title) + 4, limit - left)
        draw_text(painter, QRect(left, inner.top(), width, inner.height()),
                  command.title, theme.TEXT)
        left += width + 12
        if command.tag:
            painter.setFont(small(option.font))
            space = QRect(left, inner.top(), max(0, limit - left), inner.height())
            left += draw_tags(painter, space, [(command.tag, theme.TEXT_SECONDARY, True)]) + 10
        if limit - left > 60:
            painter.setFont(small(option.font))
            draw_text(painter, QRect(left, inner.top(), limit - left, inner.height()),
                      command.detail, theme.TEXT_SECONDARY)
        painter.restore()


def two_lines(metrics, text: str, width: int) -> list[str]:
    """Al massimo due righe; la seconda viene abbreviata se serve."""
    words = text.split()
    first = words[0] if words else ""
    used = 1
    while used < len(words) and metrics.horizontalAdvance(f"{first} {words[used]}") <= width:
        first += f" {words[used]}"
        used += 1
    lines = [first, " ".join(words[used:])]
    return [metrics.elidedText(line, Qt.TextElideMode.ElideRight, width) for line in lines if line]


class TileDelegate(QStyledItemDelegate):
    """Icona grande, o copertina del progetto, con il nome sotto."""

    def __init__(self, items: Items, thumbnails: Thumbnails):
        super().__init__(items)
        self.items, self.thumbnails = items, thumbnails

    def sizeHint(self, option, index) -> QSize:
        return self.items.tile()

    def paint(self, painter: QPainter, option, index) -> None:
        command: Command = index.data(DATA)
        painter.save()
        box = option.rect.adjusted(3, 3, -3, -3)
        draw_background(painter, option, box)
        inner = box.adjusted(8, 8, -8, -6)
        picture = QRect(inner.left(), inner.top(), inner.width(), theme.px(40))
        cover = self.thumbnails.get(command.entry) if command.entry else None
        if cover:
            wide = QRect(0, 0, min(theme.px(68), picture.width()), picture.height())
            wide.moveCenter(picture.center())
            draw_image(painter, wide, cover)
        else:
            size = theme.px(26)
            painter.drawPixmap(picture.center().x() - size // 2, picture.center().y() - size // 2,
                               theme.pixmap(command.icon, command.color(), size))
        painter.setFont(small(option.font))
        line = QRect(inner.left(), picture.bottom() + 6, inner.width(), theme.px(17))
        for text in two_lines(painter.fontMetrics(), command.title, inner.width()):
            draw_text(painter, line, text, theme.TEXT, CENTER)
            line.translate(0, line.height())
        bottom = QRect(inner.left(), inner.bottom() - line.height() + 2, inner.width(),
                       line.height())
        draw_text(painter, bottom, ", ".join(filter(None, (command.hint, command.tag))),
                  theme.TEXT_SECONDARY, CENTER)
        painter.restore()


class Items(QListWidget):
    """Risultati della palette, a elenco o a griglia."""

    def __init__(self, thumbnails: Thumbnails):
        super().__init__()
        self.grid = False
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.delegates = {False: PaletteDelegate(self), True: TileDelegate(self, thumbnails)}
        self.setItemDelegate(self.delegates[False])
        thumbnails.ready.connect(self.viewport().update)

    def set_grid(self, grid: bool) -> None:
        self.grid = grid
        self.setItemDelegate(self.delegates[grid])
        self.setViewMode(QListView.ViewMode.IconMode if grid else QListView.ViewMode.ListMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setGridSize(self.tile() if grid else QSize())

    def columns(self) -> int:
        return max(1, (self.width() - SCROLLBAR) // theme.px(TILE_WIDTH)) if self.grid else 1

    def tile(self) -> QSize:
        return QSize((self.width() - SCROLLBAR) // self.columns(), theme.px(40 + 3 * 17) + 28)

    def resizeEvent(self, event) -> None:
        if self.grid and self.gridSize() != self.tile():
            self.setGridSize(self.tile())
        super().resizeEvent(event)

    def move(self, step: int, rows: bool) -> None:
        """Passo di una voce o di una riga. Di voce in voce si torna all'inizio."""
        count, row = self.count(), self.currentRow()
        if not count:
            return
        if not rows or not self.grid:
            self.setCurrentRow((row + step) % count)
            return
        target = row + step * self.columns()
        if target >= count and row // self.columns() < (count - 1) // self.columns():
            target = count - 1  # ultima riga incompleta
        if 0 <= target < count:
            self.setCurrentRow(target)


class Palette(QWidget):
    grid_changed = Signal(bool)

    def __init__(self, source: Callable[[str], list[Command]], thumbnails: Thumbnails):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.source = source
        self.setWindowTitle(tr("Palette di DEV HUB"))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame(objectName="palette")
        outer.addWidget(frame)
        box = QVBoxLayout(frame)
        box.setContentsMargins(12, 12, 12, 10)
        box.setSpacing(8)
        self.input = QLineEdit(
            objectName="search", placeholderText=tr("Progetto, azione, #etichetta o data"))
        self.input.setAccessibleName(tr("Cerca un progetto o un'azione"))
        glass = QAction(self.input)
        set_icon(glass, "search", "TEXT_SECONDARY")
        self.input.addAction(glass, QLineEdit.ActionPosition.LeadingPosition)
        self.input.textChanged.connect(lambda: self.fill())
        self.input.installEventFilter(self)
        top = QHBoxLayout()
        top.addWidget(self.input, 1)
        self.view_button = button("", lambda: self.change_view(not self.items.grid), name="mode")
        self.view_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.view_button.installEventFilter(self)
        top.addWidget(self.view_button)
        box.addLayout(top)
        self.items = Items(thumbnails)
        self.items.setAccessibleName(tr("Risultati"))
        self.items.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.items.setMouseTracking(True)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items.itemClicked.connect(lambda _: self.run())
        self.items.currentItemChanged.connect(lambda *_: self.update_footer())
        box.addWidget(self.items, 1)
        self.about = plain_label()
        self.about.setWordWrap(False)
        self.about.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        box.addWidget(self.about)
        self.footer = plain_label("status")
        box.addWidget(self.footer)
        self.set_grid(False)

    def set_grid(self, grid: bool) -> None:
        self.items.set_grid(grid)
        self.about.setVisible(grid)  # nell'elenco la descrizione è già sulla riga
        name = tr("Passa all'elenco") if grid else tr("Passa alla griglia")
        set_icon(self.view_button, "list" if grid else "grid")
        self.view_button.setAccessibleName(name)
        self.view_button.setToolTip(tr("{0} (Ctrl+G)", name))

    def change_view(self, grid: bool) -> None:
        self.set_grid(grid)
        self.items.scrollToItem(self.items.currentItem())
        self.input.setFocus()
        self.grid_changed.emit(grid)

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
            return
        area = (QGuiApplication.screenAt(QCursor.pos())
                or QGuiApplication.primaryScreen()).availableGeometry()
        self.resize(min(theme.px(680), area.width() - 40), min(theme.px(540), area.height() - 40))
        self.move(area.center().x() - self.width() // 2,
                  area.top() + (area.height() - self.height()) // 3)
        self.input.clear()
        self.fill()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def fill(self) -> None:
        self.items.clear()
        for command in self.source(self.input.text()):
            item = QListWidgetItem(self.items)
            item.setData(DATA, command)
            item.setData(Qt.ItemDataRole.AccessibleTextRole,
                         ", ".join(filter(None, (
                             command.title, command.tag, command.hint, command.detail))))
        self.items.setCurrentRow(0 if self.items.count() else -1)
        self.update_footer()

    def current(self) -> Command | None:
        item = self.items.currentItem()
        return item.data(DATA) if item else None

    def update_footer(self) -> None:
        command = self.current()
        if command is None:
            text = tr("Nessun risultato. Prova un'altra parola.")
        elif command.folder:
            text = tr("Invio: avvia    Ctrl+Invio: cartella    Maiusc+Invio: scheda    Esc: chiudi")
        else:
            text = tr("Invio: esegui    Ctrl+G: cambia vista    Esc: chiudi")
        self.footer.setText(text)
        about = ". ".join(filter(None, (command.title, command.detail))) if command else ""
        width = max(200, self.items.width() - 10)
        self.about.setText(
            self.about.fontMetrics().elidedText(about, Qt.TextElideMode.ElideRight, width))

    def run(self, kind: str = "run") -> None:
        command = self.current()
        if action := command and getattr(command, kind):
            self.hide()
            # Dopo la chiusura: l'azione può aprire una finestra modale.
            QTimer.singleShot(0, action)

    def eventFilter(self, watched, event) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(watched, event)
        key = event.key()
        if watched is self.view_button and key not in (Qt.Key.Key_Escape, Qt.Key.Key_G):
            return super().eventFilter(watched, event)
        sideways = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(key)
        if step := {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}.get(key):
            self.items.move(step, True)
        elif sideways and self.items.grid and not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            self.items.move(sideways, False)
        elif key == Qt.Key.Key_G and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.change_view(not self.items.grid)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            modifiers = event.modifiers()
            self.run("folder" if modifiers & Qt.KeyboardModifier.ControlModifier
                     else "show" if modifiers & Qt.KeyboardModifier.ShiftModifier else "run")
        elif key == Qt.Key.Key_Escape:
            self.hide()
        else:
            return super().eventFilter(watched, event)
        return True

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.WindowDeactivate:
            self.hide()
        return super().event(event)
