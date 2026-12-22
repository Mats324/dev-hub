"""Schermate del README con progetti e servizi inventati: uv run python packaging/screenshots.py

I percorsi mostrati sono inventati: quelli veri conterrebbero il nome dell'utente.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
PROJECTS = {
    "Recipe Box": ("package.json", {"dependencies": {"react": "1"}, "scripts": {"dev": "vite"}},
                   "Collects recipes and builds the shopping list",
                   "Raccoglie ricette e prepara la lista della spesa"),
    "Garden Planner": ("package.json", {"dependencies": {"svelte": "1"}, "scripts": {"dev": "vite"}},
                       "Plans what to sow, month by month", "Che cosa seminare, mese per mese"),
    "Photo Sorter": ("pyproject.toml", '[project]\nname = "photo-sorter"\n',
                     "Sorts photos by date and place", "Ordina le foto per data e luogo"),
    "Budget Notes": ("pyproject.toml", '[project]\nname = "budget-notes"\n',
                     "Monthly expenses from bank exports", "Spese del mese dagli estratti conto"),
    "Trail Map": ("index.html", "<title>Trail Map</title><h1>Trail Map</h1>",
                  "Hiking trails on an offline map", "Sentieri su una mappa senza rete"),
    "Chess Clock": ("pubspec.yaml", "name: chess_clock\nflutter:\n",
                    "Two player clock for the phone", "Orologio per due giocatori"),
}


def shoot(language: str) -> None:
    from devhub import i18n
    i18n.choose(language)
    from PySide6.QtWidgets import QApplication

    from devhub import ui
    from devhub.catalog import Catalog
    from devhub.node import ONLINE, Config, Node, Offer, Peer, Status
    from devhub.scanner import scan

    place = tempfile.TemporaryDirectory()
    root = Path(place.name)
    for name, (file, content, *_) in PROJECTS.items():
        (root / name).mkdir(parents=True, exist_ok=True)
        (root / name / file).write_text(
            content if isinstance(content, str) else json.dumps(content))
    app = ui.create_app()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        catalog = Catalog(Path(folder) / "devhub.db")
        catalog.store(str(root), scan(root))
        for entry in catalog.entries():
            catalog.edit(entry.id, "", PROJECTS[Path(entry.path).name][3 if language == "it" else 2])
            catalog.set_review(entry.id, "confirmed")
            with catalog.db:
                catalog.db.execute("UPDATE project SET path = ? WHERE id = ?",
                                   (rf"C:\Projects\{Path(entry.path).name}", entry.id))
        first = next(e for e in catalog.entries() if e.path.endswith("Recipe Box"))
        catalog.set_favorite(first.id, True)
        me = Peer("1", "my-pc", "my-pc", "100.64.0.1", "windows")
        server = Peer("2", "home-server", "home-server", "100.64.0.2", "linux")
        node = Node(read_status=lambda: Status(me, (server,)))
        node.status, node.config = Status(me, (server,)), Config(trusted=(("2", "home-server"),))
        node.nodes, node.versions = {"2": ONLINE}, {}
        node.offers = tuple(Offer(n, "home-server", f"http://home-server:{p}", False, True)
                            for n, p in (("Home Assistant", 8123), ("Immich", 2283),
                                         ("Jellyfin", 8096)))
        window = ui.Window(catalog, node)
        window.resize(1280, 760)
        window.show()
        window.change_preferences(card_size=70)
        window.set_overview_mode("grid")
        window.toggle_all_projects()
        window.fill_results()
        window._select(first.id)
        for _ in range(20):
            app.processEvents()
        OUT.mkdir(parents=True, exist_ok=True)
        window.grab().save(str(OUT / f"overview-{language}.png"))
        window.close()
        window.node.stop()
        catalog.close()
        place.cleanup()
        QApplication.processEvents()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        shoot(sys.argv[1])
    else:
        for code in ("en", "it"):  # un processo per lingua: i testi nascono all'importazione
            subprocess.run([sys.executable, __file__, code], check=True)
