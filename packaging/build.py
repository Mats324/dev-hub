"""Crea i file da distribuire in dist/: uv run --group build python packaging/build.py

DevHub/ (programma), DevHub-VERSIONE-portable.zip, DevHub-VERSIONE-setup.exe se c'è Inno Setup,
node.py, install.sh e SHA256SUMS. Il programma creato viene provato con --self-check.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST, WORK = ROOT / "dist", ROOT / "build"
PACKAGING = ROOT / "packaging"


def icon(file: Path) -> None:
    """Stesso simbolo dell'app. Un .ico con più misure: Windows sceglie quella giusta."""
    import struct

    from PySide6.QtCore import QBuffer

    from devhub import theme, ui
    app = ui.create_app()
    images = []
    for size in (16, 24, 32, 48, 64, 256):
        buffer = QBuffer()
        buffer.open(QBuffer.OpenModeFlag.WriteOnly)
        picture = theme.icon("command", theme.ACCENT).pixmap(size, size).toImage()
        picture.setDevicePixelRatio(1)
        picture.scaled(size, size).save(buffer, "PNG")
        images.append((size, buffer.data().data()))
    offset = 6 + 16 * len(images)
    header, body = struct.pack("<HHH", 0, 1, len(images)), b""
    for size, data in images:
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        body += data
    file.write_bytes(header + body)
    del app


def version_file(file: Path, version: str) -> None:
    """Proprietà del .exe: nome, versione e licenza visibili in Esplora file."""
    numbers = tuple(int(n) for n in version.split(".")) + (0,)
    texts = {"FileDescription": "DEV HUB", "ProductName": "DEV HUB", "FileVersion": version,
             "ProductVersion": version, "OriginalFilename": "DevHub.exe",
             "LegalCopyright": "MIT License, DEV HUB contributors"}
    rows = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in texts.items())
    file.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}), kids=["
        f"StringFileInfo([StringTable('040904B0', [{rows}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])", encoding="utf-8")


def inno() -> str | None:
    places = [Path(os.environ.get(name, ""), "Inno Setup 6", "ISCC.exe")
              for name in ("ProgramFiles(x86)", "ProgramFiles")]
    places.append(Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Inno Setup 6", "ISCC.exe"))
    return shutil.which("iscc") or next((str(p) for p in places if p.is_file()), None)


def main() -> int:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    from devhub.node import VERSION
    if version != VERSION:
        raise SystemExit(f"pyproject.toml {version}, node.py {VERSION}")
    WORK.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    icon(WORK / "devhub.ico")
    version_file(WORK / "version.txt", version)
    data = [f"--add-data={file}{os.pathsep}devhub" for file in (ROOT / "src/devhub").glob("*.svg")]
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN", "--onedir",
        "--windowed", "--name=DevHub", f"--icon={WORK / 'devhub.ico'}",
        f"--version-file={WORK / 'version.txt'}", f"--distpath={DIST}", f"--workpath={WORK}",
        f"--specpath={WORK}", f"--paths={ROOT / 'src'}", *data,
        str(PACKAGING / "start.py")], check=True)
    folder = DIST / "DevHub"
    shutil.copy(ROOT / "LICENSE", folder / "LICENSE.txt")
    shutil.copy(PACKAGING / "THIRD-PARTY.md", folder / "THIRD-PARTY.txt")

    report = WORK / "self-check.txt"
    report.unlink(missing_ok=True)
    code = subprocess.run([folder / "DevHub.exe", "--self-check", report], timeout=120).returncode
    print(report.read_text(encoding="utf-8") if report.is_file() else "nessun risultato")
    if code:
        return code

    made = [Path(shutil.make_archive(str(DIST / f"DevHub-{version}-portable"), "zip", DIST, "DevHub"))]
    if compiler := inno():
        subprocess.run([compiler, "/Qp", f"/DVersion={version}", str(PACKAGING / "setup.iss")],
                       check=True)
        made.append(DIST / f"DevHub-{version}-setup.exe")
    elif "--need-setup" in sys.argv:
        raise SystemExit("Inno Setup 6 non trovato")
    for source in (ROOT / "src/devhub/node.py", ROOT / "install.sh"):
        # Fine riga Unix: con CRLF la prima riga dello script non funziona su Linux.
        (DIST / source.name).write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
        made.append(DIST / source.name)
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in made)
    (DIST / "SHA256SUMS").write_bytes(sums.encode())
    print(sums)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
