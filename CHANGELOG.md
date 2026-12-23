# Changelog

What changes for people who use DEV HUB. Newest first. Versions follow
[semantic versioning](https://semver.org): before 1.0, a new minor version may change behavior.

## [Unreleased]

## [0.7.1]

### Added

- Several nodes can be selected together in the Overview. **All nodes** clears the selection, and so
  does deselecting the last one.
- **Clear filters**, shown when the active filters leave nothing to see.

### Changed

- The buttons above the list show only their symbol. The name slides out when the pointer is over a
  button, or when it is reached with the Tab key. Lines never rearrange under the pointer, and
  Windows' animation setting is respected.
- Nodes have their own symbols, in the same bar as the other filters. When two servers share a
  symbol, the first letters that tell them apart stay visible.
- Clicking the active filter again turns it off. The sort button names the current order.
- The card size buttons are disabled at the smallest and largest size.
- Shortcuts set for views and panels are named in the Overview too.

### Fixed

- A search without matches on this computer no longer drops the selected node.
- Commands such as **Show favorites** show the whole list even if a node was selected.

## [0.7.0]

### Added

- A **Scripts** filter in the Overview, shown when the catalog holds scripts, and the command **Show
  scripts**. The **Projects** filter lists only projects.
- Scripts inside a project, in its main folder or in `script`, `scripts` and `tools`, are offered in
  its card as further ways to start it. Each one asks for its own approval.
- `.shell` files count as shell scripts.

### Changed

- After an update DEV HUB reads the folders again once, so what the new version recognizes appears
  without pressing **Rescan**.

### Fixed

- A long name without spaces wraps in the project card instead of being cut.

## [0.6.0]

### Added

- Single scripts are found as entries of their own: `.bat`, `.cmd` and `.ps1` for Windows, `.sh`,
  `.bash`, `.zsh` and `.command` for Linux and macOS. Their first comment becomes the description.
  `#script`, `#batch`, `#powershell` and `#shell` filter them. After updating, use **Rescan**.
- `.sh` scripts start on Windows too, with the bash of Git for Windows. `.ps1` scripts start on
  Linux and macOS when PowerShell is installed.
- Guided setup at first start: choose folders, read them, see what was found. It can be opened again
  from the command palette.

### Changed

- Python environments are skipped whatever their folder is called.
- On Linux and macOS a script without the execute permission runs with the interpreter named in its
  first line, not always with `sh`.
- On Linux and macOS a bare command such as `npm` always means the one in `PATH`, never a file with
  that name inside the project. Such a command may ask for approval again.
- The approval also covers a script given to a shell, such as `powershell -File a.ps1`.

### Fixed

- In a terminal window on Windows, a program inside a folder such as `R&D` did not start, and part of
  the path was read as a second command.
- The approval window says when a script is longer than what it shows, and reads UTF-16 scripts.
- Importing data no longer keeps image paths, which could point to another computer.
- Diagnostics also remove the user and computer name wherever they appear.

## [0.5.0]

### Added

- The desktop app runs on Linux x86_64 and macOS (Apple and Intel), with packages for each.
- The palette can be opened with the command `DevHub --palette`, for a shortcut assigned in the
  system's keyboard settings.

### Fixed

- A very long folder name no longer cuts the buttons of the project card.

## [0.4.0]

### Added

- A notice when a new version is out, and the version of each approved node in the Network window.
  Nothing is downloaded or installed on its own.
- A local error log and **Show diagnostics**, which removes paths, addresses and names.
- One copy of the catalog a day, the last seven, and a guided restore if the catalog is damaged.
- Export and import of catalog and images. Command approvals are never carried over.

## [0.3.0]

First public version: project catalog, search, command palette, approved start commands, web services
shared between Tailscale nodes, Windows installer, `install.sh` for Linux nodes.

[Unreleased]: https://github.com/Mats324/dev-hub/compare/v0.7.1...HEAD
[0.7.1]: https://github.com/Mats324/dev-hub/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/Mats324/dev-hub/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/Mats324/dev-hub/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Mats324/dev-hub/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Mats324/dev-hub/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Mats324/dev-hub/releases/tag/v0.3.0
