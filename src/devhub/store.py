"""Custodia dei dati: controllo all'avvio, copie giornaliere, esportazione e importazione."""

from __future__ import annotations

import os
import re
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from devhub.catalog import SCHEMA_VERSION
from devhub.i18n import tr

DATABASE, IMAGES, BACKUPS = "devhub.db", "images", "backups"
PENDING = "import"  # catalogo importato e già controllato: entra in uso al prossimo avvio
KEEP = 7
MAX_BYTES = 4 * 1024 ** 3
IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.png")  # i nomi che crea DEV HUB
# Non escono e non entrano: i comandi vanno approvati di nuovo su ogni computer.
PRIVATE = ("approved_commands", "updates", "geometry", "scanned")


class StoreError(Exception):
    """Problema da mostrare così com'è."""


def healthy(file: Path) -> bool:
    """Falso solo se il database è danneggiato. Se è occupato o illeggibile l'errore prosegue."""
    db = sqlite3.connect(file)
    try:
        return db.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok"
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError:
        return False
    finally:
        db.close()


def _copy(source: Path, target: Path) -> None:
    """Copia coerente anche mentre DEV HUB scrive."""
    one, other = sqlite3.connect(source), sqlite3.connect(target)
    try:
        one.backup(other)
    finally:
        other.close()
        one.close()


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def backup_if_due(folder: Path) -> bool:
    """Una copia al giorno, le ultime KEEP. Le immagini non si copiano: DEV HUB non le cambia."""
    place = folder / BACKUPS
    target = place / f"devhub-auto-{datetime.now():%Y%m%d}.db"
    if target.exists():
        return False
    place.mkdir(exist_ok=True)
    temporary = target.with_suffix(".new")
    temporary.unlink(missing_ok=True)
    _copy(folder / DATABASE, temporary)
    os.replace(temporary, target)
    for old in sorted(place.glob("devhub-auto-*.db"))[:-KEEP]:
        old.unlink(missing_ok=True)
    return True


def last_backup(folder: Path) -> Path | None:
    """La copia integra più recente, automatica o fatta prima di un aggiornamento."""
    files = [f for f in (folder / BACKUPS).glob("devhub-*.db")
             if not f.name.startswith("devhub-damaged")]
    for file in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            if healthy(file) and _version(file):
                return file
        except sqlite3.Error:
            continue
    return None


def _version(file: Path) -> int:
    """Versione del formato; 0 se non è un catalogo."""
    db = sqlite3.connect(file)
    try:
        found = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'project'").fetchone()
        return db.execute("PRAGMA user_version").fetchone()[0] if found else 0
    finally:
        db.close()


def set_aside(folder: Path, why: str) -> None:
    """Sposta il catalogo tra le copie, senza cancellarlo. why: damaged oppure replaced."""
    (folder / BACKUPS).mkdir(exist_ok=True)
    stamp = _stamp()
    # Prima i file ausiliari: accanto a un altro database lo danneggerebbero.
    for end in ("-journal", "-wal", "-shm", ""):
        file = folder / (DATABASE + end)
        if file.exists():
            os.replace(file, folder / BACKUPS / f"devhub-{why}-{stamp}.db{end}")


def restore(folder: Path, backup: Path) -> None:
    temporary = folder / (DATABASE + ".new")
    shutil.copyfile(backup, temporary)
    set_aside(folder, "damaged")
    os.replace(temporary, folder / DATABASE)


# Esporta e importa

def _strip(file: Path, images: set[str]) -> None:
    """Toglie approvazioni e dati di questo computer, e le immagini che non ci sono."""
    db = sqlite3.connect(file)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        with db:
            if version >= 2:
                db.execute("UPDATE profile SET approved = ''")
            if version >= 3:
                db.executemany("DELETE FROM setting WHERE key = ?", [(k,) for k in PRIVATE])
                for name, in db.execute("SELECT DISTINCT file FROM image").fetchall():
                    if name not in images:
                        db.execute("DELETE FROM image WHERE file IS ?", (name,))
                # Percorsi di immagini nei progetti: le ritrova la prossima lettura. Uno di rete,
                # in un file preparato da altri, farebbe contattare quel computer.
                db.execute("UPDATE project SET image = ''")
        db.execute("VACUUM")  # altrimenti i dati tolti resterebbero leggibili nel file
    finally:
        db.close()


def export(folder: Path, target: Path) -> None:
    """Un solo file .zip con catalogo e immagini. La rete resta fuori."""
    temporary = target.with_name(target.name + ".new")
    images = {f.name: f for f in (folder / IMAGES).glob("*") if IMAGE_NAME.fullmatch(f.name)}
    try:
        with tempfile.TemporaryDirectory() as work:
            copy = Path(work) / DATABASE
            _copy(folder / DATABASE, copy)
            _strip(copy, set(images))
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(copy, DATABASE)
                for name, file in sorted(images.items()):
                    archive.write(file, f"{IMAGES}/{name}", zipfile.ZIP_STORED)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_import(folder: Path, source: Path) -> None:
    """Controlla ed estrae in una cartella a parte: il catalogo in uso non cambia."""
    wrong = StoreError(tr("Questo file non è un'esportazione di DEV HUB, oppure è danneggiato."))
    work, ready = folder / (PENDING + ".new"), folder / PENDING
    shutil.rmtree(work, ignore_errors=True)
    try:
        (work / IMAGES).mkdir(parents=True)
        with zipfile.ZipFile(source) as archive:
            infos = archive.infolist()
            if sum(i.file_size for i in infos) > MAX_BYTES:
                raise wrong
            names = set()
            for info in infos:
                head, _, name = info.filename.rpartition("/")
                if info.filename != DATABASE and not (
                        head == IMAGES and IMAGE_NAME.fullmatch(name)):
                    continue  # nessun altro nome diventa un percorso
                # ZipFile si ferma da solo alla dimensione dichiarata e controlla il CRC.
                with archive.open(info) as inside, open(work / info.filename, "wb") as out:
                    shutil.copyfileobj(inside, out)
                names.add(name)
        database = work / DATABASE
        if not database.is_file() or not healthy(database):
            raise wrong
        version = _version(database)
        if version > SCHEMA_VERSION:
            raise StoreError(tr("Esportazione creata da una versione più recente di DEV HUB: "
                                "aggiorna prima questo."))
        db = sqlite3.connect(database)
        extra = db.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger', 'view')").fetchone()
        db.close()
        if not version or extra:
            raise wrong
        _strip(database, names)
        shutil.rmtree(ready, ignore_errors=True)
        os.replace(work, ready)
    except (zipfile.BadZipFile, sqlite3.Error, EOFError, NotImplementedError, RuntimeError) as exc:
        raise wrong from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cancel_import(folder: Path) -> None:
    shutil.rmtree(folder / PENDING, ignore_errors=True)


def apply_import(folder: Path) -> bool:
    """All'avvio, prima di aprire il catalogo. Interrotto a metà, riprende da dove era."""
    ready = folder / PENDING
    if not (ready / DATABASE).is_file():
        shutil.rmtree(ready, ignore_errors=True)
        return False
    (folder / IMAGES).mkdir(exist_ok=True)
    for file in (ready / IMAGES).glob("*.png"):
        os.replace(file, folder / IMAGES / file.name)
    set_aside(folder, "replaced")
    os.replace(ready / DATABASE, folder / DATABASE)
    shutil.rmtree(ready, ignore_errors=True)
    return True
