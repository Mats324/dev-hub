"""Nodo della rete: condivide i servizi scelti e legge quelli degli altri nodi approvati.

Nessun server centrale: ogni nodo risponde solo delle proprie cose. Solo libreria standard e
Python 3.8, così questo file funziona da solo anche dove non c'è l'interfaccia grafica:

    python3 node.py --help
"""

from __future__ import annotations

import argparse
import html
import locale
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import quote, urlsplit

VERSION = "0.5.0"


def _language() -> str:
    """Italiano se lo chiede il sistema o DEVHUB_LANG, altrimenti inglese."""
    chosen = os.environ.get("DEVHUB_LANG", "")
    if not chosen:
        for name in ("LC_ALL", "LC_MESSAGES", "LANG"):
            if os.environ.get(name):
                chosen = os.environ[name]
                break
    if not chosen:
        try:
            chosen = locale.getlocale()[0] or ""
        except ValueError:
            chosen = ""
    return "it" if chosen.lower().startswith(("it", "italian")) else "en"


LANGUAGE = _language()  # l'interfaccia grafica lo imposta come la propria lingua
ENGLISH = {
    "%s (questo nodo)": "%s (this node)",
    "%s approvato. Approva questo nodo anche da lì.": "%s approved. Approve this node there too.",
    "%s escluso.": "%s hidden.",
    "%s incluso.": "%s shown again.",
    "%s non vede più i servizi di questo nodo.": "%s no longer sees this node's services.",
    "%s non è più condiviso.": "%s is no longer shared.",
    "%s portato a %s, entro i limiti.": "%s set to %s, within limits.",
    "%s: nessuna pagina web sulle porte scelte.": "%s: no web page on the chosen ports.",
    "Condivisione non attiva, porta %d: %s": "Sharing is off, port %d: %s",
    "Configurazione non leggibile, %s: %s": "Unreadable configuration, %s: %s",
    "Container non escluso: %s": "Container is not hidden: %s",
    "Docker non risponde.": "Docker does not respond.",
    "Docker non è in esecuzione.": "Docker is not running.",
    "Docker non è installato, o non è nel PATH.": "Docker is not installed, or not in PATH.",
    "Errore di rete: %s": "Network error: %s",
    "I servizi Docker non sono più condivisi da soli.":
        "Docker services are no longer shared automatically.",
    "I servizi web di Docker vengono condivisi da soli con i nodi approvati.":
        "Docker web services are shared automatically with approved nodes.",
    "Impostazione sconosciuta: %s. Vedi: impostazioni": "Unknown setting: %s. See: settings",
    "Indirizzo non valido. Esempio: http://localhost:2283":
        "Invalid address. Example: http://localhost:2283",
    "Manca il nome.": "The name is missing.",
    "Nessun container con porte web pubblicate.": "No container with published web ports.",
    "Nessun servizio attivo.": "No active service.",
    "Nodi da scansionare: %s": "Nodes to scan: %s",
    "Nodo DEV HUB: condivide servizi con i nodi approvati.":
        "DEV HUB node: shares services with approved nodes.",
    "Nodo non approvato: %s": "Node not approved: %s",
    "Nodo non trovato in Tailscale: %s": "Node not found in Tailscale: %s",
    "Programma Tailscale non trovato: %s": "Tailscale program not found: %s",
    "Puoi condividere solo servizi di questo computer.":
        "You can only share services of this computer.",
    "Questo utente non può usare Docker. Vedi docs/RETE.md.":
        "This user cannot use Docker. See docs/NETWORK.md.",
    "per altri programmi: Home Assistant, Homepage, script":
        "for other programs: Home Assistant, Homepage, scripts",
    "Salvato. Un nodo già avviato lo applica entro pochi secondi.":
        "Saved. A running node applies it within a few seconds.",
    "Scrivi un indirizzo web, per esempio http://localhost:2283":
        "Write a web address, for example http://localhost:2283",
    "Servizio non trovato: %s": "Service not found: %s",
    "Tailscale non ha ancora un indirizzo.": "Tailscale has no address yet.",
    "Tailscale non risponde.": "Tailscale does not respond.",
    "Tailscale non è connesso.": "Tailscale is not connected.",
    "Tailscale non è installato.": "Tailscale is not installed.",
    "Togli credenziali e parametri: l'indirizzo viene condiviso.":
        "Remove credentials and parameters: the address is shared.",
    "Valore non valido per %s: %s": "Invalid value for %s: %s",
    "escluso": "hidden", "non approvato": "not approved", "porta": "port",
    "sceglie i nodi senza DEV HUB da scansionare": "choose nodes without DEV HUB to scan",
    "servizi dei container": "container services",
    "versione sconosciuta": "unknown version",
    "resta attivo e condivide": "keep running and share",
    "servizi attivi, di questo nodo e degli altri": "active services, of this node and others",
    "nodi della rete e approvazioni": "network nodes and approvals",
    "approva un nodo": "approve a node", "toglie l'approvazione": "remove an approval",
    "condivide un servizio di questo computer": "share a service of this computer",
    "smette di condividere un servizio": "stop sharing a service",
    "non condivide un container": "do not share a container",
    "condivide di nuovo un container escluso": "share a hidden container again",
    "mostra le impostazioni": "show settings", "cambia un'impostazione": "change a setting",
    "cerca subito pagine web su questo nodo e su quelli scelti":
        "look now for web pages on this node and the chosen ones",
    "attivo": "active", "risponde solo su questo computer": "answers only on this computer",
    "fermo": "stopped", "non ha ancora approvato questo nodo": "has not approved this node yet",
    "non raggiungibile": "unreachable",
    "versione %s": "version %s",
}


def _(text: str) -> str:
    return ENGLISH.get(text, text) if LANGUAGE == "en" else text


PORT = 47800
PATH = "/devhub/v1/services"
EVERY = 5.0  # secondi tra due controlli
STATUS_EVERY = 30.0  # rilettura dell'elenco dei nodi da Tailscale
TIMEOUT = 3.0
MISSES = 3  # controlli falliti prima di togliere un nodo o un servizio
DOCKER_EVERY = 15.0  # rilettura dei container, e nuova prova di quelli che non rispondono
MAX_BYTES = 256 * 1024
MAX_SERVICES = 200
MAX_NAME = 80

