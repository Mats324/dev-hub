"""Colori, stile e icone. Unica fonte per l'aspetto della finestra.

I colori sono variabili del modulo: si leggono sempre come theme.NOME, così un cambio
di tema vale subito per le parti disegnate a mano.
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from devhub.preferences import Preferences
from devhub.system import WINDOWS

PALETTES = {
    "dark": {
        "BACKGROUND": "#111318", "SIDEBAR": "#171A21", "SURFACE": "#1D212B",
        "SURFACE_HIGH": "#232834", "BORDER": "#2B303B", "CONTROL_BORDER": "#3D4453",
        "FIELD_BORDER": "#737C90", "TEXT": "#F1F3F8", "TEXT_SECONDARY": "#A9B0BE",
        "TEXT_DISABLED": "#606978", "SUCCESS": "#35C98A", "WARNING": "#F0B75A",
        "ERROR": "#FA8A92",
    },
    "light": {
        "BACKGROUND": "#F5F6F9", "SIDEBAR": "#EBEDF2", "SURFACE": "#FFFFFF",
        "SURFACE_HIGH": "#F0F2F6", "BORDER": "#D9DDE6", "CONTROL_BORDER": "#B4BAC7",
        "FIELD_BORDER": "#767E8E", "TEXT": "#171A21", "TEXT_SECONDARY": "#525A69",
        "TEXT_DISABLED": "#8A91A0", "SUCCESS": "#0B6B44", "WARNING": "#7A4F00",
        "ERROR": "#B42332",
    },
    "contrast": {
        "BACKGROUND": "#000000", "SIDEBAR": "#000000", "SURFACE": "#000000",
        "SURFACE_HIGH": "#1A1A1A", "BORDER": "#A0A0A0", "CONTROL_BORDER": "#FFFFFF",
        "FIELD_BORDER": "#FFFFFF", "TEXT": "#FFFFFF", "TEXT_SECONDARY": "#E6E6E6",
        "TEXT_DISABLED": "#A0A0A0", "SUCCESS": "#5CF2AE", "WARNING": "#FFD27A",
        "ERROR": "#FFA3A9",
    },
}
# accento: (su fondo scuro, su fondo chiaro)
ACCENT_COLORS = {
    "violet": ("#8B7CFF", "#5A45D4"), "blue": ("#5EA2FF", "#1C5FC4"),
    "teal": ("#38C6C6", "#0A686F"), "pink": ("#F27BB5", "#AB2768"),
    "gray": ("#C3C9D6", "#474E5F"),
}


# linguaggio: colore del segno; il nome è sempre scritto accanto
LANGUAGES = {
    "Python": "#4B8BBE", "Node.js": "#5FA04E", "JavaScript": "#E3C62B", "TypeScript": "#3178C6",
    "C#": "#9B5FC0", "Java": "#E0762F", "Flutter": "#2FB7E8", "Web": "#E5532D",
    "Rust": "#C8693F", "Go": "#12B0D6", "PHP": "#7A86C8", "PowerShell": "#4F7FD9",
    "Batch": "#8FA33A", "Shell": "#4FA36B", "Windows": "#4C9FE0",
}


def language_color(name: str) -> str:
    """Colore del linguaggio, scurito o schiarito finché si distingue dallo sfondo."""
    color = LANGUAGES.get(name, TEXT_SECONDARY)
    while min(contrast(color, SURFACE_HIGH), contrast(color, SELECTION)) < 3:
        color = blend(color, TEXT, 0.9)
    return color


def luminance(color: str) -> float:
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(first: str, second: str) -> float:
    """Rapporto di contrasto secondo WCAG."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def blend(color: str, base: str, amount: float) -> str:
    return "#" + "".join(
        f"{round(int(color[i:i + 2], 16) * amount + int(base[i:i + 2], 16) * (1 - amount)):02X}"
        for i in (1, 3, 5)
    )


def colors(name: str, accent: str) -> dict[str, str]:
    """Tutti i colori di un tema; quelli legati all'accento sono calcolati."""
    base = PALETTES[name]
    light = name == "light"
    color = ACCENT_COLORS[accent][light]
    if name == "contrast":
        color = blend(color, "#FFFFFF", 0.7)
    return {
        **base, "ACCENT": color,
        "ACCENT_HOVER": blend(color, "#000000" if light else "#FFFFFF", 0.86),
        "ON_ACCENT": max("#FFFFFF", "#111318", key=lambda c: contrast(c, color)),
        "SELECTION": blend(color, base["SURFACE"], 0.12 if light else 0.15),
        "CHEVRON": "chevron-dark.svg" if light else "chevron.svg",
        "CHECK": "check-light.svg" if light else "check-dark.svg",
    }


