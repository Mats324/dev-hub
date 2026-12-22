"""Vista Servizi e finestra Rete: la parte grafica del nodo."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from devhub import theme
from devhub.i18n import tr
from devhub.node import (
    ACTIVE, LIMITS, LOCAL_ONLY, OFFLINE, ONLINE, REFUSED, STOPPED, Config, Node, NodeError, Offer,
    Service, Settings, clean_ports, clean_tags, parse_service,
)
from devhub.query import parse
from devhub.updates import NODE_COMMAND, newer
from devhub.palette import Command, PaletteDelegate, matches
from devhub.widgets import DATA, button, plain_label, set_icon

SERVICE_STATES = {
    ACTIVE: tr("attivo"), STOPPED: tr("fermo"), LOCAL_ONLY: tr("risponde solo su questo computer"),
}
NODE_STATES = {
    ONLINE: tr("attivo"), OFFLINE: tr("non raggiungibile"), REFUSED: tr("deve ancora approvare questo nodo"),
}
SYSTEMS = {"windows": tr("Windows"), "linux": tr("Linux"), "macOS": "macOS"}  # telefoni e TV esclusi


class Bridge(QObject):
    """Porta gli avvisi del nodo, che ha un suo thread, in quello dell'interfaccia."""
    changed = Signal()


def service_commands(offers: tuple[Offer, ...], text: str = "") -> list[Command]:
    """Servizi attivi che corrispondono alla ricerca, per nome o per nodo."""
    commands = [
        Command("box" if offer.docker else "globe", offer.name, lambda url=offer.url: QDesktopServices.openUrl(QUrl(url)),
                tr("questo nodo") if offer.local else offer.node, offer.url,
                words=tr("servizio {0}", offer.node) + " docker" * offer.docker,
                tag="Docker" if offer.docker else "Trovato" if offer.found else "")
        for offer in offers
    ]
    query = parse(text)
    if query.periods or any(t not in ("docker", "service", "found") for t in query.tags):
        return []  # date ed etichette dei progetti: i servizi non le hanno
    return [c for c in commands if matches(c, query.words)
            and ("docker" not in query.tags or c.tag == "Docker")
            and ("found" not in query.tags or c.tag == "Trovato")]


class ServiceDialog(QDialog):
    def __init__(self, node: Node, service: Service | None, parent=None):
        super().__init__(parent)
        self.node, self.service = node, service
        self.setWindowTitle(tr("Servizio condiviso"))
        self.setMinimumWidth(theme.px(440))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 20, 20, 20)
        box.setSpacing(8)
        self.name = QLineEdit(service.name if service else "", placeholderText=tr("Esempio: Immich"))
        self.address = QLineEdit(service.url("localhost") if service else "",
                                 placeholderText=tr("Esempio: http://localhost:2283"))
        for text, field in ((tr("Nome"), self.name), (tr("Indirizzo su questo computer"), self.address)):
            label = QLabel(text)
            label.setBuddy(field)
            box.addWidget(label)
            box.addWidget(field)
        box.addWidget(plain_label("status", tr("Gli altri nodi vedono nome e indirizzo, e solo "
                                            "quando il servizio risponde.")))
        self.message = plain_label()
        box.addWidget(self.message)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("Annulla"), self.reject))
        save = button(tr("Conferma"), self.save, name="primary")
        save.setDefault(True)
        row.addWidget(save)
        box.addLayout(row)

    def save(self) -> None:
        me = self.node.status.me if self.node.status else None
        try:
            self.service = parse_service(self.name.text(), self.address.text(), me)
        except NodeError as exc:
            self.message.setText(str(exc))
            return
        self.accept()


