"""Panoramica: servizi, collegamenti e progetti di ogni nodo in un'unica schermata."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QHBoxLayout, QListView, QSizePolicy, QListWidget, QListWidgetItem, QStyle,
    QStyledItemDelegate, QVBoxLayout, QWidget,
)

from devhub import theme
from devhub.catalog import Entry
from devhub.i18n import tr
from devhub.images import Thumbnails, draw_image
from devhub.palette import Command, matches
from devhub.projectlist import MODES
from devhub.query import parse
from devhub.widgets import (
    DATA, Flow, button, draw_background, draw_tags, draw_text, plain_label, set_icon, small, tag_at,
)

SERVICE, LINK, PROJECT, MORE = "service", "link", "project", "more"
FAVORITE, RECENT, REVIEW = "favorites", "recent", "review"  # come le viste del catalogo
SCRIPT = "script"  # voci del catalogo che sono un solo script
KINDS = {"": tr("Tutto"), SERVICE: tr("Servizi"), LINK: tr("Collegamenti"), PROJECT: tr("Progetti"),
         SCRIPT: tr("Script"),
         FAVORITE: tr("Preferiti"), RECENT: tr("Recenti"), REVIEW: tr("Da confermare")}
KIND_ICONS = {"": "grid", SERVICE: "globe", LINK: "link", PROJECT: "code", SCRIPT: "terminal", FAVORITE: "star",
              RECENT: "clock", REVIEW: "help"}
TILE_WIDTH = 230  # larghezza minima, testo al 100%
TILE_HEIGHT = 88
CARD_WIDTH = 200  # vista Griglia: scheda con immagine in alto, come nella libreria
CARD_TEXT = 76
GAP = 8
SCROLLBAR = 14


@dataclass(frozen=True)
class Tile:
    kind: str
    title: str
    detail: str
    icon: str
    run: Callable[[], None]
    tags: tuple[tuple[str, str, bool], ...] = ()  # (testo, colore, è uno stato)
    entry: Entry | None = None
    words: str = ""
    about: str = ""  # testo della scheda a lato, per ciò che non è un progetto
    favorite: bool = False
    key: str = ""  # identità del preferito per servizi e collegamenti
    running: bool = False

    def action(self) -> str:
        """Testo del pulsante che compare passando sulla scheda."""
        if self.kind == PROJECT:
            return tr("Mostra il registro") if self.running else tr("Avvia")
        return tr("Apri")


@dataclass(frozen=True)
class Section:
    node: str
    summary: str
    tiles: tuple[Tile, ...]
    online: bool = True
    machine: bool = True  # falso per la sezione con tutti i progetti


def keep(tile: Tile, kind: str, text: str) -> bool:
    """I progetti arrivano già filtrati dalla ricerca del catalogo."""
    if kind == FAVORITE:
        if not tile.favorite:
            return False
    elif kind in (RECENT, REVIEW, SCRIPT):
        if tile.kind != PROJECT:
            return False
    elif kind and tile.kind not in (kind, MORE if kind == PROJECT else kind):
        return False
    if tile.kind == MORE:
        return not text.strip()
    if tile.kind == PROJECT:
        return True
    query = parse(text)
    states = {"docker": any(t[0] == "Docker" for t in tile.tags), "favorite": tile.favorite,
              "found": any(t[0] == "Trovato" for t in tile.tags),
              "service": tile.kind == SERVICE, "link": tile.kind == LINK}
    if query.periods or not all(states.get(t, False) for t in query.tags):
        return False  # date e linguaggi sono dei progetti
    return matches(Command("", tile.title, tile.run, words=tile.words), query.words)


class TileDelegate(QStyledItemDelegate):
    def __init__(self, view: Tiles, thumbnails: Thumbnails):
        super().__init__(view)
        self.view, self.thumbnails = view, thumbnails

    def sizeHint(self, option, index) -> QSize:
        value = index.data(DATA)
        if isinstance(value, Section):
            return QSize(self.view.inner_width(), theme.px(34) + (theme.px(10) if index.row() else 0))
        return QSize(self.view.tile_width(), self.view.tile_height())

    def paint(self, painter: QPainter, option, index) -> None:
        value = index.data(DATA)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if isinstance(value, Section):
            self._header(painter, option, value)
        else:
            self._tile(painter, option, value)
        painter.restore()

    def _header(self, painter: QPainter, option, section: Section) -> None:
        box = option.rect.adjusted(2, 0, -2, -4)
        dot = theme.px(9)
        painter.setPen(Qt.PenStyle.NoPen)
        middle = box.bottom() - box.height() // 3 + 2
        if section.machine:
            painter.setBrush(QColor(theme.SUCCESS if section.online else theme.TEXT_SECONDARY))
            painter.drawEllipse(box.left(), middle - dot // 2, dot, dot)
        else:
            size = theme.px(14)
            painter.drawPixmap(box.left() - 2, middle - size // 2,
                               theme.pixmap("grid", theme.TEXT_SECONDARY, size))
        bold = QFont(option.font)
        bold.setWeight(QFont.Weight.DemiBold)
        painter.setFont(bold)
        left = box.left() + dot + 10
        width = painter.fontMetrics().horizontalAdvance(section.node) + 4
        text = QRect(left, box.top() + box.height() // 3, width, box.height() * 2 // 3)
        draw_text(painter, text, section.node, theme.TEXT)
        painter.setFont(small(option.font))
        draw_text(painter, QRect(text.right() + 12, text.top(), box.right() - text.right() - 12,
                                 text.height()), section.summary, theme.TEXT_SECONDARY)

    def layout(self, rect: QRect) -> dict[str, QRect]:
        """Riquadri della scheda: le righe hanno altezza fissa e non si sovrappongono."""
        box = rect.adjusted(0, 0, -GAP, -GAP)
        if self.view.mode == "grid":
            return self._card_layout(box)
        inner = box.adjusted(12, 10, -12, -10)
        side = min(inner.height(), theme.px(44 * max(100, self.view.scale) // 100))
        picture = QRect(inner.left(), inner.top() + (inner.height() - side) // 2, side, side)
        left, width = picture.right() + 13, inner.right() - picture.right() - 13
        rows = theme.px(20) + 2 + theme.px(17) + 5 + theme.px(22)
        top = inner.top() + max(0, (inner.height() - rows) // 2)
        star = theme.px(16)
        corner = QRect(box.right() - 9 - star, box.top() + 8, star, star)
        title = QRect(left, top, min(width, corner.left() - 6 - left), theme.px(20))
        detail = QRect(left, title.bottom() + 3, width, theme.px(17))
        tags = QRect(left, detail.bottom() + 6, width, theme.px(22))
        play = min(side, theme.px(34))
        button_ = QRect(picture.center().x() - play // 2 + 1, picture.center().y() - play // 2 + 1,
                        play, play)
        return {"box": box, "picture": picture, "title": title, "detail": detail, "tags": tags,
                "star": corner.adjusted(-3, -3, 3, 3), "play": button_}

    def _card_layout(self, box: QRect) -> dict[str, QRect]:
        """Griglia: immagine larga in alto, testo sotto."""
        picture = box.adjusted(6, 6, -6, -theme.px(CARD_TEXT))
        left, width = box.left() + 10, box.width() - 20
        star = theme.px(18)
        corner = QRect(picture.right() - 6 - star, picture.top() + 6, star, star)
        title = QRect(left, picture.bottom() + 7, width, theme.px(20))
        detail = QRect(left, title.bottom() + 2, width, theme.px(17))
        tags = QRect(left, detail.bottom() + 5, width, theme.px(22))
        play = min(picture.height() - 8, theme.px(44))
        button_ = QRect(picture.center().x() - play // 2, picture.center().y() - play // 2,
                        play, play)
        return {"box": box, "picture": picture, "title": title, "detail": detail, "tags": tags,
                "star": corner.adjusted(-4, -4, 4, 4), "play": button_}

    def hit(self, rect: QRect, tile: Tile, point) -> str:
        """Cosa c'è sotto il puntatore: "star", "play", un'etichetta, oppure niente."""
        if tile.kind == MORE:
            return ""
        parts = self.layout(rect)
        if parts["star"].contains(point):
            return "star"
        if parts["picture"].contains(point):
            return "play"
        metrics = QFontMetrics(small(self.view.font()))
        tag = tag_at(metrics, parts["tags"], list(tile.tags), point)
        return f"tag:{tag}" if tag else ""

    def _tile(self, painter: QPainter, option, tile: Tile) -> None:
        parts = self.layout(option.rect)
        box = parts["box"]
        painter.setPen(QPen(QColor(theme.BORDER), 1))
        painter.setBrush(QColor(theme.SURFACE))
        painter.drawRoundedRect(box, 9, 9)
        draw_background(painter, option, box)
        if option.state & QStyle.StateFlag.State_Selected and option.widget.hasFocus():
            painter.setPen(QPen(QColor(theme.ACCENT), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box.adjusted(1, 1, -1, -1), 8, 8)
        picture = parts["picture"]
        side = picture.width()
        cover = self.thumbnails.get(tile.entry) if tile.entry else None
        if cover:
            draw_image(painter, picture, cover)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.SURFACE_HIGH))
            painter.drawRoundedRect(picture, 8, 8)
            size = min(side, picture.height()) // (3 if self.view.mode == "grid" else 2)
            color = theme.language_color(tile.entry.languages[0]) if (
                tile.entry and tile.entry.languages) else theme.TEXT_SECONDARY
            painter.drawPixmap(picture.center().x() - size // 2 + 1,
                               picture.center().y() - size // 2 + 1,
                               theme.pixmap(tile.icon, color, size))
        bold = QFont(option.font)
        bold.setWeight(QFont.Weight.DemiBold)
        painter.setFont(bold)
        title = parts["title"]
        if tile.kind == MORE:  # senza stella il titolo usa tutta la riga
            title = QRect(title.left(), title.top(), parts["detail"].width(), title.height())
        draw_text(painter, title, tile.title, theme.TEXT)
        painter.setFont(small(option.font))
        draw_text(painter, parts["detail"], tile.detail, theme.TEXT_SECONDARY)
        draw_tags(painter, parts["tags"], list(tile.tags))
        if tile.kind == MORE:
            return
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if tile.favorite or hovered:
            # Il preferito si vede sempre; per gli altri la stella vuota compare passandoci sopra.
            grid = self.view.mode == "grid"
            star = parts["star"].adjusted(*(4, 4, -4, -4) if grid else (3, 3, -3, -3))
            if grid:  # sopra un'immagine chiara la stella deve restare leggibile
                disc = QColor(theme.SURFACE)
                disc.setAlpha(200)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(disc)
                painter.drawEllipse(star.adjusted(-4, -4, 4, 4))
            painter.drawPixmap(star, theme.pixmap(
                "star-filled" if tile.favorite else "star",
                theme.ACCENT if tile.favorite else theme.TEXT_SECONDARY, star.width()))
        if hovered:
            self._play(painter, picture, parts["play"], tile)

    def _play(self, painter: QPainter, picture: QRect, area: QRect, tile: Tile) -> None:
        """Pulsante sopra l'immagine: avvia il progetto o apre il servizio."""
        shade = QColor(theme.SURFACE)
        shade.setAlpha(150)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(shade)
        painter.drawRoundedRect(picture, 8, 8)
        painter.setBrush(QColor(theme.ACCENT))
        painter.drawEllipse(area)
        size = area.width() * 9 // 20
        icon = "log" if tile.running else "play-filled"
        painter.drawPixmap(area.center().x() - size // 2 + (2 if not tile.running else 1),
                           area.center().y() - size // 2 + 1,
                           theme.pixmap(icon, theme.ON_ACCENT, size))


