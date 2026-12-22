# Contributing

Thank you for helping. Issues and pull requests are welcome in English or Italian. DEV HUB is kept by
one person in spare time, so an answer may take a while.

## Report a problem

Open an [issue](https://github.com/Mats324/dev-hub/issues/new/choose). In DEV HUB the command **Show
diagnostics** prepares the text to paste, without paths, addresses and names: read it before posting.
For a vulnerability follow [SECURITY.md](SECURITY.md) instead.

## Propose a change

For anything larger than a fix, open an issue first, so nobody works for nothing. These points are
settled, and a change that breaks one will not be merged:

- Nothing runs without the user's approval, and found code is never run on its own.
- Project folders are only read.
- The network node listens only on the Tailscale address, answers only approved nodes, and no node can
  start, stop or change anything on another.
- No telemetry and no account. The only request to the internet is the optional version check.
- `src/devhub/node.py` uses only the standard library and Python 3.8 syntax: it is copied alone to
  servers.
- PySide6 stays the only dependency of the app.
- Every action can be reached from the keyboard.

## Set up

You need [uv](https://docs.astral.sh/uv/) and git.

```
git clone https://github.com/Mats324/dev-hub.git
cd dev-hub
uv sync
uv run devhub
```

Run from source, DEV HUB keeps its data in `data/`, which git ignores. Set `DEVHUB_DATA` to another
folder to try things without touching your own catalog.

## Tests

```
uv run pytest -q tests/test_scripts.py     # the part you touched, while you work
uv run pytest -q                           # everything, before the pull request
```

- A fix comes with a test that fails without it.
- Wait for a condition (`wait_for` in `tests/conftest.py`), never for a fixed time.
- Tests never use the network, the user's clipboard or the user's folders.
- `windows_only` and `posix_only` mark what concerns one system. GitHub runs the suite on Windows,
  Linux and macOS.

## Style

- Comments and docstrings are in Italian and say why, not what. An English comment is fine if you do
  not write Italian.
- Texts for the user are written in Italian inside `tr()`, with the English version in
  `src/devhub/i18n_en.py`. If you do not write Italian, use English in both and say so: it will be
  translated.
- What differs between systems goes in `src/devhub/system.py`, or in a pair of files such as
  `job_windows.py` and `job_posix.py`.
- If users notice the change, add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).

By contributing you agree that your work is published under the [MIT license](LICENSE).

## Release (maintainer)

1. In `CHANGELOG.md` rename **Unreleased** to the new version and add an empty one above.
2. Set the version in `pyproject.toml` and in `VERSION` of `src/devhub/node.py`, then run `uv lock`.
3. Push to `main` and wait until **every** check of that commit is green.
4. `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub tests again, builds every package and publishes
   the release with the text from the changelog.
