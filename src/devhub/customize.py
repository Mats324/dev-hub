"""Finestra Personalizza: ogni scelta si vede subito, Annulla riporta tutto com'era."""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QScrollArea, QSlider, QTabWidget, QVBoxLayout, QWidget,
)

from devhub import autostart, hotkey, links, theme
from devhub.actions import ACTIONS as COMMANDS
from devhub.actions import NOT_IN_PALETTE, problem, readable
from devhub.custom import CHOICES as ICON_CHOICES
from devhub.custom import FILE, KINDS, PROGRAM, WEB, Custom, check, new_id, web_address
from devhub.i18n import LANGUAGES, tr
from devhub.launcher import LaunchError
from devhub.preferences import (
    ACCENTS, ACTIONS, DENSITIES, DETAIL_SIDES, NAV, RANGES, REQUIRED, SECTIONS, SIDEBAR_SIDES,
    TEXT_SIZES, THEMES, Parts, Preferences, folder_names,
)
from devhub.paths import start_command
from devhub.system import WINDOWS
from devhub.widgets import DATA, button, plain_label


class Choice(QComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()  # scorrendo la pagina non deve cambiare una scelta


class Level(QSlider):
    def wheelEvent(self, event) -> None:
        event.ignore()


class PartList(QWidget):
    """Ordine e visibilità: trascinando, con i pulsanti o da tastiera."""

    changed = Signal()

    def __init__(self, title: str, names: dict[str, str]):
        super().__init__()
        self.names = names
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(plain_label("heading", title))
        self.items = QListWidget(objectName="parts")
        self.items.setAccessibleName(title)
        self.items.setAccessibleDescription(tr("Spazio mostra o nasconde, Alt e frecce sposta"))
        self.items.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items.itemChanged.connect(lambda _: self.changed.emit())
        self.items.model().rowsMoved.connect(lambda *_: self.changed.emit())
        self.items.currentRowChanged.connect(lambda _: self.update_buttons())
        box.addWidget(self.items, 1)
        row = QHBoxLayout()
        self.up = button("Su", lambda: self.move_part(-1), tip=tr("Alt+Freccia su"))
        self.down = button(tr("Giù"), lambda: self.move_part(1), tip=tr("Alt+Freccia giù"))
        for widget, keys, step in ((self.up, "Alt+Up", -1), (self.down, "Alt+Down", 1)):
            widget.setAccessibleName(tr("{0}: sposta {1}", title, widget.text().lower()))
            row.addWidget(widget)
            QShortcut(QKeySequence(keys), self.items, context=Qt.ShortcutContext.WidgetShortcut,
                      activated=lambda s=step: self.move_part(s))
        box.addLayout(row)

    def show_parts(self, parts: Parts) -> None:
        self.items.blockSignals(True)
        self.items.clear()
        for key, visible in parts:
            item = QListWidgetItem(self.names[key], self.items)
            item.setData(DATA, key)
            flags = item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled
            if key in REQUIRED:
                flags &= ~Qt.ItemFlag.ItemIsUserCheckable
                item.setToolTip(tr("Sempre visibile"))
            item.setFlags(flags)
            item.setCheckState(Qt.CheckState.Checked if visible else Qt.CheckState.Unchecked)
        self.items.setCurrentRow(0)
        self.items.blockSignals(False)
        self.update_buttons()
        self.relabel()

    def relabel(self) -> None:
        """Punto di estensione: testo delle voci che cambia dopo la creazione."""

    def parts(self) -> Parts:
        rows = (self.items.item(i) for i in range(self.items.count()))
        return tuple((i.data(DATA), i.checkState() == Qt.CheckState.Checked) for i in rows)

    def move_part(self, step: int) -> None:
        row = self.items.currentRow()
        if not 0 <= row + step < self.items.count():
            return
        self.items.blockSignals(True)
        self.items.insertItem(row + step, self.items.takeItem(row))
        self.items.setCurrentRow(row + step)
        self.items.blockSignals(False)
        self.update_buttons()
        self.changed.emit()

    def update_buttons(self) -> None:
        row = self.items.currentRow()
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < self.items.count() - 1)