class NetworkDialog(QDialog):
    """Nodi approvati e servizi condivisi. Le modifiche valgono solo dopo Salva."""

    def __init__(self, node: Node, parent=None, latest: str = ""):
        super().__init__(parent)
        self.node = node
        self.latest = latest  # ultima versione nota; vuota: non segnala i nodi vecchi
        self.services = list(node.config.services)
        self.trusted = dict(node.config.trusted)
        self.hidden = set(node.config.hidden)
        self.rows: list[tuple[Service, str]] = []  # (servizio, container oppure vuoto)
        self.setWindowTitle(tr("Rete e condivisione"))
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 16, 20, 16)
        box.setSpacing(10)
        self.status = plain_label("status")
        box.addWidget(self.status)
        self.tabs = QTabWidget()
        box.addWidget(self.tabs, 1)
        outer, sharing = box, QWidget()
        box = QVBoxLayout(sharing)
        box.setContentsMargins(4, 10, 4, 4)
        self.tabs.addTab(sharing, tr("Condivisione"))
        box.addWidget(plain_label("heading", tr("Nodi approvati")))
        box.addWidget(plain_label(
            "status", tr("Un nodo approvato vede i servizi condivisi da questo computer. "
                      "Per vedere i suoi, anche lui deve approvare questo.")))
        self.peers = QListWidget(objectName="parts")
        self.peers.setAccessibleName(tr("Nodi approvati"))
        self.peers.setAccessibleDescription(tr("Spazio approva o revoca"))
        self.peers.itemChanged.connect(self.trust)
        box.addWidget(self.peers, 1)
        # Il comando si copia soltanto: DEV HUB non esegue nulla sugli altri nodi.
        self.old_nodes = QWidget()
        row = QHBoxLayout(self.old_nodes)
        row.setContentsMargins(0, 0, 0, 0)
        self.old_text = plain_label("status")
        row.addWidget(self.old_text, 1)
        self.copy_button = button(tr("Copia il comando"), self.copy_command)
        row.addWidget(self.copy_button)
        self.old_nodes.hide()
        box.addWidget(self.old_nodes)
        box.addWidget(plain_label("heading", tr("Servizi condivisi da questo computer")))
        self.docker = QCheckBox(tr("Condividi da solo i servizi web dei container Docker"))
        self.docker.setChecked(node.config.docker)
        self.docker.toggled.connect(lambda _: self.fill())
        box.addWidget(self.docker)
        self.docker_status = plain_label("status")
        box.addWidget(self.docker_status)
        self.shared = QListWidget(objectName="parts")
        self.shared.setAccessibleName(tr("Servizi condivisi da questo computer"))
        self.shared.currentRowChanged.connect(lambda _: self.update_buttons())
        self.shared.itemActivated.connect(lambda _: self.edit())
        box.addWidget(self.shared, 1)
        for items in (self.peers, self.shared):
            items.setWordWrap(True)
            items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        row = QHBoxLayout()
        self.add_button = button(tr("Aggiungi"), self.add, "plus")
        self.edit_button = button(tr("Modifica"), self.edit)
        self.remove_button = button(tr("Togli"), self.remove)
        for widget in (self.add_button, self.edit_button, self.remove_button):
            row.addWidget(widget)
        row.addStretch(1)
        box.addLayout(row)
        self.tabs.addTab(self._settings_page(node.config.settings), tr("Impostazioni"))
        self.scanned = dict(node.config.scanned)
        self.tabs.addTab(self._scan_page(node.config.settings), tr("Scansione"))
        box = outer
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button(tr("Annulla"), self.reject))
        self.save_button = button(tr("Salva"), self.accept, name="primary")
        self.save_button.setDefault(True)
        row.addWidget(self.save_button)
        box.addLayout(row)
        self.fill()
        area = self.screen().availableGeometry()
        self.resize(min(theme.px(600), area.width() - 60), min(theme.px(640), area.height() - 80))

    # Impostazioni e scansione

    def _number(self, name: str, value: float, decimals: int = 0, scale: float = 1):
        low, high = LIMITS[name]
        control = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            control.setDecimals(decimals)
            control.setSingleStep(0.5)
        control.setRange(type(value)(low / scale) or 1, type(value)(high / scale))
        control.setValue(type(value)(value / scale) if not decimals else value)
        return control

    def _settings_page(self, settings: Settings) -> QWidget:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(4, 12, 4, 4)
        form.setVerticalSpacing(10)
        self.port = self._number("port", settings.port)
        self.every = self._number("every", int(settings.every))
        self.timeout = self._number("timeout", settings.timeout, 1)
        self.misses = self._number("misses", settings.misses)
        form.addRow(tr("Porta del nodo"), self.port)
        form.addRow("", plain_label("status", tr(
            "Uguale su tutti i nodi: ognuno chiede agli altri su questa porta.")))
        form.addRow(tr("Secondi tra due controlli"), self.every)
        form.addRow(tr("Attesa massima di una risposta, in secondi"), self.timeout)
        form.addRow(tr("Controlli falliti prima di nascondere"), self.misses)
        self.tailscale = QLineEdit(settings.tailscale,
                                   placeholderText=tr("Vuoto: cercato da solo"))
        row = QHBoxLayout()
        row.addWidget(self.tailscale, 1)
        row.addWidget(button(tr("Scegli file"), self._choose_tailscale))
        form.addRow(tr("Programma tailscale"), row)
        self.names = QCheckBox(tr("Usa i nomi MagicDNS negli indirizzi"))
        self.names.setChecked(settings.names)
        form.addRow("", self.names)
        self.tags = QLineEdit(", ".join(settings.tags))
        self.tags.setPlaceholderText(tr("Esempio: tag:casa, tag:server. Vuoto: tutti i nodi."))
        form.addRow(tr("Solo i nodi con queste etichette Tailscale"), self.tags)
        for label, control in ((tr("Porta del nodo"), self.port), (tr("Programma tailscale"),
                                                                  self.tailscale)):
            control.setAccessibleName(label)
        return page

    def _choose_tailscale(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, tr("Programma tailscale"))
        if file:
            self.tailscale.setText(file)

    def _scan_page(self, settings: Settings) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(4, 12, 4, 4)
        box.setSpacing(8)
        self.scan = QCheckBox(tr("Cerca pagine web sulle porte comuni"))
        self.scan.setChecked(settings.scan)
        box.addWidget(self.scan)
        box.addWidget(plain_label("status", tr(
            "Solo richieste GET a pagine web, sui nodi che scegli tu. Le porte di database e posta "
            "non vengono mai provate. Ciò che trovi resta su questo computer.")))
        form = QFormLayout()
        self.ports = QLineEdit(", ".join(map(str, settings.scan_ports)))
        self.ports.setAccessibleName(tr("Porte da provare"))
        self.ports.setCursorPosition(0)
        form.addRow(tr("Porte da provare"), self.ports)
        self.scan_every = self._number("scan_every", int(settings.scan_every), scale=60)
        self.scan_every.setValue(max(1, int(settings.scan_every // 60)))
        form.addRow(tr("Minuti tra due scansioni"), self.scan_every)
        box.addLayout(form)
        box.addWidget(plain_label("heading", tr("Nodi senza DEV HUB da scansionare")))
        self.targets = QListWidget(objectName="parts")
        self.targets.setAccessibleName(tr("Nodi senza DEV HUB da scansionare"))
        self.targets.itemChanged.connect(self._target)
        box.addWidget(self.targets, 1)
        box.addWidget(plain_label("heading", tr("Trovati su questo computer")))
        self.local_found = QListWidget(objectName="parts")
        self.local_found.setAccessibleName(tr("Trovati su questo computer"))
        self.local_found.itemActivated.connect(lambda _: self._share_found())
        box.addWidget(self.local_found, 1)
        row = QHBoxLayout()
        self.share_found = button(tr("Condividi"), self._share_found, "plus")
        self.scan_button = button(tr("Scansiona ora"), self.node.refresh, "refresh")
        self.scan_state = plain_label("status")
        row.addWidget(self.share_found)
        row.addWidget(self.scan_button)
        row.addWidget(self.scan_state, 1)
        box.addLayout(row)
        return page

    def _target(self, item: QListWidgetItem) -> None:
        key, name = item.data(DATA)
        if item.checkState() == Qt.CheckState.Checked:
            self.scanned[key] = name
        else:
            self.scanned.pop(key, None)

    def _share_found(self) -> None:
        item = self.local_found.currentItem()
        if item:
            service = item.data(DATA)
            self.services = [s for s in self.services if s.key != service.key] + [service]
            self.fill()

    def settings(self) -> Settings:
        every = self.scan_every.value() * 60
        return replace(
            self.node.config.settings, port=self.port.value(), every=float(self.every.value()),
            timeout=float(self.timeout.value()), misses=self.misses.value(),
            tailscale=self.tailscale.text().strip(), names=self.names.isChecked(),
            tags=clean_tags(self.tags.text().replace(",", " ").split()),
            scan=self.scan.isChecked(), scan_every=float(every),
            scan_ports=clean_ports(int(p) for p in self.ports.text().replace(",", " ").split()
                                   if p.isdigit()) or self.node.config.settings.scan_ports)

    def config(self) -> Config:
        return Config(tuple(self.services), tuple(self.trusted.items()),
                      self.docker.isChecked(), tuple(sorted(self.hidden)), self.settings(),
                      tuple(self.scanned.items()))

    def _fill_scan(self) -> None:
        status = self.node.status
        self.targets.blockSignals(True)
        self.targets.clear()
        known = {p.id: p.name for p in (status.peers if status else ()) if p.id not in self.trusted}
        known.update({k: v for k, v in self.scanned.items() if k not in known})
        for key, name in sorted(known.items(), key=lambda pair: pair[1].lower()):
            item = QListWidgetItem(name, self.targets)
            item.setData(DATA, (key, name))
            item.setCheckState(Qt.CheckState.Checked if key in self.scanned
                               else Qt.CheckState.Unchecked)
        self.targets.blockSignals(False)
        self.local_found.clear()
        shared = {s.port for s in self.services}
        for service in self.node.found.get("", ()):
            if service.port not in shared:
                item = QListWidgetItem(f"{service.name}, {service.url('localhost')}",
                                       self.local_found)
                item.setData(DATA, service)
        if self.local_found.count():
            self.local_found.setCurrentRow(0)
        self.share_found.setEnabled(self.local_found.count() > 0)
        if self.node.scanned_at:
            from datetime import datetime
            moment = datetime.fromtimestamp(self.node.scanned_at).strftime("%H:%M")
            self.scan_state.setText(tr("Ultima scansione: {0}", moment) if self.node.found.get("")
                                    or len(self.node.found) > 1 else tr("Nessuna pagina trovata."))
        else:
            self.scan_state.setText(tr("Scansione non ancora fatta."))

    def fill(self) -> None:
        """Anche mentre la finestra è aperta: gli stati cambiano da soli."""
        status = self.node.status
        self.status.setText(self.node.problem or (
            tr("Questo nodo: {0}", status.me.name) if status else tr("Lettura della rete in corso")))
        known = {p.id: (p.name, SYSTEMS.get(p.os, p.os)) for p in (status.peers if status else ())
                 if p.os in SYSTEMS or p.id in self.trusted}
        # Un nodo approvato e non più in rete resta visibile, per poterlo revocare.
        known.update({i: (n, tr("non più in rete") if status else "")
                      for i, n in self.trusted.items() if i not in known})
        old = {key for key, version in self.node.versions.items()
               if self.latest and key in self.trusted and newer(self.latest, version)}
        row = self.peers.currentRow()
        self.peers.blockSignals(True)
        self.peers.clear()
        for key, (name, system) in sorted(known.items(), key=lambda pair: pair[1]):
            state = NODE_STATES.get(self.node.nodes.get(key, ""), "") if key in self.trusted else ""
            version = self.node.versions.get(key, "") if key in self.trusted else ""
            item = QListWidgetItem(", ".join(filter(None, (
                name, system, state, version and tr("versione {0}", version),
                tr("da aggiornare") if key in old else ""))), self.peers)
            item.setData(DATA, (key, name))
            item.setCheckState(Qt.CheckState.Checked if key in self.trusted
                               else Qt.CheckState.Unchecked)
        self.peers.setCurrentRow(max(0, min(row, self.peers.count() - 1)))
        self.peers.blockSignals(False)
        servers = sorted(p.name for p in (status.peers if status else ())
                         if p.id in old and p.os == "linux")
        self.old_text.setText(tr(
            "Per aggiornare {0} alla {1}, esegui lì il comando di installazione.",
            ", ".join(servers), self.latest))
        self.old_nodes.setVisible(bool(servers))
        row = self.shared.currentRow()
        self.shared.blockSignals(True)
        self.shared.clear()
        active = self.docker.isChecked()
        containers = self.node.containers if active else ()
        own = {s.port for s in self.services}
        inside = {c.service.port for c in containers}
        self.rows = [(s, "") for s in self.services]
        self.rows += [(c.service, c.container) for c in containers if c.service.port not in own]
        for service, container in self.rows:
            state = SERVICE_STATES.get(self.node.states.get(service.key, ""), tr("da salvare"))
            if container in self.hidden:
                state = "escluso"
            mark = tr(", Docker") if service.port in inside else ""
            QListWidgetItem(
                f"{service.name}, {service.url('localhost')}: {state}{mark}", self.shared)
        self.docker_status.setText(
            "" if not active else self.node.docker_problem if self.node.config.docker
            else tr("Salva per cercare i container."))
        self.docker_status.setVisible(bool(self.docker_status.text()))
        self.shared.setCurrentRow(max(0, min(row, self.shared.count() - 1)))
        self.shared.blockSignals(False)
        self.update_buttons()
        if hasattr(self, "targets"):
            self._fill_scan()

    def copy_command(self) -> None:
        QGuiApplication.clipboard().setText(NODE_COMMAND)
        self.old_text.setText(tr("Comando copiato: incollalo nel terminale del server."))

    def update_buttons(self) -> None:
        row = self.shared.currentRow()
        container = self.rows[row][1] if row >= 0 else ""
        self.edit_button.setEnabled(row >= 0 and container not in self.hidden)
        self.remove_button.setEnabled(row >= 0)
        self.remove_button.setText(tr("Togli") if not container else
                                   tr("Includi") if container in self.hidden else tr("Escludi"))

    def trust(self, item: QListWidgetItem) -> None:
        key, name = item.data(DATA)
        if item.checkState() == Qt.CheckState.Checked:
            self.trusted[key] = name
        else:
            self.trusted.pop(key, None)

    def add(self) -> None:
        self._edit(None)

    def edit(self) -> None:
        row = self.shared.currentRow()
        if row >= 0 and self.edit_button.isEnabled():
            self._edit(row)

    def _edit(self, row: int | None) -> None:
        dialog = ServiceDialog(self.node, None if row is None else self.rows[row][0], self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            service = dialog.service
            if row is None or self.rows[row][1]:
                self.services.append(service)  # un container modificato diventa una voce propria
            else:
                self.services[row] = service
            # Un indirizzo compare una volta sola: vale l'ultimo scritto.
            self.services = [s for s in self.services if s is service or s.key != service.key]
            self.fill()
            self.shared.setCurrentRow(self.services.index(service))
        dialog.deleteLater()

    def remove(self) -> None:
        row = self.shared.currentRow()
        if row >= 0:
            container = self.rows[row][1]
            if container:
                self.hidden ^= {container}
            else:
                del self.services[row]
            self.fill()
