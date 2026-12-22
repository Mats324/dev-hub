"""Scelte dell'utente su aspetto, disposizione, comandi e scansione. Valori non validi tornano predefiniti."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields, replace

from devhub.actions import ACTIONS as COMMANDS
from devhub.actions import Action, shortcuts
from devhub.custom import Custom, load_customs
from devhub.i18n import LANGUAGES
from devhub.i18n import tr
from devhub.system import WINDOWS

AS_SYSTEM = tr("Come Windows") if WINDOWS else tr("Come il sistema")
THEMES = {"system": AS_SYSTEM, "dark": tr("Scuro"), "light": tr("Chiaro"),
          "contrast": tr("Contrasto elevato")}
ACCENTS = {"violet": tr("Viola"), "blue": tr("Blu"), "teal": tr("Acqua"), "pink": tr("Rosa"), "gray": tr("Grafite")}
DENSITIES = {"comfortable": tr("Comoda"), "compact": tr("Compatta")}
TEXT_SIZES = {0: AS_SYSTEM, 100: "100%", 115: "115%", 130: "130%", 150: "150%",
              175: "175%", 200: "200%"}
SIDEBAR_SIDES = {"left": tr("A sinistra"), "right": tr("A destra")}
DETAIL_SIDES = {"right": tr("A destra"), "left": tr("A sinistra"), "bottom": tr("Sotto la lista")}

# Parti che l'utente può ordinare e nascondere, nell'ordine predefinito.
NAV = {"home": tr("Panoramica"), "running": tr("In esecuzione"), "favorites": tr("Preferiti"),
       "recent": tr("Recenti"), "review": tr("Da confermare"), "missing": tr("Non trovati"),
       "ignored": tr("Esclusi"), "languages": tr("Linguaggi")}
SECTIONS = {"images": tr("Immagini"), "description": tr("Descrizione"), "launch": tr("Avvio"),
            "path": tr("Percorso"), "evidence": tr("Indizi trovati")}
ACTIONS = {"open": tr("Cartella"), "terminal": tr("Terminale"), "code": tr("VS Code"), "log": tr("Registro")}

ORDERS = {"created": tr("Creati di recente"), "oldest": tr("Creati per primi"),
          "modified": tr("Modificati di recente"), "name": tr("Per nome")}
PALETTE_VIEWS = {"grid": tr("Griglia"), "list": tr("Elenco")}

Parts = tuple[tuple[str, bool], ...]  # (parte, visibile)


def _all(names: dict[str, str], hidden: frozenset[str] = frozenset()) -> Parts:
    return tuple((name, name not in hidden) for name in names)


# Già filtri della Panoramica: nella barra laterale sarebbero doppioni. Restano attivabili.
IN_OVERVIEW = frozenset({"favorites", "recent", "review"})


@dataclass(frozen=True)
class Preferences:
    theme: str = "dark"
    accent: str = "violet"
    density: str = "comfortable"
    text: int = 0
    sidebar_side: str = "left"
    sidebar_visible: bool = True
    sidebar_share: int = 16  # percentuale della finestra: segue i ridimensionamenti
    detail_side: str = "right"
    detail_visible: bool = True
    detail_share: int = 44  # percentuale
    log_share: int = 35
    card_size: int = 100  # percentuale: schede di Panoramica e griglia dei progetti
    nav: Parts = _all(NAV, IN_OVERVIEW)
    sections: Parts = _all(SECTIONS)
    actions: Parts = _all(ACTIONS)
    commands: Parts = tuple((name, action.featured) for name, action in COMMANDS.items())
    custom: tuple[Custom, ...] = ()  # comandi creati dall'utente
    keys: tuple[tuple[str, str], ...] = ()  # scorciatoie cambiate; vuota: nessuna
    global_key: str = "Alt+D"  # apre la palette da qualsiasi programma
    order: str = "created"
    palette_view: str = "grid"
    scan_on_start: bool = False
    update_check: bool = True  # una volta al giorno chiede a GitHub l'ultima versione
    skip: tuple[str, ...] = ()  # nomi di cartelle da non leggere
    starred: tuple[str, ...] = ()  # servizi e collegamenti preferiti: "servizio:nodo/nome"
    links_offered: bool = False  # collegamenti su desktop e Start già proposti
    welcomed: bool = False  # configurazione guidata già mostrata
    language: str = ""  # vuota: quella del sistema; vale dal prossimo avvio
    nav_merged: bool = True  # falso nelle scelte salvate prima dei filtri della Panoramica

    def dump(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def load(cls, text: str) -> Preferences:
        try:
            saved = json.loads(text)
        except ValueError:
            return cls()
        if not isinstance(saved, dict):
            return cls()
        customs = load_customs(saved.get("custom"))
        result = cls(**{
            f.name: _valid(f.name, saved[f.name], f.default)
            for f in fields(cls) if f.name in saved and f.name not in ("custom", "commands", "keys")
        })
        if not saved.get("nav_merged"):
            # Una volta sola: dopo, se l'utente le riattiva, restano visibili.
            result = replace(result, nav_merged=True, nav=tuple(
                (name, visible and name not in IN_OVERVIEW) for name, visible in result.nav))
        commands = (*cls.commands, *((c.id, True) for c in customs))
        result = replace(result, custom=customs, commands=_parts(saved.get("commands"), commands))
        return replace(result, keys=_keys(saved.get("keys"), result.all_commands()))

    def all_commands(self) -> dict[str, Action]:
        """Comandi di DEV HUB e dell'utente."""
        return {**COMMANDS, **{c.id: c.action() for c in self.custom}}

    def shortcuts(self) -> dict[str, str]:
        return shortcuts(self.keys, self.global_key, self.all_commands())

    def with_custom(self, custom: Custom) -> Preferences:
        """Aggiunge il comando, oppure sostituisce quello con lo stesso identificativo."""
        others = [c for c in self.custom if c.id != custom.id]
        if len(others) < len(self.custom):
            return replace(self, custom=tuple(
                custom if c.id == custom.id else c for c in self.custom))
        return replace(self, custom=(*others, custom), commands=((custom.id, True), *self.commands))

    def without_custom(self, name: str) -> Preferences:
        return replace(
            self, custom=tuple(c for c in self.custom if c.id != name),
            commands=tuple(pair for pair in self.commands if pair[0] != name),
            keys=tuple(pair for pair in self.keys if pair[0] != name))

    def reset(self) -> Preferences:
        """Valori iniziali, conservando comandi creati e preferiti dell'utente."""
        start = Preferences(starred=self.starred, links_offered=self.links_offered,
                            welcomed=self.welcomed)
        for custom in reversed(self.custom):
            start = start.with_custom(custom)
        return start


