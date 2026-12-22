"""Avvio: la lingua si sceglie prima di caricare l'interfaccia, che ne usa i testi."""

from pathlib import Path

from devhub import i18n


def main() -> int:
    i18n.choose(i18n.saved(Path(__file__).resolve().parents[2] / "data" / "devhub.db"))
    from devhub.ui import main as start
    return start()


if __name__ == "__main__":
    raise SystemExit(main())