# Altrove il carattere dell'interfaccia è quello del sistema, già scelto da Qt.
FONT = 'font-family: "Segoe UI Variable Text", "Segoe UI";' if WINDOWS else ""
MONO = '"Cascadia Mono", Consolas' if WINDOWS else 'Menlo, "DejaVu Sans Mono", "Liberation Mono", monospace'
NAME = "dark"
SCALE = 1.0
COMPACT = False
globals().update(colors("dark", "violet"))


def px(value: int) -> int:
    """Misura che segue la dimensione del testo."""
    return round(value * SCALE)


def pad(value: int) -> int:
    """Spazio verticale che segue la densità."""
    return round(value * 0.6) if COMPACT else value


def windows_text_size() -> int:
    if not WINDOWS:
        return 100  # altrove Qt segue già la scala del sistema
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
            return max(100, min(int(winreg.QueryValueEx(key, "TextScaleFactor")[0]), 200))
    except (OSError, ValueError):
        return 100  # la voce esiste solo se l'utente ha cambiato la dimensione


def resolve(app: QApplication, name: str) -> str:
    """Tema effettivo. Imposta anche la barra del titolo."""
    hints = app.styleHints()
    if name != "system":
        hints.setColorScheme(Qt.ColorScheme.Light if name == "light" else Qt.ColorScheme.Dark)
        return name
    hints.unsetColorScheme()
    if hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast:
        return "contrast"
    return "light" if hints.colorScheme() == Qt.ColorScheme.Light else "dark"


def apply(app: QApplication, chosen: Preferences) -> None:
    global NAME, SCALE, COMPACT
    SCALE = (chosen.text or windows_text_size()) / 100
    COMPACT = chosen.density == "compact"
    NAME = resolve(app, chosen.theme)
    globals().update(colors(NAME, chosen.accent))
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, color in (
        (roles.Window, BACKGROUND), (roles.WindowText, TEXT), (roles.Base, SURFACE),
        (roles.Text, TEXT), (roles.Button, SURFACE_HIGH), (roles.ButtonText, TEXT),
        (roles.Highlight, ACCENT), (roles.HighlightedText, ON_ACCENT),
        (roles.PlaceholderText, TEXT_SECONDARY), (roles.ToolTipBase, SURFACE_HIGH),
        (roles.ToolTipText, TEXT),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet())


