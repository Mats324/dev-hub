import json
from dataclasses import replace
from itertools import product

import sys

import pytest
from PySide6.QtCore import QModelIndex, QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from devhub import theme
from devhub.catalog import Catalog
from devhub.preferences import ACCENTS, NAV, Preferences, folder_names
from devhub.scanner import scan
from conftest import dispose, fit, wait_for


@pytest.mark.parametrize("name,accent", list(product(theme.PALETTES, ACCENTS)))
def test_every_combination_is_readable(name, accent):
    """Soglie WCAG 2.2 AA: 4,5 per il testo, 3 per bordi dei campi e focus."""
    c = theme.colors(name, accent)
    for color, ground in product(("TEXT", "TEXT_SECONDARY", "SUCCESS", "WARNING", "ERROR"),
                                 ("BACKGROUND", "SIDEBAR", "SURFACE", "SURFACE_HIGH", "SELECTION")):
        assert theme.contrast(c[color], c[ground]) >= 4.5, (color, ground)
    assert theme.contrast(c["ON_ACCENT"], c["ACCENT"]) >= 4.5
    assert theme.contrast(c["ON_ACCENT"], c["ACCENT_HOVER"]) >= 4.5
    for color, ground in product(("ACCENT", "FIELD_BORDER"),
                                 ("BACKGROUND", "SIDEBAR", "SURFACE", "SURFACE_HIGH")):
        assert theme.contrast(c[color], c[ground]) >= 3, (color, ground)
    assert theme.contrast(c["ACCENT"], c["SELECTION"]) >= 3


def test_preferences_survive_saving():
    chosen = replace(Preferences(), theme="light", text=150, detail_side="bottom",
                     nav=tuple(reversed(Preferences().nav)))
    assert Preferences.load(chosen.dump()) == chosen


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"theme": ["x"], "text": "150"}'])
def test_damaged_preferences_become_default(text):
    assert Preferences.load(text) == Preferences()


def test_invalid_values_are_corrected_one_by_one():
    loaded = Preferences.load(json.dumps({
        "theme": "light", "accent": "x", "sidebar_share": 9999, "text": True,
        "nav": [["recent", False], ["sconosciuta", True], ["home", False], ["recent", True]],
    }))
    assert (loaded.theme, loaded.accent, loaded.sidebar_share, loaded.text) == (
        "light", "violet", 35, 0)
    kept = [pair for pair in loaded.nav if pair[0] in ("recent", "home")]
    assert kept[0] == ("recent", False) and ("home", True) in kept  # resta raggiungibile
    assert {name for name, _ in loaded.nav} == set(NAV)


@pytest.fixture
def window(tmp_path):
    from devhub import ui

    QApplication.instance() or ui.create_app()
    for name in ("uno", "due"):
        (tmp_path / "radice" / name).mkdir(parents=True)
        (tmp_path / "radice" / name / "package.json").write_text("{}")
    catalog = Catalog(tmp_path / "devhub.db", tmp_path / "copie")
    catalog.store(str(tmp_path / "radice"), scan(tmp_path / "radice"))
    window = ui.Window(catalog)
    window.view = "all"  # questi test riguardano la libreria
    window.refresh()
    window.show()
    yield window
    dispose(window)
    catalog.close()


def views(window):
    from devhub.widgets import DATA
    return [window.nav.item(i).data(DATA)[0] for i in range(window.nav.count())]


def test_order_and_visibility(window):
    window.change_preferences(
        nav=(("favorites", True), ("all", True), ("recent", False), ("languages", False)),
        sections=(("path", True), ("description", True), ("images", False), ("launch", True),
                  ("evidence", False)),
        actions=(("log", True), ("open", True), ("terminal", False), ("code", False)))
    assert views(window) == ["favorites", "all"]
    assert window.sections["path"].y() < window.sections["description"].y()
    assert not window.sections["evidence"].isVisible()
    assert window.log_button.x() < window.open_button.x()
    assert not window.code_button.isVisible()
    window.go("recent")  # una vista nascosta, richiesta dalla palette, deve comparire
    assert "recent" in views(window)


def test_tab_follows_the_visible_order(window):
    def after(widget):
        """Widget visibili nell'ordine di tabulazione."""
        found, current = [], widget.nextInFocusChain()
        while current is not widget:
            found.append(current)
            current = current.nextInFocusChain()
        return found

    order = after(window.search)
    assert order.index(window.results) < order.index(window.favorite_button)
    window.change_preferences(detail_side="left",
                              actions=(("log", True), ("open", True)))
    order = after(window.search)
    assert order.index(window.favorite_button) < order.index(window.results)
    assert order.index(window.log_button) < order.index(window.open_button)