# Porte interne di database, posta e simili. Non sono pagine web, e provarle riempirebbe i loro
# registri di errori: MySQL può anche bloccare chi lo fa troppe volte.
NOT_WEB = frozenset((
    21, 22, 23, 25, 53, 110, 143, 389, 445, 465, 587, 636, 993, 995, 1433, 1521, 1883, 2181,
    3306, 4222, 5432, 5671, 5672, 6379, 8883, 9042, 9092, 11211, 25565, 26257, 27017, 33060))
HTTPS_PORTS = frozenset((443, 8443, 9443))
# Porte web comuni nelle reti di casa: pannelli, NAS, media server, domotica.
SCAN_PORTS = (80, 443, 2283, 3000, 3001, 5000, 5001, 8000, 8080, 8081, 8096, 8123, 8443, 8888,
              9000, 9443, 32400)
MAX_SCAN_PORTS = 64

# stato di un servizio di questo nodo
ACTIVE, LOCAL_ONLY, STOPPED = "active", "local", "stopped"
# stato di un nodo approvato
ONLINE, REFUSED, OFFLINE = "online", "refused", "offline"


class NodeError(Exception):
    """Messaggio da mostrare all'utente."""


@dataclass(frozen=True)
class Service:
    """Servizio web di un nodo. L'indirizzo del nodo non c'è: lo aggiunge chi legge."""
    name: str
    scheme: str
    port: int
    path: str = "/"
    docker: bool = False

    @property
    def key(self) -> Tuple[str, int, str]:
        return self.scheme, self.port, self.path

    def url(self, host: str) -> str:
        default = {"http": 80, "https": 443}[self.scheme]
        port = "" if self.port == default else ":%d" % self.port
        return "%s://%s%s%s" % (self.scheme, host, port, self.path)


@dataclass(frozen=True)
class Container:
    """Porta web pubblicata da un container."""
    container: str
    service: Service


@dataclass(frozen=True)
class Peer:
    id: str
    name: str
    host: str  # nome completo, oppure indirizzo se i nomi di Tailscale sono spenti
    ip: str
    os: str = ""
    tags: Tuple[str, ...] = ()  # etichette ACL di Tailscale, per esempio tag:server
    online: bool = True


@dataclass(frozen=True)
class Status:
    """Che cosa dice Tailscale di questo nodo e degli altri."""
    me: Peer
    peers: Tuple[Peer, ...] = ()


@dataclass(frozen=True)
class Offer:
    """Servizio attivo, da mostrare all'utente."""
    name: str
    node: str
    url: str
    local: bool
    docker: bool = False
    found: bool = False  # trovato dalla scansione, non condiviso da un nodo DEV HUB


def read_service(value) -> Optional[Service]:
    """Servizio da un dato esterno; None se qualcosa non torna."""
    if not isinstance(value, dict):
        return None
    name, scheme = value.get("name"), value.get("scheme")
    port, path = value.get("port"), value.get("path")
    if not all(isinstance(v, str) for v in (name, scheme, path)) or type(port) is not int:
        return None
    name = " ".join("".join(c if c.isprintable() else " " for c in name).split())[:MAX_NAME]
    if (not name or scheme not in ("http", "https") or not 0 < port < 65536
            or not path.startswith("/") or len(path) > 500 or path != _clean(path)):
        return None
    return Service(name, scheme, port, path, value.get("docker") is True)


def read_services(values) -> Tuple[Service, ...]:
    found = {}  # type: Dict[tuple, Service]
    for value in (values if isinstance(values, list) else [])[:MAX_SERVICES]:
        service = read_service(value)
        if service:
            found.setdefault(service.key, service)
    return tuple(found.values())


def _clean(path: str) -> str:
    return quote(path, safe="/%:@!$&'()*+,;=~-._")


def parse_service(name: str, address: str, me: Optional[Peer] = None) -> Service:
    """Servizio dai campi scritti dall'utente: basta la porta, o l'indirizzo che usa qui."""
    if not name.strip():
        raise NodeError(_("Manca il nome."))
    text = address.strip()
    if text.isdigit():
        text = "localhost:" + text
    if "://" not in text:
        text = "http://" + text
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError:
        raise NodeError(_("Indirizzo non valido. Esempio: http://localhost:2283"))
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https") or not parts.hostname:
        raise NodeError(_("Scrivi un indirizzo web, per esempio http://localhost:2283"))
    if parts.username is not None or parts.query or parts.fragment:
        raise NodeError(_("Togli credenziali e parametri: l'indirizzo viene condiviso."))
    own = {"localhost", "127.0.0.1"}
    if me:
        own |= {me.name.lower(), me.host.lower(), me.ip}
    if parts.hostname.lower() not in own:
        raise NodeError(_("Puoi condividere solo servizi di questo computer."))
    if port is None:
        port = 443 if scheme == "https" else 80
    service = read_service({"name": name, "scheme": scheme, "port": port,
                            "path": _clean(parts.path or "/")})
    if service is None:
        raise NodeError(_("Indirizzo non valido. Esempio: http://localhost:2283"))
    return service


# Configurazione

def _timeout() -> float:
    return TIMEOUT  # letto adesso: i test lo accorciano


@dataclass(frozen=True)
class Settings:
    """Come lavora il nodo. Valori fuori dai limiti tornano dentro, quelli illeggibili predefiniti.

    La porta deve essere uguale su tutti i nodi: ognuno chiede agli altri sulla propria.
    """
    port: int = PORT
    every: float = EVERY  # secondi tra due controlli
    timeout: float = field(default_factory=_timeout)
    misses: int = MISSES
    status_every: float = STATUS_EVERY
    docker_every: float = DOCKER_EVERY
    tailscale: str = ""  # programma tailscale; vuoto: cercato nel PATH e nei posti soliti
    names: bool = True  # nomi MagicDNS negli indirizzi, se la rete li ha
    tags: Tuple[str, ...] = ()  # solo i nodi con almeno una di queste etichette Tailscale
    scan: bool = False  # cerca pagine web sulle porte comuni
    scan_ports: Tuple[int, ...] = SCAN_PORTS
    scan_every: float = 300.0


