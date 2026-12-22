"""Avvio: la lingua si sceglie prima di caricare l'interfaccia, che ne usa i testi."""

import sys

from devhub import i18n, paths

SELF_CHECK = "--self-check"


def main() -> int:
    if SELF_CHECK in sys.argv:
        from devhub.selfcheck import run
        return run()
    i18n.choose(i18n.saved(paths.data_dir() / "devhub.db"))
    from devhub import diagnostics
    try:
        diagnostics.start(paths.data_dir())
        from devhub.ui import main as start
        paths.release_dll_folder()
        return start()
    except Exception as exc:  # senza console l'utente non vedrebbe nulla
        diagnostics.startup_error(exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
