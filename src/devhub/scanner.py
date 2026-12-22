"""Scansione in sola lettura: trova progetti combinando più indizi."""

from __future__ import annotations

import json
import os
import re
import shlex
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from html import unescape
from urllib.parse import unquote

from devhub.system import WINDOWS, birth_time

PROJECT_SCORE = 50
CANDIDATE_SCORE = 25
MAX_TEXT_BYTES = 512_000

SKIP_DIRS = {
    "node_modules", "venv", "env", "dist", "build", "target", "out", "bin", "obj",
    "__pycache__", "site-packages", "vendor", "$recycle.bin", "system volume information",
}
# Solo cartelle puntate note: ".A Progetti" è una cartella utente legittima.
SKIP_DOT_DIRS = {
    ".git", ".venv", ".idea", ".vscode", ".vs", ".next", ".nuxt", ".svelte-kit", ".cache",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle", ".claude", ".github",
}

# nome file: (peso, linguaggio)
MARKERS = {
    "pyproject.toml": (60, "Python"),
    "setup.py": (50, "Python"),
    "package.json": (60, "Node.js"),
    "pom.xml": (60, "Java"),
    "build.gradle": (60, "Java"),
    "build.gradle.kts": (60, "Java"),
    "cargo.toml": (60, "Rust"),
    "go.mod": (60, "Go"),
    "pubspec.yaml": (60, "Flutter"),
    "composer.json": (60, "PHP"),
    "requirements.txt": (35, "Python"),
}
MARKER_SUFFIXES = {".sln": (60, "C#"), ".slnx": (60, "C#"), ".csproj": (60, "C#")}
ENTRY_FILES = {"main.py": "Python", "app.py": "Python", "index.html": "Web"}
SOURCE_SUFFIXES = {
    ".py": "Python", ".pyw": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".java": "Java", ".cs": "C#", ".rs": "Rust", ".go": "Go", ".html": "Web",
    ".ps1": "PowerShell", ".bat": "Batch", ".cmd": "Batch", ".sh": "Shell", ".bash": "Shell",
    ".zsh": "Shell", ".command": "Shell", ".shell": "Shell",
}
# Script singoli, fuori dai progetti: ognuno è una voce del catalogo.
WINDOWS_SCRIPTS = {".bat", ".cmd", ".ps1"}
UNIX_SCRIPTS = {".sh", ".bash", ".zsh", ".command", ".shell"}
RUN_HERE = WINDOWS_SCRIPTS | {".sh", ".bash"} if WINDOWS else UNIX_SCRIPTS | {".ps1"}
SCRIPT_FOLDERS = {"script", "scripts", "tools"}  # nei progetti, oltre alla cartella principale
MAX_STARTS = 12
MAX_SCRIPTS = 20  # oltre, una sola voce per tutta la cartella
ONLY_SCRIPTS = {"Batch", "PowerShell", "Shell"}  # con un .exe accanto la voce resta la cartella
# Con questi file accanto la cartella è un programma scaricato: i suoi script sono da confermare.
PROGRAM_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".jar", ".msi"}
# Nomi che da soli non dicono quale progetto sia: si antepone la cartella superiore.
GENERIC_NAMES = {
    "android", "ios", "web", "client", "server", "frontend", "backend", "app", "api", "test",
}
PLACEHOLDER_DESCRIPTIONS = {"a new flutter project.", "add your description here"}
# README generati dai modelli di progetto: non dicono nulla su questo progetto.
TEMPLATE_README = (
    "this project is a starting point for a flutter application",
    "this template provides a minimal setup to get react working",
    "seasoned astronaut? delete this file",
)
BUILD_WRAPPERS = {"gradlew.bat", "mvnw.cmd", "gradlew", "mvnw"}
NOT_TOOLS = BUILD_WRAPPERS | {"activate.bat", "activate.ps1", "deactivate.bat"}
# Pagine HTML singole: ognuna è un progetto, aperto nel browser.
PAGE_SUFFIXES = {".html", ".htm"}
MAX_PAGES = 5  # oltre, è documentazione o un sito scaricato, non pagine scritte a mano

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico"}
# Solo nomi che promettono di mostrare il programma: una foto qualsiasi non lo rappresenta.
IMAGE_NAMES = (
    re.compile(r"screen|schermat|preview|anteprim|cover|copertin|banner|hero|mockup"),
    re.compile(r"^(app[ _-]?)?(logo|icona?)\.\w+$"),
)
# Immagini create dai modelli di progetto (Flutter, Vite, React, UWP): uguali per tutti.
TEMPLATE_IMAGES = re.compile(
    r"web/icons/icon-|windows/runner/|mipmap|appicon|splashscreen|src/assets/hero\.png$|src/logo\.svg$|favicon"
)
IMAGE_BYTES = range(1_000, 20_000_000)
IMAGE_DEPTH = 3
IMAGE_FOLDERS = 300


