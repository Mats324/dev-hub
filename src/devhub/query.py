"""Ricerca con etichette e date, uguale nella finestra e nella palette.

    #python  tag:docker  #daconfermare       etichetta
    2024  2024-05  05/2024  18/12/2026       creazione (o anno davanti al nome)
    marzo 2025  creato:2025  modificato:2026-03
Il resto del testo si cerca come prima, per nome e descrizione.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

MONTHS = {name: number for number, names in enumerate((
    ("gennaio", "gen", "january", "jan"), ("febbraio", "feb", "february"),
    ("marzo", "mar", "march"), ("aprile", "apr", "april"), ("maggio", "mag", "may"),
    ("giugno", "giu", "june", "jun"), ("luglio", "lug", "july", "jul"),
    ("agosto", "ago", "august", "aug"), ("settembre", "set", "september", "sep"),
    ("ottobre", "ott", "october", "oct"), ("novembre", "nov", "november"),
    ("dicembre", "dic", "december", "dec")), 1) for name in names}
FIELDS = {"creato": "created", "creata": "created", "data": "created", "modificato": "modified",
          "modificata": "modified", "created": "created", "date": "created",
          "modified": "modified"}
# Etichette di stato: tutte le forme portano allo stesso nome.
STATES = {
    "preferito": "favorite", "preferiti": "favorite", "stella": "favorite",
    "daconfermare": "review", "confermare": "review", "review": "review",
    "confermato": "confirmed", "confermati": "confirmed",
    "nontrovato": "missing", "nontrovati": "missing", "mancante": "missing",
    "inesecuzione": "running", "esecuzione": "running", "attivo": "running",
    "recente": "recent", "recenti": "recent",
    "script": "script", "scripts": "script", "docker": "docker", "servizio": "service", "servizi": "service",
    "collegamento": "link", "collegamenti": "link", "trovato": "found", "trovati": "found",
    # in inglese
    "favorite": "favorite", "favorites": "favorite", "favourite": "favorite", "starred": "favorite",
    "toreview": "review", "unconfirmed": "review", "confirmed": "confirmed", "missing": "missing",
    "running": "running", "recent": "recent", "service": "service", "services": "service",
    "link": "link", "links": "link", "found": "found",
}


@dataclass(frozen=True)
class Period:
    field: str  # "created" o "modified"
    start: float
    end: float  # escluso
    year: int = 0  # vale anche l'anno davanti al nome

    def contains(self, seconds: float) -> bool:
        return bool(seconds) and self.start <= seconds < self.end


@dataclass(frozen=True)
class Query:
    words: str = ""
    tags: tuple[str, ...] = ()  # normalizzate: vedi tag_key
    periods: tuple[Period, ...] = ()

    @property
    def filters(self) -> bool:
        return bool(self.tags or self.periods)


def tag_key(text: str) -> str:
    """"Da confermare", "da-confermare" e "#DaConfermare" sono la stessa etichetta."""
    key = re.sub(r"[\s_\-.]+", "", text.lower().lstrip("#"))
    return STATES.get(key, key)


def _span(year: int, month: int = 0, day: int = 0) -> tuple[float, float] | None:
    try:
        if day:
            start = datetime(year, month, day)
            end = datetime.fromordinal(start.toordinal() + 1)
        elif month:
            start = datetime(year, month, 1)
            end = datetime(year + (month == 12), month % 12 + 1, 1)
        else:
            start, end = datetime(year, 1, 1), datetime(year + 1, 1, 1)
    except ValueError:
        return None
    return start.timestamp(), end.timestamp()


def _date(text: str) -> tuple[int, int, int] | None:
    """Anno, mese, giorno (0 se mancano) da una data scritta in uno dei modi comuni.

    Solo anni plausibili: "2048" in "2048 game" resta una parola.
    """
    result = _numbers(text)
    if result and 1990 <= result[0] <= datetime.now().year + 1:
        return result
    return None


def _numbers(text: str) -> tuple[int, int, int] | None:
    if found := re.fullmatch(r"((?:19|20)\d{2})(?:-(\d{1,2})(?:-(\d{1,2}))?)?", text):
        return int(found[1]), int(found[2] or 0), int(found[3] or 0)
    if found := re.fullmatch(r"(?:(\d{1,2})[/.-])?(\d{1,2})[/.-]((?:19|20)\d{2})", text):
        return int(found[3]), int(found[2]), int(found[1] or 0)
    return None


def parse(text: str) -> Query:
    tokens = text.split()
    words, tags, periods = [], [], []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        lower = token.lower()
        field, _, value = lower.partition(":")
        if lower.startswith("#") and len(lower) > 1:
            tags.append(tag_key(lower))
        elif field == "tag" and value:
            tags.append(tag_key(value))
        else:
            chosen = FIELDS.get(field) if value else None
            spec = value if chosen else lower
            following = tokens[position + 1].lower() if position + 1 < len(tokens) else ""
            date = _date(spec)
            if spec in MONTHS and (year := _date(following)) and not year[1]:
                date, position = (year[0], MONTHS[spec], 0), position + 1
            span = _span(*date) if date and (date[1] or 1) <= 12 else None
            if span:
                field_ = chosen or "created"
                periods.append(Period(field_, *span, date[0] if not chosen and not date[1] else 0))
            else:
                words.append(token)
        position += 1
    return Query(" ".join(words), tuple(tags), tuple(periods))
