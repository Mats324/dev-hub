"""Progetti nelle tre viste: elenco, compatta, griglia."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QListView, QListWidget, QSizePolicy, QStyledItemDelegate

from devhub import theme
from devhub.i18n import tr
from devhub.images import Thumbnails, draw_image
from devhub.widgets import (
    DATA, DATE, LEFT, RIGHT, RUNNING, ProjectDelegate, draw_background, draw_star, draw_tags,
    draw_text, small, tag_at, tags,
)

# modalità: (icona, etichetta)
MODES = {"list": ("rows", tr("Elenco")), "compact": ("list", tr("Compatta")), "grid": ("grid", tr("Griglia"))}
CARD_WIDTH = 140  # larghezza minima, testo al 100%
CARD_TEXT = 62
SCROLLBAR = 14


class CompactDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(200, theme.px(20) + theme.pad(14))

    def tag_box(self, rect: QRect):
        inner = rect.adjusted(13, 1, -18, -1)
        return inner.adjusted(inner.width() // 2, 0, 0, 0), RIGHT

    def paint(self, painter: QPainter, option, index) -> None:
        entry = index.data(DATA)
        painter.save()
        box = option.rect.adjusted(1, 1, -6, -1)
        draw_background(painter, option, box)
        inner = box.adjusted(12, 0, -12, 0)
        painter.setFont(small(option.font))
        room, align = self.tag_box(option.rect)
        width = draw_tags(painter, room, tags(entry, index.data(RUNNING)), align)
        painter.setFont(QFont(option.font))
        left = inner.left()
        if entry.favorite:
            left += draw_star(painter, left, inner.center().y() + 1)
        draw_text(painter, QRect(left, inner.top(), inner.right() - width - 10 - left,
                                 inner.height()), entry.name, theme.TEXT)
        painter.restore()


class CardDelegate(QStyledItemDelegate):
    def __init__(self, view: ProjectList, thumbnails: Thumbnails):
        super().__init__(view)
        self.view, self.thumbnails = view, thumbnails

    def sizeHint(self, option, index) -> QSize:
        return self.view.card_size()

    def tag_box(self, rect: QRect):
        box = rect.adjusted(3, 3, -3, -3)
        cover = box.adjusted(6, 6, -6, -theme.px(CARD_TEXT))
        text = QRect(box.left() + 10, cover.bottom() + 7, box.width() - 20, theme.px(22))
        return text.translated(0, theme.px(23)), LEFT

    def paint(self, painter: QPainter, option, index) -> None:
        entry = index.data(DATA)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = option.rect.adjusted(3, 3, -3, -3)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.SIDEBAR))
        painter.drawRoundedRect(box, 7, 7)
        draw_background(painter, option, box)

        cover = box.adjusted(6, 6, -6, -theme.px(CARD_TEXT))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.BACKGROUND))
        painter.drawRoundedRect(cover, 6, 6)
        if pixmap := self.thumbnails.get(entry):
            draw_image(painter, cover, pixmap)
        else:
            size = theme.px(28)
            painter.drawPixmap(cover.center().x() - size // 2, cover.center().y() - size // 2,
                               theme.pixmap("code", theme.CONTROL_BORDER, size))

        text = QRect(box.left() + 10, cover.bottom() + 7, box.width() - 20, theme.px(22))
        painter.setFont(small(option.font))
        below, _ = self.tag_box(option.rect)
        used = draw_tags(painter, below, tags(entry, index.data(RUNNING)))
        date = index.data(DATE) or ""
        if painter.fontMetrics().horizontalAdvance(date) + used + 10 < below.width():
            draw_text(painter, below, date, theme.TEXT_SECONDARY, RIGHT)
        if entry.favorite:
            width = draw_star(painter, text.right() - theme.px(14), text.center().y())
            text.setRight(text.right() - width)
        bold = QFont(option.font)
        bold.setWeight(QFont.Weight.DemiBold)
        painter.setFont(bold)
        draw_text(painter, text, entry.name, theme.TEXT)
        painter.restore()


class ProjectList(QListWidget):
    zoom = Signal(int)  # Ctrl+rotellina: +1 più grandi, -1 più piccole
    tag_clicked = Signal(str)

    def __init__(self, thumbnails: Thumbnails):
        super().__init__()
        self.mode = "list"
        self.scale = 100  # percentuale delle schede nella griglia
        self.setAccessibleName(tr("Progetti"))
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.delegates = {
            "list": ProjectDelegate(self),
            "compact": CompactDelegate(self),
            "grid": CardDelegate(self, thumbnails),
        }
        self.setItemDelegate(self.delegates["list"])
        thumbnails.ready.connect(self.viewport().update)

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        grid = mode == "grid"
        self.setItemDelegate(self.delegates[mode])
        # setViewMode riporta disposizione e movimento ai propri valori iniziali.
        self.setViewMode(QListView.ViewMode.IconMode if grid else QListView.ViewMode.ListMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setGridSize(self.card_size() if grid else QSize())
        if item := self.currentItem():
            self.doItemsLayout()
            self.scrollToItem(item)

    def columns(self) -> int:
        return max(1, (self.width() - SCROLLBAR) // self.card_width()) if self.mode == "grid" else 1

    def card_width(self) -> int:
        return theme.px(CARD_WIDTH * self.scale // 100)

    def set_scale(self, scale: int) -> None:
        self.scale = scale
        if self.mode == "grid":
            self.setGridSize(self.card_size())

    def card_size(self) -> QSize:
        # Lo spazio della barra di scorrimento è sempre riservato: le schede non saltano.
        width = max(self.card_width(), (self.width() - SCROLLBAR) // self.columns())
        return QSize(width, round((width - 18) * 0.6) + theme.px(CARD_TEXT) + 12)

    def tag_under(self, point) -> str:
        index = self.indexAt(point)
        if not index.isValid():
            return ""
        box, align = self.delegates[self.mode].tag_box(self.visualRect(index))
        labels = tags(index.data(DATA), index.data(RUNNING))
        return tag_at(QFontMetrics(small(self.font())), box, labels, point, align)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and (
                tag := self.tag_under(event.position().toPoint())):
            self.tag_clicked.emit(tag)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        tag = self.tag_under(event.position().toPoint())
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if tag else Qt.CursorShape.ArrowCursor)
        self.setToolTip(tr("Mostra: {0}", tr(tag)) if tag else "")
        super().mouseMoveEvent(event)

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom.emit(1 if event.angleDelta().y() > 0 else -1)
            return
        super().wheelEvent(event)

    def resizeEvent(self, event) -> None:
        if self.mode == "grid" and self.gridSize() != self.card_size():
            self.setGridSize(self.card_size())
        super().resizeEvent(event)

    def step(self, rows: int) -> None:
        """Sposta la selezione di una riga visiva, anche con più schede per riga."""
        row = self.currentRow() + rows * self.columns()
        if 0 <= row < self.count():
            self.setCurrentRow(row)
        elif rows > 0 and self.count():
            self.setCurrentRow(self.count() - 1)