CHOICES = {"language": LANGUAGES, "theme": THEMES, "accent": ACCENTS, "density": DENSITIES, "text": TEXT_SIZES,
           "sidebar_side": SIDEBAR_SIDES, "detail_side": DETAIL_SIDES,
           "order": ORDERS, "palette_view": PALETTE_VIEWS}
CARD_STEP = 15
RANGES = {"card_size": (70, 160), "sidebar_share": (10, 35), "detail_share": (25, 70), "log_share": (15, 75)}
PARTS = {"nav", "sections", "actions"}
REQUIRED = {"home"}  # senza questa voce non si tornerebbe più alla schermata iniziale


def _valid(name: str, value, default):
    if name in PARTS:
        return _parts(value, default)
    if name == "skip":
        return folder_names(",".join(v for v in value if isinstance(v, str))
                            if isinstance(value, list) else "")
    if name == "starred":
        return tuple(dict.fromkeys(v for v in value if isinstance(v, str))) if isinstance(
            value, list) else default
    if type(value) is not type(default):
        return default
    if name in CHOICES:
        return value if value in CHOICES[name] else default
    if name in RANGES:
        low, high = RANGES[name]
        return max(low, min(value, high))
    return value


def _keys(value, known: dict[str, Action]) -> tuple[tuple[str, str], ...]:
    return tuple({
        pair[0]: pair[1] for pair in (value if isinstance(value, list) else [])
        if isinstance(pair, list) and len(pair) == 2
        and all(isinstance(v, str) for v in pair) and pair[0] in known
    }.items())


def folder_names(text: str) -> tuple[str, ...]:
    """Nomi separati da virgole, senza doppioni. Un percorso non è un nome."""
    names = (name.strip() for name in text.split(","))
    return tuple({n.lower(): n for n in names if n and not set(n) & set('\\/:*?"<>|')}.values())


def _parts(value, default: Parts) -> Parts:
    """Ordine salvato, senza parti sconosciute; quelle nuove seguono la loro vicina predefinita."""
    known = dict(default)
    result: dict[str, bool] = {}
    for pair in value if isinstance(value, list) else []:
        if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str):
            if pair[0] in known and pair[0] not in result:
                result[pair[0]] = bool(pair[1]) or pair[0] in REQUIRED
    ordered, before = list(result), None
    for name, visible in default:
        if name not in result:
            result[name] = visible
            ordered.insert(ordered.index(before) + 1 if before else 0, name)
        before = name
    return tuple((name, result[name]) for name in ordered)
