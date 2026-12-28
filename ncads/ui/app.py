from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from .. import edition
from ..i18n import set_language, tr
from . import theme


def _data_dir() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parents[2]
    here = Path(sys.executable).resolve().parent
    try:
        probe = here / ".ncads_ecriture"
        probe.write_bytes(b"")
        probe.unlink()
        return here
    except OSError:
        import os
        alt = Path(os.environ.get("APPDATA") or Path.home()) / edition.NAME
        alt.mkdir(parents=True, exist_ok=True)
        return alt


APP_DIR = _data_dir()


def dark_palette() -> QPalette:
    return theme.palette(theme.DEFAULT)


def settings() -> QSettings:
    return QSettings(str(APP_DIR / "ncads.ini"), QSettings.Format.IniFormat)


ERROR_LOG = APP_DIR / "ncads_erreur.log"
LIBRARY = APP_DIR / "ncads_bibliotheque.json"


def _install_error_log() -> None:
    import datetime
    import traceback

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n=== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} ===\n{text}")
        try:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(None, edition.NAME, f"{exc_type.__name__}: {exc}\n\n{ERROR_LOG}")
        except Exception:
            pass
    sys.excepthook = hook


def open_last(win, st: QSettings) -> None:
    last = st.value("last_project")
    if last and Path(str(last)).exists():
        win.open_project(str(last))


def main(argv=None) -> int:
    _install_error_log()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(edition.NAME)
    st = settings()
    theme.apply(app, str(st.value("theme", theme.DEFAULT)))
    set_language(str(st.value("language", edition.LANGUAGE)))
    from .. import presets
    presets.configure(LIBRARY)
    from .brand import app_icon

    app.setWindowIcon(app_icon())
    from .main_window import MainWindow
    home = MainWindow(st)
    home.show()
    warn_library(home)
    rc = app.exec()
    import gc
    del home
    gc.collect()
    return rc


def warn_library(win) -> None:
    from .. import presets
    lib = presets.library()
    if lib.warning:
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.warning(win, edition.NAME, tr(
            "preset.lib_damaged", "La bibliothèque de préréglages était illisible ({e}). Elle a été mise de côté "
                                  "({f}) et une bibliothèque vide a pris sa place : favoris, récents, noms et "
                                  "préréglages perso sont à refaire, ou à récupérer dans ce fichier.",
            e=lib.warning, f=LIBRARY.name + ".abime"))
        lib.warning = ""