def test_panels_hide_and_keep_focus(window):
    window.activateWindow()
    QTest.qWait(50)
    window.launch_button.setFocus()
    window.toggle_detail()
    assert not window.detail.isVisible()
    assert window.focusWidget() is window.results
    window.toggle_sidebar()
    assert not window.sidebar.isVisible()
    assert window.customize_button.isVisible()
    saved = Preferences.load(window.catalog.setting("interface"))
    assert not saved.detail_visible and not saved.sidebar_visible


@pytest.mark.parametrize("side", ["left", "right", "bottom"])
def test_sizes_follow_preferences(window, side):
    fit(window, 1280, 760)
    window.change_preferences(detail_side=side, detail_share=50, sidebar_share=20)
    QTest.qWait(30)
    first, second = window.body.sizes()
    assert abs(first - second) < 12
    assert abs(window.sidebar.width() - window.frame._extent() * 0.2) <= 2


def test_customize_dialog_moves_and_restores(window):
    from devhub.customize import CustomizeDialog

    before = window.preferences
    dialog = CustomizeDialog(before, window)
    dialog.changed.connect(window.set_preferences)
    dialog.show()
    parts = dialog.controls["actions"]
    dialog.tabs.setCurrentIndex(2)
    parts.items.setFocus()
    parts.move_part(1)
    assert [k for k, _ in window.preferences.actions][:2] == ["terminal", "open"]
    parts.items.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert not window.terminal_button.isVisible()
    light = dialog.controls["theme"]
    light.setCurrentIndex(light.findData("light"))
    assert theme.NAME == "light"
    dialog.reset()
    assert window.preferences == before and theme.NAME == "dark"
    dialog.close()


def test_choice_is_there_after_restart(window):
    from devhub import ui

    window.change_preferences(theme="contrast", accent="teal", text=130)
    again = ui.Window(window.catalog)
    again.view = "all"  # questi test riguardano la libreria
    again.refresh()
    assert again.preferences == window.preferences and theme.SCALE == 1.3
    again.deleteLater()
    window.change_preferences(theme="dark", text=100)


def test_buttons_have_a_name_and_a_usable_size(window):
    """WCAG 2.2: ogni pulsante ha un nome e misura almeno 24 pixel."""
    from PySide6.QtWidgets import QPushButton

    unnamed = [b.toolTip() for b in window.findChildren(QPushButton)
               if b.isVisible() and not b.text().strip() and not b.accessibleName()]
    assert not unnamed
    window.change_preferences(density="compact", text=100)
    QTest.qWait(30)
    assert all(min(b.height(), b.width()) >= 24
               for b in window.findChildren(QPushButton) if b.isVisible())


@pytest.mark.parametrize("text", [100, 150, 200])
@pytest.mark.parametrize("side", ["left", "right", "bottom"])
def test_large_text_does_not_cut_buttons(window, text, side):
    from PySide6.QtWidgets import QPushButton, QWidget

    fit(window, 860, 540)
    window.change_preferences(text=text, detail_side=side)
    QTest.qWait(80)
    needed = theme.px(860)
    if sys.platform == "darwin" and window.minimumWidth() < needed:
        pytest.skip(f"testo al {text}%: serve una finestra larga {needed}, lo schermo è più stretto")
    for b in window.findChildren(QPushButton):
        if not b.isVisible():
            continue
        assert b.width() >= b.minimumSizeHint().width(), b.text() or b.accessibleName()
        if window.detail_scroll.isAncestorOf(b):
            view = window.detail_scroll.viewport()
            wide = [(type(w).__name__, w.objectName(), getattr(w, "text", str)()[:30],
                     w.minimumSizeHint().width())
                    for w in window.detail_scroll.widget().findChildren(QWidget)
                    if w.isVisible() and w.minimumSizeHint().width() > view.width() - 40]
            assert b.mapTo(view, b.rect().topRight()).x() <= view.width(), (b.accessibleName(), wide)


def test_skipped_folder_names(tmp_path):
    for name in ("vivo", "Vecchi/morto"):
        (tmp_path / name).mkdir(parents=True)
        (tmp_path / name / "package.json").write_text("{}")
    assert len(scan(tmp_path).projects) == 2
    assert [p.name for p in scan(tmp_path, skip=("vecchi",)).projects] == ["vivo"]
    assert folder_names(" Vecchi, prove,,vecchi, C:\\dati, a/b ") == ("vecchi", "prove")
    chosen = replace(Preferences(), skip=("vecchi", "prove"), scan_on_start=True)
    assert Preferences.load(chosen.dump()) == chosen


