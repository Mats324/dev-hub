# Reliability criteria

The criteria DEV HUB is held to, how each one is met, and what proves it. "Verified" means a
test in `tests/` exercises it or it was checked by hand on a real machine, as stated. Anything
not verified is listed as such: nothing here is claimed without evidence.

Last review: version 0.3.0.

## 1. Safety of the user's data and machine

| Criterion | How it is met | Evidence |
|---|---|---|
| Project folders are never modified | The scanner only reads; edits, images and profiles live in DEV HUB's own database and `data/` folder | scanner only opens files for reading (`scanner.py`); `test_profiles_survive_rescan` |
| Nothing runs without approval | A start command runs only after the user approves it; the approval is bound to the command and the script's content and is asked again when either changes | `test_program_needs_approval_once`, `test_changing_the_script_changes_the_approval`, `test_fingerprint_follows_script_content` |
| Found code is never executed | Commands suggested by the scan stay suggestions until approved | `test_star_and_play_on_cards` (start without a profile asks for one) |
| Destructive actions ask first | Removing an entry, an image or a folder from DEV HUB asks for confirmation and states what is lost; files on disk are never deleted | `test_images_belong_to_the_user`; the confirmations were checked by hand, no automated test |
| Configuration is written atomically | `network.json` is replaced in one step; an unreadable file is kept as `.damaged`, never overwritten | `test_file_changes_are_read_and_damage_is_kept` |

## 2. Network exposure

| Criterion | How it is met | Evidence |
|---|---|---|
| No port open by default | The node listens only once at least one node is approved | `test_nothing_listens_without_approved_nodes` |
| Listen only on the tailnet | Bound to the Tailscale address, never `0.0.0.0` | `Node._serve` |
| Answer only approved peers | Source address must belong to an approved Tailscale node; the `Host` header must match, which blocks DNS rebinding from a browser | `test_unapproved_node_gets_nothing`, `test_foreign_host_header_is_refused` |
| No remote control | The protocol has one read-only `GET` endpoint; peers cannot start, stop or change anything | `Handler.do_GET` |
| Received data is bounded and checked | Only `http`/`https`, valid ports and paths, at most 200 services and 256 KB, names cleaned of control characters | `test_bad_remote_data_is_dropped`, `test_strange_answers_are_ignored` |
| Scanning is opt-in and limited | Off by default; only ports from the user's list, never database or mail ports, only nodes the user selects; results are not re-shared | `test_settings_are_checked_one_by_one`, `test_scanned_node_without_devhub` |
| No secrets in shared addresses | Credentials and query strings are refused when sharing a service | `test_addresses_written_by_the_user` |

## 3. Robustness

| Criterion | How it is met | Evidence |
|---|---|---|
| A node going offline disappears, a flaky one does not flicker | A node or service is hidden only after `misses` consecutive failures (default 3) | `test_node_disappears_and_returns`, `test_only_the_stopped_service_disappears` |
| One failure does not stop the loop | Unexpected errors are reported and the next cycle runs | `Node._run` |
| Slow scans do not delay checks | Scans run in the background and their result is applied when ready | `Node._scan`, `test_scanned_node_without_devhub` |
| Settings are validated | Every value is clamped to its limits or falls back to the default, one by one | `test_settings_are_checked_one_by_one` |
| Old files keep working | Configuration from earlier versions loads with default settings | `test_settings_are_checked_one_by_one` |
| Moved or renamed projects keep their data | NTFS file identity links the new path to the old entry | `test_moved_folder_keeps_identity`, `test_renamed_page_keeps_identity` |

## 4. Portability and dependencies

| Criterion | How it is met | Evidence |
|---|---|---|
| The node runs anywhere with Python | `node.py` uses only the standard library and Python 3.8 syntax | `test_node_runs_alone_on_old_python` (syntax check); run by hand on Linux with Python 3.12 |
| One dependency for the desktop app | PySide6 only | `pyproject.toml` |
| Two languages | Italian and English for the app and the node; a test fails if a text has no English version | `test_language.py` |
| Installing and removing keeps user data | Program and data live in different folders; the setup is per user, without admin rights | CI installs, starts and uninstalls the Windows program; `tests/install_test.sh` for the node |
| Downloads are checked | `install.sh` verifies the SHA-256 checksum and that the file starts before replacing the old one | `tests/install_test.sh` |

## 5. Observability

| Criterion | How it is met | Evidence |
|---|---|---|
| Problems are stated in plain words | Tailscale, Docker and port problems are shown in the app and printed by the node | node messages, `docs/NETWORK.md` troubleshooting |
| State is inspectable | `node.py list`, `nodes`, `settings`, `scan`, and `list --json` for other programs | `test_command_line*`, `test_list_as_json_for_other_programs` |

## 6. Testing

- 239 automated tests: scanner, catalog, launcher, interface, network with real local
  servers on 127.0.0.x, command line, language coverage.
- The full suite runs before every commit; during work only the affected tests run.
- `.github/workflows/tests.yml` runs the suite on Windows and checks `node.py` on Linux with
  Python 3.8 and 3.12. Layout tests need a window at least 1200x700: on a smaller screen they
  are skipped and the reason is printed.

## Not verified yet

Stated plainly, so nobody relies on it by mistake:

- Node to node exchange has been tested between local addresses and simulated Tailscale peers,
  not yet between two real machines on a tailnet.
- `node.py` has been run on Python 3.12 (Windows and Linux); Python 3.8 is checked only for
  syntax.
- Docker discovery is tested with recorded `docker ps` output and was tried on WSL; not on a
  production Docker host.
- macOS: the node should work (standard library only) but has never been run there.
- The Windows program is not signed: see [SIGNING.md](SIGNING.md).
- The desktop app is Windows only (registry, Job objects, global hotkey).
