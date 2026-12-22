"""Immagini dei progetti: lettura, miniature in secondo piano, galleria."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    QBuffer, QIODevice, QMimeData, QObject, QRect, QRectF, QRunnable, QSize, Qt, QThreadPool,
    Signal,
)
from PySide6.QtGui import (
    QColor, QImage, QImageReader, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut,
)
from PySide6.QtWidgets import QDialog, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from devhub import theme
from devhub.catalog import Entry, Image
from devhub.i18n import tr
from devhub.scanner import IMAGE_SUFFIXES
from devhub.widgets import button, plain_label, set_icon

THUMBNAIL = 720  # lato massimo, sufficiente per schede e dettaglio anche al 150%
STORED = 1920
FILE_FILTER = tr("Immagini (") + " ".join(f"*{s}" for s in sorted(IMAGE_SUFFIXES)) + ")"


def load(path: str, side: int) -> QImage:
    """Legge un'immagine riducendola al lato massimo; nulla se il file non è valido."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    if bytes(reader.format()) == b"ico":
        # Un .ico contiene più misure: serve la più grande, non la prima.
        images = [reader.read()]
        while reader.jumpToNextImage():
            images.append(reader.read())
        return max(images, key=QImage.width)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > side:
        reader.setScaledSize(size.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio))
    return _limit(reader.read(), side)


def _limit(image: QImage, side: int) -> QImage:
    if max(image.width(), image.height()) <= side:
        return image
    return image.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


def to_png(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if image.isNull() or not _limit(image, STORED).save(buffer, "PNG"):
        return b""
    return buffer.data().data()


def image_files(mime: QMimeData) -> list[str]:
    files = [url.toLocalFile() for url in mime.urls() if url.isLocalFile()]
    return [f for f in files if Path(f).suffix.lower() in IMAGE_SUFFIXES]


class _Job(QRunnable):
    def __init__(self, path: str, done):
        super().__init__()
        self.path, self.done = path, done

    def run(self) -> None:
        image = load(self.path, THUMBNAIL)
        try:
            self.done.emit(self.path, image)
        except RuntimeError:
            pass  # finestra già chiusa


class Thumbnails(QObject):
    """Miniature in memoria, lette fuori dal thread principale."""

    ready = Signal()
    _loaded = Signal(str, QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.cache: dict[str, QPixmap] = {}
        self.pending: set[str] = set()
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self._loaded.connect(self._store)

    def get(self, entry: Entry, index: int = 0) -> QPixmap | None:
        """Miniatura, oppure None se manca, non è leggibile o non è ancora pronta."""
        if index >= len(entry.images):
            return None
        path = entry.images[index].path
        if path in self.cache:
            pixmap = self.cache[path]
            return None if pixmap.isNull() else pixmap
        if path not in self.pending:
            self.pending.add(path)
            self.pool.start(_Job(path, self._loaded))
        return None

    def _store(self, path: str, image: QImage) -> None:
        self.pending.discard(path)
        self.cache[path] = QPixmap.fromImage(image)
        self.ready.emit()

    def clear(self) -> None:
        self.cache.clear()


def draw_image(painter: QPainter, box: QRect, pixmap: QPixmap, crop: bool = True) -> None:
    """Riempie il riquadro con le schermate; icone e loghi restano interi al centro."""
    size = QSize(pixmap.size())
    wide = size.width() >= size.height() * 1.2 and size.width() >= box.width() * 0.8
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(box), 6, 6)
    painter.setClipPath(clip)
    if crop and wide:
        size.scale(box.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
    else:
        area = box.size() if wide else box.size() - QSize(24, 24)
        if size.width() > area.width() or size.height() > area.height():
            size.scale(area, Qt.AspectRatioMode.KeepAspectRatio)
    target = QRect(box.topLeft(), size)
    target.moveCenter(box.center())
    painter.drawPixmap(target, pixmap)
    painter.restore()


class Picture(QWidget):
    """Immagine adattata allo spazio; un clic la segnala."""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap: QPixmap | None = None

    def show_pixmap(self, pixmap: QPixmap | None) -> None:
        self.pixmap = pixmap
        self.update()

    def paintEvent(self, _) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.BACKGROUND))
        painter.drawRoundedRect(self.rect(), 6, 6)
        if self.pixmap:
            draw_image(painter, self.rect(), self.pixmap, crop=False)
        if self.hasFocus():
            painter.setPen(QPen(QColor(theme.ACCENT), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 6, 6)
        painter.end()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()


class Gallery(QWidget):
    """Parte del dettaglio: immagine corrente, scorrimento, aggiunta."""

    opened = Signal(int)

    def __init__(self, thumbnails: Thumbnails, add, parent=None):
        super().__init__(parent)
        self.setObjectName("scroll")
        self.thumbnails = thumbnails
        self.entry: Entry | None = None
        self.index = 0
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 6, 0, 6)
        box.setSpacing(4)
        self.picture = Picture()
        self.picture.setFixedHeight(170)
        self.picture.setCursor(Qt.CursorShape.PointingHandCursor)
        self.picture.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.picture.setAccessibleName(tr("Immagine del progetto, Invio la ingrandisce"))
        self.picture.clicked.connect(lambda: self.opened.emit(self.index))
        box.addWidget(self.picture)
        row = QHBoxLayout()
        self.previous = button("", lambda: self.step(-1), name="mode", tip=tr("Immagine precedente"))
        self.next = button("", lambda: self.step(1), name="mode", tip=tr("Immagine successiva"))
        for widget, icon in ((self.previous, "left"), (self.next, "right")):
            set_icon(widget, icon)
            widget.setAccessibleName(widget.toolTip())
        self.counter = plain_label("status")
        self.counter.setWordWrap(False)
        self.add = button(tr("Aggiungi immagine"), add, "image", "quiet",
                          tr("Puoi anche incollarla con Ctrl+V o trascinarla nella finestra"))
        for widget in (self.previous, self.counter, self.next):
            row.addWidget(widget)
        row.addWidget(self.add)
        row.addStretch(1)
        box.addLayout(row)
        thumbnails.ready.connect(self.update_picture)

    def show_entry(self, entry: Entry | None) -> None:
        if not entry or not self.entry or entry.id != self.entry.id:
            self.index = 0
        self.entry = entry
        count = len(entry.images) if entry else 0
        self.index = max(0, min(self.index, count - 1))
        self.setVisible(entry is not None)
        self.picture.setVisible(count > 0)
        for widget in (self.previous, self.counter, self.next):
            widget.setVisible(count > 1)
        self.update_picture()

    def step(self, delta: int) -> None:
        self.index = (self.index + delta) % len(self.entry.images)
        self.update_picture()

    def update_picture(self) -> None:
        if self.entry and self.entry.images:
            self.counter.setText(tr("{0} di {1}", self.index + 1, len(self.entry.images)))
            self.picture.show_pixmap(self.thumbnails.get(self.entry, self.index))


