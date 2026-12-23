"""Finestra DEV HUB: viste, ricerca, lista, dettaglio."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
from base64 import b64decode, b64encode
from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QByteArray, QDateTime, QDir, QEvent, QLocale, QPoint, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QImage, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QBoxLayout, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
    QScrollArea, QSizePolicy, QStackedWidget, QStyle, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget,
)

from devhub import autostart, diagnostics, links, paths, store, theme
from devhub.actions import NOT_IN_PALETTE, problem, readable
from devhub.catalog import Catalog, Entry, Profile
from devhub.custom import FILE, WEB, existing_path, prepare_program, start_program, web_address
from devhub.customize import CustomizeDialog
from devhub import hotkey as global_hotkey
from devhub.guide import GuideDialog
from devhub.hotkey import Hotkey, native
from devhub.i18n import qt_locale, tr
from devhub.images import (
    FILE_FILTER, STORED, Gallery, ImageDialog, Thumbnails, image_files, load, to_png,
)
from devhub.launcher import LaunchError, prepare
from devhub.network import Bridge, NetworkDialog, service_commands
from devhub.overview import (
    FAVORITE, LINK, MORE, PROJECT, RECENT, REVIEW, SCRIPT, SERVICE, OverviewPage, Section, Tile,
)
from devhub.node import VERSION, Node
from devhub.palette import Command, Palette, arrange
from devhub.preferences import CARD_STEP, ORDERS, RANGES, THEMES, Preferences
from devhub.processes import MAX_LINES, Run, Supervisor
from devhub.projectlist import MODES, ProjectList
from devhub.report import ErrorBridge, ReportDialog
from devhub.scanner import is_script, project_starts, scan
from devhub import widgets
from devhub.system import (
    MACOS, WINDOWS, login_path, open_code, open_path, open_terminal, open_url,
)
from devhub.updates import PAGE, SOURCE_COMMANDS, Updates
from devhub.widgets import (
    DATA, DATE, RUNNING, ApprovalDialog, EditDialog, Flow, NavDelegate, ProfileDialog, Reveal, Split,
    breakable, button, day,
    plain_label, project_tag, refresh_icons, set_icon,
)

DATA_DIR = paths.data_dir()

# vista: (icona, etichetta, testo quando è vuota)
VIEWS = {
    "all": ("grid", tr("Tutti"), tr("Nessun progetto trovato nelle cartelle aggiunte.")),
    "home": ("home", tr("Panoramica"), ""),
    "running": ("play", tr("In esecuzione"), tr("Nessun progetto in esecuzione.")),
    "favorites": ("star", tr("Preferiti"), tr("Aggiungi un preferito con la stella nella scheda.")),
    "recent": ("clock", tr("Recenti"), tr("Qui compaiono i progetti che apri da DEV HUB.")),
    "review": ("help", tr("Da confermare"), tr("Nessun caso dubbio.")),
    "missing": ("alert", tr("Non trovati"), tr("Tutti i percorsi sono validi.")),
    "ignored": ("ban", tr("Esclusi"), tr("Nessun progetto escluso.")),
}


class Pages(QStackedWidget):
    """Misura solo la pagina visibile: quella nascosta non deve imporre la sua altezza."""

    def sizeHint(self) -> QSize:
        return self.currentWidget().sizeHint() if self.currentWidget() else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.minimumSizeHint() if page else super().minimumSizeHint()


class ScanThread(QThread):
    scanned = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, roots: list[str], skip: tuple[str, ...], parent=None):
        super().__init__(parent)
        self.roots, self.skip = roots, skip

    def run(self) -> None:
        for root in self.roots:
            try:
                self.scanned.emit(root, scan(Path(root), skip=self.skip))
            except Exception as exc:  # una radice rotta non blocca le altre
                self.failed.emit(root, str(exc))


class Window(QMainWindow):
    scan_ended = Signal()  # tutte le cartelle lette e nel catalogo

    def __init__(self, catalog: Catalog, node: Node | None = None):
        super().__init__()
        self.catalog = catalog
        self.node = node or Node()  # fermo finché non si chiama start
        self.network_dialog: NetworkDialog | None = None
        self.bridge = Bridge(self)
        self.bridge.changed.connect(self.network_changed)
        self.node.changed = self.bridge.changed.emit
        self.preferences = Preferences.load(catalog.setting("interface"))
        self.updates = Updates(catalog, self)
        self.updates.checked.connect(self.update_checked)
        theme.apply(QApplication.instance(), self.preferences)
        self.view = "home"
        self.scan_thread: ScanThread | None = None
        self.messages: list[str] = []
        self.profiles: list[Profile] = []
        self.suggested: Profile | None = None  # comando principale trovato, non ancora salvato
        self.chosen: dict[int, int | str] = {}  # progetto: profilo scelto, id o nome se proposto
        self.logged: tuple[int, Run | None] = (0, None)
        self.tray: QSystemTrayIcon | None = None
        self.hotkey: Hotkey | None = None
        self.hotkey_error = ""
        self.background = False
        self.quitting = False
        self.restart = False  # dopo un'importazione: riapre DEV HUB
        self.errors = ErrorBridge(self)
        self.errors.failed.connect(self.show_error)
        self.error_shown = False
        self.thumbnails = Thumbnails(self)
        self.palette_window = Palette(self.commands, self.thumbnails)
        self.palette_window.grid_changed.connect(
            lambda grid: self.change_preferences(palette_view="grid" if grid else "list"))
        self.supervisor = Supervisor(self)
        self.supervisor.output.connect(self.append_log)
        self.supervisor.changed.connect(lambda _: self.refresh(self.status.text()))
        self.setWindowTitle("DEV HUB")
        self.setWindowIcon(theme.icon("command", theme.ACCENT))
        self.setAcceptDrops(True)
        self.resize(1200, 760)
        self.restoreGeometry(QByteArray(b64decode(catalog.setting("geometry"))))

        page = QWidget(objectName="page")
        self.setCentralWidget(page)
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.below = False  # scheda sotto la lista, per scelta o per mancanza di spazio
        self.sidebar = self._build_sidebar()
        self.frame = Split(self._build_main(), self.sidebar, True, "frame")
        self.frame.setHandleWidth(5)
        layout.addWidget(self.frame)
        # Le misure trascinate si salvano a movimento finito, non a ogni pixel.
        self.save_timer = QTimer(self, singleShot=True, interval=400)
        self.save_timer.timeout.connect(self.save_preferences)
        self.frame.resized.connect(lambda size: self.remember(sidebar_share=size))
        self.body.resized.connect(lambda size: self.remember(detail_share=size))
        self.list_split.resized.connect(lambda size: self.remember(log_share=size))
        self.arrange()
        self.body.installEventFilter(self)
        hints = QApplication.styleHints()
        hints.colorSchemeChanged.connect(self.follow_windows)
        hints.accessibility().contrastPreferenceChanged.connect(self.follow_windows)

        self.run_action = self._action_table()
        self.shortcuts: dict[str, QShortcut] = {}
        # Fissa: negli appunti può esserci anche del testo da incollare.
        QShortcut(QKeySequence("Ctrl+V"), self, activated=self.paste_image)
        self.update_keys()
        self.show_update_notice()
        self.palette_window.set_grid(self.preferences.palette_view == "grid")
        self.overview.items.set_scale(self.preferences.card_size)
        self.results.set_scale(self.preferences.card_size)
        self.show_limits()
        self.refresh()
        mode = self.catalog.setting("mode", "list")
        self.set_mode(mode if mode in MODES else "list")
        mode = self.catalog.setting("overview_mode", "compact")
        self.set_overview_mode(mode if mode in MODES else "compact")
        self.search.setFocus()

    # Costruzione

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget(objectName="sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        box = QVBoxLayout(sidebar)
        box.setContentsMargins(10, 18, 10, 12)
        box.setSpacing(6)
        brand = plain_label("brand", "DEV HUB")
        brand.setContentsMargins(11, 0, 0, 8)
        box.addWidget(brand)
        self.nav = QListWidget()
        self.nav.setAccessibleName(tr("Viste"))
        self.nav.setMouseTracking(True)
        self.nav_delegate = NavDelegate(self.nav)  # riferimento tenuto, come per le altre liste
        self.nav.setItemDelegate(self.nav_delegate)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.currentItemChanged.connect(self.change_view)
        box.addWidget(self.nav, 1)
        self.update_button = button("", self.show_update, "download", "quiet")
        self.update_button.hide()  # compare solo quando c'è una versione nuova
        box.addWidget(self.update_button)
        self.palette_button = button(tr("Comandi"), self.palette_window.toggle, "command", "quiet")
        self.roots_button = button(tr("Cartelle"), self.show_roots, "folder", "quiet")
        self.roots_menu = QMenu(self)
        self.rescan_button = button(tr("Riscansiona"), self.rescan, "refresh", "quiet")
        self.add_button = button(tr("Aggiungi cartella"), self.add_folder, "folder-plus")
        for widget in (self.palette_button, self.roots_button, self.rescan_button,
                       self.add_button):
            box.addWidget(widget)
        return sidebar

    def _build_main(self) -> QWidget:
        main = QWidget()
        box = QVBoxLayout(main)
        box.setContentsMargins(20, 18, 20, 12)
        box.setSpacing(12)
        self.search = QLineEdit(
            objectName="search", placeholderText=tr("Cerca per nome, per cosa fa, #etichetta o data (2025, marzo 2025)")
        )
        self.search.setAccessibleName(tr("Cerca progetti"))
        self.search.setClearButtonEnabled(True)
        self.search.findChild(QToolButton).setAccessibleName(tr("Svuota la ricerca"))
        glass = QAction(self.search)
        set_icon(glass, "search", "TEXT_SECONDARY")
        self.search.addAction(glass, QLineEdit.ActionPosition.LeadingPosition)
        for part in self.search.findChildren(QToolButton):
            part.setAccessibleName(part.accessibleName() or tr("Cerca"))
        self.search.textChanged.connect(lambda: self.fill_results())
        self.search.returnPressed.connect(self.launch)
        self.search.installEventFilter(self)
        box.addWidget(self.search)

        side = QWidget()
        side.setMinimumWidth(250)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        self.heading = plain_label("heading")
        top = QHBoxLayout()
        top.setSpacing(2)
        # Il titolo cede spazio per primo: i pulsanti non vanno mai tagliati.
        self.heading.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self.heading, 1)
        self.order_button = Reveal(tr("Ordina i progetti"), self.show_orders, "sort")
        self.order_menu = QMenu(self)
        group = QActionGroup(self)
        self.order_actions = {}
        for order, label in ORDERS.items():
            action = self.order_menu.addAction(
                label, lambda o=order: self.change_preferences(order=o))
            action.setCheckable(True)
            group.addAction(action)
            self.order_actions[order] = action
        top.addWidget(self.order_button)
        top.addSpacing(10)
        self.mode_buttons = {}
        for mode, (icon, label) in MODES.items():
            widget = Reveal(label, lambda m=mode: self.set_mode(m), icon)
            widget.setAccessibleName(tr("Vista {0}", label))
            widget.setCheckable(True)
            self.mode_buttons[mode] = widget
            top.addWidget(widget)
        top.addSpacing(6)
        self.size_buttons = []
        for icon, label, step in (("minus", tr("Schede più piccole"), -1),
                                  ("plus", tr("Schede più grandi"), 1)):
            widget = Reveal(label, lambda s=step: self.resize_cards(s), icon)
            self.size_buttons.append(widget)
            top.addWidget(widget)
        # Sempre visibili: con i pannelli nascosti si ritrova comunque tutto.
        top.addSpacing(10)
        self.sidebar_toggle = Reveal(tr("Barra laterale"), self.toggle_sidebar, "sidebar")
        self.detail_toggle = Reveal(tr("Scheda del progetto"), self.toggle_detail, "detail")
        self.customize_button = Reveal(tr("Personalizza"), self.customize, "sliders")
        for widget in (self.sidebar_toggle, self.detail_toggle, self.customize_button):
            widget.setCheckable(widget is not self.customize_button)
            top.addWidget(widget)
        library = QWidget()
        library_box = QVBoxLayout(library)
        library_box.setContentsMargins(0, 0, 0, 0)
        library_box.addLayout(top)
        self.results = ProjectList(self.thumbnails)
        self.results.customContextMenuRequested.connect(self.show_menu)
        self.results.zoom.connect(self.resize_cards)
        self.results.tag_clicked.connect(self.open_tag)
        self.results.currentItemChanged.connect(lambda *_: self.show_detail())
        self.results.itemActivated.connect(lambda *_: self.launch())
        self.log_panel = QWidget()
        log_box = QVBoxLayout(self.log_panel)
        log_box.setContentsMargins(0, 0, 0, 0)
        log_box.setSpacing(6)
        self.log_title = plain_label("field")
        log_box.addWidget(self.log_title)
        self.log = QPlainTextEdit(objectName="log", readOnly=True)
        self.log.setAccessibleName(tr("Registro"))
        self.log.setPlaceholderText(tr("Qui compare l'output del programma."))
        self.log.setMaximumBlockCount(MAX_LINES)
        self.log.setMinimumHeight(70)
        log_box.addWidget(self.log)
        self.log_panel.hide()
        self.results.setMinimumHeight(90)
        library_box.addWidget(self.results, 1)
        # Panoramica e libreria occupano lo stesso posto: scheda e registro restano accanto.
        self.overview = OverviewPage(self.thumbnails, self.configure_network, self.toggle_sidebar,
                                     self.toggle_detail, self.show_orders, self.set_overview_mode)
        self.overview.filters_changed.connect(self.fill_results)
        self.overview.resized.connect(self.resize_cards)
        self.overview.items.tag_clicked.connect(self.open_tag)
        self.overview.items.star_clicked.connect(self.star)
        self.overview.items.play_clicked.connect(lambda _: self.launch())
        self.overview.selected.connect(self.show_detail)
        self.overview.menu.connect(lambda position: self.show_menu(position, self.overview.items))
        self.pages = Pages()
        self.pages.currentChanged.connect(lambda _: self.pages.updateGeometry())
        self.pages.addWidget(library)
        self.pages.addWidget(self.overview)
        self.list_split = Split(self.pages, self.log_panel, True)
        self.list_split.setHandleWidth(10)
        column.addWidget(self.list_split, 1)
        self.detail = self._build_detail()
        self.body = Split(side, self.detail, True)
        self.body.setHandleWidth(14)
        box.addWidget(self.body, 1)
        self.status = plain_label("status")
        box.addWidget(self.status)
        return main

    def _build_detail(self) -> QFrame:
        frame = QFrame(objectName="detail")
        # Larghezza indipendente dal testo, altrimenti la colonna salta a ogni selezione.
        frame.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        frame.setMinimumWidth(250)
        self.detail_box = outer = QBoxLayout(QBoxLayout.Direction.TopToBottom, frame)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(12)

        content = QWidget(objectName="scroll")
        box = QVBoxLayout(content)
        box.setContentsMargins(0, 0, 4, 0)
        box.setSpacing(6)
        self.title = plain_label("title")
        self.favorite_button = button("", self.toggle_favorite, name="quiet")
        self.edit_button = button("", self.edit, name="quiet")
        set_icon(self.edit_button, "pencil")
        self.edit_button.setAccessibleName(tr("Modifica scheda"))
        header = QHBoxLayout()
        header.setSpacing(0)
        header.addWidget(self.title, 1)
        for widget in (self.favorite_button, self.edit_button):
            header.addWidget(widget, 0, Qt.AlignmentFlag.AlignTop)
        box.addLayout(header)
        self.languages = QWidget(objectName="scroll")
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.languages.setSizePolicy(policy)
        self.language_flow = Flow(self.languages)
        self.language_buttons: list[QWidget] = []
        self.language_key = None
        box.addWidget(self.languages)
        self.dates = plain_label("status")
        box.addWidget(self.dates)
        box.addSpacing(4)

        self.notice = QFrame(objectName="notice")
        notice = QVBoxLayout(self.notice)
        self.notice_text = plain_label()
        notice.addWidget(self.notice_text)
        row = QHBoxLayout()
        self.notice_yes = button("", self.notice_accept)
        self.notice_no = button("", self.notice_reject)
        row.addWidget(self.notice_yes)
        row.addWidget(self.notice_no)
        row.addStretch(1)
        notice.addLayout(row)
        box.addWidget(self.notice)

        self.gallery = Gallery(self.thumbnails, self.add_image)
        self.gallery.opened.connect(self.show_image)
        self.description = plain_label()
        self.command = plain_label("command")
        self.command.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path = plain_label()
        self.evidence = plain_label("muted")
        self.command_label = plain_label("field")
        self.command_label.setContentsMargins(0, 10, 0, 0)
        for label in (self.title, self.dates, self.description, self.command, self.path,
                      self.evidence):
            # Una parola lunghissima va a capo o si taglia: non deve allargare la scheda.
            policy = label.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
            label.setSizePolicy(policy)
        self.profile_box = QComboBox()
        self.profile_box.setAccessibleName(tr("Profilo di avvio"))
        self.profile_box.currentIndexChanged.connect(self.choose_profile)
        self.profile_row = QWidget(objectName="scroll")
        row = QHBoxLayout(self.profile_row)
        row.setContentsMargins(0, 0, 0, 0)
        self.profile_edit = button(tr("Modifica"), self.edit_profile, name="quiet", tip=tr("Modifica questo avvio"))
        self.profile_add = button(tr("Nuovo"), self.add_profile, "plus", "quiet", tr("Aggiungi un altro avvio"))
        row.addWidget(self.profile_edit)
        row.addWidget(self.profile_add)
        row.addStretch(1)
        path_label = plain_label("field", tr("Percorso"))
        evidence_label = plain_label("field", tr("Indizi trovati"))
        for label in (path_label, evidence_label):
            label.setContentsMargins(0, 10, 0, 0)
        self.sections: dict[str, QWidget] = {}
        for key, widgets in (
            ("images", (self.gallery,)), ("description", (self.description,)),
            ("launch", (self.command_label, self.profile_box, self.command, self.profile_row)),
            ("path", (path_label, self.path)), ("evidence", (evidence_label, self.evidence)),
        ):
            self.sections[key] = section = QWidget(objectName="scroll")
            section_box = QVBoxLayout(section)
            section_box.setContentsMargins(0, 0, 0, 0)
            section_box.setSpacing(6)
            for widget in widgets:
                section_box.addWidget(widget)
        self.sections_box = QVBoxLayout()
        self.sections_box.setSpacing(6)
        box.addLayout(self.sections_box)
        box.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Raggiungibile con Tab: le frecce scorrono anche senza mouse.
        scroll.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        scroll.setAccessibleName(tr("Scheda del progetto"))
        self.detail_scroll = scroll
        outer.addWidget(scroll, 1)

        self.actions_box = QWidget(objectName="scroll")
        actions = QVBoxLayout(self.actions_box)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        self.launch_button = button(tr("Avvia"), self.launch_or_stop, "play", "primary")
        self.open_button = button(tr("Cartella"), self.open_folder, "folder")
        self.terminal_button = button(tr("Terminale"), self.open_terminal, "terminal")
        self.code_button = button(tr("VS Code"), self.open_vscode, "code")
        self.log_button = button(tr("Registro"), self.toggle_log, "log")
        actions.addWidget(self.launch_button)
        self.action_buttons = {"open": self.open_button, "terminal": self.terminal_button,
                               "code": self.code_button, "log": self.log_button}
        self.actions_grid = QGridLayout()
        self.actions_grid.setSpacing(8)
        actions.addLayout(self.actions_grid)
        actions.addStretch(1)
        outer.addWidget(self.actions_box)
        return frame

    # Personalizzazione

    def arrange(self) -> None:
        """Dispone pannelli, sezioni e pulsanti secondo le preferenze."""
        chosen = self.preferences
        area = self.screen().availableGeometry()
        self.setMinimumSize(min(theme.px(860), area.width() - 20), 540)
        horizontal, vertical = Qt.Orientation.Horizontal, Qt.Orientation.Vertical
        # In proporzione alla finestra, entro limiti che la tengono leggibile.
        # Il minimo segue i contenuti: con testo grande nessun pulsante va tagliato.
        self.sidebar.setMinimumWidth(
            max(theme.px(200), self.sidebar.layout().minimumSize().width(), self._nav_width()))
        self.sidebar.setMaximumWidth(max(theme.px(480), self.sidebar.minimumWidth()))
        self.sidebar.setVisible(chosen.sidebar_visible)
        self.sidebar_toggle.setChecked(chosen.sidebar_visible)
        self.overview.sidebar.setChecked(chosen.sidebar_visible)
        self.overview.detail.setChecked(chosen.detail_visible)
        self.frame.arrange(horizontal, chosen.sidebar_side == "left", chosen.sidebar_share)
        # Anche la scheda ha il minimo dei suoi pulsanti, non un numero fisso.
        # Due colonne di pulsanti uguali: serve il doppio del più largo, più gli spazi.
        widest = max(b.minimumSizeHint().width() for b in self.action_buttons.values())
        # Le righe fisse della scheda, che cambiano con il carattere del sistema.
        rows = max(w.minimumSizeHint().width() for w in (self.gallery, self.profile_row))
        self.detail.setMinimumWidth(max(250, 2 * widest + 8 + 36 + 8, rows + 4 + 36))
        self.below = below = self._fits_below()
        self.detail.setVisible(chosen.detail_visible)
        self.detail_toggle.setChecked(chosen.detail_visible)
        self.body.arrange(vertical if below else horizontal, chosen.detail_side == "left" and not below,
                          chosen.detail_share)
        self.list_split.arrange(vertical, False, chosen.log_share)
        # Sotto la lista lo spazio è largo e basso: i pulsanti vanno di fianco.
        self.detail_box.setDirection(
            QBoxLayout.Direction.LeftToRight if below else QBoxLayout.Direction.TopToBottom)
        self.actions_box.setMaximumWidth(theme.px(280) if below else 16777215)

        for key, _ in chosen.sections:
            self.sections_box.addWidget(self.sections[key])  # se già presente, va in fondo
        for widget in self.action_buttons.values():
            self.actions_grid.removeWidget(widget)
            widget.hide()
        shown = [self.action_buttons[key] for key, visible in chosen.actions if visible]
        for position, widget in enumerate(shown):
            alone = position == len(shown) - 1 and position % 2 == 0
            self.actions_grid.addWidget(widget, position // 2, position % 2, 1, 2 if alone else 1)
            widget.show()
        self.shown_actions = shown
        self._order_focus(shown)

    def _nav_width(self) -> int:
        """Spazio per la voce più lunga della barra, con icona, numero e margini."""
        metrics = self.nav.fontMetrics()
        labels = [label for _, label, _ in VIEWS.values()]
        labels += [self.nav.item(i).data(DATA)[2] for i in range(self.nav.count())]
        bar = self.nav.style().pixelMetric(QStyle.PixelMetric.PM_ScrollBarExtent, None, self.nav)
        # icona e numero, margini di voce, lista e barra laterale, barra di scorrimento
        return (max(map(metrics.horizontalAdvance, labels)) + theme.px(16) + theme.px(30)
                + 66 + bar)

    def _fits_below(self) -> bool:
        """Con testo grande o finestra stretta due colonne taglierebbero i pulsanti."""
        return self.preferences.detail_side == "bottom" or self.body.width() < theme.px(530)

    def _order_focus(self, actions: list[QWidget]) -> None:
        """Il tasto Tab segue l'ordine visibile, non quello di costruzione."""
        chosen = self.preferences
        sidebar = [self.nav, self.palette_button, self.roots_button, self.rescan_button,
                   self.add_button]
        results = [self.order_button, *self.mode_buttons.values(), *self.size_buttons,
                   self.sidebar_toggle, self.detail_toggle,
                   self.customize_button, self.results, self.log]
        inside = {
            "images": [self.gallery.picture, self.gallery.previous, self.gallery.next,
                       self.gallery.add],
            "launch": [self.profile_box, self.profile_edit, self.profile_add],
        }
        detail = [self.detail_scroll, self.favorite_button, self.edit_button,
                  *self.language_buttons, self.notice_yes, self.notice_no]
        for key, _ in chosen.sections:
            detail += inside.get(key, [])
        detail += [self.launch_button, *actions]
        order = [self.search, *self.overview.focusables(),
                 *(detail + results if chosen.detail_side == "left" and not self.below
                   else results + detail)]
        order = sidebar + order if chosen.sidebar_side == "left" else order + sidebar
        for first, second in zip(order, order[1:]):
            QWidget.setTabOrder(first, second)

    def set_preferences(self, chosen: Preferences) -> None:
        """Applica subito, senza salvare."""
        previous, self.preferences = self.preferences, chosen
        looks = ("theme", "accent", "density", "text")
        if any(getattr(previous, n) != getattr(chosen, n) for n in looks):
            self.apply_theme()
        if self.background and previous.global_key != chosen.global_key:
            self.activate_hotkey()
        self.update_keys()
        self.palette_window.set_grid(chosen.palette_view == "grid")
        self.overview.items.set_scale(chosen.card_size)
        self.results.set_scale(chosen.card_size)
        self.show_limits()
        self.arrange()
        if previous.update_check != chosen.update_check:
            self.show_update_notice()
        self.refresh(self.status.text())

    def _action_table(self) -> dict:
        """Che cosa fa ogni comando di DEV HUB."""
        return {
            "present": self.present,
            "home": lambda: self.go("home"),
            # Le voci doppie sono nascoste: i comandi portano ai filtri della Panoramica.
            **{kind: lambda k=kind: self.show_filter(k) for kind in (FAVORITE, RECENT)},
            "scripts": lambda: self.show_filter(SCRIPT),
            "all": self.show_all_projects,
            "network": self.configure_network, "guide": self.show_guide, "update": self.check_updates,
            "export": self.export_data, "import": self.import_data,
            "diagnostics": self.show_diagnostics,
            "rescan": self.rescan, "add_folder": self.add_folder, "customize": self.customize,
            "quit": self.quit, "palette": self.palette_window.toggle,
            "search": self.focus_search, "launch": self.launch, "folder": self.open_folder,
            "terminal": self.open_terminal, "code": self.open_vscode,
            "favorite": self.toggle_favorite, "edit": self.edit, "add_image": self.add_image,
            "image": lambda: self.show_image(self.gallery.index), "log": self.toggle_log,
            **{mode: lambda m=mode: self.choose_mode(m) for mode in MODES},
            **{f"order_{name}": lambda o=name: self.change_preferences(order=o)
               for name in ORDERS},
            "sidebar": self.toggle_sidebar, "detail": self.toggle_detail,
            "bigger": lambda: self.resize_cards(1), "smaller": lambda: self.resize_cards(-1),
            **{f"theme_{name}": lambda t=name: self.change_preferences(theme=t)
               for name in THEMES},
        }

    def _from_palette(self, name: str):
        """Il comando, con la finestra in primo piano se il suo effetto si vede lì."""
        if name not in self.run_action:
            return lambda: self.run_custom(name)
        run = self.run_action[name]
        if name in ("rescan", "quit"):
            return run
        return lambda: (self.present(), run())

    def run_custom(self, name: str) -> None:
        """Esegue un comando dell'utente; i programmi solo dopo l'approvazione."""
        custom = next((c for c in self.preferences.custom if c.id == name), None)
        if custom is None:
            return
        try:
            if custom.kind == WEB:
                if not open_url(web_address(custom.target)):
                    raise LaunchError(tr("Nessun browser disponibile."))
            elif custom.kind == FILE:
                open_path(existing_path(custom.target))
            elif not self._start_approved(custom):
                return
        except (LaunchError, OSError) as exc:
            self.present()
            self.status.setText(tr("{0} non riuscito. {1}", custom.name, exc))
            return
        self.status.setText(tr("{0} avviato.", custom.name))

    def _start_approved(self, custom) -> bool:
        approved = json.loads(self.catalog.setting("approved_commands", "{}"))
        launch = prepare_program(custom)
        if launch.fingerprint != approved.get(custom.id):
            self.present()
            if not self.ask_approval(custom.name, launch, custom.id in approved):
                return False
            current = {c.id for c in self.preferences.custom}
            approved = {k: v for k, v in approved.items() if k in current}
            approved[custom.id] = launch.fingerprint
            self.catalog.set_setting("approved_commands", json.dumps(approved))
            # Lo script può essere cambiato mentre la richiesta era aperta.
            launch = prepare_program(custom)
            if launch.fingerprint != approved[custom.id]:
                raise LaunchError(tr("Lo script è cambiato durante l'approvazione. Riprova."))
        start_program(launch)
        return True

    def ask_approval(self, title: str, launch, changed: bool) -> bool:
        dialog = ApprovalDialog(title, launch, changed, self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        dialog.deleteLater()
        return accepted

    def with_key(self, text: str, name: str) -> str:
        key = readable(self.keys[name])
        return f"{text} ({key})" if key else text

    def update_keys(self) -> None:
        """Scorciatoie attive e suggerimenti che le citano."""
        chosen = self.preferences
        self.keys = chosen.shortcuts()
        for name in self.shortcuts.keys() - self.keys.keys():
            self.shortcuts.pop(name).deleteLater()  # comando eliminato
        for name, key in self.keys.items():
            if name not in self.shortcuts:
                run = self.run_action.get(name) or (lambda n=name: self.run_custom(n))
                self.shortcuts[name] = QShortcut(QKeySequence(), self, activated=run)
            self.shortcuts[name].setKey(QKeySequence(key))
        for widget, text, name in (
            (self.rescan_button, tr("Riscansiona le cartelle"), "rescan"),
            (self.search, tr("Cerca progetti"), "search"),
            *((place.mode_buttons[mode], label, mode) for mode, (_, label) in MODES.items()
              for place in (self, self.overview)),
            *((widget, tr("Barra laterale"), "sidebar")
              for widget in (self.sidebar_toggle, self.overview.sidebar)),
            *((widget, tr("Scheda del progetto"), "detail")
              for widget in (self.detail_toggle, self.overview.detail)),
            (self.customize_button, tr("Personalizza"), "customize"),
            (self.edit_button, tr("Modifica scheda"), "edit"),
            (self.open_button, tr("Apri la cartella"), "folder"),
            (self.terminal_button, tr("Apri il terminale"), "terminal"),
            (self.code_button, tr("Apri in VS Code"), "code"),
            (self.log_button, tr("Mostra o nascondi il registro"), "log"),
            (self.gallery.picture, tr("Ingrandisci"), "image"),
        ):
            widget.setToolTip(self.with_key(text, name))
        tip = self.with_key(tr("Palette dei comandi"), "palette")
        if self.hotkey:
            tip += tr(", da ogni programma {0}", readable(chosen.global_key))
        self.palette_button.setToolTip(tip)

    def apply_theme(self) -> None:
        theme.apply(QApplication.instance(), self.preferences)
        for window in (self, self.palette_window):
            refresh_icons(window)
        self.setWindowIcon(theme.icon("command", theme.ACCENT))
        QApplication.instance().setWindowIcon(self.windowIcon())
        if self.tray:
            self.tray.setIcon(self.windowIcon())
        self.results.set_mode(self.results.mode)  # altezza di righe e schede

    def follow_windows(self) -> None:
        # In differita: applicare il tema può a sua volta emettere il segnale.
        if self.preferences.theme == "system":
            QTimer.singleShot(0, self._follow)

    def _follow(self) -> None:
        if self.preferences.theme != "system":
            return
        if theme.resolve(QApplication.instance(), "system") != theme.NAME:
            self.apply_theme()
            self.refresh(self.status.text())

    def save_preferences(self) -> None:
        self.save_timer.stop()
        self.catalog.set_setting("interface", self.preferences.dump())

    def remember(self, **changes) -> None:
        self.preferences = replace(self.preferences, **changes)
        self.save_timer.start()

    def change_preferences(self, **changes) -> None:
        self.set_preferences(replace(self.preferences, **changes))
        self.save_preferences()

    def show_limits(self) -> None:
        """Alla misura minima o massima il pulsante che non farebbe nulla si spegne."""
        low, high = RANGES["card_size"]
        size = self.preferences.card_size
        for widget in (self.size_buttons[0], self.overview.smaller):
            widget.setEnabled(size > low)
        for widget in (self.size_buttons[1], self.overview.bigger):
            widget.setEnabled(size < high)

    def resize_cards(self, step: int) -> None:
        low, high = RANGES["card_size"]
        size = max(low, min(self.preferences.card_size + step * CARD_STEP, high))
        if size != self.preferences.card_size:
            self.change_preferences(card_size=size)
        self.status.setText(tr("Schede al {0}%.", size))

    def toggle_sidebar(self) -> None:
        self._toggle("sidebar_visible", self.sidebar)

    def toggle_detail(self) -> None:
        self._toggle("detail_visible", self.detail)

    def _toggle(self, name: str, panel: QWidget) -> None:
        focus = QApplication.focusWidget()
        inside = focus is not None and panel.isAncestorOf(focus)
        self.change_preferences(**{name: not getattr(self.preferences, name)})
        if inside:
            self.results.setFocus()  # il focus non deve restare su una parte nascosta

    def customize(self) -> None:
        if self.save_timer.isActive():
            self.save_preferences()  # altrimenti salverebbe un'anteprima
        before = self.preferences
        dialog = CustomizeDialog(before, self, lambda: self.hotkey_error, (
            (tr("Esporta"), self.export_data),
            (tr("Importa"), lambda: self.import_data(dialog.reject)),
            (tr("Apri la cartella"), self.open_data)))
        dialog.changed.connect(self.set_preferences)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.save_preferences()
            self.status.setText(tr("Impostazioni salvate."))
            if dialog.autostart.isChecked() != autostart.enabled():
                try:
                    autostart.set_enabled(dialog.autostart.isChecked())
                except OSError as exc:
                    self.status.setText(tr("Avvio automatico non modificato. {0}", exc))
            for place, box in dialog.links.items():
                if box.isChecked() != links.exists(place):
                    try:
                        links.set_present(place, box.isChecked(), self.icon_file())
                    except OSError as exc:
                        self.status.setText(f"{links.PLACES[place]}: {exc}")
            if self.preferences.skip != before.skip:
                self.rescan()
        elif self.preferences != before:
            self.set_preferences(before)
        dialog.deleteLater()

    # Aggiornamento

    def refresh(self, message: str = "") -> None:
        """Rilegge il catalogo mantenendo vista e selezione."""
        self.fill_nav()
        roots = self.catalog.roots()
        self.roots_menu.clear()
        for root in roots:
            self.roots_menu.addAction(
                tr("Togli {0}", root).replace("&", "&&"), lambda r=root: self.remove_root(r)
            )
        busy = self.scan_thread is not None
        self.roots_button.setEnabled(bool(roots) and not busy)
        self.rescan_button.setEnabled(bool(roots) and not busy)
        self.add_button.setEnabled(not busy)
        self.status.setText(tr("Scansione in corso") if busy else message)
        self.fill_results()

    def fill_nav(self) -> None:
        views, languages = self.catalog.counts()
        views["running"] = len(self.running_projects())
        views["home"] = len(self.node.offers)
        if self.view not in {*views, *(f"lang:{name}" for name, _ in languages)}:
            self.view = "home"
        self.nav.blockSignals(True)
        self.nav.clear()
        listed = {view for view, _ in self.preferences.nav}
        if self.view in VIEWS and self.view not in listed:
            # Vista fuori dalla barra: resta segnata, altrimenti il focus ne sceglierebbe un'altra.
            icon, label, _ = VIEWS[self.view]
            self._add_nav(self.view, icon, label, views[self.view])
        for view, visible in self.preferences.nav:
            if view == "languages":
                shown = [pair for pair in languages if visible or self.view == f"lang:{pair[0]}"]
                if shown:
                    self._add_nav("", "", tr("Linguaggi"), 0)
                for name, count in shown:
                    self._add_nav(f"lang:{name}", "code", name, count)
                continue
            if not visible and view != self.view:
                continue
            icon, label, _ = VIEWS[view]
            # Le viste eccezionali compaiono solo quando contengono qualcosa.
            if (view in ("running", "review", "missing", "ignored")
                    and not views[view] and view != self.view):
                continue
            self._add_nav(view, icon, label, views[view])
        self.nav.blockSignals(False)

    def _add_nav(self, view: str, icon: str, label: str, count: int) -> None:
        item = QListWidgetItem(self.nav)
        item.setData(DATA, (view, icon, label, count))
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{label}, {count}" if view else label)
        if not view:
            item.setFlags(Qt.ItemFlag.NoItemFlags)
        elif view == self.view:
            self.nav.setCurrentItem(item)

    def fill_results(self) -> None:
        order = tr("Ordine: {0}", ORDERS[self.preferences.order].lower())
        for widget in (self.order_button, self.overview.order):
            if widget.text() != order:
                widget.setText(order)
                widget.setAccessibleDescription(order)
        home = self.view == "home"
        self.pages.setCurrentWidget(self.overview if home else self.pages.widget(0))
        if home:
            focus = self.overview.focusables()
            self.overview.show_sections(self.node_sections(), self.search.text(), self.empty_reason())
            if focus != self.overview.focusables():
                self._order_focus(self.shown_actions)  # sono cambiati i nodi nei filtri
            self.heading.setText(tr("Panoramica"))
            self.show_detail()
            return
        current = self.selected()
        running = self.running_projects()
        entries = self.catalog.search(
            self.search.text(), "all" if self.view == "running" else self.view,
            self.preferences.order, running,
        )
        order = self.preferences.order
        self.order_actions[order].setChecked(True)
        if self.view == "running":
            entries = [e for e in entries if e.id in running]
        self.results.blockSignals(True)
        self.results.clear()
        row = 0
        for position, entry in enumerate(entries):
            item = QListWidgetItem(self.results)
            item.setData(DATA, entry)
            item.setData(RUNNING, entry.id in running)
            if order != "name":
                when = entry.modified if order == "modified" else entry.created
                item.setData(DATE, day(when, "MMM yyyy"))
            tag, _ = project_tag(entry, entry.id in running)
            spoken = ", ".join(filter(None, (entry.name, tag, entry.description)))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, spoken)
            if current and entry.id == current.id and self.sender() is not self.search:
                row = position  # digitando vince il risultato migliore, altrimenti la selezione
        self.results.setCurrentRow(row if entries else -1)
        self.results.blockSignals(False)
        label = self.view[5:] if self.view.startswith("lang:") else VIEWS[self.view][1]
        self.heading.setText(f"{label}: {len(entries)}")
        self.show_detail()

    def choose_mode(self, mode: str) -> None:
        """Da tastiera e palette: la vista della schermata aperta."""
        if self.view == "home":
            self.set_overview_mode(mode)
        else:
            self.set_mode(mode)

    def set_overview_mode(self, mode: str) -> None:
        """Panoramica: la sua vista è separata, così parte a schede anche con la libreria a elenco."""
        self.overview.set_mode(mode)
        if self.catalog.setting("overview_mode", "compact") != mode:
            self.catalog.set_setting("overview_mode", mode)

    def set_mode(self, mode: str) -> None:
        self.results.set_mode(mode)
        for name, widget in self.mode_buttons.items():
            widget.setChecked(name == mode)
        for widget in getattr(self, "size_buttons", ()):
            widget.setVisible(mode == "grid")  # le righe dell'elenco non cambiano misura
        if self.catalog.setting("mode", "list") != mode:
            self.catalog.set_setting("mode", mode)

    def change_view(self, item, _=None) -> None:
        if item and item.data(DATA)[0]:
            self.view = item.data(DATA)[0]
            self.fill_results()

    def selected(self) -> Entry | None:
        if self.view == "home":
            tile = self.overview.current()
            return tile.entry if tile else None
        item = self.results.currentItem()
        return item.data(DATA) if item else None

    def show_detail(self) -> None:
        entry = self.selected()
        for widget in (self.actions_box, self.languages, self.dates, self.favorite_button,
                       self.edit_button):
            widget.setVisible(entry is not None)
        for key, visible in self.preferences.sections:
            # Senza progetto la descrizione spiega perché la lista è vuota.
            self.sections[key].setVisible(visible if entry else key == "description")
        self.notice.setVisible(False)
        self.show_launch(entry)
        self.gallery.show_entry(entry)
        if entry is None:
            self._show_empty()
            return
        self.title.setText(breakable(entry.name))
        self.show_languages(entry.languages)
        created, modified = day(entry.created), day(entry.modified)
        self.dates.setText(". ".join(filter(None, (
            created and tr("Creato il {0}", created), modified and tr("Modificato il {0}", modified)))))
        self.dates.setVisible(bool(self.dates.text()))
        self.description.setText(entry.description or tr("Nessuna descrizione. Aggiungila con la matita."))
        # Spazi a larghezza zero: il percorso va a capo dopo ogni barra senza essere tagliato.
        self.path.setText(breakable(entry.path))
        self.evidence.setText(", ".join(map(evidence, entry.evidence)) + tr(". Totale {0}.", entry.score))
        for widget in (self.open_button, self.terminal_button, self.code_button):
            widget.setEnabled(not entry.missing)
        self.favorite_button.setAccessibleName(
            tr("Togli dai preferiti") if entry.favorite else tr("Aggiungi ai preferiti")
        )
        self.favorite_button.setToolTip(
            self.with_key(tr("Togli dai preferiti") if entry.favorite else tr("Aggiungi ai preferiti"),
                          "favorite")
        )
        set_icon(self.favorite_button, *(
            ("star-filled", "ACCENT") if entry.favorite else ("star", "TEXT")))
        if entry.missing:
            self._show_notice(tr("La cartella non è più in questo percorso."),
                              tr("Ricollega"), tr("Rimuovi voce"))
        elif entry.ignored:
            self._show_notice(tr("Escluso dal catalogo. I file sono intatti."), tr("Ripristina"), "")
        elif not entry.confirmed:
            self._show_notice(tr("Pochi indizi: è un tuo progetto?"), tr("Sì, conferma"), tr("No, escludi"))

    def show_languages(self, languages: tuple[str, ...]) -> None:
        """Un pulsante per linguaggio: mostra tutti i progetti che lo usano."""
        self.languages.setVisible(bool(languages))
        key = (languages, theme.NAME, theme.SCALE)
        if key == self.language_key:
            return
        self.language_key = key
        while item := self.language_flow.takeAt(0):
            item.widget().hide()
            item.widget().deleteLater()
        self.language_buttons = []
        for name in languages:
            widget = button(name, lambda n=name: self.go(f"lang:{n}"), name="tag",
                            tip=tr("Mostra i progetti {0}", name))
            widget.setIcon(theme.icon("dot", theme.language_color(name)))
            widget.setIconSize(QSize(theme.px(10), theme.px(10)))
            widget.setAccessibleName(tr("{0}, mostra i progetti", name))
            self.language_flow.addWidget(widget)
            self.language_buttons.append(widget)
        self.language_flow.invalidate()
        self._order_focus(self.shown_actions)

    def show_orders(self, anchor: QWidget | None = None) -> None:
        anchor = anchor or self.order_button
        self.order_menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height())))

    def show_launch(self, entry: Entry | None) -> None:
        self.profiles = self.catalog.profiles(entry) if entry else []
        self.suggested = next((p for p in self.profiles if not p.id), None)
        if entry and not entry.missing and Path(entry.path).is_dir():
            # Anche gli script del progetto: solo proposti, ognuno chiede la sua approvazione.
            known = {p.command for p in self.profiles}
            self.profiles += [Profile(0, entry.id, name, command)
                              for name, command in project_starts(Path(entry.path))
                              if command not in known]
        ids = [p.id or p.name for p in self.profiles]
        chosen = self.chosen.get(entry.id) if entry else None
        self.profile_box.blockSignals(True)
        self.profile_box.clear()
        self.profile_box.addItems([p.name for p in self.profiles])
        self.profile_box.setCurrentIndex(ids.index(chosen) if chosen in ids else 0)
        self.profile_box.blockSignals(False)
        self.profile_box.setVisible(len(self.profiles) > 1)

        profile, run = self.profile(), self.current_run()
        running = bool(run and run.running)
        self.command.setVisible(profile is not None)
        self.profile_edit.setVisible(profile is not None)
        self.profile_edit.setEnabled(not running)
        if profile:
            self.command.setText(profile.command)
            if run:
                text = run.status()
            else:
                text = tr("Avvio") if profile.id else tr("Avvio suggerito, da approvare")
        else:
            text = tr("Nessun comando di avvio")
        self.command_label.setText(text)

        if running:
            text, icon, name = tr(" Ferma"), "stop", ""
            tip = tr("Chiude subito il programma: i dati non salvati si perdono")
        elif profile:
            text, icon, name, tip = tr(" Avvia"), "play", "primary", tr("Invio")
        else:
            text, icon, name, tip = tr(" Configura avvio"), "plus", "primary", tr("Invio")
        self.launch_button.setText(text)
        self.launch_button.setToolTip(tip)
        set_icon(self.launch_button, icon, "ON_ACCENT" if name else "TEXT")
        if self.launch_button.objectName() != name:
            self.launch_button.setObjectName(name)
            self.launch_button.style().unpolish(self.launch_button)
            self.launch_button.style().polish(self.launch_button)
        self.launch_button.setEnabled(
            running or bool(entry and not entry.missing and not entry.ignored)
        )
        self.sync_log()

    def _show_notice(self, text: str, yes: str, no: str) -> None:
        self.notice_text.setText(text)
        self.notice_yes.setText(yes)
        self.notice_no.setText(no)
        self.notice_no.setVisible(bool(no))
        self.notice.setVisible(True)

    def _show_empty(self) -> None:
        if not self.catalog.roots():
            title, text = tr("Catalogo vuoto"), (
                tr("Aggiungi la cartella che contiene i tuoi progetti. "
                "DEV HUB la legge senza modificarla.")
            )
        elif self.search.text():
            title, text = tr("Nessun risultato"), tr("Prova un'altra parola o cambia vista.")
        else:
            title, text = tr("Niente da mostrare"), VIEWS.get(self.view, VIEWS["all"])[2]
        if self.view == "home":
            tile = self.overview.current()
            title, text = (tile.title, tile.about) if tile else (
                tr("Panoramica"), tr("Seleziona un progetto per vederne la scheda."))
        self.title.setText(title)
        self.description.setText(text)

    # Avvio

    def profile(self) -> Profile | None:
        index = self.profile_box.currentIndex()
        return self.profiles[index] if 0 <= index < len(self.profiles) else None

    def current_run(self) -> Run | None:
        profile = self.profile()
        return self.supervisor.runs.get(profile.id) if profile and profile.id else None

    def running_projects(self) -> set[int]:
        return {run.project_id for run in self.supervisor.active()}

    def choose_profile(self, _: int) -> None:
        entry, profile = self.selected(), self.profile()
        if entry and profile:
            self.chosen[entry.id] = profile.id or profile.name
            self.show_launch(entry)

    def launch_or_stop(self) -> None:
        run = self.current_run()
        if run and run.running:
            self.supervisor.stop(self.profile().id)
        else:
            self.launch()

    def launch(self) -> None:
        """Avvia il profilo scelto; se è già attivo mostra soltanto il registro."""
        tile = self.overview.current() if self.view == "home" else None
        if tile and tile.kind != PROJECT:
            tile.run()  # servizio o collegamento; un progetto prosegue qui sotto
            return
        entry, profile, run = self.selected(), self.profile(), self.current_run()
        if entry is None or entry.missing or entry.ignored:
            return
        if run and run.running:
            self.show_log()
            return
        if profile is None:
            self.present()
            self.add_profile()
            return
        try:
            launch = prepare(entry.path, profile.command, profile.cwd, profile.mode)
            if launch.fingerprint != profile.approved:
                self.present()
                if not self.ask_approval(entry.name, launch, bool(profile.approved)):
                    return
                self._keep_suggested(profile)
                profile = self.catalog.save_profile(
                    replace(profile, approved=launch.fingerprint)
                )
                self.chosen[entry.id] = profile.id
                # I file possono essere cambiati mentre la richiesta era aperta.
                launch = prepare(entry.path, profile.command, profile.cwd, profile.mode)
                if launch.fingerprint != profile.approved:
                    raise LaunchError(tr("Lo script è cambiato durante l'approvazione. Riprova."))
            self.supervisor.start(entry.id, profile.id, launch)
        except (LaunchError, OSError) as exc:
            self.present()
            self.refresh(tr("Avvio non riuscito. {0}", exc))
            return
        self.catalog.mark_opened(entry.id)
        self.refresh(tr("{0} avviato.", entry.name))
        if self.current_run():
            self.show_log()

    def add_profile(self) -> None:
        if entry := self.selected():
            self._profile_dialog(Profile(0, entry.id, "", ""))

    def edit_profile(self) -> None:
        if profile := self.profile():
            self._profile_dialog(profile)

    def _keep_suggested(self, profile: Profile) -> None:
        """Il primo profilo salvato non deve far sparire il comando suggerito, se è un altro."""
        if self.suggested and not profile.id and profile != self.suggested:
            self.catalog.save_profile(self.suggested)

    def _profile_dialog(self, profile: Profile) -> None:
        dialog = ProfileDialog(profile, self)
        outcome = dialog.exec()
        edited = dialog.result_for(profile)
        dialog.deleteLater()
        if outcome == ProfileDialog.DELETE:
            self.catalog.delete_profile(profile.id)
            self.supervisor.clear_finished()
            self.refresh(tr("Profilo eliminato."))
        elif outcome == QDialog.DialogCode.Accepted:
            if not edited.command:
                self.status.setText(tr("Profilo non salvato: manca il comando."))
                return
            self._keep_suggested(profile)
            saved = self.catalog.save_profile(edited)
            self.chosen[saved.project_id] = saved.id
            self.refresh(tr("Profilo salvato."))

    # Registro

    def toggle_log(self) -> None:
        if self.log_panel.isVisible():
            self.log_panel.hide()
        else:
            self.show_log()

    def show_log(self) -> None:
        self.log_panel.show()
        self.list_split.fit()
        self.sync_log()

    def sync_log(self) -> None:
        """Mostra l'output del profilo selezionato, ricaricandolo solo se è un altro avvio."""
        if not self.log_panel.isVisible():
            return
        entry, profile, run = self.selected(), self.profile(), self.current_run()
        status = run.status() if run else tr("Nessun avvio in questa sessione")
        self.log_title.setText(
            tr("Registro di {0}, {1}: {2}", entry.name, profile.name, status) if entry and profile
            else tr("Registro")
        )
        target = (profile.id if profile else 0, run)
        if target != self.logged:
            self.logged = target
            self.log.setPlainText("\n".join(run.lines) if run else "")
            self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def append_log(self, profile_id: int, lines: list[str]) -> None:
        if self.logged == (profile_id, self.supervisor.runs.get(profile_id)):
            self.log.appendPlainText("\n".join(lines))

    # Tastiera e menu

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Resize and watched is not self.search:
            if self._fits_below() != self.below:
                QTimer.singleShot(0, self.arrange)
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1}.get(event.key())
            if step:
                (self.overview if self.view == "home" else self.results).step(step)
                return True
            if event.matches(QKeySequence.StandardKey.Paste) and self.paste_image():
                return True
            if event.key() == Qt.Key.Key_Escape:
                self.search.clear()
                return True
        return super().eventFilter(watched, event)

    def show_roots(self) -> None:
        height = self.roots_menu.sizeHint().height()
        self.roots_menu.popup(self.roots_button.mapToGlobal(QPoint(0, -height)))

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def show_menu(self, position, view=None) -> None:
        view = view or self.results
        item = view.itemAt(position)
        entry = item.data(DATA) if item else None
        entry = getattr(entry, "entry", entry)  # nella Panoramica la voce è una scheda
        if not isinstance(entry, Entry):
            return
        view.setCurrentItem(item)
        menu = QMenu(self)
        run = self.current_run()
        running = bool(run and run.running)
        for text, action, enabled in (
            (tr("Ferma") if running else tr("Avvia"), self.launch_or_stop,
             running or (bool(self.profiles) and not entry.missing and not entry.ignored)),
            (tr("Apri cartella"), self.open_folder, not entry.missing),
            (tr("Apri nel terminale"), self.open_terminal, not entry.missing),
            (tr("Apri in VS Code"), self.open_vscode, not entry.missing),
            ("", None, True),
            (tr("Copia percorso"), lambda: QApplication.clipboard().setText(entry.path), True),
            (tr("Togli dai preferiti") if entry.favorite else tr("Aggiungi ai preferiti"),
             self.toggle_favorite, True),
            (tr("Modifica scheda"), self.edit, True),
            ("", None, True),
            (tr("Ripristina nel catalogo") if entry.ignored else tr("Escludi dal catalogo"),
             self.restore if entry.ignored else self.ignore, True),
        ):
            if action is None:
                menu.addSeparator()
                continue
            menu_action = QAction(text, menu)
            menu_action.setEnabled(enabled)
            menu_action.triggered.connect(lambda _=False, run=action: run())
            menu.addAction(menu_action)
        menu.exec(view.viewport().mapToGlobal(position))
        menu.deleteLater()

    # Immagini

    def add_image(self) -> None:
        if self.selected():
            files, _ = QFileDialog.getOpenFileNames(self, tr("Scegli le immagini"), "", FILE_FILTER)
            self.store_images([load(f, STORED) for f in files])

    def store_images(self, images: list[QImage]) -> bool:
        entry = self.selected()
        if entry is None or not images:
            return False
        valid = [png for png in map(to_png, images) if png]
        try:
            for png in valid:
                self.catalog.add_image(entry.id, png)
        except OSError as exc:
            self.refresh(tr("Immagine non salvata. {0}", exc))
            return True
        message = tr("Immagine aggiunta.") if len(valid) == 1 else tr("{0} immagini aggiunte.", len(valid))
        if len(valid) < len(images):
            message += tr(" {0} non leggibili.", len(images) - len(valid))
        self.refresh(message)
        return True

    def paste_image(self) -> bool:
        """False se negli appunti non c'è un'immagine: allora incolla il testo."""
        mime = QApplication.clipboard().mimeData()
        if files := image_files(mime):
            return self.store_images([load(f, STORED) for f in files])
        if mime.hasImage() and not mime.hasText():
            return self.store_images([QApplication.clipboard().image()])
        return False

    def dragEnterEvent(self, event) -> None:
        if self.selected() and image_files(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        if self.store_images([load(f, STORED) for f in image_files(event.mimeData())]):
            event.acceptProposedAction()

    def show_image(self, index: int) -> None:
        entry = self.selected()
        if entry is None or not entry.images:
            return
        dialog = ImageDialog(entry, index, self)
        outcome, image = dialog.exec(), dialog.image
        dialog.deleteLater()
        if outcome == ImageDialog.COVER:
            self.catalog.set_cover(image.id)
            self.gallery.index = 0
            self.refresh(tr("Copertina cambiata."))
        elif outcome == ImageDialog.REMOVE:
            if image.id and not self.confirm(
                tr("Rimuovere questa immagine?"),
                tr("La copia salvata in DEV HUB viene eliminata. Il file originale resta dov'è."),
                tr("Rimuovi"),
            ):
                return
            self.catalog.remove_image(entry.id, image)
            self.refresh(tr("Immagine rimossa.") if image.id else tr("Immagine nascosta."))

    # Palette

    def commands(self, text: str) -> list[Command]:
        running = self.running_projects()
        if text.strip():
            found = self.catalog.search(text, running=running)[:12]
        else:
            # Prima quelli usati, poi i più nuovi: la palette non è mai senza progetti.
            found = self.catalog.search("", "recent")[:5]
            known = {entry.id for entry in found}
            newest = self.catalog.search("", "all", "created")
            found += [e for e in newest if e.id not in known and not e.missing][:5 - len(found)]
        projects = [
            Command(
                "star-filled" if entry.favorite else "folder", entry.name,
                lambda i=entry.id: self.on_project(i, self.launch),
                tr("In esecuzione") if entry.id in running else
                tr("Non trovato") if entry.missing else " · ".join(entry.languages[:2]),
                entry.description,
                folder=lambda i=entry.id: self.on_project(i, self.open_folder),
                show=lambda i=entry.id: self.on_project(i, self.present), entry=entry,
            )
            for entry in found
        ]
        services = service_commands(self.node.offers, text)[:12]
        return arrange(text, [*projects, *services], self._actions(bool(text.strip())))

    def _actions(self, searching: bool) -> list[Command]:
        names = {entry.id: entry.name for entry in self.catalog.entries()}
        actions = [
            Command("stop", tr("Ferma {0}", names.get(run.project_id, 'programma')),
                    lambda p=profile_id: self.supervisor.stop(p), words="stop termina chiudi")
            for profile_id, run in self.supervisor.runs.items() if run.running
        ]
        known = self.preferences.all_commands()
        for name, featured in self.preferences.commands:
            if name not in NOT_IN_PALETTE and (featured or searching):
                action = known[name]
                actions.append(Command(action.icon, action.label, self._from_palette(name),
                                       readable(self.keys[name]), words=action.words))
        if searching:  # senza testo sarebbero troppi
            _, languages = self.catalog.counts()
            actions += [
                Command("dot", tr("Mostra progetti {0}", name), lambda n=name: self.go(f"lang:{n}"),
                        str(count), language=name)
                for name, count in languages
            ]
        return actions

    def show_filter(self, kind: str) -> None:
        self.search.clear()
        self.view, self.overview.kind, self.overview.nodes = "home", kind, frozenset()
        self.refresh()
        self.present()

    def go(self, view: str) -> None:
        self.search.clear()
        self.view = view
        self.refresh()
        self.present()

    def on_project(self, project_id: int, action) -> None:
        """Seleziona il progetto, cambiando vista solo se non è già visibile, poi agisce."""
        if not self._select(project_id):
            self.search.clear()
            self.view, self.overview.kind, self.overview.nodes = "home", "", frozenset()
            self.overview.expanded = True
            self.refresh()
            if not self._select(project_id):
                return
        entry = self.selected()
        run = self.current_run()
        if entry.missing or run and run.running:
            self.present()  # l'azione da sola non mostrerebbe nulla
        action()

    def _select(self, project_id: int) -> bool:
        if self.view == "home":
            return self.overview.select_entry(project_id)
        for row in range(self.results.count()):
            if self.results.item(row).data(DATA).id == project_id:
                self.results.setCurrentRow(row)
                return True
        return False

    def present(self) -> None:
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    # Rete

    def network_changed(self) -> None:
        """Un nodo o un servizio è comparso, sparito o ha cambiato stato."""
        if self.network_dialog:
            self.network_dialog.fill()
        # La lista dei progetti non cambia: rileggerla farebbe perdere la posizione.
        self.fill_nav()
        if self.view == "home":
            self.fill_results()

    def node_sections(self) -> list[Section]:
        """Un blocco per nodo: prima questo, poi gli altri attivi."""
        node, text = self.node, self.search.text()
        status = node.status
        me = status.me.name if status else tr("Questo computer")
        own = [o for o in node.offers if o.local]
        web = [c for c in self.preferences.custom if c.kind == WEB]
        kind = self.overview.kind
        listed = kind in (FAVORITE, RECENT, REVIEW, SCRIPT)  # un elenco del catalogo, tutto intero
        if kind == SCRIPT:
            projects = [self._project_tile(e) for e in self.catalog.search(
                text, "all", self.preferences.order, self.running_projects()) if is_script(e.path)]
        elif listed:
            projects = [self._project_tile(e) for e in self.catalog.search(
                text, kind, self.preferences.order, self.running_projects())]
        else:
            projects = self._overview_projects(text)
        starred = set(self.preferences.starred)
        pages = [Tile(LINK, c.name, QUrl(c.target).host(), c.icon or "link",
                      lambda i=c.id: self.run_custom(i), words="collegamento sito",
                      about=tr("Collegamento: {0}. Clic o Invio per aprirlo.", c.target),
                      favorite=f"collegamento:{c.id}" in starred, key=f"collegamento:{c.id}")
                 for c in web]
        tiles = [*first_favorites(map(self._service_tile, own)), *first_favorites(pages),
                 *projects]
        every = self.catalog.search("", "all", self.preferences.order)
        self.overview.offer_scripts(any(is_script(e.path) for e in every))
        searching = bool(text.strip())
        # Con il filtro Progetti si vede direttamente l'elenco completo, senza doppioni.
        complete = not listed and (self.overview.expanded or kind == PROJECT)
        if kind == PROJECT and not searching:
            tiles = [t for t in tiles if t.kind != PROJECT]
        elif len(every) > len(projects) and not searching and not listed:
            more = self.overview.expanded
            tiles.append(Tile(
                MORE, tr("Nascondi l'elenco completo") if more else tr("Mostra tutti i progetti"),
                tr("{0} nel catalogo", len(every)), "grid", self.toggle_all_projects,
                about=tr("Mostra o nasconde, qui sotto, la sezione con tutti i progetti.")))
        counts = [tr("{0} servizi", len(own)) if len(own) != 1 else tr("1 servizio")] if own else []
        result = [Section(me, ", ".join([tr("questo nodo"), *counts]), tuple(tiles))]
        if complete and not searching:
            if kind == PROJECT:  # gli script hanno il proprio filtro
                every = [e for e in every if not is_script(e.path)]
            result.append(Section(
                tr("Tutti i progetti"),
                f"{len(every)}, {ORDERS[self.preferences.order].lower()}",
                tuple(self._project_tile(e) for e in every), machine=False))
        systems = {p.name: p.os for p in status.peers} if status else {}
        for name in sorted({o.node for o in node.offers if not o.local}):
            remote = [o for o in node.offers if o.node == name and not o.local]
            system = {"linux": tr("Linux"), "windows": tr("Windows"), "macOS": "macOS"}.get(
                systems.get(name, ""), systems.get(name, ""))
            count = tr("1 servizio") if len(remote) == 1 else tr("{0} servizi", len(remote))
            result.append(Section(name, ", ".join(filter(None, (system, count))),
                                  tuple(first_favorites(map(self._service_tile, remote)))))
        return result

    def _service_tile(self, offer) -> Tile:
        url = QUrl(offer.url)
        port = url.port(443 if url.scheme() == "https" else 80)
        tags = (("Docker", theme.TEXT_SECONDARY, True),) if offer.docker else ()
        if offer.found:  # dalla scansione: non è un servizio condiviso da un nodo DEV HUB
            tags = (("Trovato", theme.TEXT_SECONDARY, True),)
        where = tr("questo computer") if offer.local else offer.node
        key = f"servizio:{offer.node}/{offer.name}"
        if offer.found:
            about = tr("Servizio trovato dalla scansione su {0}: {1}. Clic o Invio per aprirlo.",
                       where, offer.url)
        else:
            about = tr("Servizio di {0}{1}: {2}. Clic o Invio per aprirlo.", where,
                       tr(", container Docker") if offer.docker else "", offer.url)
        return Tile(SERVICE, offer.name, tr("porta {0}", port), "box" if offer.docker else "globe",
                    lambda u=offer.url: open_url(u), tags,
                    words=tr("servizio {0}", offer.node) + " docker" * offer.docker
                    + " found trovato" * offer.found,
                    about=about, favorite=key in self.preferences.starred, key=key)

    def open_tag(self, tag: str) -> None:
        """Un'etichetta porta all'elenco di ciò che la condivide."""
        states = {"In esecuzione": "running", "Non trovato": "missing", "Da confermare": "review"}
        if tag == "Da confermare":
            self.search.clear()
            # Il filtro della Panoramica sostituisce la voce della barra laterale.
            self.view, self.overview.kind, self.overview.nodes = "home", REVIEW, frozenset()
            self.refresh()
        elif tag in states:
            self.go(states[tag])
        elif tag == "Docker":
            self.search.clear()
            self.view, self.overview.kind = "home", SERVICE
            self.refresh()
            self.search.setText("docker")
        elif tag in dict(self.catalog.counts()[1]):
            self.go(f"lang:{tag}")
        self.status.setText(tr("Filtro: {0}.", tag))

    def toggle_all_projects(self) -> None:
        self.overview.expanded = not self.overview.expanded
        self.fill_results()

    def show_all_projects(self) -> None:
        self.search.clear()
        self.view, self.overview.kind, self.overview.expanded = "home", "", True
        self.overview.nodes = frozenset()
        self.refresh()
        self.present()

    def _project_tile(self, entry: Entry) -> Tile:
        running = entry.id in self.running_projects()
        # Stato (in esecuzione, non trovato, da confermare) e poi il linguaggio, come nella libreria.
        tags = tuple(widgets.tags(entry, running))
        # Invio avvia, come nella libreria; il clic mostra la scheda a lato.
        return Tile(PROJECT, entry.name, entry.description or entry.location,
                    "terminal" if is_script(entry.path) else "code",
                    self.launch, tags, entry, favorite=entry.favorite, running=running)

    def _overview_projects(self, text: str) -> list[Tile]:
        """Cercando, tutti quelli trovati; altrimenti in esecuzione, preferiti e recenti."""
        running = self.running_projects()
        if text.strip():
            found = self.catalog.search(text, "all", self.preferences.order, running)
        else:
            chosen = {e.id: e for e in self.catalog.search("", "all") if e.id in running}
            for view in ("favorites", "recent"):
                for entry in self.catalog.search("", view):
                    chosen.setdefault(entry.id, entry)
            found = [e for e in chosen.values() if not e.missing][:8]
        return [self._project_tile(e) for e in found]

    def empty_reason(self) -> str:
        if self.node.problem:
            return self.node.problem
        return (tr("Qui compaiono servizi, collegamenti e progetti. Aggiungi una cartella di "
                "progetti, oppure premi Rete per collegare gli altri computer."))

    def configure_network(self) -> None:
        self.node.refresh()
        self.network_dialog = dialog = NetworkDialog(self.node, self, self.latest_version())
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        self.network_dialog = None
        dialog.deleteLater()
        if accepted and dialog.config() != self.node.config:
            try:
                self.node.save(dialog.config())
            except OSError as exc:
                self.status.setText(tr("Rete non salvata. {0}", exc))
                return
            self.status.setText(tr("Rete salvata."))

    # Dati e diagnostica

    def _folder(self) -> Path:
        return self.catalog.images_dir.parent

    def open_data(self) -> None:
        open_path(str(self._folder()))

    def export_data(self) -> None:
        parent = QApplication.activeModalWidget() or self
        name = f"DevHub-{date.today():%Y-%m-%d}.zip"
        file, _ = QFileDialog.getSaveFileName(
            parent, tr("Esporta i dati"), str(Path.home() / name), "ZIP (*.zip)")
        if not file:
            return
        try:
            store.export(self._folder(), Path(file))
        except (OSError, sqlite3.Error) as exc:
            QMessageBox.warning(parent, tr("Esporta i dati"),
                                tr("Esportazione non riuscita. {0}", exc))
            return
        QMessageBox.information(parent, tr("Esporta i dati"), tr(
            "Dati esportati in {0}.\n\nContiene nomi, percorsi e comandi dei tuoi progetti: non "
            "pubblicarlo. Nodi di rete e approvazioni dei comandi restano fuori.", file))

    def import_data(self, close_dialog=lambda: None) -> None:
        """Prepara l'importazione: il catalogo cambia solo al riavvio, e quello attuale resta."""
        parent = QApplication.activeModalWidget() or self
        file, _ = QFileDialog.getOpenFileName(
            parent, tr("Importa i dati"), str(Path.home()), "ZIP (*.zip)")
        if not file:
            return
        try:
            store.prepare_import(self._folder(), Path(file))
        except (OSError, store.StoreError) as exc:
            QMessageBox.warning(parent, tr("Importa i dati"), str(exc))
            return
        if not self.confirm(
            tr("Sostituire il catalogo attuale?"),
            tr("DEV HUB si riavvia con i dati importati. Il catalogo di adesso resta nella cartella "
               "backups. I comandi di avvio andranno approvati di nuovo."), tr("Importa e riavvia"),
        ):
            store.cancel_import(self._folder())
            return
        close_dialog()
        self.restart = True
        self.quit()
        if not self.quitting:  # programmi in esecuzione, l'utente ha annullato l'uscita
            self.restart = False
            store.cancel_import(self._folder())
            self.status.setText(tr("Importazione annullata."))

    def show_diagnostics(self) -> None:
        projects, screen = len(self.catalog.entries()), self.screen()
        dialog = ReportDialog(
            f"projects: {projects}, nodes: {len(self.node.config.trusted)}, "
            f"scale: {screen.devicePixelRatio():g}, theme: {self.preferences.theme}", self)
        dialog.exec()
        dialog.deleteLater()

    def show_error(self) -> None:
        """Una volta per avvio: un errore che si ripete non deve riempire lo schermo."""
        if self.error_shown:
            return
        self.error_shown = True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("DEV HUB")
        box.setText(tr("Qualcosa non ha funzionato."))
        box.setInformativeText(tr(
            "DEV HUB resta aperto. Se il problema si ripete, copia la diagnostica e segnalalo: "
            "nulla parte da solo."))
        details = box.addButton(tr("Mostra la diagnostica"), QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton(tr("Chiudi"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is details:
            self.show_diagnostics()
        box.deleteLater()

    def backup_if_due(self) -> None:
        try:
            store.backup_if_due(self._folder())
        except (OSError, sqlite3.Error) as exc:
            diagnostics.record(exc)
            self.status.setText(tr("Copia giornaliera del catalogo non riuscita. {0}", exc))

    # Nuove versioni

    def start_update_checks(self) -> None:
        """DEV HUB resta aperto per giorni: ogni ora guarda se è passato un giorno."""
        self.update_timer = QTimer(self, interval=3600 * 1000)
        self.update_timer.timeout.connect(self.check_if_due)
        self.update_timer.timeout.connect(self.backup_if_due)
        self.update_timer.start()
        QTimer.singleShot(5000, self.check_if_due)  # non rallenta l'avvio

    def check_if_due(self) -> None:
        if self.preferences.update_check:
            self.updates.check_if_due()

    def check_updates(self) -> None:
        """Chiesto dall'utente: vale anche con il controllo giornaliero spento."""
        self.status.setText(tr("Controllo dell'ultima versione in corso."))
        self.updates.check(asked=True)

    def update_checked(self, done: bool, asked: bool) -> None:
        self.show_update_notice()
        if not asked:
            return  # il controllo giornaliero non interrompe: resta il pulsante
        if not done:
            self.status.setText(tr("Controllo non riuscito. Verifica la connessione e riprova."))
        elif self.updates.available:
            self.status.setText(tr("DEV HUB {0} disponibile.", self.updates.available))
            self.show_update()
        else:
            self.status.setText(tr("DEV HUB {0} è la versione più recente.", VERSION))

    def show_update_notice(self) -> None:
        version = self.updates.available if self.preferences.update_check else ""
        self.update_button.setText(" " + tr("Aggiorna: {0}", version))  # breve: la barra è stretta
        self.update_button.setToolTip(tr("DEV HUB {0} disponibile.", version))
        self.update_button.setVisible(bool(version))

    def latest_version(self) -> str:
        """Riferimento per dire se un nodo è da aggiornare."""
        return self.updates.latest or VERSION

    def show_update(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(tr("Nuova versione"))
        box.setText(tr("DEV HUB {0} è disponibile. Stai usando la {1}.",
                       self.updates.available, VERSION))
        box.setInformativeText(
            tr("Scarica il nuovo file dalla pagina della versione, chiudi DEV HUB e aprilo. "
               "Progetti e impostazioni restano.") if paths.FROZEN and WINDOWS else
            tr("Scarica il nuovo file dalla pagina della versione, chiudi DEV HUB e sostituisci il "
               "programma. Progetti e impostazioni restano.") if paths.FROZEN else
            tr("Chiudi DEV HUB ed esegui questi comandi nella sua cartella. Progetti e "
               "impostazioni restano.") + "\n\n" + SOURCE_COMMANDS)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                    | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        accept = box.addButton(tr("Apri la pagina"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Non ora"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(accept)
        box.exec()
        if box.clickedButton() is accept:
            open_url(PAGE)
        box.deleteLater()

    # Esecuzione in secondo piano

    def run_in_background(self) -> None:
        """Icona nell'area di notifica e scorciatoia globale."""
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            self.tray.setToolTip("DEV HUB")
            self.tray_menu = QMenu(self)
            self.tray_menu.addAction(tr("Apri DEV HUB"), self.present)
            self.tray_menu.addAction(tr("Comandi"), self.toggle_palette)
            self.tray_menu.addAction(tr("Personalizza"), self._from_palette("customize"))
            self.tray_menu.addSeparator()
            self.tray_menu.addAction(tr("Esci"), self.quit)
            self.tray.setContextMenu(self.tray_menu)
            self.tray.activated.connect(
                lambda reason: reason == QSystemTrayIcon.ActivationReason.Trigger and self.present()
            )
            self.tray.show()
        self.background = True
        self.activate_hotkey()
        self.status.setText(self.hotkey_error)

    def activate_hotkey(self) -> None:
        """Registra in Windows la scorciatoia globale scelta. Altrove la offre il sistema."""
        if not global_hotkey.SUPPORTED:
            return
        if self.hotkey:
            self.hotkey.stop()
            self.hotkey = None
        self.hotkey_error = ""
        key = self.preferences.global_key
        if key and not problem(key):
            candidate = Hotkey(*native(key), self)
            if candidate.activate():
                candidate.pressed.connect(self.toggle_palette)
                self.hotkey = candidate
            else:
                self.hotkey_error = (tr("{0} è già usata da un altro programma. Scegline un'altra in Personalizza, Comandi.", readable(key)))
        self.update_keys()

    def toggle_palette(self) -> None:
        if dialog := QApplication.activeModalWidget():
            dialog.activateWindow()  # prima va chiusa la finestra in attesa di risposta
        else:
            self.palette_window.toggle()

    def quit(self) -> None:
        if self.supervisor.active():
            self.present()
        if self.stop_everything():
            self.quitting = True
            self.close()
            QApplication.quit()

    # Azioni sul catalogo

    def toggle_favorite(self) -> None:
        tile = self.overview.current() if self.view == "home" else None
        if tile and tile.kind != PROJECT:
            self.star(tile)
        elif entry := self.selected():
            self.catalog.set_favorite(entry.id, not entry.favorite)
            self.refresh()

    def star(self, tile: Tile) -> None:
        """Stella di una scheda: i progetti nel catalogo, servizi e collegamenti nelle scelte."""
        if tile.entry:
            self.catalog.set_favorite(tile.entry.id, not tile.favorite)
            self.refresh()
            return
        if tile.kind == MORE or not tile.key:
            return
        starred = tuple(k for k in self.preferences.starred if k != tile.key)
        if not tile.favorite:
            starred = (*starred, tile.key)
        self.preferences = replace(self.preferences, starred=starred)
        self.save_preferences()
        self.fill_results()
        self.status.setText(tr("{0}: tolto dai preferiti.", tile.title) if tile.favorite
                            else tr("{0}: aggiunto ai preferiti.", tile.title))

    # Collegamenti avviabili

    def icon_file(self) -> Path:
        """Icona per i collegamenti, rifatta col colore attuale."""
        file = DATA_DIR / ("devhub.ico" if WINDOWS else "devhub.png")
        DATA_DIR.mkdir(exist_ok=True)
        if not theme.icon("command", theme.ACCENT).pixmap(256, 256).save(str(file), "ICO" if WINDOWS else "PNG"):
            raise OSError(tr("icona non salvata"))
        return file

    def offer_links(self) -> None:
        """Al primo avvio propone i collegamenti, una volta sola: poi stanno in Personalizza."""
        if self.preferences.links_offered:
            return
        self.preferences = replace(self.preferences, links_offered=True)
        self.save_preferences()
        if all(links.exists(place) for place in links.PLACES):
            return
        if paths.FROZEN and links.exists("start"):
            return  # già scelti durante l'installazione
        box = QMessageBox(self)
        box.setWindowTitle(tr("Collegamenti di DEV HUB"))
        box.setText(tr("Vuoi aprire DEV HUB dal desktop e dal menu Start?") if WINDOWS else
                    tr("Vuoi aprire DEV HUB dal desktop e dal menu delle applicazioni?"))
        box.setInformativeText(tr("Crea il collegamento in entrambi i posti. Puoi aggiungerli o "
                               "toglierli quando vuoi in Personalizza, Generale."))
        accept = box.addButton(tr("Crea i collegamenti"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(tr("Non ora"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is accept:
            self.create_links(tuple(links.PLACES))
        box.deleteLater()

    def edit(self) -> None:
        if entry := self.selected():
            dialog = EditDialog(entry, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.catalog.edit(entry.id, dialog.name.text(), dialog.description.toPlainText())
                self.refresh(tr("Scheda salvata."))
            dialog.deleteLater()

    def ignore(self) -> None:
        if entry := self.selected():
            if entry.id in self.running_projects():
                self.status.setText(tr("Ferma {0} prima di escluderlo.", entry.name))
                return
            self.catalog.set_review(entry.id, "ignored")
            self.refresh(tr("{0} escluso. Lo ritrovi in Esclusi, i file sono intatti.", entry.name))

    def restore(self) -> None:
        if entry := self.selected():
            self.catalog.set_review(entry.id, "confirmed")
            self.refresh(tr("{0} confermato nel catalogo.", entry.name))

    def notice_accept(self) -> None:
        entry = self.selected()
        if entry and entry.missing:
            self.relink(entry)
        elif entry:
            self.restore()

    def notice_reject(self) -> None:
        entry = self.selected()
        if entry and entry.missing:
            if entry.id in self.running_projects():
                self.status.setText(tr("Ferma {0} prima di rimuoverlo.", entry.name))
                return
            if self.confirm(
                tr("Rimuovere {0}?", entry.name),
                tr("Nome, descrizione, immagini, preferito e profili salvati in DEV HUB andranno persi."), tr("Rimuovi"),
            ):
                self.catalog.forget(entry.id)
                self.supervisor.clear_finished()
                self.refresh()
        elif entry:
            self.ignore()

    def relink(self, entry: Entry) -> None:
        suffix = Path(entry.path).suffix
        if suffix.lower() in (".html", ".htm") or is_script(entry.path):  # un file, non una cartella
            kinds = tr("Pagine web (*.html *.htm)") if not is_script(entry.path) else f"*{suffix}"
            folder, _ = QFileDialog.getOpenFileName(
                self, tr("Dove si trova ora {0}?", entry.name), "", kinds)
        else:
            folder = QFileDialog.getExistingDirectory(self, tr("Dove si trova ora {0}?", entry.name))
        if not folder:
            return
        path = str(Path(folder).resolve())
        if self.catalog.relink(entry.id, path):
            self.refresh(tr("{0} ricollegato.", entry.name))
        else:
            self.status.setText(tr("Quella cartella è già un progetto con dati propri."))

    def confirm(self, title: str, text: str, action: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle("DEV HUB")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"{title}\n\n{text}")
        accept = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(tr("Annulla"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        accepted = box.clickedButton() is accept
        box.deleteLater()
        return accepted

    # Prima apertura

    def first_start(self) -> None:
        """Senza cartelle la guida; poi, una volta sola, i collegamenti."""
        if self.catalog.roots() or self.preferences.welcomed:
            self.offer_links()
        else:
            self.show_guide()

    def show_guide(self) -> None:
        self.preferences = replace(self.preferences, welcomed=True)
        self.save_preferences()
        dialog = GuideDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def create_links(self, places) -> None:
        """Scelta già fatta dall'utente: non si propone più."""
        self.preferences = replace(self.preferences, links_offered=True)
        self.save_preferences()
        try:
            icon = self.icon_file() if places else None
            for place in places:
                links.create(place, icon)
            if places:
                self.status.setText(tr("Collegamenti creati."))
        except OSError as exc:
            self.status.setText(tr("Collegamenti non creati. {0}", exc))

    # Cartelle e scansione

    def add_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, tr("Scegli la cartella dei progetti"))
        if folder:
            self.start_scan([str(Path(folder).resolve())])

    def remove_root(self, root: str) -> None:
        if self.supervisor.active():
            self.status.setText(tr("Ferma prima i progetti in esecuzione."))
            return
        if self.confirm(
            tr("Togliere questa cartella da DEV HUB?"),
            tr("{0}\n\nI file restano intatti. Preferiti, immagini, modifiche e profili di questi progetti in DEV HUB andranno persi.", root), tr("Togli"),
        ):
            self.catalog.remove_root(root)
            self.supervisor.clear_finished()
            self.refresh()

    def rescan(self) -> None:
        self.start_scan(self.catalog.roots())

    def start_scan(self, roots: list[str]) -> None:
        if self.scan_thread or not roots:
            return
        self.messages = []
        self.scan_thread = ScanThread(roots, self.preferences.skip, self)
        self.scan_thread.scanned.connect(self.scan_done)
        self.scan_thread.failed.connect(
            lambda root, error: self.messages.append(tr("Non letta: {0} ({1}).", root, error))
        )
        self.scan_thread.finished.connect(self.scan_finished)
        self.refresh()
        self.scan_thread.start()

    def scan_done(self, root: str, result) -> None:
        self.catalog.store(root, result)
        self.messages.append(tr("{0} cartelle lette.", result.folders))
        if result.errors:
            self.messages.append(tr("{0} non accessibili.", len(result.errors)))

    def outdated_scan(self) -> bool:
        """Una versione nuova può riconoscere cose che la precedente non vedeva."""
        return bool(self.catalog.roots()) and self.catalog.setting("scanned") != VERSION

    def scan_finished(self) -> None:
        if set(self.catalog.roots()) <= set(self.scan_thread.roots):
            self.catalog.set_setting("scanned", VERSION)  # lette tutte, non solo una nuova
        self.scan_thread.deleteLater()
        self.scan_thread = None
        self.thumbnails.clear()  # le immagini nei progetti possono essere cambiate
        self.refresh(" ".join(self.messages))
        self.scan_ended.emit()

    # Apertura

    def _open(self, action) -> None:
        entry = self.selected()
        if entry is None:
            return
        path = Path(entry.path)
        if not path.exists():
            self.status.setText(tr("Cartella non trovata. Riscansiona per aggiornare il catalogo."))
            return
        try:
            action(str(path if path.is_dir() else path.parent))  # pagina singola: la sua cartella
        except OSError as exc:
            self.status.setText(tr("Apertura non riuscita: {0}", exc))
            return
        self.catalog.mark_opened(entry.id)
        self.refresh()

    def open_folder(self) -> None:
        self._open(open_path)

    def open_terminal(self) -> None:
        self._open(open_terminal)

    def open_vscode(self) -> None:
        self._open(open_code)

    def closeEvent(self, event) -> None:
        self.catalog.set_setting("geometry", b64encode(self.saveGeometry().data()).decode())
        if self.quitting:
            return
        if self.tray:
            if not self.catalog.setting("tray_notice"):
                self.catalog.set_setting("tray_notice", "1")
                self.tray.showMessage(
                    tr("DEV HUB resta attivo"),
                    tr("Lo riapri dall'icona vicino all'orologio. Per chiuderlo davvero scegli Esci."))
            return  # la finestra si nasconde, i programmi avviati continuano
        if not self.stop_everything():
            event.ignore()

    def stop_everything(self) -> bool:
        """Ferma tutto prima di uscire. False se l'utente ci ripensa."""
        if active := self.supervisor.active():
            text = tr("Un programma è in esecuzione e verrà fermato. I dati non salvati si perdono.") \
                if len(active) == 1 else tr("{0} programmi sono in esecuzione e verranno fermati. "
                                            "I dati non salvati si perdono.", len(active))
            if not self.confirm(
                tr("Chiudere DEV HUB?"),
                text,
                tr("Ferma e chiudi"),
            ):
                return False
            self.supervisor.stop_all()
        if self.scan_thread:
            self.scan_thread.wait()
        if self.hotkey:
            self.hotkey.stop()
        self.node.stop()
        self.thumbnails.pool.clear()
        self.thumbnails.pool.waitForDone()
        if self.tray:
            self.tray.hide()
        return True


def evidence(text: str) -> str:
    """Indizio salvato in italiano, come "file sorgente (+15)", nella lingua scelta."""
    head, mark, points = text.rpartition(" (")
    return tr(head) + mark + points


APP_ID = "DevHub.DevHub"


def create_app() -> QApplication:
    if WINDOWS:
        # Senza un'identità propria Windows raggruppa la finestra sotto pythonw.exe, con la sua icona.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication(sys.argv)
    QLocale.setDefault(qt_locale())  # numeri e date come la lingua scelta
    app.setStyle("Fusion")
    app.setApplicationName("DEV HUB")
    app.setApplicationDisplayName("DEV HUB")
    app.setDesktopFileName("devhub")  # Linux: lega la finestra alla voce del menu e alla sua icona
    QDir.addSearchPath("devhub", str(Path(__file__).parent))
    theme.apply(app, Preferences())
    app.setWindowIcon(theme.icon("command", theme.ACCENT))
    return app


def first_favorites(tiles) -> list[Tile]:
    """Preferiti in testa, il resto nell'ordine di prima."""
    return sorted(tiles, key=lambda tile: not tile.favorite)


PALETTE = "--palette"  # per una scorciatoia assegnata nelle impostazioni del sistema


def show_running_instance(name: str, palette: bool = False) -> bool:
    """Chiede alla copia già aperta di mostrarsi, o di aprire la palette. False se non c'è."""
    socket = QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(500):
        return False
    socket.write(b"palette" if palette else b"show")
    socket.waitForBytesWritten(500)
    socket.disconnectFromServer()
    return True


def open_catalog(folder: Path) -> Catalog | None:
    """Apre il catalogo; se è danneggiato chiede che cosa fare. None: l'utente vuole uscire."""
    if store.apply_import(folder):
        diagnostics.write("import applied")
    file = folder / store.DATABASE
    if file.exists() and not store.healthy(file):
        diagnostics.write("damaged catalog")
        backup = store.last_backup(folder)
        choice = ask_damaged(backup)
        if choice == "restore":
            store.restore(folder, backup)
        elif choice == "empty":
            store.set_aside(folder, "damaged")
        else:
            return None
    return Catalog(file)


def ask_damaged(backup: Path | None) -> str:
    box = QMessageBox(QMessageBox.Icon.Warning, "DEV HUB", tr("Il catalogo è danneggiato."))
    box.setInformativeText((
        tr("Puoi tornare alla copia del {0}.", QLocale().toString(
            QDateTime.fromSecsSinceEpoch(int(backup.stat().st_mtime)), QLocale.FormatType.ShortFormat))
        if backup else tr("Non ci sono copie integre: puoi ricominciare e scansionare di nuovo.")
    ) + " " + tr("Il file danneggiato resta nella cartella backups. I progetti non sono toccati."))
    restore = box.addButton(tr("Ripristina la copia"), QMessageBox.ButtonRole.AcceptRole) \
        if backup else None
    empty = box.addButton(tr("Ricomincia da vuoto"), QMessageBox.ButtonRole.DestructiveRole)
    leave = box.addButton(tr("Esci"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(restore or leave)
    box.setEscapeButton(leave)
    box.exec()
    clicked = box.clickedButton()
    box.deleteLater()
    return "restore" if restore and clicked is restore else "empty" if clicked is empty else ""


def main() -> int:
    app = create_app()
    # Nome legato alla cartella dei dati: due copie sugli stessi dati non devono convivere.
    name = "devhub-" + hashlib.sha256(str(DATA_DIR).lower().encode()).hexdigest()[:16]
    if show_running_instance(name, PALETTE in sys.argv):
        return 0
    if not WINDOWS:
        QLocalServer.removeServer(name)  # rimasto da una chiusura improvvisa
        # La prima lettura può durare: meglio adesso che al primo avvio di un progetto.
        threading.Thread(target=login_path, daemon=True).start()
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(name)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    catalog = open_catalog(DATA_DIR)
    if catalog is None:
        return 0
    window = Window(catalog, Node(DATA_DIR / "network.json"))

    def greet() -> None:
        connection = server.nextPendingConnection()
        if not connection.bytesAvailable():
            connection.waitForReadyRead(300)
        wanted = bytes(connection.readAll().data())
        connection.deleteLater()
        window.toggle_palette() if wanted == b"palette" else window.present()

    server.newConnection.connect(greet)
    if paths.FROZEN and WINDOWS:
        # Il programma di installazione lo cerca: prima di aggiornare chiede di chiudere DEV HUB.
        import ctypes
        ctypes.windll.kernel32.CreateMutexW(None, False, "DevHubInstalled")
    diagnostics.notify = window.errors.failed.emit
    window.run_in_background()
    window.node.start()
    QTimer.singleShot(2000, window.backup_if_due)
    window.start_update_checks()
    app.setQuitOnLastWindowClosed(window.tray is None)
    if autostart.BACKGROUND not in sys.argv or window.tray is None:
        window.show()
    if PALETTE in sys.argv:
        QTimer.singleShot(0, window.toggle_palette)
    if MACOS:
        # Clic sull'icona nel Dock con la finestra chiusa.
        def reopen(state) -> None:
            if state == Qt.ApplicationState.ApplicationActive and not any(
                    w.isVisible() for w in QApplication.topLevelWidgets()):
                window.present()
        QTimer.singleShot(3000, lambda: app.applicationStateChanged.connect(reopen))
    if window.preferences.scan_on_start or window.outdated_scan():
        window.rescan()
    if window.isVisible():
        QTimer.singleShot(300, window.first_start)  # dopo che la finestra è comparsa
    code = app.exec()
    diagnostics.notify = lambda: None
    if not window.quitting:  # Cmd+Q o uscita dalla sessione: non si passa da Esci
        window.supervisor.stop_all()
        window.node.stop()
    catalog.close()
    if window.restart:
        server.close()  # la nuova copia non deve trovare questa ancora in ascolto
        program, arguments, folder = paths.start_command()
        subprocess.Popen([program, *arguments], cwd=folder,
                         env=paths.clean_environment(dict(os.environ)))
    return code