LIMITS = {"port": (1024, 65535), "every": (2, 600), "timeout": (0.5, 30), "misses": (1, 20),
          "status_every": (5, 3600), "docker_every": (5, 3600), "scan_every": (60, 86400)}


def read_settings(value) -> Settings:
    """Impostazioni da un dato esterno, una per una."""
    start = Settings()
    if not isinstance(value, dict):
        return start
    chosen = {}  # type: Dict[str, object]
    for name, (low, high) in LIMITS.items():
        number = value.get(name)
        if isinstance(number, (int, float)) and not isinstance(number, bool):
            kind = type(getattr(start, name))
            chosen[name] = kind(max(low, min(number, high)))
    program = value.get("tailscale")
    if isinstance(program, str) and len(program) < 500 and "\n" not in program:
        chosen["tailscale"] = program.strip()
    for name in ("names", "scan"):
        if isinstance(value.get(name), bool):
            chosen[name] = value[name]
    tags = value.get("tags")
    if isinstance(tags, (list, tuple)):
        chosen["tags"] = clean_tags(t for t in tags if isinstance(t, str))
    ports = value.get("scan_ports")
    if isinstance(ports, (list, tuple)):
        chosen["scan_ports"] = clean_ports(p for p in ports if type(p) is int)
    return replace(start, **chosen)


def clean_tags(tags) -> Tuple[str, ...]:
    """"server, tag:casa" diventa ("tag:server", "tag:casa")."""
    result = []
    for tag in tags:
        tag = tag.strip().lower()
        if tag and re.fullmatch(r"(tag:)?[a-z0-9][a-z0-9-]{0,62}", tag):
            tag = tag if tag.startswith("tag:") else "tag:" + tag
            if tag not in result:
                result.append(tag)
    return tuple(result)


def clean_ports(ports) -> Tuple[int, ...]:
    """Porte valide e web, senza doppioni, al massimo MAX_SCAN_PORTS."""
    result = []
    for port in ports:
        if 0 < port < 65536 and port not in NOT_WEB and port not in result:
            result.append(port)
    return tuple(result[:MAX_SCAN_PORTS])


@dataclass(frozen=True)
class Config:
    services: Tuple[Service, ...] = ()
    trusted: Tuple[Tuple[str, str], ...] = ()  # (identificativo Tailscale, nome)
    docker: bool = False  # condivide da solo i servizi web dei container
    hidden: Tuple[str, ...] = ()  # container da non condividere
    settings: Settings = field(default_factory=Settings)
    scanned: Tuple[Tuple[str, str], ...] = ()  # nodi senza DEV HUB da scansionare (id, nome)

    def dump(self) -> str:
        return json.dumps({"version": 1, "services": [asdict(s) for s in self.services],
                           "trusted": dict(self.trusted), "docker": self.docker,
                           "hidden": list(self.hidden), "settings": asdict(self.settings),
                           "scanned": dict(self.scanned)}, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, text: str) -> Config:
        saved = json.loads(text)
        if not isinstance(saved, dict) or saved.get("version") != 1:
            raise ValueError(_("versione sconosciuta"))
        trusted, hidden, scanned = saved.get("trusted"), saved.get("hidden"), saved.get("scanned")

        def pairs(value) -> Tuple[Tuple[str, str], ...]:
            return tuple((k, v) for k, v in (value if isinstance(value, dict) else {}).items()
                         if isinstance(v, str))

        return cls(read_services(saved.get("services")), pairs(trusted),
                   saved.get("docker") is True, tuple(
                       v for v in (hidden if isinstance(hidden, list) else [])
                       if isinstance(v, str)),
                   read_settings(saved.get("settings")), pairs(scanned))


