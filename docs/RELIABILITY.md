# Reliability criteria

The criteria DEV HUB is held to, how each one is met, and what proves it. "Verified" means a
test in `tests/` exercises it or it was checked by hand on a real machine, as stated. Anything
not verified is listed as such: nothing here is claimed without evidence.

Last review: version 0.7.1.

## 1. Safety of the user's data and machine

| Criterion | How it is met | Evidence |
|---|---|---|
| Project folders are never modified | The scanner only reads; edits, images and profiles live in DEV HUB's own database and `data/` folder | scanner only opens files for reading (`scanner.py`); `test_profiles_survive_rescan` |
| Nothing runs without approval | A start command runs only after the user approves it; the approval is bound to the command and to the script it starts, also when a shell is given the script, and is asked again when either changes; code that a program loads by itself is not covered | `test_program_needs_approval_once`, `test_changing_the_script_changes_the_approval`, `test_fingerprint_follows_script_content` |
| Found code is never executed | Commands suggested by the scan stay suggestions until approved | `test_star_and_play_on_cards` (start without a profile asks for one) |
| Destructive actions ask first | Removing an entry, an image or a folder from DEV HUB asks for confirmation and states what is lost; files on disk are never deleted | `test_images_belong_to_the_user`; the confirmations were checked by hand, no automated test |
| Configuration is written atomically | `network.json` is replaced in one step; an unreadable file is kept as `.damaged`, never overwritten | `test_file_changes_are_read_and_damage_is_kept` |
| The catalog survives damage | Checked at every start; one copy a day, the last seven; restoring asks first and keeps the damaged file | `test_damage_is_found_and_the_newest_good_copy_returns`, `test_opening_a_damaged_catalog_asks_first`, `test_one_backup_a_day_and_only_the_last_ones` |
| Data can move to another computer | Export and import of catalog and images; the previous catalog is kept; a wrong or hostile file changes nothing and never brings approvals | `test_export_and_import_on_another_computer`, `test_import_never_brings_approvals_or_foreign_files`, `test_wrong_files_change_nothing` |

## 2. Network exposure

| Criterion | How it is met | Evidence |
|---|---|---|
| No port open by default | The node listens only once at least one node is approved | `test_nothing_listens_without_approved_nodes` |
| Listen only on the tailnet | Bound to the Tailscale address, never `0.0.0.0` | `Node._serve` |
| Answer only approved peers | Source address must belong to an approved Tailscale node; the `Host` header must match, which blocks DNS rebinding from a browser | `test_unapproved_node_gets_nothing`, `test_foreign_host_header_is_refused` |
| No remote control | The protocol has one read-only `GET` endpoint; peers cannot start, stop or change anything | `Handler.do_GET` |
| Received data is bounded and checked | Only `http`/`https`, valid ports and paths, at most 200 services and 256 KB, names cleaned of control characters | `test_bad_remote_data_is_dropped`, `test_strange_answers_are_ignored` |
| Scanning is opt-in and limited | Off by default; only ports from the user's list, never database or mail ports, only nodes the user selects; results are not re-shared | `test_settings_are_checked_one_by_one`, `test_scanned_node_without_devhub` |
| One request to the internet, optional | At most one successful check a day reads the latest version number from GitHub at a fixed address; no data about the user is added, nothing is downloaded or installed, and it can be turned off | `test_one_check_a_day_kept_between_starts`, `test_notice_can_be_turned_off`, `test_answer_from_github` |
| No secrets in shared addresses | Credentials and query strings are refused when sharing a service | `test_addresses_written_by_the_user` |

## 3. Robustness

