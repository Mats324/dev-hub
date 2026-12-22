"""Elenco unico dei comandi: nome, icona, scorciatoia predefinita. Regole sulle scorciatoie."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence

from devhub import hotkey
from devhub.i18n import tr
from devhub.system import MACOS, WINDOWS as ON_WINDOWS


@dataclass(frozen=True)
class Action:
    label: str
    icon: str
    key: str = ""
    words: str = ""  # sinonimi per la ricerca
    featured: bool = False  # proposto dalla palette prima di scrivere


ACTIONS = {
    "present": Action(tr("Apri DEV HUB"), "command", words="finestra mostra", featured=True),
    "favorites": Action(tr("Mostra preferiti"), "star", featured=True),
    "recent": Action(tr("Mostra recenti"), "clock", words="ultimi usati", featured=True),
    "scripts": Action(tr("Mostra gli script"), "terminal", words="bat cmd ps1 sh batch shell"),
    "all": Action(tr("Mostra tutti i progetti"), "grid", featured=True),
    "home": Action(tr("Mostra la panoramica"), "home",
                   words="servizi rete tailscale nodi collegamenti docker", featured=True),
    "network": Action(tr("Rete e condivisione"), "globe", words="tailscale nodi approva servizi"),
    "guide": Action(tr("Configurazione guidata"), "help",
                    words=tr("prima apertura inizio aiuto cartelle")),
    "rescan": Action(tr("Riscansiona le cartelle"), "refresh", "F5", tr("aggiorna scansione"), True),
    "add_folder": Action(tr("Aggiungi cartella"), "folder-plus", words="nuova progetto",
                         featured=True),
    "customize": Action(tr("Personalizza DEV HUB"), "sliders", "Ctrl+,",
                        tr("impostazioni tema aspetto disposizione scansione scorciatoie"), True),
    "update": Action(tr("Controlla gli aggiornamenti"), "download",
                     words=tr("versione nuova release aggiorna")),
    "export": Action(tr("Esporta i dati"), "download", words=tr("copia backup salva zip")),
    "import": Action(tr("Importa i dati"), "folder-plus", words=tr("ripristina backup zip")),
    "diagnostics": Action(tr("Mostra la diagnostica"), "log",
                          words=tr("errore problema segnala registro")),
    "quit": Action(tr("Esci da DEV HUB"), "exit", words="chiudi", featured=True),
    "palette": Action(tr("Apri la palette"), "command", "Ctrl+K"),
    "search": Action(tr("Vai alla ricerca"), "search", "Ctrl+F", tr("cerca trova")),
    "launch": Action(tr("Avvia il progetto selezionato"), "play", words="esegui"),
    "folder": Action(tr("Apri la cartella del progetto selezionato"), "folder", "Ctrl+Return",
                     tr("esplora file")),
    "terminal": Action(tr("Apri il terminale nel progetto selezionato"), "terminal"),
    "code": Action(tr("Apri il progetto selezionato in VS Code"), "code", words="editor"),
    "favorite": Action(tr("Aggiungi o togli dai preferiti"), "star", "Ctrl+D", "stella"),
    "edit": Action(tr("Modifica la scheda selezionata"), "pencil", "F2", tr("nome descrizione")),
    "add_image": Action(tr("Aggiungi un'immagine al progetto"), "image", words="copertina foto"),
    "image": Action(tr("Ingrandisci l'immagine"), "image", "Ctrl+I"),
    "log": Action(tr("Mostra o nascondi il registro"), "log", "Ctrl+L", "output"),
    "list": Action(tr("Vista Elenco"), "rows", "Ctrl+1"),
    "compact": Action(tr("Vista Compatta"), "list", "Ctrl+2"),
    "grid": Action(tr("Vista Griglia"), "grid", "Ctrl+3"),
    "bigger": Action(tr("Schede più grandi"), "plus", "Ctrl+=", tr("ingrandisci zoom dimensione")),
    "smaller": Action(tr("Schede più piccole"), "minus", "Ctrl+-", tr("riduci zoom dimensione")),
    "sidebar": Action(tr("Mostra o nascondi la barra laterale"), "sidebar", "Ctrl+B"),
    "detail": Action(tr("Mostra o nascondi la scheda"), "detail", "Ctrl+E", "dettaglio"),
    "order_created": Action(tr("Ordina: creati di recente"), "sort", words="data nuovi"),
    "order_oldest": Action(tr("Ordina: creati per primi"), "sort", words="data vecchi"),
    "order_modified": Action(tr("Ordina: modificati di recente"), "sort", words="data aggiornati"),
    "order_name": Action(tr("Ordina: per nome"), "sort", words="alfabetico"),
    "theme_system": Action(tr("Tema: Come Windows") if ON_WINDOWS else tr("Tema: Come il sistema"), "sliders", words="colori aspetto"),
    "theme_dark": Action(tr("Tema: Scuro"), "sliders", words="colori aspetto"),
    "theme_light": Action(tr("Tema: Chiaro"), "sliders", words="colori aspetto"),
    "theme_contrast": Action(tr("Tema: Contrasto elevato"), "sliders", words="colori aspetto"),
}
NOT_IN_PALETTE = {"palette"}

TEXT_EDITING = {"Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Y", "Ctrl+Z"}
WINDOWS = {"Alt+F4", "Alt+Tab", "Alt+Esc", "Ctrl+Esc", "Ctrl+Alt+Del"}
NAMES = {"Return": tr("Invio"), "Enter": tr("Invio"), "Space": tr("Spazio"), "Shift": tr("Maiusc"),
         "Del": tr("Canc"), "Ins": tr("Ins"), "Meta": tr("Windows"), "Left": tr("Sinistra"),
         "Right": tr("Destra"), "Up": "Su", "Down": tr("Giù"), "PgUp": tr("Pag su"), "PgDown": tr("Pag giù"),
         "Home": tr("Inizio"), "End": tr("Fine")}
if MACOS:  # Qt chiama Ctrl il tasto Comando
    NAMES.update(Ctrl="Cmd", Meta="Ctrl", Alt="Option")
elif not ON_WINDOWS:
    NAMES["Meta"] = "Super"


def readable(key: str) -> str:
    """Ctrl+Return diventa Ctrl+Invio. Anche il tasto + resta leggibile."""
    head, plus, last = key.rpartition("+")
    if key.endswith("++"):
        head, plus, last = key[:-2], "+", "+"
    parts = [*(head.split("+") if head else []), last]
    return "+".join(NAMES.get(part, part) for part in parts)


def problem(key: str) -> str:
    """Motivo per cui la combinazione non si può usare; vuoto se va bene."""
    sequence = QKeySequence(key)
    if sequence.count() != 1 or sequence[0].key() == Qt.Key.Key_unknown:
        return tr("Combinazione non valida.")
    modifiers, code = sequence[0].keyboardModifiers(), sequence[0].key()
    held = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier)
    if not modifiers & held and not Qt.Key.Key_F1 <= code <= Qt.Key.Key_F24:
        return tr("Aggiungi Ctrl o Alt, oppure usa un tasto funzione: da solo serve per scrivere.")
    if key in TEXT_EDITING:
        return tr("{0} serve per modificare il testo.", readable(key))
    if key in WINDOWS:
        return tr("{0} è riservata a Windows.", readable(key)) if ON_WINDOWS else tr(
            "{0} è riservata al sistema.", readable(key))
    if hotkey.types_a_character(key):
        return tr("{0} scrive un carattere con AltGr.", readable(key))
    return ""


def shortcuts(chosen: tuple[tuple[str, str], ...], global_key: str,
              actions: dict[str, Action] = ACTIONS) -> dict[str, str]:
    """Scorciatoia di ogni comando. Nessun doppione: la scelta dell'utente prevale."""
    result = dict.fromkeys(actions, "")
    used = {global_key} - {""}
    own = dict(chosen)
    defaults = [(name, action.key) for name, action in actions.items() if name not in own]
    for name, key in [*own.items(), *defaults]:
        if name in result and key and key not in used and not problem(key):
            result[name] = key
            used.add(key)
    return result
