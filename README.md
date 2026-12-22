# DEV HUB

A desktop app for Windows, Linux and macOS that finds your development projects, catalogs them and starts them,
plus a small network node that shows the web services of your other computers over
Tailscale. Everything stays local. [Leggi in italiano](README.it.md).

![Overview with projects, filters and the project panel](docs/images/overview-en.png)

## What it does

- **Finds projects** in the folders you add: Node.js, Python, .NET, Flutter, static HTML pages
  and more. Your folders are only read, never changed.
- **Finds scripts** for Windows (`.bat`, `.cmd`, `.ps1`), Linux and macOS (`.sh`, `.bash`, `.zsh`,
  `.command`), each with the description written in its first comment.
- **One overview** of services, links and projects, with filters (Services, Links, Projects,
  Favorites, Recent, To review), list, compact and grid views, adjustable card size.
- **Search** by name, description, `#tag` (`#python`, `#script`, `#toreview`, `#docker`) or date
  (`2025`, `march 2025`, `created:2025-03`, `modified:2026`), in the window and in the
  command palette (`Alt+D` from any program).
- **Starts projects** with commands you approve. An approval is tied to the command and the
  script's content: if either changes, DEV HUB asks again. Found code is never run on its own.
- **Network services**: each computer shares the web services you choose, Docker containers
  included, with the Tailscale nodes you approve. Nodes that go offline disappear; an optional
  scan finds web pages on devices without DEV HUB, such as a NAS or a router.
- **Italian and English**, keyboard access for every action, accent color and theme of your
  choice, desktop and Start menu shortcuts.

## Requirements

- For the desktop app, one of:
  - Windows 10 (1809) or 11, 64 bit
  - Linux x86_64 with glibc 2.35 or newer (Ubuntu 22.04, Debian 12, Fedora 36 or later), X11 or
    Wayland
  - macOS 14 or later, Apple or Intel chip
- Tailscale, only for the network features.
- The network node alone (`src/devhub/node.py`) runs on Linux, macOS or Windows with Python
  3.8 or newer and no other library.

## Install

**Windows.** Download `DevHub-<version>-setup.exe` from the
[latest release](https://github.com/Mats324/dev-hub/releases/latest). It installs for your user
only, without administrator rights, and needs neither Python nor git. The `portable.zip` needs no
installation: extract it and open `DevHub.exe`. To update, run the new setup.

Once a day DEV HUB reads the latest version number from GitHub and, when there is a new one, shows
a button in the sidebar. It downloads and installs nothing. Turn it off in **Customize**,
**General**.

The files are not signed yet, so Windows SmartScreen may say "Windows protected your PC":
[why, and how to check a download](docs/SIGNING.md).

**Linux.** Download `DevHub-<version>-linux-x86_64.tar.gz` from the same page, then:

```bash
tar xzf DevHub-*-linux-x86_64.tar.gz -C ~/.local/share
~/.local/share/DevHub/DevHub
```

At first start it offers to add itself to the desktop and the applications menu. If the window does
not open on X11, install `libxcb-cursor0` (Debian, Ubuntu) or `xcb-util-cursor` (Fedora, Arch).

**macOS.** Download `DevHub-<version>-macos-arm64.zip` (Apple chip) or `-macos-x86_64.zip` (Intel),
extract it and drag `DevHub.app` into Applications. The first time macOS refuses to open it: go to
**System Settings**, **Privacy & Security**, and choose **Open Anyway**. Do this only for a file
downloaded from the page above.

**Differences outside Windows**

- The palette shortcut for every program is assigned in the system's keyboard settings, to the
  command shown in **Customize**, **Commands**.
- **Stop** ends the program and the processes it started, except those that detach on purpose. If
  DEV HUB itself is killed, started programs keep running.
- Some Linux desktops have no notification area: there, closing the window quits DEV HUB.

**Linux server** (node only), as your normal user, no `sudo`:

```bash
curl -fsSL https://github.com/Mats324/dev-hub/releases/latest/download/install.sh -o install.sh
sh install.sh
```

It verifies the checksum, installs the `devhub-node` command and starts it with systemd. Run it
again to update; `sh install.sh --uninstall` removes it and keeps the configuration.

**From source**, on Windows, with git:

```powershell
git clone https://github.com/Mats324/dev-hub.git
cd dev-hub
.\avvia.bat
```

On Linux and macOS, instead of the last line: `uv run devhub`.

`avvia.bat` needs [uv](https://docs.astral.sh/uv/) and offers to install it. To update: close DEV
HUB, then `git pull` and `uv sync --no-dev`.

The language follows Windows and can be changed in **Customize**, **General**. Data (catalog,
images, network settings) lives in `%LOCALAPPDATA%\DEV HUB Data` on Windows,
`~/.local/share/dev-hub` on Linux, `~/Library/Application Support/DEV HUB` on macOS, or in `data/`
when running from source. Updating or uninstalling does not touch it. To move from source to the installed program,
close DEV HUB and copy the content of `data/` there.

**Backup and moving to another PC.** DEV HUB copies the catalog once a day into `backups`, keeps
the last seven, and offers the newest intact one if the catalog is ever damaged. **Customize**,
**General**, **Export** writes catalog and images to one `.zip`, to import on another computer.
Command approvals and network nodes are never exported. The file contains project names and paths:
do not publish it.

**When something goes wrong.** Errors go to `devhub.log`, in the data folder, and nowhere else. The
command **Show diagnostics** shows a version without paths and addresses, ready for an
[issue](https://github.com/Mats324/dev-hub/issues).

## Network node

See [docs/NETWORK.md](docs/NETWORK.md): adding a Linux server, approvals, settings, Docker,
scanning, systemd, Home Assistant and dashboards, troubleshooting.

```bash
devhub-node nodes
devhub-node approve my-pc
devhub-node list
```

## Security model

- No command runs without your approval; nothing found during a scan is executed. The approval covers
  the command and the script it starts, or the `scripts` of `package.json`. It does not cover the rest
  of the code: after approving `python main.py`, a change in `main.py` does not ask again.
- The node opens no port until you approve another node, listens only on the Tailscale
  address and answers only approved nodes. Only versions, names and web addresses are exchanged, never
  files, paths or commands, and no node can control another.
- Details and the evidence for each point: [docs/RELIABILITY.md](docs/RELIABILITY.md).
- To report a vulnerability: [SECURITY.md](SECURITY.md).

## Development

```powershell
uv sync
uv run pytest -q                      # full suite, about two minutes
uv run pytest -q tests/test_network.py -k scan   # only what you touched
```

`uv run --group build python packaging/build.py` builds the program in `dist/`; the setup also
needs Inno Setup 6. Pushing a tag such as `v0.3.0` runs every test and publishes the release.

`uv run python packaging/screenshots.py` renders the README images again, with invented projects.

Texts are written in Italian and wrapped in `tr()`; English versions are in
`src/devhub/i18n_en.py`, and a test fails when one is missing.

See [CONTRIBUTING.md](CONTRIBUTING.md) to take part and [CHANGELOG.md](CHANGELOG.md) for what changed.

## License

[MIT](LICENSE).