def stylesheet() -> str:
    return f"""
* {{ {FONT} font-size: {px(14)}px; color: {TEXT}; }}
QMainWindow, QDialog, QMessageBox, QWidget#page {{ background: {BACKGROUND}; }}
QWidget#sidebar {{ background: {SIDEBAR}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:hover {{ background: {ACCENT}; }}
QSplitter#frame::handle {{ background: {BORDER}; }}
QSplitter#frame::handle:hover {{ background: {ACCENT}; }}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: {px(15)}px; font-weight: 600; }}
QLabel#heading {{ font-size: {px(16)}px; font-weight: 600; }}
QLabel#title {{ font-size: {px(22)}px; font-weight: 600; }}
QLabel#muted, QLabel#status, QLabel#field {{ color: {TEXT_SECONDARY}; }}
QLabel#status, QLabel#field {{ font-size: {px(12)}px; }}
QLabel#command {{ background: {BACKGROUND}; border-radius: 6px; padding: 10px;
                  font-family: {MONO}; font-size: {px(13)}px; }}
QLineEdit, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {FIELD_BORDER};
    border-radius: 8px; padding: {pad(9)}px 11px; selection-background-color: {ACCENT};
    selection-color: {ON_ACCENT}; placeholder-text-color: {TEXT_SECONDARY}; }}
QLineEdit#search {{ padding: {pad(12)}px 12px; font-size: {px(17)}px; border-radius: 10px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border: 2px solid {ACCENT};
    padding: {pad(9) - 1}px 10px; }}
QLineEdit#search:focus {{ padding: {pad(12) - 1}px 11px; }}
QListWidget {{ background: transparent; border: 1px solid transparent; outline: none; }}
QFrame#detail {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#notice {{ background: {SURFACE_HIGH}; border-radius: 8px; }}
QPlainTextEdit#log {{ background: {BACKGROUND}; border-color: {BORDER};
    font-family: {MONO}; font-size: {px(13)}px; }}
QComboBox {{ background: {SURFACE_HIGH}; border: 1px solid {FIELD_BORDER};
    border-radius: 7px; padding: {pad(7)}px 10px; }}
QComboBox:focus {{ border: 2px solid {ACCENT}; padding: {pad(7) - 1}px 9px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url(devhub:{CHEVRON}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {SURFACE_HIGH}; border: 1px solid {CONTROL_BORDER};
    selection-background-color: {SELECTION}; selection-color: {TEXT}; }}
QScrollArea, QWidget#scroll {{ background: transparent; border: none; }}
QScrollArea {{ border: 2px solid transparent; border-radius: 6px; }}
QScrollArea:focus {{ border-color: {ACCENT}; }}
QPushButton {{ background: {SURFACE_HIGH}; border: 1px solid {CONTROL_BORDER};
    border-radius: 7px; padding: {pad(8)}px 12px; }}
QPushButton:hover {{ background: {BORDER}; }}
QPushButton:pressed {{ background: {SURFACE}; }}
QPushButton:focus {{ border: 2px solid {ACCENT}; padding: {pad(8) - 1}px 11px; }}
QPushButton:disabled {{ color: {TEXT_DISABLED}; border-color: {BORDER}; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: {ON_ACCENT};
    font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:focus {{ border-color: {TEXT}; }}
QPushButton#primary:disabled {{ background: {SURFACE_HIGH}; border-color: {BORDER};
    color: {TEXT_DISABLED}; }}
QPushButton#quiet {{ background: transparent; border-color: transparent; text-align: left; }}
QPushButton#quiet:hover {{ background: {SURFACE_HIGH}; }}
QPushButton#quiet:focus {{ border-color: {ACCENT}; }}
QPushButton#mode {{ background: transparent; border-color: transparent; padding: 6px; }}
QPushButton#mode:hover {{ background: {SURFACE_HIGH}; }}
QPushButton#mode:checked {{ background: {SELECTION}; border-color: {FIELD_BORDER}; }}
QPushButton#mode:focus {{ border-color: {ACCENT}; padding: 5px; }}
QPushButton#chip {{ background: transparent; border: 1px solid {CONTROL_BORDER};
    border-radius: {px(10) + 2}px; padding: 3px 12px; min-height: {px(20)}px; }}
QPushButton#chip:hover {{ background: {SURFACE_HIGH}; }}
QPushButton#chip:checked {{ background: {SELECTION}; border-color: {ACCENT}; }}
QPushButton#chip:focus {{ border: 2px solid {ACCENT}; padding: 2px 11px; }}
QPushButton#tag {{ background: {SURFACE_HIGH}; border: 1px solid {CONTROL_BORDER};
    border-radius: {px(10) + 2}px; padding: 2px 10px; min-height: {px(20)}px; font-size: {px(12)}px; }}
QPushButton#tag:hover {{ background: {SELECTION}; }}
QPushButton#tag:focus {{ border: 2px solid {ACCENT}; padding: 1px 9px; }}
QFrame#palette {{ background: {SURFACE}; border: 1px solid {CONTROL_BORDER};
    border-radius: 12px; }}
QMenu {{ background: {SURFACE_HIGH}; border: 1px solid {CONTROL_BORDER}; padding: 4px; }}
QMenu::item {{ padding: 7px 22px 7px 10px; border-radius: 4px; }}
QMenu::item:selected {{ background: {SELECTION}; }}
QMenu::item:disabled {{ color: {TEXT_DISABLED}; }}
QMenu::separator {{ height: 1px; background: {CONTROL_BORDER}; margin: 4px; }}
QToolTip {{ background: {SURFACE_HIGH}; color: {TEXT}; border: 1px solid {CONTROL_BORDER};
    padding: 4px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {CONTROL_BORDER}; border-radius: 5px;
    min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; border: 2px solid transparent; border-radius: 7px;
    padding: {pad(7)}px 12px; margin-right: 4px; }}
QTabBar::tab:hover {{ background: {SURFACE_HIGH}; }}
QTabBar::tab:selected {{ background: {SELECTION}; font-weight: 600; }}
QTabBar::tab:focus {{ border-color: {ACCENT}; }}
QCheckBox {{ spacing: 8px; padding: 4px; border: 2px solid transparent; border-radius: 6px; }}
QCheckBox:focus {{ border-color: {ACCENT}; }}
QCheckBox::indicator, QListWidget::indicator {{ width: {px(16)}px; height: {px(16)}px;
    border: 1px solid {FIELD_BORDER}; border-radius: 4px; background: {SURFACE}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background: {ACCENT};
    border-color: {ACCENT}; image: url(devhub:{CHECK}); }}
QListWidget#parts {{ background: {SURFACE}; border: 1px solid {FIELD_BORDER};
    border-radius: 8px; padding: 4px; }}
QListWidget#parts:focus {{ border: 2px solid {ACCENT}; padding: 3px; }}
QListWidget#parts::item {{ padding: {pad(5)}px 6px; border-radius: 5px; }}
QListWidget#parts::item:selected {{ background: {SELECTION}; color: {TEXT}; }}
QSlider {{ min-height: 28px; border: 2px solid transparent; border-radius: 6px; }}
QSlider:focus {{ border-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {FIELD_BORDER}; }}
QSlider::handle:horizontal {{ width: 20px; height: 20px; margin: -8px 0;
    border-radius: 10px; background: {ACCENT}; }}
"""