class CommandList(PartList):
    """Comandi della palette, ciascuno con la propria scorciatoia."""

    def __init__(self):
        super().__init__(tr("Comandi"), {})
        self.keys: dict[str, str] = {}

    def show_parts(self, parts: Parts) -> None:
        super().show_parts(parts)
        self.items.blockSignals(True)
        for row in range(self.items.count()):
            item = self.items.item(row)
            if item.data(DATA) in NOT_IN_PALETTE:  # nella palette non avrebbe senso
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
                item.setData(Qt.ItemDataRole.CheckStateRole, None)
        self.items.blockSignals(False)

    def relabel(self) -> None:
        self.items.blockSignals(True)
        for row in range(self.items.count()):
            item = self.items.item(row)
            name = item.data(DATA)
            key = self.keys.get(name)
            item.setText(f"{self.names[name]} ({readable(key)})" if key else self.names[name])
        self.items.blockSignals(False)

    def current(self) -> str:
        item = self.items.currentItem()
        return item.data(DATA) if item else next(iter(COMMANDS))


class KeyField(QLineEdit):
    """Registra la combinazione premuta. Tab, Invio ed Esc da soli fanno il solito lavoro."""

    chosen = Signal(str)

    def __init__(self, name: str):
        super().__init__(readOnly=True, placeholderText=tr("Nessuna"))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setAccessibleName(name)
        self.setAccessibleDescription(tr("Premi la combinazione da usare, Canc la toglie"))
        self.setToolTip(tr("Fai clic e premi la combinazione. Canc la toglie."))

    def show_key(self, key: str) -> None:
        self.setText(readable(key))

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ShortcutOverride:
            event.accept()  # la combinazione va registrata, non eseguita
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        key, held = event.key(), event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if key in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_AltGr,
                   Qt.Key.Key_Meta, Qt.Key.Key_unknown):
            return
        if not held and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            event.ignore()
        elif not held and key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.chosen.emit("")
        else:
            self.chosen.emit(QKeySequence(held | Qt.Key(key)).toString())


class CustomDialog(QDialog):
    """Crea o modifica un comando dell'utente. Salvare non avvia nulla."""

    def __init__(self, custom: Custom, parent=None):
        super().__init__(parent)
        self.custom = custom
        self.setWindowTitle(tr("Comando"))
        self.setMinimumWidth(theme.px(500))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 20, 20, 20)
        box.setSpacing(8)
        self.name = QLineEdit(custom.name, placeholderText=tr("Come lo cercherai nella palette"))
        self.kind = Choice()
        for kind, label in KINDS.items():
            self.kind.addItem(label, kind)
        self.icon = Choice()
        for icon, label in ICON_CHOICES.items():
            self.icon.addItem(theme.icon(icon or "command"), label, icon)
        self.icon.setIconSize(QSize(theme.px(16), theme.px(16)))
        self.icon.setCurrentIndex(self.icon.findData(custom.icon))
        self.target = QLineEdit(custom.target)
        self.cwd = QLineEdit(custom.cwd, placeholderText=tr("Vuota: quella del programma"))
        self.terminal = QCheckBox(tr("Mostra la finestra del terminale"))
        self.terminal.setChecked(custom.terminal)
        self._field(box, tr("Nome"), self.name)
        self._field(box, tr("Icona"), self.icon)
        self._field(box, tr("Tipo"), self.kind)
        self.target_label = self._field(box, "", self.target)
        row = QHBoxLayout()
        self.browse_file = button(tr("Scegli file"), self.pick_file)
        self.browse_folder = button(tr("Scegli cartella"), self.pick_folder)
        row.addWidget(self.browse_file)
        row.addWidget(self.browse_folder)
        row.addStretch(1)
        box.addLayout(row)
        self.cwd_label = self._field(box, tr("Cartella di lavoro"), self.cwd)
        box.addWidget(self.terminal)
        self.hint = plain_label("status")
        box.addWidget(self.hint)
        self.message = plain_label()
        box.addWidget(self.message)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("Annulla"), self.reject))
        save = button(tr("Conferma"), self.save, name="primary")
        save.setDefault(True)
        row.addWidget(save)
        box.addLayout(row)
        self.kind.currentIndexChanged.connect(lambda _: self.show_kind())
        self.kind.setCurrentIndex(self.kind.findData(custom.kind))
        self.show_kind()

    def _field(self, box: QVBoxLayout, text: str, field: QWidget) -> QLabel:
        label = QLabel(text)
        label.setBuddy(field)
        box.addWidget(label)
        box.addWidget(field)
        return label

    def show_kind(self) -> None:
        kind = self.kind.currentData()
        label, example = {
            WEB: (tr("Indirizzo"), "https://github.com"), FILE: (tr("Percorso"), tr(r"C:\Documenti\note.txt") if WINDOWS else "/home/note.txt"),
            PROGRAM: (tr("Comando"), tr(r'"C:\Script\backup.bat" argomento') if WINDOWS
                      else "~/bin/backup.sh"),
        }[kind]
        self.target_label.setText(label)
        self.target.setPlaceholderText(tr("Esempio: {0}", example))
        self.browse_file.setVisible(kind != WEB)
        self.browse_folder.setVisible(kind == FILE)
        for widget in (self.cwd_label, self.cwd, self.terminal, self.hint):
            widget.setVisible(kind == PROGRAM)
        self.hint.setText(
            tr("Togli la spunta se il programma ha già una sua finestra. Al primo avvio, e se lo "
            "script cambia, DEV HUB chiede la tua approvazione."))
        self.message.clear()
        self.adjustSize()

    def pick_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("Scegli il file"))
        if path:
            path = str(Path(path))
            quoted = f'"{path}"' if WINDOWS else shlex.quote(path)
            self.target.setText(quoted if self.kind.currentData() == PROGRAM else path)

    def pick_folder(self) -> None:
        if path := QFileDialog.getExistingDirectory(self, tr("Scegli la cartella")):
            self.target.setText(str(Path(path)))

    def save(self) -> None:
        kind = self.kind.currentData()
        custom = Custom(
            self.custom.id, " ".join(self.name.text().split()), kind, self.target.text().strip(),
            self.cwd.text().strip() if kind == PROGRAM else "", self.terminal.isChecked(),
            self.icon.currentData())
        try:
            check(custom)
            if kind == WEB:
                custom = replace(custom, target=web_address(custom.target))
        except (LaunchError, OSError) as exc:
            self.message.setText(str(exc))
            return
        self.custom = custom
        self.accept()