def test_saving_skipped_folders_rescans_but_keeps_user_data(window):
    from devhub.customize import CustomizeDialog

    due = next(e for e in window.catalog.entries() if e.name == "due")
    window.catalog.set_favorite(due.id, True)

    def fill():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, CustomizeDialog)
        dialog.controls["skip"].setText("uno, due")
        dialog.accept()

    QTimer.singleShot(100, fill)
    window.customize()
    assert window.scan_thread is not None
    assert wait_for(lambda: window.scan_thread is None)
    assert [e.name for e in window.catalog.entries()] == ["due"]


def test_dragging_a_border_changes_and_saves_the_size(window):
    fit(window, 1200, 700)
    QTest.qWait(50)
    handle, before = window.body.handle(1), window.detail.width()
    start = handle.rect().center()
    QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(handle, start - QPoint(90, 0))
    QTest.mouseRelease(handle, Qt.MouseButton.LeftButton, pos=start)
    assert window.detail.width() > before + 40
    assert window.preferences.detail_share > 44
    assert wait_for(lambda: Preferences.load(window.catalog.setting(
        "interface")).detail_share == window.preferences.detail_share)


def test_dropping_a_part_changes_the_order(window):
    from devhub.customize import CustomizeDialog

    dialog = CustomizeDialog(window.preferences, window)
    dialog.changed.connect(window.set_preferences)
    items = dialog.controls["sections"].items
    # Lo stesso spostamento che Qt esegue al rilascio del mouse.
    assert items.model().moveRow(QModelIndex(), 0, QModelIndex(), items.count())
    assert window.preferences.sections[-1] == ("images", True)
    dialog.close()


def test_windows_theme_change_is_followed(window, monkeypatch):
    window.change_preferences(theme="system")
    for wanted in ("light", "contrast", "dark"):
        monkeypatch.setattr(theme, "resolve", lambda app, name, w=wanted: w)
        QApplication.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)
        assert wait_for(lambda w=wanted: theme.NAME == w)
        assert theme.TEXT == theme.PALETTES[wanted]["TEXT"]


def test_screen_reader_hears_the_state(window):
    entry = window.catalog.entries()[0]
    window.catalog.edit(entry.id, "", "Prova la lettura")
    window.refresh()
    spoken = [window.results.item(i).data(Qt.ItemDataRole.AccessibleTextRole)
              for i in range(window.results.count())]
    assert f"{entry.name}, Node.js, Prova la lettura" in spoken


def test_side_panels_follow_the_window(window):
    from devhub import theme
    window.change_preferences(sidebar_share=20, detail_share=40, detail_side="right")
    widths = []
    for width in (1000, 1300, 1700):
        fit(window, width, 760)
        QTest.qWait(30)
        total = window.frame._extent()
        side = window.sidebar.width()
        expected = min(max(total * 0.2, window.sidebar.minimumWidth()), theme.px(480))
        assert abs(side - expected) <= 3, width
        body = window.body.sizes()[window.body.indexOf(window.detail)]
        expected = max(window.body._extent() * 0.4, window.detail.minimumWidth())
        assert abs(body - expected) <= 3, width
        widths.append(side)
    assert widths[0] < widths[1] < widths[2]  # cresce con la finestra
    window.frame.moveSplitter(window.frame.sizes()[0] + 120, 1)
    assert wait_for(lambda: Preferences.load(
        window.catalog.setting("interface")).sidebar_share != 20)  # a movimento finito


def test_long_folder_name_does_not_widen_the_card(tmp_path):
    from devhub import ui
    from devhub.widgets import breakable
    name = "cartellalunghissima" * 5
    assert breakable(name).replace("\u200b", "") == name
    (tmp_path / "r" / name).mkdir(parents=True)
    (tmp_path / "r" / name / "package.json").write_text("{}")
    QApplication.instance() or ui.create_app()
    catalog = Catalog(tmp_path / "c.db")
    catalog.store(str(tmp_path / "r"), scan(tmp_path / "r"))
    window = ui.Window(catalog)
    window.show()
    window.go("all")
    fit(window, 860, 540)
    QTest.qWait(50)
    view = window.detail_scroll.viewport()
    right = window.edit_button.mapTo(view, window.edit_button.rect().topRight()).x()
    assert window.title.text().replace("\u200b", "") == name and right <= view.width()
    dispose(window)
    catalog.close()
