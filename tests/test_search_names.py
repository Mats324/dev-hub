from datetime import datetime

import pytest

from devhub.catalog import Catalog
from devhub.names import display_name, name_year
from devhub.query import parse, tag_key
from devhub.scanner import Project, ScanResult


@pytest.mark.parametrize("folder, shown", [
    ("2023. PhotoBox", "PhotoBox"),
    ("2026. tracker / client", "tracker / client"),
    ("3. Ufficio - Studio e Ricerca loc", "Ufficio - Studio e Ricerca loc"),
    ("{AB-12] Sviluppo Informatica", "Sviluppo Informatica"),
    (".A Progetti di Coding 2025", "Progetti di Coding 2025"),
    ("F1.1. ListView - WinForm", "ListView - WinForm"),
    ("Cs_n1.  DB1", "DB1"),
    ("zzz_old_tool", "old_tool"),
    ("01 - intro", "intro"),
    ("ID12 - prova", "prova"),
    ("2026-05-01 note", "note"),
    # Nomi veri che non vanno toccati
    ("3D Viewer", "3D Viewer"), ("App5", "App5"), ("Mr. Robot", "Mr. Robot"),
    ("PyOpenGraph-0.2", "PyOpenGraph-0.2"), ("Node.js app", "Node.js app"), ("2048", "2048"),
    ("2026.", "2026."),  # tutto prefisso: meglio il nome intero che niente
])
def test_display_name(folder, shown):
    assert display_name(folder) == shown


def test_name_year():
    assert name_year("2024. notesApp") == 2024
    assert name_year("2026-05-01 note") == 2026
    assert name_year("App2024") == name_year("3. Ufficio") == 0


def test_parse_tags_and_dates():
    query = parse("#python Tag:Da-Confermare immich")
    assert query.words == "immich" and query.tags == ("python", "review")
    assert tag_key("#DaConfermare") == tag_key("da confermare") == "review"
    (year,) = parse("2024").periods
    assert year.field == "created" and year.year == 2024
    assert year.contains(datetime(2024, 12, 31, 23).timestamp())
    assert not year.contains(datetime(2025, 1, 1, 0, 30).timestamp())
    (month,) = parse("marzo 2025").periods
    assert month.contains(datetime(2025, 3, 31).timestamp()) and not month.year
    assert not month.contains(datetime(2025, 4, 1, 1).timestamp())
    (day,) = parse("modificato:18/12/2026").periods
    assert day.field == "modified" and day.contains(datetime(2026, 12, 18, 12).timestamp())
    assert parse("05/2024").periods and parse("creato:2025-03").periods
    for word in ("2048 game", "13/2024", "30/02/2024", "App5", "#", "marzo"):
        assert not parse(word).filters, word


def when(text):
    return datetime.fromisoformat(text).timestamp()


@pytest.fixture
def catalog():
    catalog = Catalog(":memory:")
    catalog.store("C:/x", ScanResult([
        Project("C:/x/2024. Alpha", "2024. Alpha", 60, True, ["Python"], "strumento alpha",
                created=when("2025-03-10"), modified=when("2026-01-05")),
        Project("C:/x/Beta", "Beta", 60, True, ["C#"], created=when("2024-06-01"),
                modified=when("2024-06-02")),
        Project("C:/x/Gamma", "Gamma", 20, False, ["Node.js", "C"],
                created=when("2025-03-20"), modified=when("2025-04-01")),
    ]))
    yield catalog
    catalog.close()


def found(catalog, text, **options):
    return sorted(e.name for e in catalog.search(text, **options))


def test_shown_name_and_real_path(catalog):
    alpha = next(e for e in catalog.entries() if e.name == "Alpha")
    assert alpha.path == "C:/x/2024. Alpha" and alpha.year == 2024
    assert found(catalog, "alpha") == ["Alpha"]
    assert [e.name for e in catalog.search("", order="name")] == ["Alpha", "Beta", "Gamma"]


def test_search_by_tag(catalog):
    assert found(catalog, "#python") == ["Alpha"]
    assert found(catalog, "#py") == ["Alpha"]  # inizio del nome di un linguaggio
    assert found(catalog, "#c") == ["Gamma"]  # esiste il linguaggio C: niente C#
    assert found(catalog, "#c#") == ["Beta"]
    assert found(catalog, "tag:node.js") == ["Gamma"]
    assert found(catalog, "#daconfermare") == ["Gamma"]
    assert found(catalog, "#confermato") == ["Alpha", "Beta"]
    beta = next(e for e in catalog.entries() if e.name == "Beta")
    catalog.set_favorite(beta.id, True)
    assert found(catalog, "#preferito") == ["Beta"]
    assert found(catalog, "#inesecuzione", running={beta.id}) == ["Beta"]
    assert found(catalog, "#docker") == []


def test_search_by_date(catalog):
    # L'anno vale per la creazione e per l'anno messo davanti al nome.
    assert found(catalog, "2024") == ["Alpha", "Beta"]
    assert found(catalog, "2025") == ["Alpha", "Gamma"]
    assert found(catalog, "marzo 2025") == ["Alpha", "Gamma"]
    assert found(catalog, "creato:2025-03") == ["Alpha", "Gamma"]
    assert found(catalog, "modificato:2026") == ["Alpha"]
    assert found(catalog, "10/03/2025") == ["Alpha"]
    assert found(catalog, "marzo 2025 #python") == ["Alpha"]
    assert found(catalog, "marzo 2025 alpha") == ["Alpha"]
    assert found(catalog, "2023") == []


def test_service_commands_follow_tags():
    from devhub.network import service_commands
    from devhub.node import Offer
    offers = (Offer("Immich", "nas", "http://x:2283/", False, True),
              Offer("Party", "nas", "http://x:3000/", False, False))
    assert [c.title for c in service_commands(offers, "#docker")] == ["Immich"]
    assert [c.title for c in service_commands(offers, "#servizio party")] == ["Party"]
    assert service_commands(offers, "#python") == service_commands(offers, "2025") == []