# Tracciati Lucide (https://lucide.dev), licenza ISC.
_STAR = (
    '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 '
    '2 9.27l6.91-1.01L12 2z"{}/>'
)
_FOLDER = (
    '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9'
    'A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>'
)
ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" '
            'height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'
            '<rect x="3" y="14" width="7" height="7" rx="1"/>',
    "star": _STAR.format(""),
    "star-filled": _STAR.format(' fill="currentColor"'),
    "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    "help": '<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/>'
            '<path d="M12 17h.01"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 '
             '1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "ban": '<circle cx="12" cy="12" r="10"/><path d="m4.9 4.9 14.2 14.2"/>',
    "code": '<path d="m16 18 6-6-6-6"/><path d="m8 6-6 6 6 6"/>',
    "terminal": '<path d="m4 17 6-6-6-6"/><path d="M12 19h8"/>',
    "folder": _FOLDER,
    "folder-plus": _FOLDER + '<path d="M12 10v6"/><path d="M9 13h6"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    "refresh": '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
               '<path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74'
               'L3 16"/><path d="M8 16H3v5"/>',
    "pencil": '<path d="M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83'
              'l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z"/>'
              '<path d="m15 5 4 4"/>',
    "play": '<path d="m6 3 14 9-14 9V3z"/>',
    "play-filled": '<path d="m6 3 14 9-14 9V3z" fill="currentColor"/>',
    "stop": '<rect x="4" y="4" width="16" height="16" rx="2"/>',
    "plus": '<path d="M5 12h14"/><path d="M12 5v14"/>',
    "minus": '<path d="M5 12h14"/>',
    "log": '<path d="M15 12H3"/><path d="M17 18H3"/><path d="M21 6H3"/>',
    "list": '<path d="M3 5h18"/><path d="M3 12h18"/><path d="M3 19h18"/>',
    "rows": '<rect width="18" height="7" x="3" y="3" rx="1"/>'
            '<rect width="18" height="7" x="3" y="14" rx="1"/>',
    "image": '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/>'
             '<path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
    "left": '<path d="m15 18-6-6 6-6"/>',
    "right": '<path d="m9 18 6-6-6-6"/>',
    "command": '<path d="M15 6v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6a3 3 0 1 0-3 3h12'
               'a3 3 0 1 0-3-3"/>',
    "exit": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/>'
            '<path d="M21 12H9"/>',
    "sliders": '<path d="M4 21v-7"/><path d="M4 10V3"/><path d="M12 21v-9"/><path d="M12 8V3"/>'
               '<path d="M20 21v-5"/><path d="M20 12V3"/><path d="M1 14h6"/><path d="M9 8h6"/>'
               '<path d="M17 16h6"/>',
    "sidebar": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/>',
    "detail": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M15 3v18"/>',
    "dot": '<circle cx="12" cy="12" r="9" fill="currentColor"/>',
    "sort": '<path d="m3 16 4 4 4-4"/><path d="M7 20V4"/><path d="M11 4h10"/>'
            '<path d="M11 8h7"/><path d="M11 12h4"/>',
    "monitor": '<rect width="20" height="14" x="2" y="3" rx="2"/><path d="M8 21h8"/>'
               '<path d="M12 17v4"/>',
    "server": '<rect width="20" height="8" x="2" y="2" rx="2"/><path d="M6 6h.01"/>'
              '<rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 18h.01"/>',
    "network": '<rect width="6" height="6" x="9" y="2" rx="1"/><path d="M12 8v4"/>'
               '<rect width="6" height="6" x="2" y="16" rx="1"/><path d="M5 16v-4h14v4"/>'
               '<rect width="6" height="6" x="16" y="16" rx="1"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 '
             '0 0 0-20"/><path d="M2 12h20"/>',
    "box": '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 '
           '1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/>'
           '<path d="M12 22V12"/>',
    "home": '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709'
            '-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 '
            '1-2-2z"/>',
    "book": '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
    "database": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/>'
                '<path d="M3 12a9 3 0 0 0 18 0"/>',
    "cloud": '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
    "mail": '<rect width="20" height="16" x="2" y="4" rx="2"/>'
            '<path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "zap": '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2'
             '-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
    "link": '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/>'
            '<path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
}


@lru_cache(maxsize=None)
def pixmap(name: str, color: str, size: int = 16) -> QPixmap:
    scale = 3  # nitida fino al 300% di ridimensionamento dello schermo
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        f'{ICONS[name].replace("currentColor", color)}</svg>'
    )
    image = QPixmap(size * scale, size * scale)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    image.setDevicePixelRatio(scale)
    return image


def icon(name: str, color: str = "") -> QIcon:
    size = px(16)
    result = QIcon(pixmap(name, color or TEXT, size))
    result.addPixmap(pixmap(name, TEXT_DISABLED, size), QIcon.Mode.Disabled)
    return result