@dataclass
class Project:
    path: str
    name: str
    score: int
    confirmed: bool
    languages: list[str] = field(default_factory=list)
    description: str = ""
    command: str = ""
    evidence: list[str] = field(default_factory=list)
    image: str = ""  # immagine trovata nel progetto
    file_key: str = ""  # identità nel disco: resta uguale se la cartella viene spostata
    created: float = 0  # secondi Unix
    modified: float = 0  # file più recente, sottocartelle comprese


@dataclass
class ScanResult:
    projects: list[Project]
    folders: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)  # (cartella, motivo)
    newest: dict[str, float] = field(default_factory=dict)  # cartella: file più recente


def scan(root: Path, max_depth: int = 8, skip: tuple[str, ...] = ()) -> ScanResult:
    """skip: nomi di cartelle da non leggere, oltre a quelli esclusi sempre."""
    root = Path(root).resolve()
    with os.scandir(root):  # radice irraggiungibile: errore, non catalogo vuoto
        pass
    result = ScanResult([])
    skipped = frozenset({*SKIP_DIRS, *SKIP_DOT_DIRS, *(name.lower() for name in skip)})
    found = _visit(root, 0, max_depth, False, result, skipped)
    # La radice scelta di solito è un contenitore: conta solo se sotto non c'è altro.
    nested = [p for p in found if p.path != str(root)]
    result.projects = nested or found
    # Dal basso: ogni cartella dà la sua data ai progetti che la contengono.
    owners: dict[str, list[Project]] = {}
    for project in result.projects:
        owners.setdefault(project.path, []).append(project)
    for folder, when in result.newest.items():
        for place in (folder, *map(str, Path(folder).parents)):
            for project in owners.get(place, ()):
                project.modified = max(project.modified, when)
            if place == str(root):
                break
    return result


def _visit(
    folder: Path, depth: int, max_depth: int, inside_project: bool, result: ScanResult,
    skipped: frozenset[str],
) -> list[Project]:
    try:
        with os.scandir(folder) as entries:
            items = list(entries)
        files = {e.name.lower(): e.name for e in items if e.is_file(follow_symlinks=False)}
        dirs = [
            e.name for e in items
            if e.is_dir(follow_symlinks=False) and not e.is_junction()
        ]
    except OSError as exc:
        result.errors.append((str(folder), exc.strerror or str(exc)))
        return []

    if "pyvenv.cfg" in files:
        return []  # ambiente Python con un nome qualsiasi: è pieno di script altrui
    result.folders += 1
    result.newest[str(folder)] = max(_times(items), default=0)
    own_git = ".git" in {d.lower() for d in dirs}
    project = None
    # Dentro un progetto un manifest è un componente, salvo repository Git proprio.
    if not inside_project or own_git:
        project = _evaluate(folder, files, own_git)
        if project and not project.confirmed and set(project.languages) <= ONLY_SCRIPTS:
            project = None  # script con un README accanto: contano gli script, uno per uno
        if project:
            project.created = _created(folder, _times(items))

    found: list[Project] = []
    if depth < max_depth:
        inside = inside_project or bool(project and project.confirmed)
        for name in sorted(dirs, key=str.lower):
            if name.lower() in skipped:
                continue
            found += _visit(folder / name, depth + 1, max_depth, inside, result, skipped)

    if project is None:
        return found + ([] if inside_project else _loose(folder, items, dirs))
    if project.confirmed:
        return [project, *found]
    # Candidato debole: se contiene progetti certi è un contenitore.
    # Gli script nelle sue sottocartelle non bastano: sono parte di lui.
    strong = [p for p in found if p.confirmed and not is_script(p.path)]
    if strong:  # contenitore: le sue pagine sparse contano come quelle di ogni cartella
        strong += [p for p in found if p.confirmed and is_script(p.path)]
        return strong + ([] if inside_project else _loose(folder, items, dirs))
    return [project]