| Criterion | How it is met | Evidence |
|---|---|---|
| A node going offline disappears, a flaky one does not flicker | A node or service is hidden only after `misses` consecutive failures (default 3) | `test_node_disappears_and_returns`, `test_only_the_stopped_service_disappears` |
| One failure does not stop the loop | Unexpected errors are reported and the next cycle runs | `Node._run` |
| Slow scans do not delay checks | Scans run in the background and their result is applied when ready | `Node._scan`, `test_scanned_node_without_devhub` |
| Settings are validated | Every value is clamped to its limits or falls back to the default, one by one | `test_settings_are_checked_one_by_one` |
| Old files keep working | Configuration from earlier versions loads with default settings | `test_settings_are_checked_one_by_one` |
| Moved or renamed projects keep their data | The identity of the folder on the disk links the new path to the old entry; the creation date tells a reused identity apart | `test_moved_folder_keeps_identity`, `test_renamed_page_keeps_identity`, `test_moved_folder_keeps_its_data_and_a_new_one_does_not_inherit` |

## 4. Portability and dependencies

| Criterion | How it is met | Evidence |
|---|---|---|
| The node runs anywhere with Python | `node.py` uses only the standard library and Python 3.8 syntax | `test_node_runs_alone_on_old_python` (syntax check); run by hand on Linux with Python 3.12 |
| One dependency for the desktop app | PySide6 only | `pyproject.toml` |
| Two languages | Italian and English for the app and the node; a test fails if a text has no English version | `test_language.py` |
| Installing and removing keeps user data | Program and data live in different folders; the setup is per user, without admin rights | CI installs version 0.3.0 with data, updates it to the new one, checks the data, starts and uninstalls the Windows program; `tests/install_test.sh` for the node |
| Downloads are checked | `install.sh` verifies the SHA-256 checksum and that the file starts before replacing the old one | `tests/install_test.sh` |

## 5. Observability

| Criterion | How it is met | Evidence |
|---|---|---|
| Problems are stated in plain words | Tailscale, Docker and port problems are shown in the app and printed by the node | node messages, `docs/NETWORK.md` troubleshooting |
| State is inspectable | `node.py list`, `nodes`, `settings`, `scan`, and `list --json` for other programs | `test_command_line*`, `test_list_as_json_for_other_programs` |
| Errors leave a trace | Uncaught errors from any thread go to a local log and a single notice; a failed start is shown in a window; nothing is sent | `test_errors_from_every_thread_are_recorded`, `test_startup_error_is_shown` |
| Reports do not expose the user | Diagnostics drop paths, addresses, host names and quoted texts, and are shown before copying | `test_report_hides_personal_text` |

## 6. Testing

- 331 automated tests, some only for one system: scanner, catalog, launcher, interface, network with real local
  servers on 127.0.0.x, command line, language coverage.
- The full suite runs before every commit; during work only the affected tests run.
- `.github/workflows/tests.yml` runs the suite on Windows, Linux (Xvfb) and macOS, and checks
  `node.py` on Linux with Python 3.8 and 3.12. Layout tests need a window at least 1200x700: on a
  smaller screen they are skipped and the reason is printed. On macOS they run a second time on a
  larger simulated screen.
- It also builds the program for Windows, Linux x86_64, macOS Apple and macOS Intel, extracts or
  installs each one, starts it and checks that it stays open with no error in its log.

## Not verified yet

Stated plainly, so nobody relies on it by mistake:

- Node to node exchange has been checked by hand between one Windows PC and one Debian server on a
  tailnet, both ways, with two Docker services; other combinations only with simulated peers.
- `node.py` has been run on Python 3.12 (Windows and Linux); Python 3.8 is checked only for
  syntax.
- Docker discovery is tested with recorded `docker ps` output, on WSL and on one Debian server.
- Linux and macOS programs are started only on GitHub's machines and in WSL: nobody has yet used
  them for a day on a real desktop. GNOME, KDE, Wayland, notification area, each terminal and the
  start at login have not been tried by hand there.
- macOS: the node passes its tests, but has not exchanged data with a second real machine.
- Outside Windows a started program that detaches on purpose escapes **Stop**, and started programs
  survive if DEV HUB is killed. Windows prevents both with Job objects.
- The Windows program is not signed: see [SIGNING.md](SIGNING.md).
- The global hotkey is registered by DEV HUB only on Windows; elsewhere the system assigns it.
