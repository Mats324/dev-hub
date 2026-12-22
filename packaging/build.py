"""Crea i file da distribuire in dist/: uv run --group build python packaging/build.py

Windows: DevHub-VERSIONE-portable.zip, DevHub-VERSIONE-setup.exe se c'è Inno Setup, node.py,
install.sh e SHA256SUMS. Linux: DevHub-VERSIONE-linux-ARCHITETTURA.tar.gz. macOS:
DevHub-VERSIONE-macos-ARCHITETTURA.zip. Ogni sistema crea solo i propri file.
Il programma creato viene provato con --self-check.
"""

import hashlib
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST, WORK = ROOT / "dist", ROOT / "build"
PACKAGING = ROOT / "packaging"
WINDOWS, MACOS = sys.platform == "win32", sys.platform == "darwin"


def icon(file: Path) -> None:
    """Stesso simbolo dell'app, in più misure: .ico per Windows, .icns per macOS."""
    import struct

    from PySide6.QtCore import QBuffer

    from devhub import theme, ui
    app = ui.create_app()
    images = []
    sizes = {128: b"ic07", 256: b"ic08", 512: b"ic09", 1024: b"ic10"} if MACOS else (
        16, 24, 32, 48, 64, 256)
    for size in sizes:
        buffer = QBuffer()
        buffer.open(QBuffer.OpenModeFlag.WriteOnly)
        picture = theme.icon("command", theme.ACCENT).pixmap(size, size).toImage()
        picture.setDevicePixelRatio(1)
        picture.scaled(size, size).save(buffer, "PNG")
        images.append((size, buffer.data().data()))
    if MACOS:
        body = b"".join(sizes[size] + struct.pack(">I", len(data) + 8) + data
                        for size, data in images)
        file.write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)
        return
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


def write_sums(files: list[Path], target: Path) -> None:
    sums = "".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files)
    target.write_bytes(sums.encode())
    print(sums)


def finish_app(app: Path, version: str) -> None:
    """Versione nel pacchetto macOS. Cambiarlo annulla la firma locale, che va rifatta: senza
    alcuna firma i Mac con chip Apple non aprono il programma."""
    file = app / "Contents" / "Info.plist"
    info = plistlib.loads(file.read_bytes())
    info.update(CFBundleShortVersionString=version, CFBundleVersion=version,
                LSApplicationCategoryType="public.app-category.developer-tools",
                NSHumanReadableCopyright="MIT License, DEV HUB contributors")
    file.write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)


def main() -> int:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    from devhub.node import VERSION
    if version != VERSION:
        raise SystemExit(f"pyproject.toml {version}, node.py {VERSION}")
    WORK.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    picture = WORK / ("devhub.icns" if MACOS else "devhub.ico")
    icon(picture)
    options = [f"--icon={picture}"]
    if WINDOWS:
        version_file(WORK / "version.txt", version)
        options.append(f"--version-file={WORK / 'version.txt'}")
    if MACOS:
        options += ["--osx-bundle-identifier=io.github.mats324.devhub",
                    f"--add-data={ROOT / 'LICENSE'}:.", f"--add-data={PACKAGING / 'THIRD-PARTY.md'}:."]
    data = [f"--add-data={file}{os.pathsep}devhub" for file in (ROOT / "src/devhub").glob("*.svg")]
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level=WARN", "--onedir",
        "--windowed", "--name=DevHub", *options, f"--distpath={DIST}", f"--workpath={WORK}",
        f"--specpath={WORK}", f"--paths={ROOT / 'src'}", *data,
        str(PACKAGING / "start.py")], check=True)
    folder = DIST / "DevHub"
    program = folder / ("DevHub.exe" if WINDOWS else "DevHub")
    if MACOS:
        program = DIST / "DevHub.app/Contents/MacOS/DevHub"
        finish_app(DIST / "DevHub.app", version)
    else:
        shutil.copy(ROOT / "LICENSE", folder / "LICENSE.txt")
        shutil.copy(PACKAGING / "THIRD-PARTY.md", folder / "THIRD-PARTY.txt")

    report = WORK / "self-check.txt"
    report.unlink(missing_ok=True)
    code = subprocess.run([program, "--self-check", report], timeout=120).returncode
    print(report.read_text(encoding="utf-8") if report.is_file() else "nessun risultato")
    if code:
        return code

    if not WINDOWS:
        name = f"DevHub-{version}-{'macos' if MACOS else 'linux'}-{platform.machine()}"
        made = DIST / (name + (".zip" if MACOS else ".tar.gz"))
        if MACOS:  # ditto conserva collegamenti simbolici e firma
            subprocess.run(["ditto", "-c", "-k", "--keepParent", DIST / "DevHub.app", made], check=True)
        else:
            shutil.make_archive(str(DIST / name), "gztar", DIST, "DevHub")
        write_sums([made], DIST / f"SHA256SUMS-{name}")
        return 0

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
    write_sums(made, DIST / "SHA256SUMS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