def _evaluate(folder: Path, files: dict[str, str], own_git: bool) -> Project | None:
    score = 0
    evidence: list[str] = []
    languages: list[str] = []

    def add(weight: int, label: str, language: str = "") -> None:
        nonlocal score
        score += weight
        evidence.append(f"{label} (+{weight})")
        if language and language not in languages:
            languages.append(language)

    for low, real in files.items():
        marker = MARKERS.get(low) or MARKER_SUFFIXES.get(Path(low).suffix)
        if marker:
            add(marker[0], real, marker[1])
    if own_git:
        add(40, ".git")
    for low, language in ENTRY_FILES.items():
        if low in files:
            add(25, files[low], language)
    if any(n.startswith("readme") for n in files):
        add(10, "README")
    sources = {SOURCE_SUFFIXES[s] for n in files if (s := Path(n).suffix) in SOURCE_SUFFIXES}
    if sources:
        add(15, "file sorgente")
        languages += [s for s in sorted(sources) if s not in languages]
    if any(n.endswith(".exe") for n in files):
        add(10, "eseguibile", "Windows")

    if score < CANDIDATE_SCORE:
        return None
    pyproject = _load_toml(folder, files.get("pyproject.toml"))
    package = _load_json(folder, files.get("package.json"))
    return Project(
        path=str(folder),
        name=_name(folder),
        score=score,
        confirmed=score >= PROJECT_SCORE,
        languages=languages,
        description=_description(folder, files, pyproject, package),
        command=_command(folder, files, pyproject, package),
        evidence=evidence,
        image=_image(folder, files),
        file_key=file_key(folder),
    )


def is_script(path: str) -> bool:
    """Voce del catalogo che è uno script singolo e non una cartella."""
    return _script_language(Path(path).suffix.lower()) != ""


def _script_language(suffix: str) -> str:
    return SOURCE_SUFFIXES[suffix] if suffix in WINDOWS_SCRIPTS | UNIX_SCRIPTS else ""


def _loose(folder: Path, items: list[os.DirEntry], dirs: list[str]) -> list[Project]:
    return _pages(folder, items, dirs) + _scripts(folder, items)


def _scripts(folder: Path, items: list[os.DirEntry]) -> list[Project]:
    """Script per Windows, Linux e macOS in una cartella che non è un progetto.

    Si trovano tutti su ogni sistema; il comando si propone solo dove lo script può girare.
    """
    found = []
    for item in sorted(items, key=lambda e: e.name.lower()):
        low = item.name.lower()
        try:
            if low in NOT_TOOLS or not item.is_file(follow_symlinks=False):
                continue
            info = item.stat(follow_symlinks=False)
        except OSError:
            continue
        path = folder / item.name
        if info.st_size and _script_language(path.suffix.lower()):
            found.append((path, info))
    if not found:
        return []
    others = {Path(e.name).suffix.lower() for e in items}
    confirmed = not others & PROGRAM_SUFFIXES
    score = PROJECT_SCORE if confirmed else CANDIDATE_SCORE
    if len(found) > MAX_SCRIPTS:
        languages = sorted({_script_language(p.suffix.lower()) for p, _ in found})
        return [Project(
            path=str(folder), name=_name(folder), score=score, confirmed=confirmed,
            languages=languages, evidence=[f"{len(found)} script (+{score})"],
            file_key=file_key(folder), created=_created(folder, _times(items)))]
    result = []
    for path, info in found:
        suffix = path.suffix.lower()
        result.append(Project(
            # Con l'estensione: "copia.bat" e "copia.sh" stanno spesso insieme.
            path=str(path), name=path.name, score=score, confirmed=confirmed,
            languages=[_script_language(suffix)], description=script_description(path),
            command=_here(path.name) if suffix in RUN_HERE else "",
            evidence=[f"script {'Windows' if suffix in WINDOWS_SCRIPTS else 'Linux e macOS'} "
                      f"(+{score})"],
            file_key=file_key(path), created=birth_time(path) or info.st_mtime,
            modified=info.st_mtime))
    return result