def read_config(file: Path) -> Config:
    try:
        return Config.load(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Config()
    except (OSError, ValueError) as exc:
        raise NodeError(_("Configurazione non leggibile, %s: %s") % (file, exc))


def write_config(file: Path, config: Config) -> None:
    """Sostituzione in un colpo solo: un'interruzione non lascia un file a metà."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(file.name + ".new")
    temporary.write_text(config.dump(), encoding="utf-8")
    os.replace(str(temporary), str(file))


# Tailscale

def tailscale_status(program: str = "") -> Status:
    if program:
        if not Path(program).is_file():
            raise NodeError(_("Programma Tailscale non trovato: %s") % program)
        return _run_tailscale(program)
    program = shutil.which("tailscale")
    if not program and sys.platform == "darwin":
        app = Path("/Applications/Tailscale.app/Contents/MacOS/Tailscale")
        program = str(app) if app.is_file() else None
    if not program and os.name == "nt":
        installed = Path(os.environ.get("ProgramFiles", r"C:\Program Files"),
                         "Tailscale", "tailscale.exe")
        program = str(installed) if installed.is_file() else None
    if not program:
        raise NodeError(_("Tailscale non è installato."))
    return _run_tailscale(program)


def _run_tailscale(program: str) -> Status:
    try:
        done = subprocess.run(
            [program, "status", "--json"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse_status(json.loads(done.stdout.decode("utf-8")))
    except (OSError, ValueError, subprocess.SubprocessError):
        raise NodeError(_("Tailscale non risponde."))


def parse_status(data: dict) -> Status:
    if data.get("BackendState") != "Running":
        raise NodeError(_("Tailscale non è connesso."))
    names = bool((data.get("CurrentTailnet") or {}).get("MagicDNSEnabled"))

    def peer(value: dict) -> Optional[Peer]:
        ip = next((a for a in value.get("TailscaleIPs") or () if ":" not in a), "")
        host = (value.get("DNSName") or "").rstrip(".")
        name = host.split(".")[0] or value.get("HostName") or ip
        if not ip or not value.get("ID"):
            return None
        tags = tuple(t for t in value.get("Tags") or () if isinstance(t, str))
        return Peer(value["ID"], name, host if names and host else ip, ip, value.get("OS") or "",
                    tags, value.get("Online") is not False)

    me = peer(data.get("Self") or {})
    if me is None:
        raise NodeError(_("Tailscale non ha ancora un indirizzo."))
    others = [peer(p) for p in (data.get("Peer") or {}).values()]
    return Status(me, tuple(sorted((p for p in others if p), key=lambda p: p.name)))


def adjust(status: Status, settings: Settings) -> Status:
    """Applica le scelte sulla rete: indirizzi al posto dei nomi, solo alcune etichette."""
    def place(peer: Peer) -> Peer:
        return peer if settings.names else replace(peer, host=peer.ip)

    peers = tuple(place(p) for p in status.peers
                  if not settings.tags or set(p.tags) & set(settings.tags))
    return Status(place(status.me), peers)


# Docker

def docker_containers() -> Tuple[Container, ...]:
    """Legge soltanto l'elenco dei container attivi."""
    program = shutil.which("docker")
    if not program:
        raise NodeError(_("Docker non è installato, o non è nel PATH."))
    try:
        done = subprocess.run(
            [program, "ps", "--no-trunc", "--format", "{{json .}}"], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        raise NodeError(_("Docker non risponde."))
    if done.returncode:
        if b"permission denied" in done.stderr.lower():
            raise NodeError(_("Questo utente non può usare Docker. Vedi docs/RETE.md."))
        raise NodeError(_("Docker non è in esecuzione."))
    return parse_docker(done.stdout.decode("utf-8", "replace"))


def parse_docker(text: str) -> Tuple[Container, ...]:
    """Una riga JSON per container. Le porte interne a Docker e quelle non web si saltano."""
    found = {}  # type: Dict[int, Container]
    for line in text.splitlines():
        try:
            value = json.loads(line)
            container, published = value["Names"].split(",")[0], value["Ports"]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        ports = {}  # type: Dict[int, int]
        for first, last, inside in re.findall(
                r":(\d+)(?:-(\d+))?->(\d+)(?:-\d+)?/tcp", published):
            for step in range(min(int(last or first) - int(first) + 1, 20)):
                if int(inside) + step not in NOT_WEB:
                    ports.setdefault(int(first) + step, int(inside) + step)
        for outside, internal in sorted(ports.items()):
            service = read_service({
                "name": container if len(ports) == 1 else "%s %d" % (container, outside),
                "scheme": "https" if internal in HTTPS_PORTS else "http",
                "port": outside, "path": "/", "docker": True})
            if service:
                found.setdefault(outside, Container(container, service))
    return tuple(sorted(found.values(), key=lambda c: c.service.name.lower()))


# Controlli

def answers(service: Service, ip: str, host: str, timeout: Optional[float] = None) -> bool:
    """Vero se il servizio risponde davvero: una porta aperta o un errore 5xx non bastano."""
    return look(service, ip, host, timeout, read=False) is not None


def look(service: Service, ip: str, host: str, timeout: Optional[float] = None,
         read: bool = True) -> Optional[str]:
    """Titolo della pagina ("" se manca) quando il servizio risponde; None altrimenti."""
    timeout = timeout or TIMEOUT
    connection = http.client.HTTPConnection(ip, service.port, timeout=timeout)
    try:
        connection.sock = socket.create_connection((ip, service.port), timeout)
        if service.scheme == "https":
            # Si guarda solo se risponde, senza inviare dati: vale anche un certificato interno.
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            connection.sock = context.wrap_socket(connection.sock, server_hostname=host)
        connection.request("GET", service.path, headers={"Host": urlsplit(service.url(host)).netloc,
                                                         "User-Agent": "devhub"})
        response = connection.getresponse()
        if response.status >= 500:
            return None
        if not read:
            return ""
        found = re.search(rb"<title[^>]*>([^<]{1,200})", response.read(16384), re.I)
        return title(found.group(1)) if found else ""
    except (OSError, http.client.HTTPException):
        return None
    finally:
        connection.close()


def title(raw: bytes) -> str:
    text = html.unescape(raw.decode("utf-8", "replace"))
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())[:MAX_NAME]


def service_state(service: Service, me: Peer, timeout: Optional[float] = None) -> str:
    """Prova l'indirizzo che useranno gli altri nodi, poi quello interno."""
    if answers(service, me.ip, me.host, timeout):
        return ACTIVE
    return LOCAL_ONLY if answers(service, "127.0.0.1", "localhost", timeout) else STOPPED


def scan(ip: str, host: str, ports: Tuple[int, ...], timeout: Optional[float] = None,
         workers: int = 8) -> Tuple[Service, ...]:
    """Pagine web sulle porte indicate di un indirizzo. Solo richieste GET, nessun dato inviato."""
    candidates = [Service(str(p), "https" if p in HTTPS_PORTS else "http", p) for p in ports]
    with ThreadPoolExecutor(max(1, min(workers, len(candidates) or 1)),
                            thread_name_prefix="devhub-scan") as pool:
        found = list(pool.map(lambda s: (s, look(s, ip, host, timeout)), candidates))
    return tuple(replace(s, name=name or "%s %d" % (_("porta"), s.port))
                 for s, name in found if name is not None)


def read_version(value) -> str:
    """Versione come 1.2.3. Vuota se manca, come nei nodi fino alla 0.3.0, o se non è valida."""
    return value if isinstance(value, str) and re.match(r"[0-9]{1,4}(\.[0-9]{1,4}){2}\Z", value) \
        else ""


def ask(peer: Peer, me: Peer, port: int, timeout: Optional[float] = None
        ) -> Tuple[str, Tuple[Service, ...], str]:
    """Stato, servizi attivi e versione di un altro nodo."""
    # Origine fissata: l'altro nodo ci riconosce dall'indirizzo Tailscale.
    connection = http.client.HTTPConnection(peer.ip, port, timeout=timeout or TIMEOUT,
                                            source_address=(me.ip, 0))
    try:
        connection.request("GET", PATH, headers={"User-Agent": "devhub"})
        response = connection.getresponse()
        if response.status == 403:
            return REFUSED, (), ""
        body = response.read(MAX_BYTES + 1)
        if response.status != 200 or len(body) > MAX_BYTES:
            return OFFLINE, (), ""
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict) or data.get("devhub") != 1:
            return OFFLINE, (), ""
        return ONLINE, read_services(data.get("services")), read_version(data.get("version"))
    except (OSError, ValueError, http.client.HTTPException):
        return OFFLINE, (), ""
    finally:
        connection.close()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # In Windows questa opzione permetterebbe a un altro programma di prendere la stessa porta.
    allow_reuse_address = os.name != "nt"

    def __init__(self, node: Node, ip: str, port: int):
        self.node = node
        super().__init__((ip, port), Handler)

    def server_bind(self) -> None:
        # Senza la ricerca del nome fatta da HTTPServer, che può durare secondi.
        self.socket.bind(self.server_address) if not self.allow_reuse_address else self._reuse()
        self.server_address = self.socket.getsockname()
        self.server_name, self.server_port = self.server_address[:2]

    def _reuse(self) -> None:
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.socket.bind(self.server_address)

    def handle_error(self, request, client_address) -> None:
        pass  # connessione interrotta dall'altra parte