class Tiles(QListWidget):
    """Intestazioni a tutta larghezza e schede che vanno a capo, in un'unica lista."""

    zoom = Signal(int)  # Ctrl+rotellina: +1 più grandi, -1 più piccole
    tag_clicked = Signal(str)
    star_clicked = Signal(object)  # Tile
    play_clicked = Signal(object)  # Tile, già diventata quella scelta

    def __init__(self, thumbnails: Thumbnails):
        super().__init__()
        self.scale = 100
        self.mode = "compact"  # list: una colonna; compact: schede piccole; grid: con immagine
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(False)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        # Riferimento tenuto: altrimenti Python lo libera mentre Qt lo usa ancora.
        self.delegate = TileDelegate(self, thumbnails)
        self.setItemDelegate(self.delegate)
        thumbnails.ready.connect(self.viewport().update)

    def inner_width(self) -> int:
        # Qt tiene da parte la barra di scorrimento anche quando non serve: va tolta la sua
        # misura vera, altrimenti l'ultima scheda va a capo e lascia un vuoto a destra.
        bar = self.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, self)
        return max(theme.px(TILE_WIDTH), self.viewport().width() - bar - 4)

    def columns(self) -> int:
        if self.mode == "list":
            return 1
        base = CARD_WIDTH if self.mode == "grid" else TILE_WIDTH
        return max(1, (self.inner_width() + GAP) // (theme.px(base * self.scale // 100) + GAP))

    def tile_height(self) -> int:
        if self.mode == "grid":
            # Immagine 16:10 sopra il testo, come le schede della libreria.
            return round((self.tile_width() - GAP - 12) * 0.62) + theme.px(CARD_TEXT) + GAP + 6
        # Altezza meno che proporzionale: il testo non cresce con la scheda.
        return theme.px(round(TILE_HEIGHT * max(1.0, self.scale / 100) ** 0.5))

    def set_scale(self, scale: int) -> None:
        self.scale = scale
        self.doItemsLayout()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.doItemsLayout()

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom.emit(1 if event.angleDelta().y() > 0 else -1)
            return
        super().wheelEvent(event)

    def under(self, point) -> tuple[str, Tile | None, QListWidgetItem | None]:
        index = self.indexAt(point)
        tile = index.data(DATA) if index.isValid() else None
        if not isinstance(tile, Tile):
            return "", None, None
        return self.delegate.hit(self.visualRect(index), tile, point), tile, self.item(index.row())

    def tag_under(self, point) -> str:
        part = self.under(point)[0]
        return part[4:] if part.startswith("tag:") else ""

    def mousePressEvent(self, event) -> None:
        self.consumed = False
        part, tile, item = self.under(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and part:
            # Etichetta, stella e pulsante fanno solo la loro cosa: la scheda non si apre.
            self.consumed = True
            if part == "star":
                self.star_clicked.emit(tile)
            elif part == "play":
                self.setCurrentItem(item)
                self.play_clicked.emit(tile)
            else:
                self.tag_clicked.emit(part[4:])
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if getattr(self, "consumed", False):
            self.consumed = False  # senza, Qt segnalerebbe un clic sulla scheda
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self.under(event.position().toPoint())[0]:
            self.consumed = True  # doppio clic sulla stella: non deve anche avviare
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event) -> None:
        part, tile, _ = self.under(event.position().toPoint())
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if part else Qt.CursorShape.ArrowCursor)
        if part == "star":
            tip = tr("Togli dai preferiti") if tile.favorite else tr("Aggiungi ai preferiti")
        elif part == "play":
            tip = tile.action()
        else:
            tip = tr("Mostra: {0}", tr(part[4:])) if part else ""
        self.setToolTip(tip)
        super().mouseMoveEvent(event)

    def tile_width(self) -> int:
        # Nemmeno un pixel oltre la larghezza utile: la scheda in più andrebbe a capo.
        return self.inner_width() // self.columns()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.doItemsLayout()  # le misure delle schede dipendono dalla larghezza

    def selectable(self) -> list[int]:
        return [row for row in range(self.count()) if isinstance(self.item(row).data(DATA), Tile)]

    def step(self, rows: int) -> None:
        """Dalla ricerca: una riga di schede alla volta, saltando le intestazioni."""
        rows_ = self.selectable()
        if not rows_:
            return
        current = self.currentRow()
        if current not in rows_:
            self.setCurrentRow(rows_[0])
            return
        position = rows_.index(current) + rows * self.columns()
        self.setCurrentRow(rows_[max(0, min(position, len(rows_) - 1))])