def project_starts(folder: Path) -> list[tuple[str, str]]:
    """Script di un progetto che possono girare qui: (nome, comando). Solo da proporre."""
    names = []
    try:
        with os.scandir(folder) as entries:
            items = sorted(entries, key=lambda e: e.name.lower())
        for item in items:
            if item.is_file(follow_symlinks=False):
                names.append(item.name)
        for item in items:
            if item.name.lower() in SCRIPT_FOLDERS and item.is_dir(follow_symlinks=False):
                with os.scandir(item.path) as entries:
                    names += [os.path.join(item.name, e.name)
                              for e in sorted(entries, key=lambda e: e.name.lower())
                              if e.is_file(follow_symlinks=False)]
    except OSError:
        pass  # si propone ciò che si è letto
    return [(name, _here(name)) for name in names
            if Path(name).suffix.lower() in RUN_HERE
            and Path(name).name.lower() not in NOT_TOOLS][:MAX_STARTS]


def script_description(path: Path) -> str:
    """Primo commento dello script, o .SYNOPSIS per PowerShell."""
    text = _page_head(path)
    if found := re.search(r"^[ \t#]*\.SYNOPSIS[ \t]*\r?\n(.+?)(?:\r?\n[ \t#]*(?:\r?\n|\.[A-Z]|#>)|\Z)",
                          text, re.S | re.M | re.I):
        return " ".join(found[1].replace("#", " ").split())[:300]
    mark = (r"@?(?:rem\b|::)" if path.suffix.lower() in (".bat", ".cmd") else r"#")
    # Prima del commento sono ammesse solo le righe con cui iniziano quasi tutti gli script.
    usual = re.compile(r"\s*$|#!|@?echo off\s*$|@?setlocal|@?chcp\b|@?cls\s*$|set -|param\(", re.I)
    lines: list[str] = []
    for line in text.lstrip("\ufeff").splitlines()[:60]:
        comment = re.match(rf"\s*{mark}(?!!)(.*)", line, re.I)
        words = comment[1].strip(" \t#*=-_:") if comment else ""
        if re.search(r"[^\W\d_]{3}", words) and not re.match(r"shellcheck|-\*-|vim?:|coding", words):
            lines.append(words)
        elif lines:
            break  # fine del primo blocco
        elif not comment and not usual.match(line):
            break
    return " ".join(lines)[:300]


def _pages(folder: Path, items: list[os.DirEntry], dirs: list[str]) -> list[Project]:
    """Pagine statiche sparse in una cartella che non è un progetto.

    Escluse index.html, che rende progetto la cartella, e le pagine salvate dal browser,
    che hanno accanto la cartella nome_files.
    """
    folders = {d.lower() for d in dirs}
    pages = [
        e for e in items
        if e.is_file(follow_symlinks=False) and Path(e.name).suffix.lower() in PAGE_SUFFIXES
        and Path(e.name).stem.lower() != "index"
        and not {f"{Path(e.name).stem.lower()}_files", f"{Path(e.name).stem.lower()}_file"}
        & folders
    ]
    if not 0 < len(pages) <= MAX_PAGES:
        return []
    result = []
    for page in sorted(pages, key=lambda e: e.name.lower()):
        path = folder / page.name
        try:
            info = page.stat(follow_symlinks=False)
        except OSError:
            continue
        head = _page_head(path)
        if "saved from url=" in head.lower():
            continue  # salvata dal browser
        result.append(Project(
            path=str(path), name=path.stem, score=PROJECT_SCORE, confirmed=True,
            languages=["Web"], description=page_description(path, head),
            command=_here(page.name), evidence=["pagina HTML (+50)"],
            file_key=file_key(path), created=birth_time(path) or info.st_mtime,
            modified=info.st_mtime,
        ))
    return result