class CustomizeDialog(QDialog):
    changed = Signal(Preferences)

    def __init__(self, preferences: Preferences, parent=None,
                 hotkey_error: Callable[[], str] = str,
                 tools: tuple[tuple[str, Callable[[], None]], ...] = ()):
        super().__init__(parent)
        self.tools = tools  # pulsanti sui dati, che agiscono subito
        self.hotkey_error = hotkey_error  # esito dell'ultima scorciatoia globale applicata
        self.preferences = preferences
        self.loading = False
        self.controls: dict[str, Choice | Level | QCheckBox | QLineEdit | PartList] = {}
        self.setWindowTitle(tr("Personalizza"))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(12)
        self.tabs = QTabWidget()
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.addTab(self._looks(), tr("Aspetto"))
        self.tabs.addTab(self._panels(), tr("Pannelli"))
        self.tabs.addTab(self._contents(), tr("Contenuti"))
        self.tabs.addTab(self._commands(), tr("Comandi"))
        self.tabs.addTab(self._scanning(), tr("Generale"))
        box.addWidget(self.tabs, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("Ripristina tutto"), self.reset,
                             tip=tr("Torna alle impostazioni iniziali e conserva i comandi tuoi. Vale solo se salvi.")))
        row.addStretch(1)
        row.addWidget(button(tr("Annulla"), self.reject))
        save = button(tr("Salva"), self.accept, name="primary")
        save.setDefault(True)
        row.addWidget(save)
        box.addLayout(row)
        self.show_preferences()
        self.fit()

    def fit(self) -> None:
        area = self.screen().availableGeometry()
        self.resize(min(theme.px(720), area.width() - 60), min(theme.px(590), area.height() - 80))

    # Pagine

    def _page(self) -> tuple[QScrollArea, QGridLayout]:
        content = QWidget(objectName="scroll")
        grid = QGridLayout(content)
        grid.setContentsMargins(4, 12, 8, 4)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(12)
        scroll = QScrollArea()
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # i controlli si raggiungono con Tab
        return scroll, grid

    def _row(self, grid: QGridLayout, text: str, name: str, control: QWidget) -> None:
        self.controls[name] = control
        label = QLabel(text)
        label.setBuddy(control)
        control.setAccessibleName(text)
        row = grid.rowCount()
        grid.addWidget(label, row, 0)
        grid.addWidget(control, row, 1)

    def _choice(self, grid: QGridLayout, text: str, name: str, options: dict) -> None:
        control = Choice()
        for value, label in options.items():
            control.addItem(label, value)
        control.currentIndexChanged.connect(lambda _: self.change(name, control.currentData()))
        self._row(grid, text, name, control)

    def _level(self, grid: QGridLayout, text: str, name: str) -> None:
        control = Level(Qt.Orientation.Horizontal)
        control.setRange(*RANGES[name])
        control.setSingleStep(5)
        control.setPageStep(10)
        control.valueChanged.connect(lambda value: self.change(name, value))
        self._row(grid, text, name, control)

    def _check(self, grid: QGridLayout, text: str, name: str) -> None:
        control = QCheckBox(text)
        control.toggled.connect(lambda value: self.change(name, value))
        self.controls[name] = control
        grid.addWidget(control, grid.rowCount(), 1)

    def _looks(self) -> QWidget:
        page, grid = self._page()
        self._choice(grid, tr("Tema"), "theme", THEMES)
        self._choice(grid, tr("Colore principale"), "accent", ACCENTS)
        self._choice(grid, tr("Dimensione del testo"), "text", TEXT_SIZES)
        self._choice(grid, tr("Spaziatura"), "density", DENSITIES)
        self._level(grid, tr("Dimensione delle schede"), "card_size")
        grid.addWidget(plain_label(
            "status", tr("Schede più grandi, meno per riga. Anche con Ctrl+rotellina o Ctrl+Più e "
                      "Ctrl+Meno.")), grid.rowCount(), 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(grid.rowCount(), 1)
        return page

    def _panels(self) -> QWidget:
        page, grid = self._page()
        self._choice(grid, tr("Barra laterale"), "sidebar_side", SIDEBAR_SIDES)
        self._check(grid, tr("Mostra la barra laterale"), "sidebar_visible")
        self._level(grid, tr("Larghezza della barra"), "sidebar_share")
        self._choice(grid, tr("Scheda del progetto"), "detail_side", DETAIL_SIDES)
        self._check(grid, tr("Mostra la scheda"), "detail_visible")
        self._level(grid, tr("Spazio della scheda"), "detail_share")
        self._level(grid, tr("Altezza del registro"), "log_share")
        hint = plain_label("status", tr("Puoi anche trascinare i bordi tra i pannelli nella finestra."))
        grid.addWidget(hint, grid.rowCount(), 0, 1, 2)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(grid.rowCount(), 1)
        return page

    def _contents(self) -> QWidget:
        page, grid = self._page()
        for column, (name, title, names) in enumerate((
            ("nav", tr("Barra laterale"), NAV), ("sections", tr("Scheda"), SECTIONS),
            ("actions", tr("Pulsanti"), ACTIONS),
        )):
            control = PartList(title, names)
            control.changed.connect(lambda n=name, c=control: self.change(n, c.parts()))
            self.controls[name] = control
            grid.addWidget(control, 0, column)
            grid.setColumnStretch(column, 1)
        grid.addWidget(plain_label(
            "status", tr("Trascina le voci per ordinarle, togli la spunta per nasconderle. "
            "Da tastiera: Alt+Frecce e Spazio.")), 1, 0, 1, 3)
        return page

    def _commands(self) -> QWidget:
        page, grid = self._page()
        self.controls["commands"] = self.command_list = CommandList()
        self.command_list.changed.connect(
            lambda: self.change("commands", self.command_list.parts()))
        self.command_list.items.currentItemChanged.connect(lambda *_: self.show_keys())
        grid.addWidget(self.command_list, 0, 0)
        side = QVBoxLayout()
        side.setSpacing(8)
        grid.addLayout(side, 0, 1)
        self.global_field = KeyField(tr("Palette da ogni programma"))
        side.addWidget(plain_label("", tr("Palette da ogni programma")))
        if hotkey.SUPPORTED:
            side.addWidget(self.global_field)
            side.addLayout(self._key_buttons(self.global_field, tr("palette da ogni programma"),
                                             self.set_global_key, lambda: Preferences().global_key))
        else:
            program, arguments, _ = start_command()
            self.global_field.hide()
            side.addWidget(plain_label("status", tr(
                "Nelle impostazioni della tastiera del sistema assegna una scorciatoia a questo "
                "comando:")))
            line = QLineEdit(shlex.join([program, *arguments, "--palette"]), readOnly=True)
            line.setAccessibleName(tr("Comando che apre la palette"))
            line.setCursorPosition(0)
            side.addWidget(line)
        side.addSpacing(12)
        self.key_title = plain_label()
        self.key_field = KeyField(tr("Scorciatoia del comando selezionato"))
        side.addWidget(self.key_title)
        side.addWidget(self.key_field)
        side.addLayout(self._key_buttons(self.key_field, tr("comando selezionato"), self.set_key,
                                         lambda: self.default_key()))
        self.key_message = plain_label()
        side.addWidget(self.key_message)
        side.addSpacing(12)
        side.addWidget(plain_label("", tr("Comandi tuoi")))
        row = QHBoxLayout()
        row.addWidget(button(tr("Nuovo"), self.add_custom, tip=tr("Sito, file, cartella o programma")))
        self.edit_custom = button(tr("Modifica"), self.change_custom)
        self.delete_custom = button(tr("Elimina"), self.remove_custom)
        for widget in (self.edit_custom, self.delete_custom):
            row.addWidget(widget)
        row.addStretch(1)
        side.addLayout(row)
        side.addStretch(1)
        grid.addWidget(plain_label(
            "status", tr("Con la spunta il comando compare appena apri la palette. "
            "Gli altri si trovano scrivendo. Per una scorciatoia: scegli il comando, "
            "fai clic nel campo e premi i tasti.")), 1, 0, 1, 2)
        grid.setColumnStretch(0, 5)
        grid.setColumnStretch(1, 4)
        return page

    def _key_buttons(self, field: KeyField, what: str, apply, default) -> QHBoxLayout:
        field.chosen.connect(apply)
        row = QHBoxLayout()
        for text, action in ((tr("Togli"), lambda: apply("")),
                             (tr("Predefinita"), lambda: apply(default()))):
            widget = button(text, action)
            widget.setAccessibleName(f"{text}: {what}")
            row.addWidget(widget)
        row.addStretch(1)
        return row

    def _scanning(self) -> QWidget:
        page, grid = self._page()
        self._choice(grid, tr("Lingua"), "language", LANGUAGES)
        grid.addWidget(plain_label("status", tr("La lingua cambia al prossimo avvio di DEV HUB.")),
                       grid.rowCount(), 1)
        control = QLineEdit(placeholderText=tr("Esempio: vecchi, prove"))
        control.textChanged.connect(lambda text: self.change("skip", folder_names(text)))
        self._row(grid, tr("Cartelle da ignorare"), "skip", control)
        grid.addWidget(plain_label(
            "status", tr("Nomi separati da virgole, non percorsi: valgono ovunque si trovino. "
            "node_modules, venv, build e simili sono già ignorate. I progetti su cui hai "
            "salvato qualcosa restano nel catalogo.")), grid.rowCount(), 1)
        self._check(grid, tr("Riscansiona all'avvio di DEV HUB"), "scan_on_start")
        # Non è una preferenza: lo stato vero sta in Windows e cambia solo con Salva.
        self.autostart = QCheckBox(tr("Avvia DEV HUB con Windows") if WINDOWS
                                   else tr("Avvia DEV HUB all'accesso"))
        self.autostart.setChecked(autostart.enabled())
        grid.addWidget(self.autostart, grid.rowCount(), 1)
        grid.addWidget(plain_label(
            "status", tr("Parte nascosto vicino all'orologio: la palette è pronta da subito.")),
            grid.rowCount(), 1)
        self._check(grid, tr("Avvisami quando esce una nuova versione"), "update_check")
        grid.addWidget(plain_label(
            "status", tr("Una volta al giorno legge da GitHub il numero dell'ultima versione. "
            "Non scarica e non installa nulla.")), grid.rowCount(), 1)
        # Come l'avvio: lo stato vero sono i file .lnk, cambiati solo con Salva.
        self.links = {}
        names = {"desktop": tr("Collegamento sul desktop"),
                 "start": tr("Collegamento nel menu Start") if WINDOWS
                 else tr("Voce nel menu delle applicazioni")}
        for place in links.PLACES:
            text = names[place]
            self.links[place] = QCheckBox(text)
            self.links[place].setChecked(links.exists(place))
            grid.addWidget(self.links[place], grid.rowCount(), 1)
        if WINDOWS:
            grid.addWidget(plain_label(
                "status", tr("Aprono questa copia di DEV HUB. Dal menu Start puoi anche aggiungerlo "
                "alla barra delle applicazioni.")), grid.rowCount(), 1)
        if self.tools:
            row = grid.rowCount()
            grid.addWidget(QLabel(tr("I tuoi dati")), row, 0)
            flow = QHBoxLayout()
            flow.setSpacing(8)
            for text, action in self.tools:
                flow.addWidget(button(text, action))
            flow.addStretch(1)
            grid.addLayout(flow, row, 1)
            grid.addWidget(plain_label(
                "status", tr("DEV HUB conserva una copia del catalogo al giorno, le ultime sette. "
                "L'esportazione contiene nomi, percorsi e comandi: non pubblicarla.")),
                grid.rowCount(), 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(grid.rowCount(), 1)
        return page

    # Valori

    def show_preferences(self) -> None:
        self.loading = True
        self.command_list.names = {
            name: action.label for name, action in self.preferences.all_commands().items()}
        for name, control in self.controls.items():
            value = getattr(self.preferences, name)
            if isinstance(control, PartList):
                control.show_parts(value)
            elif isinstance(control, Choice):
                control.setCurrentIndex(control.findData(value))
            elif isinstance(control, Level):
                control.setValue(value)
            elif isinstance(control, QLineEdit):
                control.setText(", ".join(value))
            else:
                control.setChecked(value)
        self.loading = False
        self.show_accents()
        self.show_keys()

    def show_keys(self, message: str = "") -> None:
        chosen = self.preferences
        keys = chosen.shortcuts()
        self.command_list.keys = keys
        self.command_list.relabel()
        name = self.command_list.current()
        self.key_title.setText(chosen.all_commands()[name].label)
        own = any(c.id == name for c in chosen.custom)
        self.edit_custom.setEnabled(own)
        self.delete_custom.setEnabled(own)
        self.key_field.show_key(keys[name])
        self.global_field.show_key(chosen.global_key)
        self.key_message.setText(message)

    def _refused(self, key: str, name: str) -> str:
        """Motivo per non assegnare key a name; nome vuoto: scorciatoia globale."""
        if not key:
            return ""
        if reason := problem(key):
            return reason
        chosen = self.preferences
        if name and key == chosen.global_key:
            return tr("{0} apre già la palette da ogni programma.", readable(key))
        keys = chosen.shortcuts()
        owner = next((n for n, k in keys.items() if k == key and n != name), None)
        if owner:
            return tr("{0} è già usata da: {1}.", readable(key), chosen.all_commands()[owner].label)
        return ""

    def default_key(self) -> str:
        return self.preferences.all_commands()[self.command_list.current()].key

    def add_custom(self) -> None:
        self._edit_custom(Custom(new_id(self.preferences.custom), "", WEB, ""))

    def change_custom(self) -> None:
        name = self.command_list.current()
        if custom := next((c for c in self.preferences.custom if c.id == name), None):
            self._edit_custom(custom)

    def _edit_custom(self, custom: Custom) -> None:
        dialog = CustomDialog(custom, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._replace(self.preferences.with_custom(dialog.custom), custom.id)
        dialog.deleteLater()

    def remove_custom(self) -> None:
        # Nessuna conferma: fino a Salva si torna indietro con Annulla.
        self._replace(self.preferences.without_custom(self.command_list.current()))
        self.key_message.setText(tr("Comando eliminato. Annulla lo recupera, Salva conferma."))

    def _replace(self, chosen: Preferences, select: str = "") -> None:
        self.preferences = chosen
        self.show_preferences()
        names = [name for name, _ in chosen.commands]
        self.command_list.items.setCurrentRow(names.index(select) if select else 0)
        self.changed.emit(chosen)

    def set_key(self, key: str) -> None:
        name = self.command_list.current()
        reason = self._refused(key, name)
        if not reason:
            keys = {n: k for n, k in self.preferences.keys if n != name}
            if key != self.default_key():
                keys[name] = key
            self.change("keys", tuple(keys.items()))
        self.show_keys(reason)

    def set_global_key(self, key: str) -> None:
        reason = self._refused(key, "")
        if not reason and key and not hotkey.native(key)[1]:
            reason = tr("Questo tasto non funziona dagli altri programmi.")
        if not reason:
            self.change("global_key", key)
            reason = self.hotkey_error()
        self.show_keys(reason)

    def show_accents(self) -> None:
        """Campioni di colore nel tema attivo; il nome resta sempre scritto."""
        control = self.controls["accent"]
        control.setIconSize(QSize(theme.px(16), theme.px(16)))
        for index, name in enumerate(ACCENTS):
            color = theme.colors(theme.NAME, name)["ACCENT"]
            control.setItemIcon(index, theme.icon("dot", color))

    def change(self, name: str, value) -> None:
        if self.loading:
            return
        self.preferences = replace(self.preferences, **{name: value})
        self.changed.emit(self.preferences)
        if name in ("theme", "text"):
            self.show_accents()
        if name == "text":
            self.fit()

    def reset(self) -> None:
        self.preferences = self.preferences.reset()
        self.autostart.setChecked(False)
        self.show_preferences()
        self.changed.emit(self.preferences)
        self.show_accents()
        self.fit()