class ImageDialog(QDialog):
    """Vista grande. L'esito di exec() dice che cosa fare con l'immagine scelta."""

    COVER, REMOVE = 2, 3

    def __init__(self, entry: Entry, index: int, parent=None):
        super().__init__(parent)
        self.entry, self.index = entry, index
        self.setWindowTitle(tr("Immagini di {0}", entry.name))
        self.resize(960, 660)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 16, 16, 16)
        self.picture = Picture()
        self.picture.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        box.addWidget(self.picture, 1)
        self.caption = plain_label("status")
        box.addWidget(self.caption)
        row = QHBoxLayout()
        self.cover = button(tr("Usa come copertina"), lambda: self.done(self.COVER))
        self.remove = button(tr("Rimuovi"), lambda: self.done(self.REMOVE))
        row.addWidget(self.cover)
        row.addWidget(self.remove)
        row.addStretch(1)
        if len(entry.images) > 1:
            row.addWidget(button(tr("Precedente"), lambda: self.step(-1)))
            row.addWidget(button(tr("Successiva"), lambda: self.step(1)))
            QShortcut(QKeySequence("Left"), self, activated=lambda: self.step(-1))
            QShortcut(QKeySequence("Right"), self, activated=lambda: self.step(1))
        close = button(tr("Chiudi"), self.reject)
        row.addWidget(close)
        box.addLayout(row)
        self.step(0)
        close.setFocus()

    @property
    def image(self) -> Image:
        return self.entry.images[self.index]

    def step(self, delta: int) -> None:
        count = len(self.entry.images)
        self.index = (self.index + delta) % count
        loaded = load(self.image.path, STORED)
        self.picture.show_pixmap(None if loaded.isNull() else QPixmap.fromImage(loaded))
        if loaded.isNull():
            source = tr("file non leggibile")
        else:
            source = tr("copia salvata in DEV HUB") if self.image.id else tr("trovata nel progetto")
        self.caption.setText(tr("{0} di {1}, {2}", self.index + 1, count, source))
        self.cover.setVisible(bool(self.image.id))
        self.cover.setEnabled(self.index > 0)
        self.remove.setText(tr("Rimuovi") if self.image.id else tr("Nascondi"))