def _page_head(path: Path) -> str:
    """Inizio della pagina o dello script. Senza UTF-8 valido si legge come Windows-1252."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(65_536)
    except OSError:
        return ""
    try:
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            return data[:len(data) // 2 * 2].decode("utf-16", "replace")  # spesso PowerShell
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        if exc.start > len(data) - 4:  # carattere tagliato a fine blocco
            return data[:exc.start].decode("utf-8", "replace")
        return data.decode("cp1252", "replace")


def page_description(path: Path, head: str | None = None) -> str:
    """Descrizione o titolo scritti nella pagina."""
    head = _page_head(path) if head is None else head
    found = re.search(
        r"<meta[^>]+name=[\"']description[\"'][^>]+content=[\"']([^\"']+)", head, re.I
    ) or re.search(r"<title[^>]*>(.*?)</title>", head, re.I | re.S)
    return " ".join(unescape(found.group(1)).split())[:300] if found else ""


def _times(items: list[os.DirEntry]) -> list[float]:
    """Ultima modifica dei file. Gli archivi ZIP senza data danno 1980: si ignorano."""
    times = []
    for item in items:
        try:
            if item.is_file(follow_symlinks=False):
                times.append(item.stat(follow_symlinks=False).st_mtime)
        except OSError:
            continue
    return [t for t in times if t > 631_152_000]  # 1990


def _created(folder: Path, times: list[float]) -> float:
    """Copiare una cartella le dà la data della copia, ma i file conservano la propria.

    Se sono tutti più vecchi della cartella è quindi una copia: vale il file più vecchio.
    Se almeno uno è più recente, quelli vecchi sono stati scaricati o aggiunti dopo.
    """
    try:
        born = birth_time(folder)
        if not born:  # disco che non la conserva
            return min([*times, folder.stat().st_mtime])
    except OSError:
        return 0
    return min(times) if times and max(times) < born else born


def folder_dates(folder: Path) -> tuple[float, float]:
    """Creazione e ultima modifica viste dalla sola cartella principale."""
    try:
        with os.scandir(folder) as entries:
            times = _times(list(entries))
    except OSError:
        return 0, 0
    return _created(folder, times), max(times, default=0)


def file_key(folder: Path) -> str:
    try:
        info = os.stat(folder)
    except OSError:
        return ""
    if not info.st_ino:
        return ""
    key = f"{info.st_dev}:{info.st_ino}"
    # Windows non riusa il numero di una cartella eliminata; altrove capita, e la data distingue.
    born = 0 if WINDOWS else birth_time(folder)
    return f"{key}:{born:.6f}" if born else key


def _name(folder: Path) -> str:
    if folder.name.lower() in GENERIC_NAMES and folder.parent.name:
        return f"{folder.parent.name} / {folder.name}"
    return folder.name or str(folder)


def _read(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            return stream.read(MAX_TEXT_BYTES).decode("utf-8-sig", errors="replace")
    except OSError:
        return ""


def _load_json(folder: Path, name: str | None) -> dict:
    if not name:
        return {}
    try:
        data = json.loads(_read(folder / name))
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def _load_toml(folder: Path, name: str | None) -> dict:
    if not name:
        return {}
    try:
        return tomllib.loads(_read(folder / name))
    except (ValueError, RecursionError):
        return {}


def _table(data: dict, key: str) -> dict:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def _description(folder: Path, files: dict[str, str], pyproject: dict, package: dict) -> str:
    values = [_table(pyproject, "project").get("description"), package.get("description")]
    if "pubspec.yaml" in files:
        text = _read(folder / files["pubspec.yaml"])
        match = re.search(r"^description:[ \t]*([^\s>|].*)$", text, flags=re.M)
        values.append(match[1].strip(" \"'\r") if match else None)
    for value in values:
        if isinstance(value, str) and _meaningful(value):
            return value.strip()[:500]
    for name in ("readme.md", "readme.txt", "readme"):
        if name in files:
            return _first_paragraph(_read(folder / files[name]))
    return ""


def _image(folder: Path, files: dict[str, str]) -> str:
    """Prima immagine del README, altrimenti un file che dal nome mostra il programma."""
    readme = next((files[n] for n in ("readme.md", "readme.txt", "readme") if n in files), "")
    if readme:
        pattern = r"!\[[^\]]*\]\(\s*<?([^)\s>]+)|<img[^>]+src=[\"']([^\"']+)"
        for match in re.finditer(pattern, _read(folder / readme), flags=re.I):
            target = unquote(match[1] or match[2]).lstrip("/")
            path = Path(os.path.normpath(folder / target))
            # Mai fuori dal progetto: un README non deve far aprire percorsi di rete.
            if path.is_relative_to(folder) and _usable_image(path):
                return str(path)

    best: tuple | None = None
    pending, visited = [(folder, 0)], 0
    while pending and visited < IMAGE_FOLDERS:
        current, depth = pending.pop(0)
        visited += 1
        try:
            with os.scandir(current) as entries:
                items = list(entries)
        except OSError:
            continue
        if depth and any(e.name == ".git" for e in items):
            continue  # altro progetto
        for item in items:
            low = item.name.lower()
            if item.is_dir(follow_symlinks=False):
                if (depth < IMAGE_DEPTH and not item.is_junction()
                        and low not in SKIP_DIRS and not low.startswith(".")):
                    pending.append((Path(item.path), depth + 1))
            elif Path(low).suffix in IMAGE_SUFFIXES:
                names = (low, current.name.lower() if depth else "")
                rank = next((i for i, p in enumerate(IMAGE_NAMES) if any(map(p.search, names))), None)
                if rank is not None and _usable_image(Path(item.path)):
                    candidate = (rank, depth, low, item.path)
                    best = min(best, candidate) if best else candidate
    return best[3] if best else ""


def _usable_image(path: Path) -> bool:
    try:
        return (path.suffix.lower() in IMAGE_SUFFIXES and path.is_file()
                and not TEMPLATE_IMAGES.search(path.as_posix().lower())
                and path.stat().st_size in IMAGE_BYTES)
    except (OSError, ValueError):
        return False


def _meaningful(text: str) -> bool:
    return bool(text.strip()) and text.strip().lower() not in PLACEHOLDER_DESCRIPTIONS


def _first_paragraph(text: str) -> str:
    if any(phrase in text.lower() for phrase in TEMPLATE_README):
        return ""
    text = re.sub(r"```.*?```|<!--.*?-->", "", text, flags=re.S)
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [
            line.strip() for line in block.splitlines()
            if line.strip() and not re.match(r"\s*(#|!\[|\[!\[|<|[-*+] |[-=*_]{3,}\s*$|\|)", line)
        ]
        clean = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", " ".join(lines))
        clean = re.sub(r"</?[a-zA-Z][^>]*>", "", clean)
        clean = re.sub(r"[*_`>]", "", clean).strip()
        if len(clean) >= 15 and _meaningful(clean):
            return clean[:500]
    return ""


def _here(name: str) -> str:
    """File della cartella del progetto, scritto come nel terminale del sistema."""
    return f'".\\{name}"' if WINDOWS else shlex.quote(f"./{name}")


def _command(folder: Path, files: dict[str, str], pyproject: dict, package: dict) -> str:
    """Solo suggerimento: parte soltanto dopo l'approvazione dell'utente."""
    scripts = _table(package, "scripts")
    manager = "npm"
    if "pnpm-lock.yaml" in files:
        manager = "pnpm"
    elif "yarn.lock" in files:
        manager = "yarn"
    for script in ("dev", "start"):
        if script in scripts:
            return f"{manager} run {script}"

    python = "python" if WINDOWS else "python3"
    if "uv.lock" in files:
        python = "uv run python"
    else:
        for env in (".venv", "venv"):
            inside = r"Scripts\python.exe" if WINDOWS else "bin/python"
            if (folder / env / inside).is_file():
                python = rf".\{env}\{inside}" if WINDOWS else f"./{env}/{inside}"
                break
    entry_points = _table(_table(pyproject, "project"), "scripts")
    if entry_points and "uv.lock" in files:
        return f"uv run {next(iter(entry_points))}"
    for name in ("main.py", "app.py"):
        if name in files:
            return f"{python} {files[name]}"
    if "cargo.toml" in files:
        return "cargo run"
    if "go.mod" in files:
        return "go run ."
    if "pubspec.yaml" in files:
        return "flutter run"
    # Accanto ai sorgenti un .exe è quasi sempre uno strumento di supporto, non il programma.
    has_sources = any(Path(n).suffix in SOURCE_SUFFIXES for n in files)
    suffixes = (".sh", ".command") if not WINDOWS else (".bat", ".cmd", ".ps1") if has_sources else (".exe",)
    for suffix in suffixes:
        matches = sorted(
            real for low, real in files.items()
            if low.endswith(suffix) and low not in BUILD_WRAPPERS
        )
        if len(matches) == 1:
            return _here(matches[0])
    return files.get("index.html", "")
