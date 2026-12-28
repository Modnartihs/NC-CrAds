from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QPalette

DEFAULT = "wolvenkit"
CHECK = (Path(__file__).resolve().parent / "img" / "check.svg").as_posix()

_WK = {
    "window": "#1e1e1e",
    "base": "#151515",
    "alt": "#1b1b1b",
    "chrome": "#262626",
    "button": "#2d2d2d",
    "button_hover": "#363636",
    "border": "#3a3a3a",
    "text": "#e6e6e6",
    "dim": "#8f8f8f",
    "info": "#b0b0b0",
    "disabled": "#666666",
    "accent": "#e0283a",
    "highlight": "#9c1f2b",
    "status": "#c8202d",
    "status_text": "#ffffff",
    "second": "#3e8e9c",
    "canvas": "#181818",
    "tl_bg": "#191919",
    "tl_lane": "#222222",
    "tl_ruler": "#262626",
    "tl_text": "#d2d2d2",
    "tl_dim": "#8a8a8a",
    "tl_tick": "#6e6e6e",
    "tl_tick_major": "#a8a8a8",
    "tl_layer_on": "#c4c4c4",
    "tl_layer_off": "#787878",
    "frame": "#ff3b4a",
    "curve": "#e0283a",
    "tile_on": "#5a5a5a",
    "tile_off": "#333333",
    "tile_current": "#e0283a",
    "sep": "#3a3a3a",
}

_WK_TEAL = dict(_WK, **{
    "accent": "#3e8e9c",
    "highlight": "#2e6f7a",
    "frame": "#4fd0e0",
    "curve": "#4fb3c2",
    "tile_current": "#4fb3c2",
})

_CLASSIC = {
    "window": "#2d2d32", "base": "#242428", "alt": "#2d2d32", "chrome": "#2d2d32",
    "button": "#2d2d32", "button_hover": "#2d2d32", "border": "#2b2b31",
    "text": "#e1e1e8", "dim": "#8a8a96", "info": "#a9a9b6", "disabled": "#73737d",
    "accent": "#0096be", "highlight": "#0096be", "status": "", "status_text": "",
    "second": "#00c8f0", "canvas": "#26262a",
    "tl_bg": "#1a1a20", "tl_lane": "#22222a", "tl_ruler": "#24242c", "tl_text": "#cdcdd7",
    "tl_dim": "#9696a5", "tl_tick": "#6e6e7d", "tl_tick_major": "#a5a5b2",
    "tl_layer_on": "#bebec8", "tl_layer_off": "#787882",
    "frame": "#00dcff", "curve": "#00bee6",
    "tile_on": "#5a5a66", "tile_off": "#34343a", "tile_current": "#00dcff", "sep": "#3a3a46",
}

THEMES: dict[str, dict] = {"wolvenkit": _WK, "wolvenkit_teal": _WK_TEAL, "classic": _CLASSIC}
LABELS = {
    "wolvenkit": ("theme.wolvenkit", "WolvenKit rouge",
                  ("theme.wolvenkit_tip", "Fonds très sombres, rouge WolvenKit pour les onglets, les sélections et "
                                          "la barre d'état.")),
    "wolvenkit_teal": ("theme.wolvenkit_teal", "WolvenKit sarcelle",
                       ("theme.wolvenkit_teal_tip", "Les mêmes fonds ; sélections et cadre de l'image en sarcelle, "
                                                    "le rouge gardé pour les onglets et la barre d'état.")),
    "classic": ("theme.classic", "Ancien (cyan)",
                ("theme.classic_tip", "L'apparence d'avant, gris bleuté et cyan.")),
}

_current: dict = _WK
_key: str = DEFAULT


def current() -> str:
    return _key


def valid(key) -> str:
    return key if key in THEMES else DEFAULT


def c(name: str) -> QColor:
    return QColor(_current[name])


def hexa(name: str) -> str:
    return _current[name]


def mark(widget, role: str):
    widget.setProperty("role", role)
    return widget


def palette(key: str) -> QPalette:
    t = THEMES[valid(key)]
    p = QPalette()
    q = lambda n: QColor(t[n])
    R = QPalette.ColorRole
    for role, n in ((R.Window, "window"), (R.WindowText, "text"), (R.Base, "base"), (R.AlternateBase, "alt"),
                    (R.ToolTipBase, "chrome"), (R.ToolTipText, "text"), (R.Text, "text"), (R.Button, "button"),
                    (R.ButtonText, "text"), (R.Highlight, "highlight"), (R.Link, "second"),
                    (R.PlaceholderText, "dim")):
        p.setColor(role, q(n))
    p.setColor(R.HighlightedText, QColor(255, 255, 255))
    for role in (R.Text, R.ButtonText, R.WindowText):
        p.setColor(QPalette.ColorGroup.Disabled, role, q("disabled"))
    return p


