"""Elementi riutilizzabili: righe disegnate, etichette, finestra di modifica."""

from __future__ import annotations

import re

from dataclasses import replace
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QRect, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QLayout, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QSplitter,
    QStyle, QStyledItemDelegate, QStyleOptionButton, QStylePainter, QVBoxLayout, QWidget,
)

from devhub import theme
from devhub.catalog import Entry, Profile
from devhub.i18n import qt_locale, tr
from devhub.launcher import MANAGED, TERMINAL, Launch
from devhub.system import animations

DATA = Qt.ItemDataRole.UserRole
RUNNING = Qt.ItemDataRole.UserRole + 1
DATE = Qt.ItemDataRole.UserRole + 2  # data secondo cui è ordinata la lista
LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def plain_label(name: str = "", text: str = "") -> QLabel:
    # Testo semplice: README e nomi cartella non devono essere interpretati come HTML.
    label = QLabel(text, objectName=name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def set_icon(target: QPushButton | QAction, name: str, color: str = "TEXT") -> None:
    """Icona che segue il tema: color è il nome di un colore di theme."""
    target.setProperty("themed", [name, color])
    target.setIcon(theme.icon(name, getattr(theme, color)))
    if isinstance(target, QPushButton):
        target.setIconSize(QSize(theme.px(16), theme.px(16)))


def refresh_icons(root: QWidget) -> None:
    for target in (*root.findChildren(QPushButton), *root.findChildren(QAction)):
        if themed := target.property("themed"):
            set_icon(target, *themed)


def small(font: QFont) -> QFont:
    result = QFont(font)
    result.setPixelSize(theme.px(12))
    return result


class Split(QSplitter):
    """Due parti ridimensionabili; misura quella laterale, in pixel o in percentuale."""

    resized = Signal(int)

    def __init__(self, main: QWidget, side: QWidget, relative: bool, name: str = ""):
        super().__init__(objectName=name)
        self.main, self.side, self.relative = main, side, relative
        self.wanted = 0
        self.addWidget(main)
        self.addWidget(side)
        self.setChildrenCollapsible(False)
        self.splitterMoved.connect(self._moved)

    def arrange(self, orientation: Qt.Orientation, side_first: bool, wanted: int) -> None:
        self.setOrientation(orientation)
        self.insertWidget(0, self.side if side_first else self.main)
        self.wanted = wanted
        self.fit()

    def _extent(self) -> int:
        size = self.width() if self.orientation() == Qt.Orientation.Horizontal else self.height()
        return max(1, size - self.handleWidth())

    def fit(self) -> None:
        total = self._extent()
        side = round(total * self.wanted / 100) if self.relative else self.wanted
        sizes = [total - side, side]
        self.setSizes(sizes if self.widget(1) is self.side else sizes[::-1])

    def _moved(self) -> None:
        side = self.sizes()[self.indexOf(self.side)]
        self.wanted = round(side * 100 / self._extent()) if self.relative else side
        self.resized.emit(self.wanted)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()


def button(text: str, action, icon: str = "", name: str = "", tip: str = "") -> QPushButton:
    result = QPushButton(f" {text}" if icon else text, objectName=name)
    if icon:
        set_icon(result, icon, "ON_ACCENT" if name == "primary" else "TEXT")
    result.setToolTip(tip)
    result.setAutoDefault(False)
    result.clicked.connect(lambda: action())
    return result


class Reveal(QPushButton):
    """Pulsante con il solo simbolo: il nome esce di lato con il puntatore o con il tasto Tab."""

    def __init__(self, label: str, action, icon: str, name: str = "mode", tip: str = ""):
        super().__init__(label, objectName=name)
        self.extra = 0  # quanta parte del nome si vede, in pixel
        self.mark = 0  # lettere sempre visibili, per distinguere due simboli uguali
        self.motion = QVariantAnimation(self, duration=140)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self._grow)
        set_icon(self, icon)
        self.setAccessibleName(label)
        self.setToolTip(tip)
        self.setAutoDefault(False)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda: action())

    def _side(self) -> int:
        return theme.px(13 if self.objectName() == "chip" else 7)

    def _text_width(self, text: str) -> int:
        return self.fontMetrics().horizontalAdvance(text) + theme.px(7) if text else 0

    def base_width(self) -> int:
        return max(24, 2 * self._side() + theme.px(16) + self._text_width(self.text()[:self.mark]))

    def room(self) -> int:
        """Spazio che serve in più quando il nome è tutto visibile."""
        return self._text_width(self.text()) - self._text_width(self.text()[:self.mark])

    def sizeHint(self) -> QSize:
        return QSize(self.base_width() + min(self.extra, self.room()), super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self.base_width(), self.sizeHint().height())

    def reveal(self, shown: bool) -> None:
        if shown:
            self.raise_()  # se manca posto copre i vicini
        if shown and self.parentWidget():  # uno alla volta
            for other in self.parentWidget().findChildren(
                    Reveal, options=Qt.FindChildOption.FindDirectChildrenOnly):
                if other is not self:
                    other.reveal(False)
        target = self.room() if shown else 0
        self.motion.stop()
        if not self.isVisible() or not animations():
            self._grow(target)
        elif target != self.extra:
            self.motion.setStartValue(self.extra)
            self.motion.setEndValue(target)
            self.motion.start()

    def _grow(self, extra: int) -> None:
        self.extra = extra
        layout = self.parentWidget().layout() if self.parentWidget() else None
        if isinstance(layout, Flow):
            layout.arrange()  # solo questa riga: il resto della finestra non si ricalcola
        else:
            self.updateGeometry()
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.reveal(True)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.reveal(False)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            self.reveal(True)

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if not self.underMouse():
            self.reveal(False)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.motion.stop()
        self.extra = 0

    def paintEvent(self, event) -> None:
        painter = QStylePainter(self)
        if self.extra:
            painter.fillRect(self.rect(), QColor(theme.BACKGROUND))
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.text, option.icon = "", QIcon()
        painter.drawControl(QStyle.ControlElement.CE_PushButton, option)
        size, side = theme.px(16), self._side()
        self.icon().paint(painter, QRect(side, (self.height() - size) // 2, size, size),
                          mode=QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled)
        # A riposo solo le lettere che distinguono; mentre si apre il nome è tagliato dal bordo.
        text = self.text() if self.extra else self.text()[:self.mark]
        if text:
            left = side + size + theme.px(7)
            painter.setClipRect(QRect(left, 0, self.width() - left - side // 2, self.height()))
            painter.setPen(QColor(theme.TEXT if self.isEnabled() else theme.TEXT_DISABLED))
            painter.drawText(QRect(left, 0, self._text_width(text), self.height()), LEFT, text)


def breakable(text: str) -> str:
    """Punti invisibili dove andare a capo: dopo i separatori e dentro i nomi molto lunghi."""
    return re.sub(r"([\\/_.-]|[^\\/_.\s-]{16})(?=\S)", "\\1\u200b", text)


def _place(entry: Entry) -> str:
    """Senza descrizione, la cartella che lo contiene aiuta a riconoscerlo."""
    parent = max(entry.location.rpartition(s)[0] for s in "\\/")
    return f"In {parent}" if parent else tr("Nessuna descrizione")


def draw_text(painter: QPainter, rect: QRect, text: str, color: str, align=LEFT) -> None:
    painter.setPen(QColor(color))
    text = painter.fontMetrics().elidedText(
        " ".join(text.split()), Qt.TextElideMode.ElideRight, rect.width()
    )
    painter.drawText(rect, align, text)


def draw_background(painter: QPainter, option, box: QRect) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    selected = bool(option.state & QStyle.StateFlag.State_Selected)
    if not selected and not option.state & QStyle.StateFlag.State_MouseOver:
        return
    focused = selected and option.widget is not None and option.widget.hasFocus()
    outlined = focused or selected and theme.NAME == "contrast"
    painter.setPen(QPen(QColor(theme.ACCENT), 2 if focused else 1) if outlined
                   else Qt.PenStyle.NoPen)
    painter.setBrush(QColor(theme.SELECTION if selected else theme.SURFACE))
    painter.drawRoundedRect(box, 7, 7)
    if selected:  # segno ben visibile: lo sfondo da solo ha poco contrasto
        height = min(box.height() // 2, theme.px(24))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.ACCENT))
        painter.drawRoundedRect(
            QRect(box.left() + 2, box.center().y() - height // 2, 3, height), 1.5, 1.5)


def project_tag(entry: Entry, running: bool) -> tuple[str, str]:
    """Etichetta e colore: uno stato anomalo prevale sui linguaggi."""
    if running:
        return "In esecuzione", theme.SUCCESS
    if entry.missing:
        return "Non trovato", theme.ERROR
    if not entry.confirmed:
        return "Da confermare", theme.WARNING
    return " · ".join(entry.languages[:2]), theme.TEXT_SECONDARY


def day(seconds: float, form: str = "d MMMM yyyy") -> str:
    if not seconds:
        return ""
    return qt_locale().toString(datetime.fromtimestamp(seconds), form)


def tags(entry: Entry, running: bool) -> list[tuple[str, str, bool]]:
    """Etichette di una riga: (testo, colore, è uno stato). Lo stato viene prima."""
    text, color = project_tag(entry, running)
    state = [(text, color, True)] if color != theme.TEXT_SECONDARY else []
    languages = [(name, theme.language_color(name), False) for name in entry.languages]
    return [*state, *languages][:2]


def tag_places(metrics, box: QRect, labels, align=LEFT) -> list[tuple[QRect, str, str, bool]]:
    """Posizione di ogni etichetta che entra nel riquadro: serve a disegnarle e a cliccarle."""
    dot, height, gap, side = theme.px(7), theme.px(20), 5, 7
    placed, used = [], 0
    for text, color, state in labels:
        # Il testo resta quello interno (serve ai filtri); si misura e si disegna tradotto.
        width = metrics.horizontalAdvance(tr(text)) + 2 * side + 2 + (0 if state else dot + gap)
        if used + width > box.width():
            break
        placed.append((used, width, text, color, state))
        used += width + gap
    used = max(0, used - gap)
    left = box.left() if align == LEFT else box.right() - used
    return [(QRect(left + offset, box.center().y() - height // 2 + 1, width, height),
             text, color, state) for offset, width, text, color, state in placed]


def tag_at(metrics, box: QRect, labels, point, align=LEFT) -> str:
    """Testo dell'etichetta sotto il punto, vuoto se non ce n'è una."""
    return next((text for chip, text, _, _ in tag_places(metrics, box, labels, align)
                 if chip.contains(point)), "")


def draw_tags(painter: QPainter, box: QRect, labels, align=LEFT) -> int:
    """Disegna le etichette che entrano nel riquadro. Restituisce la larghezza usata."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    dot, height, gap, side = theme.px(7), theme.px(20), 5, 7
    places = tag_places(painter.fontMetrics(), box, labels, align)
    for chip, text, color, state in places:
        painter.setPen(QPen(QColor(theme.CONTROL_BORDER), 1))
        painter.setBrush(QColor(theme.SURFACE_HIGH))
        painter.drawRoundedRect(chip, height / 2, height / 2)
        inner = chip.adjusted(side, 0, -side + 2, 0)
        if not state:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawEllipse(inner.left(), chip.center().y() - dot // 2, dot, dot)
            inner.setLeft(inner.left() + dot + gap)
        draw_text(painter, inner, tr(text), color if state else theme.TEXT_SECONDARY)
    return (places[-1][0].right() - places[0][0].left() + 1) if places else 0


class Flow(QLayout):
    """Elementi in fila, che vanno a capo quando manca spazio.

    Un elemento con la proprietà "glued" resta accanto al precedente; "space" è lo spazio in più
    prima di un gruppo, che a inizio riga non serve.
    """

    def __init__(self, parent=None, gap: int = 6):
        super().__init__(parent)
        self.gap, self.items = gap, []
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:
        self.items.append(item)

    def count(self) -> int:
        return len(self.items)

    def itemAt(self, index: int):
        return self.items[index] if 0 <= index < len(self.items) else None

    def takeAt(self, index: int):
        return self.items.pop(index) if 0 <= index < len(self.items) else None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._place(QRect(0, 0, width, 0), False)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._place(rect, True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self.items:
            size = size.expandedTo(item.sizeHint())
        return size

    def arrange(self) -> None:
        """Rimette in fila gli elementi senza cambiare le righe né ricalcolare la finestra."""
        if self.geometry().isValid():
            self._place(self.geometry(), True)

    def _rows(self, width: int) -> list[list]:
        """Le righe si decidono a nomi chiusi: aprirne uno non manda mai a capo gli altri."""
        groups: list[list] = []
        for item in self.items:
            if item.isEmpty():
                continue  # nascosto: nemmeno lo spazio
            if groups and item.widget() and item.widget().property("glued"):
                groups[-1].append(item)
            else:
                groups.append([item])
        rows: list[list] = []
        used = 0
        for group in groups:
            # Un gruppo più largo della finestra è l'unico che si divide.
            for part in [group] if self._wide(group) <= width else [[item] for item in group]:
                wide, before = self._wide(part), self.gap + self._space(part[0])
                if rows and used + before + wide <= width:
                    rows[-1] += part
                    used += before + wide
                else:
                    rows.append(list(part))
                    used = wide
        return rows

    @staticmethod
    def _size(item) -> QSize:
        """Misura a nome chiuso."""
        widget = item.widget()
        return widget.minimumSizeHint() if isinstance(widget, Reveal) else item.sizeHint()

    def _wide(self, items: list) -> int:
        return sum(self._size(item).width() for item in items) + self.gap * (len(items) - 1)

    @staticmethod
    def _space(item) -> int:
        return (item.widget().property("space") or 0) if item.widget() else 0

    def _place(self, rect: QRect, move: bool) -> int:
        y = rect.y()
        for number, row in enumerate(self._rows(rect.width())):
            y += self.gap if number else 0
            sizes = [self._size(item) for item in row]
            line = max(size.height() for size in sizes)
            if move:
                self._place_row(row, sizes, QRect(rect.x(), y, rect.width(), line))
            y += line
        return y - rect.y()

    def _place_row(self, row: list, sizes: list[QSize], area: QRect) -> None:
        """Un nome aperto sposta quelli dopo finché c'è posto, poi li copre senza uscire."""
        spaces = [self._space(item) if n else 0 for n, item in enumerate(row)]
        free = max(0, area.width() - self._wide(row) - sum(spaces))
        x, pushed = area.x(), 0
        for item, size, space in zip(row, sizes, spaces):
            x += space
            widget = item.widget()
            extra = min(widget.extra, widget.room()) if isinstance(widget, Reveal) else 0
            width = min(size.width() + extra, area.width())
            left = max(area.x(), min(x + min(pushed, free), area.right() + 1 - width))
            place = QRect(left, area.y() + (area.height() - size.height()) // 2, width, size.height())
            # Un Reveal si misura da solo: il suo elemento terrebbe la misura a nome chiuso.
            (widget if isinstance(widget, Reveal) else item).setGeometry(place)
            x += size.width() + self.gap
            pushed += extra


def draw_star(painter: QPainter, left: int, middle: int) -> int:
    """Segno dei preferiti, centrato sulla riga. Restituisce lo spazio occupato."""
    size = theme.px(14)
    painter.drawPixmap(left, middle - size // 2, theme.pixmap("star-filled", theme.ACCENT, size))
    return size + 6


class ProjectDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(200, 4 + 2 * theme.pad(7) + 2 * theme.px(21))

    def tag_box(self, rect: QRect):
        inner = rect.adjusted(13, 2 + theme.pad(7), -18, -2 - theme.pad(7))
        half = inner.height() // 2
        return QRect(inner.left() + inner.width() // 2, inner.top(), inner.width() // 2, half), RIGHT

    def paint(self, painter: QPainter, option, index) -> None:
        entry: Entry = index.data(DATA)
        painter.save()
        box = option.rect.adjusted(1, 2, -6, -2)
        draw_background(painter, option, box)
        inner = box.adjusted(12, theme.pad(7), -12, -theme.pad(7))
        half = inner.height() // 2

        painter.setFont(small(option.font))
        room, align = self.tag_box(option.rect)
        tag_width = draw_tags(painter, room, tags(entry, index.data(RUNNING)), align)
        date = index.data(DATE) or ""
        date_width = painter.fontMetrics().horizontalAdvance(date) + 4 if date else 0
        draw_text(painter, QRect(inner.right() - date_width, inner.top() + half, date_width, half),
                  date, theme.TEXT_SECONDARY, RIGHT)
        painter.setFont(QFont(option.font))
        draw_text(painter, QRect(inner.left(), inner.top() + half,
                                 inner.width() - date_width - (12 if date else 0), half),
                   entry.description or _place(entry), theme.TEXT_SECONDARY)

        left = inner.left()
        if entry.favorite:
            left += draw_star(painter, left, inner.top() + half // 2)
        bold = QFont(option.font)
        bold.setWeight(QFont.Weight.DemiBold)
        painter.setFont(bold)
        draw_text(painter, QRect(left, inner.top(), inner.right() - tag_width - 10 - left, half),
                   entry.name, theme.TEXT)
        painter.restore()


class NavDelegate(QStyledItemDelegate):
    """Voce (vista, icona, etichetta, contatore); vista vuota = intestazione di gruppo."""

    def sizeHint(self, option, index) -> QSize:
        return QSize(120, theme.px(20) + theme.pad(14))

    def paint(self, painter: QPainter, option, index) -> None:
        view, icon, label, count = index.data(DATA)
        painter.save()
        box = option.rect.adjusted(1, 1, -2, -1)
        inner = box.adjusted(10, 0, -10, 0)
        if not view:
            painter.setFont(small(option.font))
            draw_text(painter, inner, label, theme.TEXT_SECONDARY)
            painter.restore()
            return
        draw_background(painter, option, box)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        size = theme.px(16)
        color = theme.ACCENT if selected else theme.TEXT_SECONDARY
        if view.startswith("lang:"):
            icon, color = "dot", theme.language_color(view[5:])
            mark = theme.px(10)
            painter.drawPixmap(inner.left() + (size - mark) // 2,
                               inner.top() + (inner.height() - mark) // 2,
                               theme.pixmap(icon, color, mark))
        else:
            painter.drawPixmap(inner.left(), inner.top() + (inner.height() - size) // 2,
                               theme.pixmap(icon, color, size))
        painter.setFont(QFont(option.font))
        draw_text(painter, inner.adjusted(size + 10, 0, -theme.px(30), 0), label, theme.TEXT)
        draw_text(painter, inner, str(count), theme.TEXT_SECONDARY, RIGHT)
        painter.restore()


class EditDialog(QDialog):
    def __init__(self, entry: Entry, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Modifica scheda"))
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        self.name = QLineEdit(entry.name, placeholderText=entry.detected_name)
        self.description = QPlainTextEdit(entry.description)
        self.description.setPlaceholderText(entry.detected_description or tr("A cosa serve?"))
        self.description.setTabChangesFocus(True)
        self.description.setFixedHeight(theme.px(110))
        for text, field in ((tr("Nome"), self.name), (tr("Descrizione"), self.description)):
            label = QLabel(text)
            label.setBuddy(field)
            layout.addWidget(label)
            layout.addWidget(field)
        layout.addWidget(plain_label(
            "status", tr("I file del progetto non cambiano. Campo vuoto: torna il valore rilevato.")))
        layout.addLayout(_dialog_buttons(self, tr("Salva")))


def _dialog_buttons(dialog: QDialog, accept: str, *extra: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    for widget in extra:
        row.addWidget(widget)
    row.addStretch(1)
    row.addWidget(button(tr("Annulla"), dialog.reject))
    confirm = button(accept, dialog.accept, name="primary")
    confirm.setDefault(True)
    row.addWidget(confirm)
    return row


class ProfileDialog(QDialog):
    DELETE = 2  # esito di exec() oltre ad Accepted e Rejected

    def __init__(self, profile: Profile, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Profilo di avvio"))
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        self.name = QLineEdit(profile.name)
        self.command = QLineEdit(profile.command, placeholderText=tr("Esempio: npm run dev"))
        self.cwd = QLineEdit(profile.cwd, placeholderText=tr("Cartella del progetto"))
        self.mode = QComboBox()
        self.mode.addItem(tr("Nel registro di DEV HUB"), MANAGED)
        self.mode.addItem(tr("In una finestra terminale"), TERMINAL)
        self.mode.setCurrentIndex(self.mode.findData(profile.mode))
        for text, field in (
            (tr("Nome"), self.name), (tr("Comando"), self.command),
            (tr("Sottocartella di lavoro"), self.cwd), (tr("Dove eseguirlo"), self.mode),
        ):
            label = QLabel(text)
            label.setBuddy(field)
            layout.addWidget(label)
            layout.addWidget(field)
        layout.addWidget(plain_label(
            "status", tr("Scegli la finestra terminale se il programma ti chiede di scrivere "
            "qualcosa. In quel caso DEV HUB non può fermarlo.")))
        extra = [button(tr("Elimina"), lambda: self.done(self.DELETE))] if profile.id else []
        layout.addLayout(_dialog_buttons(self, tr("Salva"), *extra))

    def result_for(self, profile: Profile) -> Profile:
        return replace(
            profile, name=self.name.text().strip() or tr("Avvio"),
            command=self.command.text().strip(), cwd=self.cwd.text().strip(),
            mode=self.mode.currentData(),
        )


class ApprovalDialog(QDialog):
    def __init__(self, title: str, launch: Launch, changed: bool, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Approva il comando"))
        self.setMinimumWidth(560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)
        layout.addWidget(plain_label("heading", tr("Avviare {0}?", title)))
        if changed:
            layout.addWidget(plain_label(
                "", tr("Il comando o il suo script è cambiato dall'ultima approvazione.")))
        for label, value in (
            (tr("Comando eseguito"), launch.command_line or launch.document),
            (tr("Cartella"), launch.cwd),
        ):
            layout.addWidget(plain_label("field", label))
            layout.addWidget(plain_label("command", breakable(value)))
        if launch.definition:
            layout.addWidget(plain_label("field", tr("Contenuto dello script")))
            script = QPlainTextEdit(launch.definition, objectName="log")
            script.setReadOnly(True)
            script.setFixedHeight(theme.px(130))
            layout.addWidget(script)
        layout.addWidget(plain_label(
            "status", tr("Il programma avrà i permessi del tuo utente. L'approvazione vale finché "
            "comando e script non cambiano; DEV HUB non controlla il resto del codice.")))
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button(tr("Annulla"), self.reject)
        row.addWidget(cancel)
        row.addWidget(button(tr("Approva e avvia"), self.accept, name="primary"))
        layout.addLayout(row)
        # Premere Invio due volte per errore non deve approvare nulla.
        cancel.setDefault(True)
        cancel.setFocus()
