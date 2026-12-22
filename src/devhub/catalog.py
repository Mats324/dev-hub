"""Catalogo SQLite: identità stabile, correzioni dell'utente, ricerca full-text."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

from devhub.i18n import tr
from devhub.names import display_name, name_year
from devhub.query import Query, parse, tag_key
from devhub.scanner import Project, ScanResult, file_key, folder_dates, is_script
from devhub.system import LINUX

SCHEMA_VERSION = 4
STOPWORDS = set(
    "a ad al alla che con da dal del della delle dei di e ed gli i il in la le lo mi nel "
    "o per su tra un una uno the for and of to with".split()
)

# I campi user_* e review appartengono all'utente: la scansione non li scrive mai.
SCHEMA = """
CREATE TABLE IF NOT EXISTS root (path TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE project (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE COLLATE NOCASE,
    file_key TEXT NOT NULL DEFAULT '',
    missing INTEGER NOT NULL DEFAULT 0,
    name TEXT NOT NULL, score INTEGER NOT NULL, confirmed INTEGER NOT NULL,
    languages TEXT NOT NULL, description TEXT NOT NULL,
    command TEXT NOT NULL, evidence TEXT NOT NULL,
    user_name TEXT NOT NULL DEFAULT '',
    user_description TEXT NOT NULL DEFAULT '',
    favorite INTEGER NOT NULL DEFAULT 0,
    review TEXT NOT NULL DEFAULT '' CHECK (review IN ('', 'confirmed', 'ignored')),
    last_opened_at TEXT
);
CREATE INDEX project_file_key ON project(file_key);
CREATE VIRTUAL TABLE project_fts USING fts5(
    name, description, languages, path, tokenize = "unicode61 remove_diacritics 2"
);
"""

if LINUX:  # lì "App" e "app" sono due cartelle diverse
    SCHEMA = SCHEMA.replace(" COLLATE NOCASE", "")

PROFILE_SCHEMA = """
CREATE TABLE profile (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    command TEXT NOT NULL,
    cwd TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL CHECK (mode IN ('managed', 'terminal')),
    approved TEXT NOT NULL DEFAULT ''
);
CREATE INDEX profile_project ON profile(project_id);
"""
# image è trovata dalla scansione; la tabella image contiene le copie scelte dall'utente.
IMAGE_SCHEMA = """
ALTER TABLE project ADD COLUMN image TEXT NOT NULL DEFAULT '';
ALTER TABLE project ADD COLUMN hide_image INTEGER NOT NULL DEFAULT 0;
CREATE TABLE image (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    file TEXT NOT NULL,
    position INTEGER NOT NULL
);
CREATE INDEX image_project ON image(project_id);
CREATE TABLE setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
DATE_SCHEMA = """
ALTER TABLE project ADD COLUMN created REAL NOT NULL DEFAULT 0;
ALTER TABLE project ADD COLUMN modified REAL NOT NULL DEFAULT 0;
"""
# ordine: criterio; le date mancanti finiscono in fondo
ORDERS = {
    "created": lambda e: -e.created,
    "oldest": lambda e: e.created or float("inf"),
    "modified": lambda e: -e.modified,
    "name": lambda e: e.name.lower(),
}
PROJECT_ROWS = (
    "SELECT project.*, EXISTS(SELECT 1 FROM profile WHERE project_id = project.id) "
    "AS has_profile, EXISTS(SELECT 1 FROM image WHERE project_id = project.id) "
    "AS has_image FROM project"
)


@dataclass(frozen=True)
class Image:
    id: int  # 0: trovata nel progetto, non copiata
    path: str


@dataclass(frozen=True)
class Profile:
    id: int  # 0: suggerito dalla scansione, non ancora salvato
    project_id: int
    name: str
    command: str
    cwd: str = ""
    mode: str = "managed"
    approved: str = ""  # impronta approvata; vuota se mai approvato


@dataclass(frozen=True)
class Entry:
    """Progetto come lo vede l'utente: le sue correzioni vincono sui dati rilevati."""

    id: int
    path: str
    location: str
    name: str
    description: str
    detected_name: str
    detected_description: str
    languages: tuple[str, ...]
    command: str
    evidence: tuple[str, ...]
    score: int
    confirmed: bool
    ignored: bool
    missing: bool
    favorite: bool
    last_opened_at: str | None
    images: tuple[Image, ...] = ()  # la prima è la copertina
    created: float = 0  # secondi Unix; 0 se sconosciuta
    modified: float = 0
    year: int = 0  # anno messo davanti al nome della cartella

    def has_tag(self, tag: str, running: frozenset[int] | set[int] = frozenset(),
                exact: bool = True) -> bool:
        """Etichetta normalizzata con query.tag_key: stato o linguaggio."""
        states = {
            "favorite": self.favorite, "review": not self.confirmed and not self.missing,
            "confirmed": self.confirmed, "missing": self.missing, "running": self.id in running,
            "recent": self.last_opened_at is not None, "script": is_script(self.path),
        }
        if tag in states:
            return states[tag]
        keys = [tag_key(name) for name in self.languages]
        return tag in keys if exact else any(k.startswith(tag) for k in keys)

    def in_period(self, period) -> bool:
        if period.year and self.year == period.year:
            return True
        return period.contains(self.modified if period.field == "modified" else self.created)

    def in_view(self, view: str) -> bool:
        if view == "ignored":
            return self.ignored
        if self.ignored:
            return False
        if view.startswith("lang:"):
            return view[5:] in self.languages
        return {
            "all": True,
            "favorites": self.favorite,
            "recent": self.last_opened_at is not None,
            "review": not self.confirmed and not self.missing,
            "missing": self.missing,
        }[view]


class Catalog:
    def __init__(self, path: Path | str, images: Path | None = None):
        self.images_dir = images or Path(path).parent / "images"
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self._migrate(path)
        self.db.execute("PRAGMA foreign_keys = ON")

    def close(self) -> None:
        self.db.close()

    def _migrate(self, path: Path | str) -> None:
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version == SCHEMA_VERSION:
            return
        if version > SCHEMA_VERSION:
            raise RuntimeError(tr("Catalogo creato da una versione più recente di DEV HUB"))
        old = self.db.execute("SELECT 1 FROM sqlite_master WHERE name = 'project'").fetchone()
        if old:
            self._backup(Path(path), version)
        if version < 1:
            self._create_projects(bool(old))
        if version < 2:
            self._run_migration(PROFILE_SCHEMA, 2)
        if version < 3:
            self._run_migration(IMAGE_SCHEMA, 3)
        self._run_migration(DATE_SCHEMA, 4)
        with self.db:
            for row in self.db.execute("SELECT id, path FROM project").fetchall():
                self.db.execute("UPDATE project SET created = ?, modified = ? WHERE id = ?",
                                (*folder_dates(Path(row["path"])), row["id"]))

    def _create_projects(self, old: bool) -> None:
        before = after = ""
        if old:
            before = "DROP TABLE project_fts; ALTER TABLE project RENAME TO project_old;"
            columns = "id, path, name, score, confirmed, languages, description, command, evidence"
            after = (
                f"INSERT INTO project ({columns}) SELECT {columns} FROM project_old;"
                "DROP TABLE project_old;"
            )
        self._run_migration(f"{before} {SCHEMA} {after}", 1)
        with self.db:
            for row in self.db.execute("SELECT id, path FROM project").fetchall():
                self.db.execute(
                    "UPDATE project SET file_key = ? WHERE id = ?",
                    (file_key(Path(row["path"])), row["id"]),
                )
            self._reindex()

    def _run_migration(self, script: str, version: int) -> None:
        try:
            self.db.executescript(f"BEGIN; {script} PRAGMA user_version = {version}; COMMIT;")
        except sqlite3.Error:
            self.db.rollback()
            raise

    def _backup(self, path: Path, version: int) -> None:
        folder = path.parent / "backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = sqlite3.connect(folder / f"{path.stem}-v{version}-{stamp}.db")
        try:
            self.db.backup(target)
        finally:
            target.close()

    # Cartelle

    def roots(self) -> list[str]:
        return [r["path"] for r in self.db.execute("SELECT path FROM root ORDER BY path")]

    def remove_root(self, root: str) -> None:
        files = self._image_files()
        with self.db:
            self.db.execute("DELETE FROM root WHERE path = ?", (root,))
            remaining = self.roots()
            for row in self.db.execute("SELECT id, path FROM project").fetchall():
                if _owner(row["path"], remaining) is None:
                    self.db.execute("DELETE FROM project WHERE id = ?", (row["id"],))
            self._reindex()
        self._delete_unused(files)

    def store(self, root: str, result: ScanResult) -> None:
        """Unisce una scansione al catalogo senza toccare i dati dell'utente."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO root VALUES (?)", (root,))
            seen = {self._merge(project) for project in result.projects}
            roots = self.roots()
            unreadable = [path for path, _ in result.errors]
            for row in self.db.execute(PROJECT_ROWS).fetchall():
                owner = _owner(row["path"], roots)
                if row["id"] in seen or owner is None or owner.lower() != root.lower():
                    continue
                if _owner(row["path"], unreadable):
                    continue  # non letta: non sappiamo se il progetto esista ancora
                if not os.path.exists(row["path"]):
                    self.db.execute("UPDATE project SET missing = 1 WHERE id = ?", (row["id"],))
                elif not _has_user_data(row):
                    self.db.execute("DELETE FROM project WHERE id = ?", (row["id"],))
            self._reindex()

    def _merge(self, project: Project) -> int:
        row = self.db.execute(
            "SELECT id FROM project WHERE path = ?", (project.path,)
        ).fetchone()
        if row is None and project.file_key:
            # Stessa cartella nel disco e vecchio percorso sparito: è stata spostata.
            row = next(
                (r for r in self.db.execute(
                    "SELECT id, path FROM project WHERE file_key = ?", (project.file_key,))
                 if not os.path.exists(r["path"]) and _same_folder(project.file_key, r["path"], project.path)),
                None,
            )
        values = (
            project.path, project.file_key, project.name, project.score, project.confirmed,
            json.dumps(project.languages), project.description, project.command,
            json.dumps(project.evidence, ensure_ascii=False), project.image,
            project.created, project.modified,
        )
        if row:
            self.db.execute(
                "UPDATE project SET path=?, file_key=?, name=?, score=?, confirmed=?, "
                "languages=?, description=?, command=?, evidence=?, image=?, created=?, modified=?, "
                "missing=0 WHERE id=?",
                (*values, row["id"]),
            )
            return row["id"]
        return self.db.execute(
            "INSERT INTO project (path, file_key, name, score, confirmed, languages, "
            "description, command, evidence, image, created, modified) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", values,
        ).lastrowid

    # Azioni dell'utente

    def set_favorite(self, project_id: int, favorite: bool) -> None:
        self._update(project_id, "favorite = ?", favorite)

    def set_review(self, project_id: int, review: str) -> None:
        self._update(project_id, "review = ?", review)

    def mark_opened(self, project_id: int) -> None:
        self._update(project_id, "last_opened_at = ?", datetime.now(timezone.utc).isoformat())

    def edit(self, project_id: int, name: str, description: str) -> None:
        """Un campo vuoto, o uguale al rilevato, torna a seguire la scansione."""
        row = self.db.execute("SELECT * FROM project WHERE id = ?", (project_id,)).fetchone()
        name, description = name.strip(), description.strip()
        with self.db:
            self.db.execute(
                "UPDATE project SET user_name = ?, user_description = ? WHERE id = ?",
                ("" if name == row["name"] else name,
                 "" if description == row["description"] else description, project_id),
            )
            self._reindex()

    def relink(self, project_id: int, path: str) -> bool:
        """Collega un progetto spostato. False se il percorso ha già dati propri."""
        with self.db:
            other = self.db.execute(
                PROJECT_ROWS + " WHERE path = ? AND id <> ?", (path, project_id)
            ).fetchone()
            if other:
                if _has_user_data(other):
                    return False
                self.db.execute("DELETE FROM project WHERE id = ?", (other["id"],))
            self.db.execute(
                "UPDATE project SET path = ?, file_key = ?, missing = 0 WHERE id = ?",
                (path, file_key(Path(path)), project_id),
            )
            self._reindex()
        return True

    def forget(self, project_id: int) -> None:
        files = self._image_files()
        with self.db:
            self.db.execute("DELETE FROM project WHERE id = ?", (project_id,))
            self._reindex()
        self._delete_unused(files)

    def _update(self, project_id: int, assignment: str, value) -> None:
        with self.db:
            self.db.execute(f"UPDATE project SET {assignment} WHERE id = ?", (value, project_id))

    # Immagini e impostazioni

    def add_image(self, project_id: int, png: bytes) -> None:
        """Copia l'immagine nei dati di DEV HUB e la mette in fondo alle altre."""
        self.images_dir.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}.png"
        (self.images_dir / name).write_bytes(png)
        with self.db:
            self.db.execute(
                "INSERT INTO image (project_id, file, position) SELECT ?, ?, "
                "coalesce(max(position), 0) + 1 FROM image WHERE project_id = ?",
                (project_id, name, project_id),
            )

    def set_cover(self, image_id: int) -> None:
        with self.db:
            self.db.execute(
                "UPDATE image SET position = (SELECT min(position) - 1 FROM image AS other "
                "WHERE other.project_id = image.project_id) WHERE id = ?", (image_id,)
            )

    def remove_image(self, project_id: int, image: Image) -> None:
        """Elimina la copia; l'immagine trovata nel progetto viene solo nascosta."""
        if not image.id:
            self._update(project_id, "hide_image = ?", 1)
            return
        files = self._image_files()
        with self.db:
            self.db.execute("DELETE FROM image WHERE id = ?", (image.id,))
        self._delete_unused(files)

    def _image_files(self) -> set[str]:
        return {row["file"] for row in self.db.execute("SELECT file FROM image")}

    def _delete_unused(self, before: set[str]) -> None:
        for name in before - self._image_files():
            try:
                (self.images_dir / name).unlink(missing_ok=True)
            except OSError:
                pass  # file in uso: resta una copia inutile, non un errore per l'utente

    def setting(self, key: str, default: str = "") -> str:
        row = self.db.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO setting VALUES (?, ?)", (key, value))

    # Profili di avvio

    def profiles(self, entry: Entry) -> list[Profile]:
        """Profili salvati; se non ce ne sono, quello suggerito dalla scansione."""
        rows = self.db.execute(
            "SELECT * FROM profile WHERE project_id = ? ORDER BY id", (entry.id,)
        )
        saved = [Profile(**dict(row)) for row in rows]
        if not saved and entry.command:
            return [Profile(0, entry.id, "Avvio", entry.command)]
        return saved

    def save_profile(self, profile: Profile) -> Profile:
        values = (profile.name, profile.command, profile.cwd, profile.mode, profile.approved)
        with self.db:
            if profile.id:
                self.db.execute(
                    "UPDATE profile SET name=?, command=?, cwd=?, mode=?, approved=? WHERE id=?",
                    (*values, profile.id),
                )
                return profile
            cursor = self.db.execute(
                "INSERT INTO profile (name, command, cwd, mode, approved, project_id) "
                "VALUES (?,?,?,?,?,?)", (*values, profile.project_id),
            )
        return replace(profile, id=cursor.lastrowid)

    def delete_profile(self, profile_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM profile WHERE id = ?", (profile_id,))

    # Lettura

    def _reindex(self) -> None:
        self.db.execute("DELETE FROM project_fts")
        self.db.execute(
            "INSERT INTO project_fts (rowid, name, description, languages, path) "
            "SELECT id, user_name || ' ' || name, "
            "iif(user_description <> '', user_description, description), languages, path "
            "FROM project"
        )

    def entries(self) -> list[Entry]:
        roots = self.roots()
        images: dict[int, list[Image]] = {}
        for row in self.db.execute("SELECT * FROM image ORDER BY position, id"):
            images.setdefault(row["project_id"], []).append(
                Image(row["id"], str(self.images_dir / row["file"])))
        entries = [
            _entry(r, roots, images.get(r["id"], []))
            for r in self.db.execute("SELECT * FROM project")
        ]
        return sorted(entries, key=lambda e: (e.name.lower(), e.path.lower()))

    def counts(self) -> tuple[dict[str, int], list[tuple[str, int]]]:
        """Contatori delle viste e linguaggi presenti, dal più usato."""
        entries = self.entries()
        views = {
            view: sum(e.in_view(view) for e in entries)
            for view in ("all", "favorites", "recent", "review", "missing", "ignored")
        }
        languages = Counter(lang for e in entries if not e.ignored for lang in e.languages)
        return views, sorted(languages.items(), key=lambda x: (-x[1], x[0]))

    def search(self, text: str = "", view: str = "all", order: str = "",
               running: frozenset[int] | set[int] = frozenset()) -> list[Entry]:
        """Con un testo vince la pertinenza; order vale per l'elenco completo.

        Etichette (#python) e date (2024, marzo 2025) restringono l'elenco: vedi query.py.
        """
        entries = [e for e in self.entries() if e.in_view(view)]
        query = parse(text)
        if query.filters:
            entries = self._filter(entries, query, running)
            text = query.words
        words = re.findall(r"[^\W_]+", text.lower())
        terms = [w for w in words if w not in STOPWORDS] or words
        if not terms:
            if view == "recent":
                entries.sort(key=lambda e: e.last_opened_at, reverse=True)
            elif order:
                entries.sort(key=ORDERS[order])
            return entries

        points: Counter[int] = Counter()
        for term in terms:
            # FTS5 non ha stemming italiano: il prefisso corto lega
            # "convertire" a "conversione", con peso minore del prefisso pieno.
            stem = term[: max(4, round(len(term) * 0.6))]
            for prefix, weight in {stem: 1.0, term: 3.0}.items():
                for row in self.db.execute(
                    "SELECT rowid, bm25(project_fts, 8, 4, 2, 0.5) AS rank "
                    "FROM project_fts WHERE project_fts MATCH ?", (f'"{prefix}"*',),
                ):
                    relevance = max(0.0, -row["rank"])
                    points[row["rowid"]] += weight + relevance / (1 + relevance)
            for entry in entries:
                if term in entry.name.lower():
                    points[entry.id] += 5.0
        found = [e for e in entries if points[e.id]]
        return sorted(found, key=lambda e: (-points[e.id], not e.confirmed))

    @staticmethod
    def _filter(entries: list[Entry], query: Query, running) -> list[Entry]:
        # "#c" con un linguaggio C vuole quello; senza, vale come inizio ("#py": Python).
        known = {tag_key(name) for e in entries for name in e.languages}
        return [e for e in entries
                if all(e.has_tag(t, running, t in known) for t in query.tags)
                and all(e.in_period(p) for p in query.periods)]


def _pure(path: str) -> PurePath:
    """Un catalogo importato può contenere percorsi di un altro sistema."""
    return PurePosixPath(path) if path.startswith("/") else PureWindowsPath(path)


def _same_folder(key: str, old: str, new: str) -> bool:
    """Linux riusa subito il numero di una cartella eliminata. Se il disco non conserva la data
    di creazione, che li distingue, si segue solo chi ha lo stesso nome: un progetto nuovo non
    deve ricevere i dati di uno cancellato."""
    return not LINUX or key.count(":") == 2 or _pure(old).name == _pure(new).name


def _owner(path: str, roots: list[str]) -> str | None:
    """Radice più specifica che contiene il percorso."""
    target = _pure(path)
    matches = [r for r in roots
               if type(_pure(r)) is type(target) and target.is_relative_to(_pure(r))]
    return max(matches, key=len, default=None)


def _has_user_data(row: sqlite3.Row) -> bool:
    return bool(
        row["favorite"] or row["review"] or row["user_name"]
        or row["user_description"] or row["last_opened_at"] or row["has_profile"]
        or row["has_image"] or row["hide_image"]
    )


def _entry(row: sqlite3.Row, roots: list[str], images: list[Image]) -> Entry:
    if row["image"] and not row["hide_image"] and not row["missing"]:
        images = [*images, Image(0, row["image"])]
    owner = _owner(row["path"], roots)
    location = str(_pure(row["path"]).relative_to(_pure(owner))) if owner else row["path"]
    return Entry(
        id=row["id"], path=row["path"],
        location=row["path"] if location == "." else location,
        name=row["user_name"] or display_name(row["name"]),
        description=row["user_description"] or row["description"],
        detected_name=display_name(row["name"]), detected_description=row["description"],
        languages=tuple(json.loads(row["languages"])), command=row["command"],
        evidence=tuple(json.loads(row["evidence"])), score=row["score"],
        confirmed=bool(row["confirmed"]) or row["review"] == "confirmed",
        ignored=row["review"] == "ignored", missing=bool(row["missing"]),
        favorite=bool(row["favorite"]), last_opened_at=row["last_opened_at"],
        images=tuple(images), created=row["created"], modified=row["modified"],
        year=name_year(row["name"]),
    )