def stylesheet(key: str) -> str:
    t = THEMES[valid(key)]
    roles = (f'QLabel[role="hint"] {{ color: {t["dim"]}; font-size: 11px; }}'
             f'QLabel[role="dim"] {{ color: {t["dim"]}; }}'
             f'QLabel[role="info"] {{ color: {t["info"]}; font-size: 11px; }}'
             f'QFrame[role="card"] {{ background: {t["chrome"]}; border: 1px solid {t["border"]}; border-radius: 4px; }}'
             f'QFrame[role="card"]:hover {{ border-color: {t["accent"]}; }}'
             f'QLabel[role="cardtitle"] {{ font-size: 17px; font-weight: bold; }}'
             f'QLabel[role="badge"] {{ color: {t["dim"]}; font-size: 11px; }}'
             f'QLabel[role="brand"] {{ font-size: 34px; font-weight: bold; }}'
             f'QLabel[role="version"] {{ color: #e0283a; font-weight: bold; }}'
             f'QWidget#titlebar {{ background: {t["chrome"]}; border-bottom: 1px solid {t["border"]}; }}'
             f'QWidget#titlebar QMenuBar {{ background: transparent; }}'
             f'QLabel#tb_title {{ color: {t["text"]}; padding: 0 14px; }}'
             f'QToolButton#tb_min, QToolButton#tb_max, QToolButton#tb_close {{ background: transparent; '
             f'border: none; border-radius: 0; padding: 0; min-width: 46px; min-height: 30px; }}'
             f'QToolButton#tb_min:hover, QToolButton#tb_max:hover {{ background: {t["button_hover"]}; }}'
             f'QToolButton#tb_close:hover {{ background: #c42b1c; color: #ffffff; }}')
    sep = (f"QMainWindow::separator {{ background: {t['border']}; width: 6px; height: 6px; }}"
           f"QMainWindow::separator:hover {{ background: {t['accent']}; }}")
    if valid(key) == "classic":
        return sep + roles
    return sep + roles + f"""
QMenuBar {{ background: {t['chrome']}; }}
QMenuBar::item {{ padding: 4px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {t['button_hover']}; }}
QMenu {{ background: {t['window']}; border: 1px solid {t['border']}; }}
QMenu::item {{ padding: 4px 24px 4px 20px; }}
QMenu::item:selected {{ background: {t['highlight']}; color: #ffffff; }}
QMenu::item:disabled {{ color: {t['disabled']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 6px; }}
QDockWidget::title {{ background: {t['chrome']}; padding: 5px 8px; text-align: left; }}
QTabBar::tab {{ background: {t['chrome']}; color: {t['dim']}; padding: 5px 12px; border: none; margin-right: 1px; }}
QTabBar::tab:selected {{ background: {t['accent']}; color: #ffffff; }}
QTabBar::tab:hover:!selected {{ background: {t['button_hover']}; color: {t['text']}; }}
QPushButton {{ background: {t['button']}; border: 1px solid {t['border']}; padding: 4px 10px; border-radius: 2px; }}
QPushButton:hover {{ background: {t['button_hover']}; border-color: #5a5a5a; }}
QPushButton:pressed, QPushButton:checked {{ background: {t['highlight']}; border-color: {t['accent']}; color: #ffffff; }}
QPushButton:disabled {{ background: {t['alt']}; color: {t['disabled']}; border-color: {t['border']}; }}
QPushButton:flat {{ background: transparent; border: none; }}
QPushButton:flat:hover {{ color: {t['accent']}; }}
QToolButton {{ background: {t['button']}; border: 1px solid {t['border']}; padding: 3px; border-radius: 2px; }}
QToolButton:hover {{ background: {t['button_hover']}; border-color: #5a5a5a; }}
QToolButton:pressed, QToolButton:checked {{ background: {t['highlight']}; border-color: {t['accent']}; }}
QLineEdit {{ background: {t['base']}; border: 1px solid {t['border']}; padding: 3px 4px; border-radius: 2px; }}
QLineEdit:focus {{ border-color: {t['accent']}; }}
QTreeView, QListView, QTableView {{ background: {t['base']}; border: 1px solid {t['border']}; }}
QTreeView::item:selected, QListView::item:selected {{ background: {t['highlight']}; color: #ffffff; }}
QScrollArea {{ background: {t['window']}; }}
QCheckBox::indicator {{ width: 13px; height: 13px; border: 1px solid #6a6a6a; background: {t['base']}; border-radius: 2px; }}
QCheckBox::indicator:hover {{ border-color: {t['accent']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url("{CHECK}"); }}
QCheckBox::indicator:disabled {{ border-color: {t['border']}; background: {t['alt']}; }}
QCheckBox::indicator:checked:disabled {{ background: {t['border']}; }}
QListView::indicator, QTableView::indicator {{ width: 13px; height: 13px; border: 1px solid #6a6a6a; background: {t['base']}; border-radius: 2px; }}
QListView::indicator:checked, QTableView::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; image: url("{CHECK}"); }}
QStatusBar {{ background: {t['status']}; color: {t['status_text']}; }}
QStatusBar QLabel {{ color: {t['status_text']}; }}
QToolTip {{ background: {t['chrome']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 4px; }}
QScrollBar:vertical {{ background: {t['base']}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #4a4a4a; min-height: 24px; border-radius: 3px; margin: 1px; }}
QScrollBar:horizontal {{ background: {t['base']}; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: #4a4a4a; min-width: 24px; border-radius: 3px; margin: 1px; }}
QScrollBar::handle:hover {{ background: #5e5e5e; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
"""


def apply(app, key: str) -> str:
    global _current, _key
    _key = valid(key)
    _current = THEMES[_key]
    app.setStyle("Fusion")
    app.setPalette(palette(_key))
    app.setStyleSheet(stylesheet(_key))
    return _key