class OverviewPage(QWidget):
    """Filtri in alto, poi un blocco per ogni nodo attivo."""

    filters_changed = Signal()
    resized = Signal(int)  # +1 schede più grandi, -1 più piccole
    selected = Signal()
    menu = Signal(object)  # posizione del clic destro nella lista

    def __init__(self, thumbnails: Thumbnails, configure, toggle_sidebar, toggle_detail,
                 show_orders, choose_mode=None):
        super().__init__()
        self.kind, self.node = "", ""
        self.expanded = False  # sezione con tutti i progetti
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(6)
        # I filtri vanno a capo: con finestra stretta o testo grande nessuno viene tagliato.
        chips = QWidget(objectName="scroll")
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        chips.setSizePolicy(policy)
        self.node_row = Flow(chips)
        self.kind_buttons = self._chips(self.node_row, KINDS, self.kind, self.set_kind, tr("Mostra"),
                                        KIND_ICONS)
        gap = QWidget(objectName="scroll")
        gap.setFixedSize(8, 1)
        self.node_row.addWidget(gap)
        top.addWidget(chips, 1)
        self.tools: list[QWidget] = []  # in fondo ai filtri: vanno a capo con loro
        self.node_group = QButtonGroup(self)
        self.node_buttons: dict[str, QWidget] = {}
        self.smaller = button("", lambda: self.zoom(-1), name="mode")
        self.bigger = button("", lambda: self.zoom(1), name="mode")
        for widget, icon, label in ((self.smaller, "minus", tr("Schede più piccole")),
                                    (self.bigger, "plus", tr("Schede più grandi"))):
            set_icon(widget, icon)
            widget.setAccessibleName(label)
            self.tools.append(widget)
        self.order = button("", lambda: show_orders(self.order), name="mode")
        set_icon(self.order, "sort")
        self.order.setAccessibleName(tr("Ordina i progetti"))
        self.tools.append(self.order)
        # Stesse viste della libreria: una scelta sola vale per tutte le schermate.
        self.mode_buttons: dict[str, QWidget] = {}
        for mode, (icon, label) in MODES.items():
            widget = button("", lambda m=mode: choose_mode and choose_mode(m), name="mode",
                            tip=label)
            set_icon(widget, icon)
            widget.setAccessibleName(tr("Vista {0}", label))
            widget.setCheckable(True)
            self.mode_buttons[mode] = widget
            self.tools.append(widget)
        self.setup = button(tr("Rete"), configure, "sliders", "quiet", tr("Nodi approvati e condivisione"))
        self.setup.setAccessibleName(tr("Rete e condivisione"))
        self.sidebar = button("", toggle_sidebar, name="mode", tip=tr("Barra laterale"))
        set_icon(self.sidebar, "sidebar")
        self.sidebar.setAccessibleName(tr("Barra laterale"))
        self.detail = button("", toggle_detail, name="mode", tip=tr("Scheda del progetto"))
        set_icon(self.detail, "detail")
        self.detail.setAccessibleName(tr("Scheda del progetto"))
        for widget in (self.sidebar, self.detail):
            widget.setCheckable(True)
        # Raccolti per ambito: ogni gruppo va a capo intero, con uno spazio dagli altri.
        self.tools = [
            self._group(tr("Schede"), [self.smaller, self.bigger, self.order], first=True),
            self._group(tr("Vista"), list(self.mode_buttons.values())),
            self._group(tr("Rete"), [self.setup]),
            self._group(tr("Pannelli"), [self.sidebar, self.detail]),
        ]
        self._place_tools()
        box.addLayout(top)
        self.empty = plain_label()
        self.empty.setAlignment(Qt.AlignmentFlag.AlignTop)
        box.addWidget(self.empty)
        self.items = Tiles(thumbnails)
        self.items.setAccessibleName(tr("Panoramica"))
        self.items.itemActivated.connect(lambda _: self.open())
        self.items.itemClicked.connect(lambda _: self.click())
        self.items.zoom.connect(self.zoom)
        self.items.currentItemChanged.connect(lambda *_: self.selected.emit())
        self.items.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.items.customContextMenuRequested.connect(self.menu.emit)
        box.addWidget(self.items, 1)
        self.sections: list[Section] = []

    def _chips(self, row, names: dict[str, str], chosen: str, action, prefix: str, icons=None):
        group = QButtonGroup(self)
        result = {}
        for key, label in names.items():
            widget = button(label, lambda k=key: action(k), (icons or {}).get(key, ""), "chip")
            widget.setCheckable(True)
            widget.setChecked(key == chosen)
            widget.setAccessibleName(f"{prefix} {label.lower()}")
            group.addButton(widget)
            row.addWidget(widget)
            result[key] = widget
        return result

    def _group(self, name: str, widgets: list[QWidget], first: bool = False) -> QWidget:
        holder = QWidget(objectName="scroll")
        holder.setAccessibleName(name)
        row = QHBoxLayout(holder)
        row.setContentsMargins(0 if first else 12, 0, 0, 0)
        row.setSpacing(2)
        for widget in widgets:
            row.addWidget(widget)
        return holder

    def _place_tools(self) -> None:
        """Strumenti sempre dopo i filtri dei nodi, separati da uno spazio."""
        for widget in [self.tool_gap, *self.tools] if hasattr(self, "tool_gap") else self.tools:
            self.node_row.removeWidget(widget)
        if not hasattr(self, "tool_gap"):
            self.tool_gap = QWidget(objectName="scroll")
            self.tool_gap.setFixedSize(14, 1)
        for widget in (self.tool_gap, *self.tools):
            self.node_row.addWidget(widget)
        self.node_row.invalidate()

    def zoom(self, step: int) -> None:
        self.resized.emit(step)

    def offer_scripts(self, present: bool) -> None:
        """Il filtro compare solo se nel catalogo ci sono script."""
        self.kind_buttons[SCRIPT].setVisible(present)
        if not present and self.kind == SCRIPT:
            self.kind = ""

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self.filters_changed.emit()

    def set_node(self, node: str) -> None:
        self.node = node
        self.filters_changed.emit()

    def focusables(self) -> list[QWidget]:
        chips = [w for w in self.kind_buttons.values() if not w.isHidden()]
        return [*chips, *self.node_buttons.values(), self.smaller,
                self.bigger, self.order, *self.mode_buttons.values(), self.setup, self.sidebar,
                self.detail, self.items]

    def set_mode(self, mode: str) -> None:
        self.items.set_mode(mode)
        for name, widget in self.mode_buttons.items():
            widget.setChecked(name == mode)

    def _node_chips(self, sections: list[Section]) -> None:
        names = [s.node for s in sections if s.tiles and s.machine]
        if self.node and self.node not in names:
            self.node = ""  # il nodo filtrato si è spento
        wanted = ["", *names] if len(names) > 1 else []
        if list(self.node_buttons) != wanted:
            for widget in self.node_buttons.values():
                self.node_group.removeButton(widget)
                self.node_row.removeWidget(widget)
                widget.deleteLater()
            self.node_buttons = {}
            for name in wanted:
                widget = button(name or tr("Tutti i nodi"), lambda n=name: self.set_node(n), name="chip")
                widget.setCheckable(True)
                widget.setAccessibleName(tr("Nodo {0}", name) if name else tr("Tutti i nodi"))
                self.node_group.addButton(widget)
                self.node_row.addWidget(widget)
                self.node_buttons[name] = widget
            self._place_tools()
        for name, widget in self.node_buttons.items():
            widget.setChecked(name == self.node)

    def show_sections(self, sections: list[Section], text: str, empty: str) -> None:
        current = self.current()
        self._node_chips(sections)
        for key, widget in self.kind_buttons.items():
            widget.setChecked(key == self.kind)
        self.items.clear()
        chosen = None
        for section in sections:
            # Con un nodo scelto resta anche il catalogo: i progetti sono di questo computer.
            if self.node and section.node != self.node and (
                    section.machine or self.node != sections[0].node):
                continue
            tiles = [t for t in section.tiles if keep(t, self.kind, text)]
            if not tiles:
                continue
            header = QListWidgetItem(self.items)
            header.setData(DATA, section)
            header.setFlags(Qt.ItemFlag.NoItemFlags)
            header.setData(Qt.ItemDataRole.AccessibleTextRole,
                           f"{section.node}, {section.summary}")
            for tile in tiles:
                item = QListWidgetItem(self.items)
                item.setData(DATA, tile)
                item.setData(Qt.ItemDataRole.AccessibleTextRole, ", ".join(filter(None, (
                    tile.title, *(tr(t[0]) for t in tile.tags), tile.detail, section.node))))
                if current and (tile.kind, tile.title, tile.detail) == (
                        current.kind, current.title, current.detail):
                    chosen = item
        rows = self.items.selectable()
        if chosen:
            self.items.setCurrentItem(chosen)
        elif rows:
            self.items.setCurrentRow(rows[0])
        self.items.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        self.empty.setText(tr("Nessun risultato. Prova un'altra parola o un altro filtro.")
                           if text.strip() or self.kind or self.node else empty)

    def click(self) -> None:
        """Un clic apre servizi e collegamenti; un progetto si seleziona e basta."""
        tile = self.current()
        if tile and tile.kind != PROJECT:
            tile.run()

    def select_entry(self, project_id: int) -> bool:
        for row in self.items.selectable():
            tile = self.items.item(row).data(DATA)
            if tile.entry and tile.entry.id == project_id:
                self.items.setCurrentRow(row)
                return True
        return False

    def current(self) -> Tile | None:
        item = self.items.currentItem()
        value = item.data(DATA) if item else None
        return value if isinstance(value, Tile) else None

    def open(self) -> None:
        if tile := self.current():
            tile.run()

    def step(self, rows: int) -> None:
        self.items.step(rows)