class Handler(BaseHTTPRequestHandler):
    timeout = 5
    server_version = "devhub"
    sys_version = ""

    def do_GET(self) -> None:
        node = self.server.node  # type: ignore[attr-defined]
        # L'indirizzo Tailscale è legato alla chiave del nodo: basta a riconoscerlo.
        # L'Host impedisce a un sito aperto nel browser di leggere l'elenco.
        hosts = {"%s:%d" % (self.server.server_address[0], self.server.server_address[1])}
        if self.client_address[0] not in node.allowed or self.headers.get("Host") not in hosts:
            self.reply(403, b"")
        elif self.path != PATH:
            self.reply(404, b"")
        else:
            self.reply(200, json.dumps({
                "devhub": 1, "version": VERSION,
                "services": [asdict(s) for s in node.active]}).encode("utf-8"))

    def reply(self, code: int, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_) -> None:
        pass


class Node:
    """Controlla i servizi locali, risponde agli altri nodi e tiene l'elenco aggiornato."""

    def __init__(self, file: Optional[Path] = None,
                 read_status: Optional[Callable[[], Status]] = None,
                 changed: Callable[[], None] = lambda: None,
                 every: Optional[float] = None, port: Optional[int] = None,
                 read_docker: Callable[[], Tuple[Container, ...]] = docker_containers):
        self.read_docker = read_docker
        self.file, self.changed = file, changed
        # Senza una funzione propria vale il programma scelto nelle impostazioni.
        self.read_status = read_status or (lambda: tailscale_status(self.settings.tailscale))
        self._every, self._port = every, port  # per i test: vincono sulle impostazioni
        self.config = Config()
        self.status = None  # type: Optional[Status]
        self.problem = ""  # perché la rete non funziona, per l'utente
        self.containers = ()  # type: Tuple[Container, ...]
        self.docker_problem = ""
        self.allowed = frozenset()  # type: frozenset
        self.active = ()  # type: Tuple[Service, ...]
        self.states = {}  # type: Dict[tuple, str]
        self.nodes = {}  # type: Dict[str, str]
        self.versions = {}  # type: Dict[str, str]  # solo dei nodi che rispondono
        self.offers = ()  # type: Tuple[Offer, ...]
        self._remote = {}  # type: Dict[str, Tuple[Service, ...]]
        self._misses = {}  # type: Dict[object, int]
        self._stamp = None  # type: object
        self._next_status = 0.0
        self._next_docker = 0.0
        self._retry = {}  # type: Dict[tuple, float]
        self.found = {}  # type: Dict[str, Tuple[Service, ...]]  # scansione: "" è questo nodo
        self.scanned_at = 0.0  # time.time() dell'ultima scansione finita
        self._next_scan = 0.0
        self._scan_job = None  # type: object
        self._server = None  # type: Optional[Server]
        self._lock = threading.Lock()  # un solo giro alla volta
        self._wake, self._stop = threading.Event(), threading.Event()
        self._thread = None  # type: Optional[threading.Thread]
        self._pool = None  # type: Optional[ThreadPoolExecutor]
        try:
            self._reload()
        except NodeError as exc:
            self.problem = str(exc)

    @property
    def settings(self) -> Settings:
        return self.config.settings

    @property
    def every(self) -> float:
        return self._every if self._every is not None else self.settings.every

    @property
    def port(self) -> int:
        return self._port if self._port is not None else self.settings.port

    # Configurazione

    def _reload(self) -> None:
        """Rilegge il file se è cambiato. Se non è leggibile resta valida l'ultima versione."""
        if not self.file:
            return
        try:
            info = self.file.stat()
            stamp = (info.st_mtime_ns, info.st_size)  # type: object
        except OSError:
            stamp = None
        if stamp == self._stamp:
            return
        self.config = read_config(self.file)
        self._stamp = stamp

    def save(self, config: Config) -> None:
        if self.file:
            try:
                read_config(self.file)
            except NodeError:  # danneggiata: si conserva, invece di sovrascriverla
                os.replace(str(self.file), str(self.file) + ".damaged")
            write_config(self.file, config)
        self.config = config
        self.refresh()

    def refresh(self) -> None:
        """Chiede un controllo immediato."""
        self._next_status = self._next_docker = self._next_scan = 0.0
        self._retry = {}
        self._wake.set()

    # Ciclo

    def start(self) -> None:
        if not self._thread:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="devhub-rete", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(1)  # poi si chiude da solo: non deve trattenere l'uscita
            self._thread = None
        self._close_server()
        if self._pool:
            self._pool.shutdown(wait=False)
            self._pool = None

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.cycle()
            except Exception as exc:  # un errore imprevisto non deve fermare i controlli
                self.problem = _("Errore di rete: %s") % exc
            self._wake.wait(self.every)

    def cycle(self) -> None:
        with self._lock:
            before = self._visible()
            problem = ""
            try:
                self._reload()
            except NodeError as exc:
                problem = str(exc)
            config = self.config
            if time.monotonic() >= self._next_status:
                self._next_status = time.monotonic() + config.settings.status_every
                try:
                    self.status = adjust(self.read_status(), config.settings)
                except NodeError as exc:
                    self.status = None
                    self._next_status = 0.0
                    problem = problem or str(exc)
            self._read_containers(config)
            self.allowed = self._allowed(config)
            if self.status and self._server and self._server.server_address[1] != self.port:
                self._close_server()  # porta cambiata nelle impostazioni
            if self.status:
                problem = self._serve(config, self.status.me) or problem
            else:
                self._close_server()
            self._check(config)
            self._scan(config)
            self.problem = problem
            if self._visible() != before and not self._stop.is_set():
                self.changed()

    def _visible(self) -> tuple:
        return (self.offers, dict(self.states), dict(self.nodes), dict(self.versions),
                self.problem, self.status,
                self.containers, self.docker_problem, dict(self.found))

    def _read_containers(self, config: Config) -> None:
        if not config.docker:
            self.containers, self.docker_problem, self._next_docker = (), "", 0.0
        elif time.monotonic() >= self._next_docker:
            self._next_docker = time.monotonic() + config.settings.docker_every
            try:
                self.containers, self.docker_problem = self.read_docker(), ""
            except NodeError as exc:
                # L'elenco resta: se i container sono davvero fermi lo dicono i controlli.
                self.docker_problem = str(exc)

    def services(self, config: Config) -> Tuple[Tuple[Service, ...], frozenset]:
        """Servizi da controllare, e chiavi di quelli aggiunti da Docker.

        A parità di porta vale quello scritto dall'utente, che così può cambiare nome e percorso.
        """
        inside = {c.service.port for c in self.containers}
        own = tuple(replace(s, docker=s.port in inside) for s in config.services)
        taken = {s.port for s in own}
        found = tuple(c.service for c in self.containers
                      if c.container not in config.hidden and c.service.port not in taken)
        return own + found, frozenset(s.key for s in found)

    def _allowed(self, config: Config) -> frozenset:
        trusted = dict(config.trusted)
        return frozenset(p.ip for p in self.status.peers if p.id in trusted) if self.status \
            else frozenset()

    def _serve(self, config: Config, me: Peer) -> str:
        """Ascolta solo sull'indirizzo Tailscale e solo se c'è almeno un nodo approvato."""
        if not config.trusted:
            self._close_server()
            return ""
        if self._server and self._server.server_address[0] == me.ip:
            return ""
        self._close_server()
        try:
            self._server = Server(self, me.ip, self.port)
        except OSError as exc:
            return _("Condivisione non attiva, porta %d: %s") % (self.port, exc.strerror or exc)
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.2},
                         daemon=True).start()
        return ""

    def _close_server(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def _check(self, config: Config) -> None:
        status = self.status
        if status is None:
            # Senza Tailscale nessun indirizzo condiviso funziona, nemmeno i propri.
            self.states, self.nodes, self._remote, self._misses = {}, {}, {}, {}
            self.active, self.offers, self.versions = (), (), {}
            return
        if self._pool is None:
            self._pool = ThreadPoolExecutor(16, thread_name_prefix="devhub-rete")
        trusted = dict(config.trusted)
        peers = [p for p in status.peers if p.id in trusted]
        mine, found = self.services(config)
        now = time.monotonic()
        # I container che non rispondono si riprovano più di rado: forse non sono pagine web.
        waiting = {s.key for s in mine if s.key in found and s.key in self.states
                   and self.states[s.key] != ACTIVE and now < self._retry.get(s.key, 0.0)}
        timeout = config.settings.timeout
        own = [(s, self._pool.submit(service_state, s, status.me, timeout)) for s in mine
               if s.key not in waiting]
        others = [(p, self._pool.submit(ask, p, status.me, self.port, timeout)) for p in peers]

        states = {k: self.states[k] for k in waiting}  # type: Dict[tuple, str]
        misses = config.settings.misses
        for service, future in own:
            state, old = future.result(), self.states.get(service.key)
            lost = self._lost(service.key, state == ACTIVE, misses)
            states[service.key] = ACTIVE if old == ACTIVE and not lost else state
            if state != ACTIVE:
                self._retry[service.key] = now + config.settings.docker_every
        self._retry = {k: v for k, v in self._retry.items() if k in states}
        nodes, remote = {}, {}  # type: Dict[str, str], Dict[str, Tuple[Service, ...]]
        versions = {}  # type: Dict[str, str]
        for peer, future in others:
            state, services, version = future.result()
            lost = self._lost(peer.id, state == ONLINE, misses)
            # Un rifiuto è una risposta certa; un silenzio va confermato.
            if state == OFFLINE and self.nodes.get(peer.id) == ONLINE and not lost:
                state, services = ONLINE, self._remote.get(peer.id, ())
                version = self.versions.get(peer.id, "")
            if state == ONLINE:
                versions[peer.id] = version
            nodes[peer.id], remote[peer.id] = state, services
        known = set(states) | set(nodes)
        self._misses = {k: v for k, v in self._misses.items() if k in known}
        self.states, self.nodes, self._remote = states, nodes, remote
        self.versions = versions
        self.active = tuple(s for s in mine if states[s.key] == ACTIVE)
        offers = [Offer(s.name, status.me.name, s.url(status.me.host), True, s.docker)
                  for s in self.active]
        for peer in peers:
            offers += [Offer(s.name, peer.name, s.url(peer.host), False, s.docker)
                       for s in remote[peer.id]]
        # Trovati dalla scansione: solo di nodi senza DEV HUB, e visti solo qui.
        names = dict(config.scanned)
        for peer in status.peers:
            if peer.id in names and peer.id not in trusted and config.settings.scan:
                offers += [Offer(s.name, peer.name, s.url(peer.host), False, False, True)
                           for s in self.found.get(peer.id, ())]
        self.offers = tuple(sorted(
            offers, key=lambda o: (o.name.lower(), not o.local, o.node, o.url)))

    def _lost(self, key: object, good: bool, misses: int = MISSES) -> bool:
        """Vero dopo più controlli falliti di fila."""
        self._misses[key] = 0 if good else self._misses.get(key, 0) + 1
        return self._misses[key] >= misses

    # Scansione

    def _scan(self, config: Config) -> None:
        """In secondo piano, così i controlli normali non aspettano. Il risultato arriva dopo."""
        settings, status = config.settings, self.status
        job = self._scan_job
        if job is not None and job.done():  # type: ignore[attr-defined]
            self._scan_job = None
            try:
                self.found = job.result()  # type: ignore[attr-defined]
                self.scanned_at = time.time()
            except Exception:
                pass
        if not settings.scan or status is None:
            self.found, self._scan_job = {}, None
            return
        if self._scan_job is not None or time.monotonic() < self._next_scan:
            return
        self._next_scan = time.monotonic() + settings.scan_every
        mine, _found = self.services(config)
        taken = {s.port for s in mine} | {self.port}
        names = dict(config.scanned)
        targets = [("", status.me.ip, status.me.host, taken)]
        targets += [(p.id, p.ip, p.host, frozenset()) for p in status.peers
                    if p.id in names and p.online]
        ports = settings.scan_ports
        timeout = settings.timeout
        if self._pool is None:
            self._pool = ThreadPoolExecutor(16, thread_name_prefix="devhub-rete")

        def run() -> Dict[str, Tuple[Service, ...]]:
            return {key: scan(ip, host, tuple(p for p in ports if p not in skip), timeout)
                    for key, ip, host, skip in targets}

        self._scan_job = self._pool.submit(run)

    def scan_now(self) -> Dict[str, Tuple[Service, ...]]:
        """Scansione immediata, per la riga di comando e per il pulsante Scansiona."""
        config, status = self.config, self.status
        if status is None:
            raise NodeError(self.problem or _("Tailscale non è connesso."))
        mine, _found = self.services(config)
        taken = {s.port for s in mine} | {self.port}
        result = {"": scan(status.me.ip, status.me.host, tuple(
            p for p in config.settings.scan_ports if p not in taken), config.settings.timeout)}
        names = dict(config.scanned)
        for peer in status.peers:
            if peer.id in names and peer.online:
                result[peer.id] = scan(peer.ip, peer.host, config.settings.scan_ports,
                                       config.settings.timeout)
        return result


# Riga di comando, per i nodi senza interfaccia grafica

def state_text(state: str) -> str:
    return _({ACTIVE: "attivo", LOCAL_ONLY: "risponde solo su questo computer", STOPPED: "fermo",
              ONLINE: "attivo", REFUSED: "non ha ancora approvato questo nodo",
              OFFLINE: "non raggiungibile"}[state])


def _default_file() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", str(Path.home())), "devhub", "network.json")
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "devhub" / \
        "network.json"


def _find(peers: Tuple[Peer, ...], name: str) -> Peer:
    for peer in peers:
        if peer.name.lower() == name.lower():
            return peer
    raise NodeError(_("Nodo non trovato in Tailscale: %s") % name)


# Comandi in italiano e in inglese: (nome, alias, aiuto, argomenti)
COMMANDS = (
    ("avvia", "start", "resta attivo e condivide", ()),
    ("elenco", "list", "servizi attivi, di questo nodo e degli altri", ()),
    ("nodi", "nodes", "nodi della rete e approvazioni", ()),
    ("approva", "approve", "approva un nodo", ("nodo",)),
    ("revoca", "revoke", "toglie l'approvazione", ("nodo",)),
    ("condividi", "share", "condivide un servizio di questo computer", ("nome", "indirizzo")),
    ("togli", "unshare", "smette di condividere un servizio", ("nome",)),
    ("escludi", "hide", "non condivide un container", ("container",)),
    ("includi", "unhide", "condivide di nuovo un container escluso", ("container",)),
    ("impostazioni", "settings", "mostra le impostazioni", ()),
    ("imposta", "set", "cambia un'impostazione", ("chiave", "valore")),
    ("scansiona", "scan", "cerca subito pagine web su questo nodo e su quelli scelti", ()),
)
SETTING_NAMES = {"porta": "port", "intervallo": "every", "attesa": "timeout",
                 "tentativi": "misses", "rete": "status_every", "docker-intervallo": "docker_every",
                 "tailscale": "tailscale", "nomi": "names", "etichette": "tags",
                 "scansione": "scan", "porte": "scan_ports", "scansione-intervallo": "scan_every"}
TRUE, FALSE = {"si", "sì", "yes", "on", "true", "1"}, {"no", "off", "false", "0"}


def command_line(arguments: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="node.py", description=_("Nodo DEV HUB: condivide servizi con i nodi approvati."))
    parser.add_argument("--config", type=Path, default=_default_file())
    parser.add_argument("--version", action="version", version="devhub node %s" % VERSION)
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    for name, alias, text, values in COMMANDS:
        first, other = (alias, name) if LANGUAGE == "en" else (name, alias)
        sub = commands.add_parser(first, aliases=[other], help=_(text))
        for value in values:
            sub.add_argument(value)
        if name == "elenco":
            sub.add_argument("--json", action="store_true",
                             help=_("per altri programmi: Home Assistant, Homepage, script"))
    docker = commands.add_parser("docker", help=_("servizi dei container"))
    docker.add_argument("azione", choices=("attiva", "disattiva", "elenco", "on", "off", "list"))
    target = commands.add_parser(*(("scanning",) if LANGUAGE == "en" else ("scansione",)),
                                 aliases=["scansione" if LANGUAGE == "en" else "scanning"],
                                 help=_("sceglie i nodi senza DEV HUB da scansionare"))
    target.add_argument("azione", choices=("aggiungi", "togli", "add", "remove"))
    target.add_argument("nodo")
    chosen = parser.parse_args(arguments)
    aliases = {alias: name for name, alias, _text, _values in COMMANDS}
    aliases.update({"scanning": "scansione"})
    chosen.command = aliases.get(chosen.command, chosen.command)
    try:
        return _execute(chosen)
    except (NodeError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


def _status(config: Config) -> Status:
    program = config.settings.tailscale
    return adjust(tailscale_status(program) if program else tailscale_status(), config.settings)


def _setting(config: Config, key: str, value: str) -> Config:
    """Una impostazione scritta a mano: controllata come quelle lette dal file."""
    name = SETTING_NAMES.get(key.lower(), key.lower())
    start = asdict(config.settings)
    if name not in start:
        raise NodeError(_("Impostazione sconosciuta: %s. Vedi: impostazioni") % key)
    current = start[name]
    try:
        if isinstance(current, bool):
            if value.lower() not in TRUE | FALSE:
                raise ValueError(value)
            start[name] = value.lower() in TRUE
        elif isinstance(current, (int, float)):
            start[name] = type(current)(float(value))
        elif name == "tags":
            start[name] = list(clean_tags(value.replace(",", " ").split()))
        elif name == "scan_ports":
            start[name] = [int(v) for v in value.replace(",", " ").split()]
        else:
            start[name] = value
    except ValueError:
        raise NodeError(_("Valore non valido per %s: %s") % (key, value))
    settings = read_settings(start)
    if getattr(settings, name) != (tuple(start[name]) if isinstance(start[name], list)
                                   else start[name]):
        print(_("%s portato a %s, entro i limiti.") % (key, getattr(settings, name)),
              file=sys.stderr)
    return replace(config, settings=settings)


def _execute(chosen: argparse.Namespace) -> int:
    file, command = chosen.config, chosen.command
    config = read_config(file)
    if command == "avvia":
        node = Node(file)
        shown = []  # type: List[str]

        def report() -> None:
            for problem in (node.problem, node.docker_problem):
                if problem and problem not in shown:
                    print(problem, file=sys.stderr, flush=True)
            shown[:] = [node.problem, node.docker_problem]

        node.changed = report
        node.start()
        try:
            while True:
                time.sleep(3600)
        finally:
            node.stop()
    if command == "togli":
        kept = tuple(s for s in config.services if s.name.lower() != chosen.nome.lower())
        if len(kept) == len(config.services):
            raise NodeError(_("Servizio non trovato: %s") % chosen.nome)
        write_config(file, replace(config, services=kept))
        print(_("%s non è più condiviso.") % chosen.nome)
    elif command == "revoca":
        kept_nodes = tuple(t for t in config.trusted if t[1].lower() != chosen.nodo.lower())
        if len(kept_nodes) == len(config.trusted):
            raise NodeError(_("Nodo non approvato: %s") % chosen.nodo)
        write_config(file, replace(config, trusted=kept_nodes))
        print(_("%s non vede più i servizi di questo nodo.") % chosen.nodo)
    elif command == "approva":
        peer = _find(_status(config).peers, chosen.nodo)
        write_config(file, replace(config, trusted=tuple(
            {**dict(config.trusted), peer.id: peer.name}.items())))
        print(_("%s approvato. Approva questo nodo anche da lì.") % peer.name)
    elif command == "condividi":
        status = _status(config)
        service = parse_service(chosen.nome, chosen.indirizzo, status.me)
        others = tuple(s for s in config.services if s.key != service.key)
        write_config(file, replace(config, services=others + (service,)))
        print("%s: %s, %s" % (service.name, service.url(status.me.host),
                              state_text(service_state(service, status.me,
                                                       config.settings.timeout))))
    elif command == "docker" and chosen.azione in ("disattiva", "off"):
        write_config(file, replace(config, docker=False))
        print(_("I servizi Docker non sono più condivisi da soli."))
    elif command == "docker":
        containers = docker_containers()  # se Docker non è utilizzabile non si attiva nulla
        if chosen.azione in ("attiva", "on"):
            write_config(file, replace(config, docker=True))
            print(_("I servizi web di Docker vengono condivisi da soli con i nodi approvati."))
        me = _status(config).me
        for item in containers:
            print("%s, %s: %s" % (
                item.service.name, item.service.url(me.host), _("escluso")
                if item.container in config.hidden else state_text(service_state(item.service, me))))
        if not containers:
            print(_("Nessun container con porte web pubblicate."))
    elif command == "escludi":
        write_config(file, replace(config, hidden=tuple(
            sorted({*config.hidden, chosen.container}))))
        print(_("%s escluso.") % chosen.container)
    elif command == "includi":
        if chosen.container not in config.hidden:
            raise NodeError(_("Container non escluso: %s") % chosen.container)
        write_config(file, replace(config, hidden=tuple(
            h for h in config.hidden if h != chosen.container)))
        print(_("%s incluso.") % chosen.container)
    elif command == "impostazioni":
        names = {v: k for k, v in SETTING_NAMES.items()}
        for key, value in asdict(config.settings).items():
            if isinstance(value, list):
                value = ", ".join(map(str, value)) or "-"
            first, other = (key, names[key]) if LANGUAGE == "en" else (names[key], key)
            print("%s (%s): %s" % (first, other, value if value != "" else "-"))
        print(_("Nodi da scansionare: %s") % (", ".join(dict(config.scanned).values()) or "-"))
    elif command == "imposta":
        write_config(file, _setting(config, chosen.chiave, chosen.valore))
        print(_("Salvato. Un nodo già avviato lo applica entro pochi secondi."))
    elif command == "scansione":
        peer = _find(_status(config).peers, chosen.nodo)
        scanned = dict(config.scanned)
        if chosen.azione in ("aggiungi", "add"):
            scanned[peer.id] = peer.name
        else:
            scanned.pop(peer.id, None)
        write_config(file, replace(config, scanned=tuple(scanned.items())))
        print(_("Nodi da scansionare: %s") % (", ".join(scanned.values()) or "-"))
    elif command == "scansiona":
        node = Node()
        node.config = config
        node.status = _status(config)
        names = {"": node.status.me.name, **{p.id: p.name for p in node.status.peers}}
        for key, services in node.scan_now().items():
            host = node.status.me.host if not key else next(
                p.host for p in node.status.peers if p.id == key)
            for service in services:
                print("%s, %s: %s" % (service.name, names[key], service.url(host)))
            if not services:
                print(_("%s: nessuna pagina web sulle porte scelte.") % names[key])
        node.stop()
    elif command == "nodi":
        status = _status(config)
        trusted = dict(config.trusted)
        print("%s, %s" % (_("%s (questo nodo)") % status.me.name, _("versione %s") % VERSION))
        for peer in status.peers:
            words = [peer.name, peer.os]
            if peer.id in trusted:
                state, _services, version = ask(peer, status.me, config.settings.port,
                                                config.settings.timeout)
                words.append(state_text(state))
                if version:
                    words.append(_("versione %s") % version)
            else:
                words.append(_("non approvato"))
            print(", ".join(words))
    elif command == "elenco":
        node = Node()
        node.config = config
        node.cycle()
        node.stop()
        if node.problem and not node.offers:
            raise NodeError(node.problem)
        if node.docker_problem:
            print(node.docker_problem, file=sys.stderr)
        if chosen.json:
            print(json.dumps({"devhub": 1, "node": node.status.me.name if node.status else "",
                              "services": [asdict(o) for o in node.offers]},
                             ensure_ascii=False, indent=2))
            return 0
        for offer in node.offers:
            print("%s, %s: %s%s" % (offer.name, offer.node, offer.url,
                                    " [Docker]" if offer.docker else ""))
        if not node.offers:
            print(_("Nessun servizio attivo."))
    return 0


if __name__ == "__main__":
    raise SystemExit(command_line())
