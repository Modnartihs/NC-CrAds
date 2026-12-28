from __future__ import annotations

from datetime import datetime
from pathlib import Path

import shiboken6
from PySide6.QtCore import QSettings, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout, QFrame,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget)

from .. import edition
from ..i18n import LANGUAGES, language, tr
from .anim_panel import AnimationPanel
from .effects_panel import EffectsPanel
from .canvas_view import CanvasView
from .document import Document
from .export_dialog import ExportDialog
from .formats_bar import FormatsBar, FormatsScroll, OverviewPanel
from .panels import AssetsPanel, LayersPanel, PropertiesPanel, image_filter
from .presets_panel import PresetsPanel
from . import theme
from .titlebar import FramelessEdges, TitleBar
from ..indicators import FAMILIES
from .labels import EFFECT_LABELS
from .transport import TransportBar

AUTOSAVE_MS = 60_000
AUTOSAVE_CHOICES = (0, 1, 2, 5, 10, 15, 30)
AUTOSAVE_DEFAULT = 5
MAX_RECENT = 8
LAYOUT_VERSION = 5
RIGHT_WIDTH = 460
RIGHT_MIN = 300


def backup_label(p: Path, stem: str) -> str:
    rest = p.stem[len(stem) + 1:]
    try:
        label = datetime.strptime(rest[:19], "%Y-%m-%d_%H-%M-%S").strftime("%d/%m/%Y %H:%M:%S")
    except ValueError:
        label = rest
    if rest.endswith("_secours"):
        label += " — " + tr("backup.recovery", "copie de secours")
    return label


class NewProjectDialog(QDialog):
    def __init__(self, settings: QSettings, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("new.title", "Nouveau projet de pub"))
        self.folder = QLineEdit(settings.value("new/folder", str(Path.home())))
        b = QPushButton(tr("export.browse", "Parcourir…"))
        b.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.folder)
        row.addWidget(b)
        self.ad_id = QLineEdit()
        self.ad_id.setPlaceholderText("ma_pub")
        self.author = QLineEdit(settings.value("new/author", ""))
        for w, tip in ((self.folder, tr("new.folder_tip", "Dossier où le projet sera créé, dans son propre "
                                                          "sous-dossier.")),
                       (b, tr("new.browse_tip", "Choisir le dossier parent.")),
                       (self.ad_id, tr("kind.ad_id_tip", "Identifiant unique de la pub : il nomme les fichiers et "
                                                         "les records TweakXL. Lettres minuscules, chiffres et _.")),
                       (self.author, tr("kind.ad_author_tip", "Votre nom de moddeur : il range les fichiers de la pub "
                                                              "dans l'archive (ncads\\<auteur>\\<pub>)."))):
            w.setToolTip(tip)
        form = QFormLayout()
        form.addRow(tr("new.folder", "Dossier parent"), row)
        form.addRow(tr("kind.ad_id", "Identifiant de la pub"), self.ad_id)
        form.addRow(tr("export.author", "Auteur"), self.author)
        hint = QLabel(tr("new.hint", "Le projet est créé dans <dossier parent>/<identifiant>/, avec un sous-dossier assets/ où seront copiées les images importées."))
        hint.setWordWrap(True)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.StandardButton.Ok).setToolTip(tr("new.ok_tip", "Créer le projet et l'ouvrir."))
        bb.button(QDialogButtonBox.StandardButton.Cancel).setToolTip(tr("new.cancel_tip", "Ne rien créer."))
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(hint)
        lay.addWidget(bb)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("new.folder", "Dossier parent"), self.folder.text())
        if d:
            self.folder.setText(d)


class MainWindow(FramelessEdges, QMainWindow):
    closed = Signal(bool)

    def __init__(self, settings: QSettings, doc: Document | None = None):
        super().__init__()
        from .brand import logo_image
        logo = logo_image()
        self.titlebar = TitleBar(self, QPixmap.fromImage(logo) if logo is not None else None)
        self.setMenuWidget(self.titlebar)
        self.init_frameless()
        self.settings = settings
        self._quit_all = False
        self.doc: Document | None = None
        self._docks: list[QDockWidget] = []
        self.dock: dict[str, QDockWidget] = {}
        self.layout_restored = False
        self.resize(1500, 920)
        self.setTabPosition(Qt.DockWidgetArea.AllDockWidgetAreas, QTabWidget.TabPosition.North)
        self._build_actions()
        self._build_menus()
        self.status_zoom = QLabel()
        self.status_pos = QLabel()
        self.statusBar().addPermanentWidget(self.status_pos)
        self.statusBar().addPermanentWidget(self.status_zoom)
        self._autosave = QTimer(self)
        self._autosave.setInterval(AUTOSAVE_MS)
        self._autosave.timeout.connect(self._do_autosave)
        self._autosave.start()
        self._autosave_save = QTimer(self)
        self._autosave_save.timeout.connect(self._do_autosave_save)
        self._apply_autosave_minutes(self.autosave_minutes())
        if doc is not None:
            self.set_document(doc)
        else:
            self._show_welcome()
        geo = settings.value("window/geometry")
        if geo is not None:
            self.restoreGeometry(geo)

    def _act(self, text, slot, shortcut=None, checkable=False):
        a = QAction(text, self)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setCheckable(checkable)
        a.triggered.connect(slot)
        return a

    def _build_actions(self):
        self.a_new = self._act(tr("menu.new", "Nouveau projet…"), self.new_project, "Ctrl+N")
        self.a_open = self._act(tr("menu.open", "Ouvrir…"), self.open_project, "Ctrl+O")
        self.a_save = self._act(tr("menu.save", "Enregistrer"), self.save, "Ctrl+S")
        self.a_save_as = self._act(tr("menu.save_as", "Enregistrer sous…"), self.save_as, "Ctrl+Shift+S")
        self.a_revert = self._act(tr("menu.revert", "Revenir à une version enregistrée…"), self.revert_to_backup)
        self.a_import = self._act(tr("menu.import", "Importer des images…"), self.import_images, "Ctrl+I")
        self.a_export = self._act(tr("menu.export", "Exporter…"), self.export, "Ctrl+E")
        self.a_close = self._act(tr("menu.close", "Fermer le projet"), self.close_project, "Ctrl+W")
        self.a_quit = self._act(tr("menu.quit", "Quitter"), self.quit_all, "Ctrl+Q")
        self.a_fit = self._act(tr("menu.fit", "Ajuster à la fenêtre"), lambda: self.canvas.fit(), "Ctrl+0")
        self.a_100 = self._act(tr("menu.zoom100", "Taille réelle (100 %)"), lambda: self.canvas.zoom_100(), "Ctrl+1")
        self.a_clip = self._act(tr("menu.clip", "Masquer le débordement"), lambda v: self.canvas.set_clip(v),
                                checkable=True)
        self.a_pose_all = self._act(tr("layers.pose_all", "Reporter la pose sur tous les formats"),
                                    lambda: self.doc and self.doc.selected and self.doc.copy_pose_to_all(self.doc.selected))
        self.a_delete = self._act(tr("layers.delete_sel", "Supprimer la ligne sélectionnée (calque ou animation)"),
                                  lambda: self.doc and self.layers.delete_selected())
        self.a_duplicate = self._act(tr("layers.duplicate", "Dupliquer le calque"),
                                     lambda: self.doc and self.doc.selected
                                     and self.doc.duplicate_layer(self.doc.selected), "Ctrl+J")
        self.a_about = self._act(tr("menu.about", "À propos"), self.about)
        self.a_play = self._act(tr("menu.play", "Lecture / pause de l'animation"),
                                lambda: self.doc and self.transport.play.toggle(), "Ctrl+Space")
        self.a_stop = self._act(tr("menu.stop", "Arrêter l'aperçu"),
                                lambda: self.doc and self.transport.stop_preview(), "Escape")
        self.a_layout = self._act(tr("menu.layout", "Disposition par défaut"),
                                  lambda: self.doc and self.default_layout())
        self.a_ind = self._act(tr("menu.indicators", "Indicateurs visuels"), self._on_indicators,
                               "Ctrl+Shift+I", checkable=True)
        self.a_ind.setToolTip(tr("menu.indicators_tip", "Dessine sur l'image ce que font les animations du calque "
                                                        "sélectionné : en vert l'entrée, en orange la sortie."))

    def _build_menus(self):
        mb = self.titlebar.menubar
        self.m_file = mb.addMenu(tr("menu.file", "Fichier").upper())
        self.m_recent = None
        self.m_edit = mb.addMenu(tr("menu.edit", "Édition").upper())
        self.m_view = mb.addMenu(tr("menu.view", "Affichage").upper())
        m_lang = mb.addMenu(tr("menu.language", "Langue").upper())
        g = QActionGroup(self)
        for code, name in LANGUAGES.items():
            a = QAction(name, self, checkable=True)
            a.setChecked(code == language())
            a.triggered.connect(lambda _=False, c=code: self._set_language(c))
            g.addAction(a)
            m_lang.addAction(a)
        m_help = mb.addMenu(tr("menu.help", "Aide").upper())
        m_help.addAction(self.a_about)
        self._fill_file_menu()

    def _fill_file_menu(self):
        m = self.m_file
        m.clear()
        for a in (self.a_new, self.a_open):
            m.addAction(a)
        self.m_recent = m.addMenu(tr("menu.recent", "Projets récents"))
        for p in self._recent():
            a = self.m_recent.addAction(p)
            a.triggered.connect(lambda _=False, path=p: self.open_project(path))
        self.m_recent.setEnabled(bool(self._recent()))
        m.addSeparator()
        for a in (self.a_save, self.a_save_as):
            m.addAction(a)
        self.m_autosave = m.addMenu(tr("menu.autosave", "Sauvegarde automatique"))
        group = QActionGroup(self.m_autosave)
        cur = self.autosave_minutes()
        for n in AUTOSAVE_CHOICES:
            label = tr("autosave.off", "Désactivée") if n == 0 else tr("autosave.every", "Toutes les {n} min", n=n)
            if n == AUTOSAVE_DEFAULT:
                label += " " + tr("autosave.default", "(par défaut)")
            a = QAction(label, self.m_autosave, checkable=True)
            a.setData(n)
            a.setChecked(n == cur)
            a.triggered.connect(lambda _=False, v=n: self.set_autosave_minutes(v))
            group.addAction(a)
            self.m_autosave.addAction(a)
        m.addAction(self.a_revert)
        m.addSeparator()
        for a in (self.a_import, self.a_export):
            m.addAction(a)
        m.addSeparator()
        m.addAction(self.a_close)
        m.addAction(self.a_quit)
        m.setToolTipsVisible(True)
        self._update_actions()

    def _update_actions(self) -> None:
        on = self.doc is not None
        for a in (self.a_save, self.a_save_as, self.a_revert, self.a_import, self.a_export, self.a_close,
                  self.a_fit, self.a_100, self.a_clip, self.a_pose_all, self.a_delete, self.a_duplicate,
                  self.a_play, self.a_stop, self.a_layout, self.a_ind):
            a.setEnabled(on)

    def _fill_edit_view_menus(self):
        e = self.m_edit
        e.clear()
        if self.doc:
            u = self.doc.undo.createUndoAction(self, tr("menu.undo", "Annuler"))
            u.setShortcut(QKeySequence.StandardKey.Undo)
            r = self.doc.undo.createRedoAction(self, tr("menu.redo", "Rétablir"))
            r.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
            e.addAction(u)
            e.addAction(r)
            e.addSeparator()
        e.addAction(self.a_duplicate)
        e.addAction(self.a_pose_all)
        e.addAction(self.a_delete)
        v = self.m_view
        v.clear()
        for a in (self.a_fit, self.a_100, self.a_clip):
            v.addAction(a)
        v.addSeparator()
        for a in (self.a_play, self.a_stop):
            v.addAction(a)
        v.addSeparator()
        v.addAction(self.a_ind)
        fam = v.addMenu(tr("menu.ind_families", "Indicateurs à montrer"))
        fam.setToolTipsVisible(True)
        hidden = self._ind_hidden()
        for f in FAMILIES:
            a = fam.addAction(tr(*EFFECT_LABELS[f]) if f in EFFECT_LABELS else tr("ind.static", "Effets fixes"))
            a.setCheckable(True)
            a.setChecked(f not in hidden)
            a.setObjectName(f"ind_{f}")
            a.triggered.connect(lambda on, ff=f: self._on_ind_family(ff, on))
        self.m_ind_families = fam
        v.addSeparator()
        for d in self._docks:
            if d.objectName() != "dock_timeline":
                v.addAction(d.toggleViewAction())
        v.addSeparator()
        v.addAction(self.a_layout)
        self.m_theme = v.addMenu(tr("menu.theme", "Thème"))
        self.m_theme.setToolTipsVisible(True)
        group = QActionGroup(self.m_theme)
        for key, (k, fr, tip) in theme.LABELS.items():
            a = QAction(tr(k, fr), self.m_theme, checkable=True)
            a.setToolTip(tr(*tip))
            a.setObjectName(f"theme_{key}")
            a.setChecked(key == theme.current())
            a.triggered.connect(lambda _=False, kk=key: self.set_theme(kk))
            group.addAction(a)
            self.m_theme.addAction(a)

    def _recent(self) -> list[str]:
        r = self.settings.value("recent", [])
        if isinstance(r, str):
            r = [r]
        return [p for p in (r or []) if Path(p).exists()]

    def _push_recent(self, path: Path):
        r = [str(path)] + [p for p in self._recent() if p != str(path)]
        self.settings.setValue("recent", r[:MAX_RECENT])
        self._fill_file_menu()

    def tool_name(self) -> str:
        return edition.NAME

    def set_document(self, doc: Document):
        for d in self._docks:
            self.removeDockWidget(d)
            d.deleteLater()
        self._docks = []
        self.doc = doc
        self.canvas = CanvasView(doc)
        self.formats = FormatsBar(doc)
        self.transport = TransportBar(doc, self.settings)
        center = QWidget()
        lay = QVBoxLayout(center)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(FormatsScroll(self.formats))
        lay.addWidget(self.canvas, 1)
        self.setCentralWidget(center)
        self.layers = LayersPanel(doc)
        self.assets = AssetsPanel(doc)
        self.props = PropertiesPanel(doc)
        self.overview = OverviewPanel(doc)
        self.anim = AnimationPanel(doc)
        self.effects = EffectsPanel(doc)
        self.presets = PresetsPanel(doc, self.transport, self.settings)
        self.dock = {}
        props_scroll = QScrollArea()
        props_scroll.setWidget(self.props)
        props_scroll.setWidgetResizable(True)
        props_scroll.setFrameShape(QFrame.Shape.NoFrame)
        presets_scroll = QScrollArea()
        presets_scroll.setWidget(self.presets)
        presets_scroll.setWidgetResizable(True)
        presets_scroll.setFrameShape(QFrame.Shape.NoFrame)
        for title, w, name in ((tr("dock.layers", "Calques"), self.layers, "layers"),
                               (tr("dock.props", "Propriétés"), props_scroll, "props"),
                               (tr("dock.anim", "Animation"), self.anim, "anim"),
                               (tr("dock.effects", "Effets"), self.effects, "effects"),
                               (tr("dock.presets", "Préréglages"), presets_scroll, "presets"),
                               (tr("dock.assets", "Images"), self.assets, "assets"),
                               (tr("dock.overview", "Vue d'ensemble"), self.overview, "overview"),
                               (tr("dock.timeline", "Timeline"), self.transport, "timeline")):
            d = QDockWidget(title, self)
            d.setObjectName(f"dock_{name}")
            d.setWidget(w)
            self.dock[name] = d
            self._docks.append(d)
        tl = self.dock["timeline"]
        tl.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        tl.setTitleBarWidget(QWidget())
        self.default_layout(size_now=False)
        self.layers.set_colors(self.transport.colors)
        tv = self.transport.timeline
        tv.open_item.connect(self._open_item)
        tv.menu_requested.connect(self._timeline_menu)
        tv.message.connect(lambda m: self.statusBar().showMessage(m, 6000))
        tv.height_wanted.connect(self._size_timeline)
        self.layers.picked.connect(self._on_picked)
        self.presets.apply_requested.connect(self._apply_preset)
        self.layers.show_preset.connect(self._show_preset)
        self.transport.ind.toggled.connect(self._on_indicators)
        self._sync_indicators()
        self.layers.library_changed.connect(self.presets.refresh)
        self.canvas.zoom_changed.connect(lambda z: self.status_zoom.setText(tr("status.zoom", "Zoom {z} %", z=round(z * 100))))
        self.canvas.cursor_moved.connect(lambda x, y: self.status_pos.setText(f"{x:.0f} , {y:.0f}"))
        doc.changed.connect(self._update_title)
        doc.undo.cleanChanged.connect(self._update_title)
        self._fill_edit_view_menus()
        self._update_actions()
        self._update_title()
        state = self.settings.value("window/state")
        self.layout_restored = bool(state is not None and self.restoreState(state, LAYOUT_VERSION))
        if not self.layout_restored:
            QTimer.singleShot(0, self, self._size_docks)
        else:
            QTimer.singleShot(0, self, self._restore_sizes)
            QTimer.singleShot(250, self, self._restore_sizes)
        QTimer.singleShot(0, self.canvas.fit)

    def _save_sizes(self) -> None:
        if self.dock and self.width() > 0:
            self.settings.setValue("window/right_ratio", round(self.dock["layers"].width() / self.width(), 4))

    def _restore_sizes(self) -> None:
        if not self.dock or not shiboken6.isValid(self):
            return
        try:
            ratio = float(self.settings.value("window/right_ratio", 0) or 0)
        except (TypeError, ValueError):
            ratio = 0.0
        if not 0.05 <= ratio <= 0.8:
            ratio = RIGHT_WIDTH / 1500
        self.resizeDocks([self.dock["layers"]], [max(RIGHT_MIN, round(self.width() * ratio))],
                         Qt.Orientation.Horizontal)
        self._size_timeline()

    def default_layout(self, size_now: bool = True):
        d = self.dock
        right, bottom = Qt.DockWidgetArea.RightDockWidgetArea, Qt.DockWidgetArea.BottomDockWidgetArea
        self.setCorner(Qt.Corner.BottomLeftCorner, bottom)
        self.setCorner(Qt.Corner.BottomRightCorner, bottom)
        for dk in self._docks:
            dk.setFloating(False)
            self.removeDockWidget(dk)
        self.addDockWidget(right, d["layers"])
        self.addDockWidget(right, d["props"])
        self.splitDockWidget(d["layers"], d["props"], Qt.Orientation.Vertical)
        self.tabifyDockWidget(d["props"], d["anim"])
        self.tabifyDockWidget(d["props"], d["effects"])
        self.tabifyDockWidget(d["props"], d["presets"])
        self.tabifyDockWidget(d["props"], d["assets"])
        self.addDockWidget(bottom, d["overview"])
        self.splitDockWidget(d["overview"], d["timeline"], Qt.Orientation.Vertical)
        for name in ("layers", "props", "anim", "effects", "presets", "timeline"):
            d[name].show()
        d["assets"].hide()
        d["overview"].hide()
        d["props"].raise_()
        if size_now:
            self._size_docks()

    def _size_docks(self):
        d = self.dock
        if d:
            self.resizeDocks([d["layers"]], [RIGHT_WIDTH], Qt.Orientation.Horizontal)
            self.resizeDocks([d["layers"], d["props"]], [400, 480], Qt.Orientation.Vertical)
            self._size_timeline()

    def _size_timeline(self) -> None:
        if self.dock and "timeline" in self.dock:
            self.resizeDocks([self.dock["timeline"]], [self.transport.sizeHint().height()], Qt.Orientation.Vertical)

    def _timeline_menu(self, layer_id: str, sel: str, pos) -> None:
        self._popup(self.layers.menu_for(layer_id, sel), pos)

    def _popup(self, menu, pos) -> None:
        menu.exec(pos)

    def _open_item(self, layer_id: str, sel: str) -> None:
        self.doc.select(layer_id, sel)
        self._on_picked("preset" if sel.startswith("grp:") else "effect" if sel.startswith("fx:") else "anim")

    def _ind_hidden(self) -> set[str]:
        raw = self.settings.value("indicators/hidden", "")
        raw = ",".join(raw) if isinstance(raw, (list, tuple)) else str(raw or "")
        return {f for f in raw.split(",") if f in FAMILIES}

    def _ind_on(self) -> bool:
        return str(self.settings.value("indicators/on", "true")).lower() not in ("false", "0")

    def _sync_indicators(self) -> None:
        on = self._ind_on()
        self.a_ind.setChecked(on)
        if self.doc is not None:
            with QSignalBlocker(self.transport.ind):
                self.transport.ind.setChecked(on)
            self.canvas.set_indicators(on, self._ind_hidden())

    def _on_indicators(self, on: bool) -> None:
        self.settings.setValue("indicators/on", bool(on))
        self._sync_indicators()

    def _on_ind_family(self, family: str, shown: bool) -> None:
        hidden = self._ind_hidden()
        (hidden.discard if shown else hidden.add)(family)
        self.settings.setValue("indicators/hidden", ",".join(sorted(hidden)))
        self._sync_indicators()

    def _apply_preset(self, recipe_id: str, stay: bool) -> None:
        if self.doc is not None and self.doc.selected:
            self.layers.apply_recipe(self.doc.selected, recipe_id, stay)

    def _show_preset(self, recipe_id: str) -> None:
        dk = self.dock["presets"]
        dk.show()
        dk.raise_()
        self.presets.search.clear()
        self.presets.refresh()
        self.presets._select(recipe_id)

    def _on_picked(self, kind: str):
        if kind == "preset":
            return
        dk = self.dock[{"anim": "anim", "effect": "effects"}.get(kind, "props")]
        dk.show()
        dk.raise_()

    def _show_welcome(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addStretch(1)
        title = QLabel(f"{self.tool_name()} {edition.version()}")
        title.setStyleSheet("font-size: 26px; font-weight: bold;")
        v.addWidget(title, alignment=Qt.AlignmentFlag.AlignCenter)
        v.addWidget(QLabel(tr("welcome.sub", "Créer des pubs pour les panneaux de Cyberpunk 2077")),
                    alignment=Qt.AlignmentFlag.AlignCenter)
        row = QHBoxLayout()
        row.addStretch(1)
        buttons = [(tr("menu.new", "Nouveau projet…"), self.new_project,
                    tr("welcome.new_tip", "Créer un projet dans son propre dossier.")),
                   (tr("menu.open", "Ouvrir…"), self.open_project,
                    tr("welcome.open_tip", "Ouvrir un fichier .ncads."))]
        for text, slot, tip in buttons:
            b = QPushButton(text)
            b.setFixedWidth(220)
            b.setMinimumHeight(36)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        for p in self._recent()[:5]:
            b = QPushButton(p)
            b.setFlat(True)
            b.setToolTip(tr("welcome.recent_tip", "Rouvrir ce projet."))
            b.clicked.connect(lambda _=False, path=p: self.open_project(path))
            v.addWidget(b, alignment=Qt.AlignmentFlag.AlignCenter)
        v.addStretch(2)
        self.setCentralWidget(w)
        self.setWindowTitle(self.tool_name())
        self.titlebar.set_title(self.tool_name(), tr("kind.ad_full", "Night City Creator Ads"))
        self._fill_edit_view_menus()
        self._update_actions()

    def close_project(self) -> bool:
        if not self.doc:
            return False
        if not self._confirm_discard():
            return False
        self._teardown()
        self.settings.setValue("last_project", "")
        return True

    def drop_document(self) -> None:
        if self.doc is not None and shiboken6.isValid(self):
            self._teardown()

    def _teardown(self) -> None:
        if hasattr(self, "presets"):
            self.presets._end_preview()
        if hasattr(self, "transport"):
            self.transport.stop_preview()
        self.settings.setValue("window/state", self.saveState(LAYOUT_VERSION))
        self._save_sizes()
        for d in self._docks:
            self.removeDockWidget(d)
            d.deleteLater()
        self._docks = []
        self.dock = {}
        self.doc = None
        self._show_welcome()

    def _update_title(self, *_):
        if not self.doc or not shiboken6.isValid(self) or not shiboken6.isValid(self.doc.undo):
            return
        name = self.doc.path.name if self.doc.path else tr("title.untitled", "sans titre")
        self.setWindowTitle(f"{name}{' *' if self.doc.dirty else ''} — {self.tool_name()}")
        self.titlebar.set_title(f"{name}{' *' if self.doc.dirty else ''}",
                                f"{self.tool_name()} — {self.doc.path}" if self.doc.path else self.tool_name())

    def _confirm_discard(self) -> bool:
        if not self.doc or not self.doc.dirty:
            return True
        r = QMessageBox.question(self, self.tool_name(),
                                 tr("ask.save", "Enregistrer les modifications de {p} ?", p=self.doc.path.name),
                                 QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
                                 | QMessageBox.StandardButton.Cancel)
        if r == QMessageBox.StandardButton.Save:
            return self.save()
        return r == QMessageBox.StandardButton.Discard

    def new_project(self):
        if not self._confirm_discard():
            return
        dlg = NewProjectDialog(self.settings, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            doc = Document.create(dlg.folder.text(), dlg.ad_id.text().strip(), dlg.author.text().strip())
        except Exception as e:
            QMessageBox.warning(self, self.tool_name(), str(e))
            return
        self.settings.setValue("new/folder", dlg.folder.text())
        self.settings.setValue("new/author", dlg.author.text().strip())
        self._push_recent(doc.path)
        self.set_document(doc)

    def open_project(self, path: str | None = None):
        if not self._confirm_discard():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, tr("menu.open", "Ouvrir…"),
                                                  str(Path(self._recent()[0]).parent) if self._recent() else "",
                                                  tr("home.filter", "Projets {app} (*.ncads)", app=edition.NAME))
            if not path:
                return
        path = Path(path)
        try:
            doc = Document.open(path)
        except Exception as e:
            QMessageBox.warning(self, self.tool_name(), tr("err.open", "Impossible d'ouvrir {p} : {e}", p=path, e=e))
            return
        auto = doc.autosave_path()
        if auto.exists() and auto.stat().st_mtime > path.stat().st_mtime:
            when = datetime.fromtimestamp(auto.stat().st_mtime).strftime("%d/%m %H:%M")
            r = QMessageBox.question(self, self.tool_name(), tr(
                "ask.restore2", "Une copie de secours plus récente que le projet existe ({t}) : le logiciel a été "
                                "fermé sans enregistrer. La reprendre ?\n\nNon : elle est gardée dans sauvegardes/.",
                t=when))
            if r == QMessageBox.StandardButton.Yes:
                from ..model import AdProject
                restored = AdProject.load(auto)
                doc.edit(tr("undo.restore", "Récupération de la sauvegarde automatique"),
                         lambda p: p.__dict__.update(restored.__dict__))
            else:
                kept = doc.keep_recovery()
                if kept is not None:
                    QMessageBox.information(self, self.tool_name(), tr(
                        "info.recovery_kept", "La copie de secours est gardée : {p}\nFichier > Revenir à une version "
                                              "enregistrée… permet de la reprendre.", p=kept))
        self._push_recent(path)
        self.set_document(doc)

    def save(self) -> bool:
        if not self.doc:
            return False
        try:
            self.doc.save()
        except Exception as e:
            QMessageBox.warning(self, self.tool_name(), str(e))
            return False
        self.statusBar().showMessage(tr("status.saved", "Enregistré : {p}", p=self.doc.path), 3000)
        return True

    def save_as(self, path: str | Path | None = None) -> bool:
        if not self.doc:
            return False
        if not isinstance(path, (str, Path)) or not str(path):
            path, _ = QFileDialog.getSaveFileName(self, tr("menu.save_as", "Enregistrer sous…"),
                                                  str(self.doc.path or ""),
                                                  tr("home.filter", "Projets {app} (*.ncads)", app=edition.NAME))
            if not path:
                return False
        target = Path(path)
        if target.suffix.lower() != ".ncads":
            target = target.with_name(target.name + ".ncads")
        before = self.doc.path
        try:
            rep = self.doc.save_as(target)
        except Exception as e:
            QMessageBox.warning(self, self.tool_name(), tr(
                "saveas.failed", "Impossible d'enregistrer sous {p} :\n{e}\n\nRien n'a été copié ni modifié : "
                                 "vous travaillez toujours sur {o}.", p=target, e=e, o=before))
            return False
        self._push_recent(target)
        self._update_title()
        if rep is None:
            self.statusBar().showMessage(tr("status.saved", "Enregistré : {p}", p=target), 3000)
        else:
            self._report_save_as(rep)
        return True

    def _report_save_as(self, rep) -> None:
        p = rep.plan
        short = tr("saveas.status", "Enregistré sous {p} - identifiant {id}, fichiers copiés : {n}",
                   p=rep.path, id=rep.ad_id, n=rep.copied)
        notes = []
        if rep.converted:
            notes.append(tr("saveas.converted", "Le nom « {n} » contient des caractères qu'un identifiant "
                                                "n'accepte pas (minuscules, chiffres et _ seulement) : "
                                                "l'identifiant de la copie est {id}. Il nomme les fichiers "
                                                "exportés et les records TweakXL ; la boîte d'export permet "
                                                "de le changer.", n=rep.path.stem, id=rep.ad_id))
        if p.missing:
            notes.append(tr("saveas.missing", "Introuvables dans le projet d'origine, donc pas copiés (les "
                                              "calques qui les utilisent restent sans image, comme dans "
                                              "l'original) :")
                         + "\n" + "\n".join(f"   {m}" for m in p.missing))
        if p.renamed:
            notes.append(tr("saveas.renamed", "Un fichier du même nom, mais différent, existait déjà dans le "
                                              "dossier choisi : copiés sous un autre nom (l'autre fichier "
                                              "n'est pas touché) :")
                         + "\n" + "\n".join(f"   {a}  →  {b}" for a, b in p.renamed.items()))
        if rep.depot_root:
            notes.append(tr("saveas.depot_root", "Le dossier dans l'archive a été fixé à la main ({r}) : la "
                                                 "copie exporte au même endroit que l'original. À changer dans "
                                                 "la boîte d'export si les deux doivent coexister.",
                            r=rep.depot_root))
        if not notes:
            self.statusBar().showMessage(short, 8000)
            return
        head = short + "\n" + tr("saveas.history", "L'original n'a pas changé ; l'historique (Ctrl+Z) de la "
                                                   "copie repart de zéro.")
        QMessageBox.information(self, tr("saveas.title", "Enregistré sous"), head + "\n\n" + "\n\n".join(notes))

    def import_images(self):
        if not self.doc:
            return
        files, _ = QFileDialog.getOpenFileNames(self, tr("dlg.import", "Importer des images"), "", image_filter())
        if files:
            self.doc.import_images(files)

    def export(self):
        if not self.doc:
            return
        ExportDialog(self.doc, self.settings, self).exec()

    def about(self):
        text = tr("about.text", "NC Creator Ads {v}\nCréation de pubs standalone pour Cyberpunk 2077.\nExport : "
                                ".inkwidget, .inkatlas, .inkanim et scripts TweakXL.", v=edition.version())
        QMessageBox.about(self, self.tool_name(), text)

    def set_theme(self, key: str) -> None:
        from PySide6.QtWidgets import QApplication
        key = theme.apply(QApplication.instance(), key)
        self.settings.setValue("theme", key)
        if self.doc is not None:
            self.canvas.setBackgroundBrush(theme.c("canvas"))
            self.formats.refresh()
            self.anim.refresh()
        for w in QApplication.allWidgets():
            w.update()

    def _set_language(self, code: str):
        self.settings.setValue("language", code)
        QMessageBox.information(self, self.tool_name(), tr("info.restart", "La langue changera au prochain lancement."))

    def _do_autosave(self):
        if self.doc and self.doc.autosave():
            self.statusBar().showMessage(tr("status.recovery", "Copie de secours écrite"), 2000)

    def autosave_minutes(self) -> int:
        try:
            n = int(self.settings.value("autosave/minutes", AUTOSAVE_DEFAULT))
        except (TypeError, ValueError):
            n = AUTOSAVE_DEFAULT
        return n if n in AUTOSAVE_CHOICES else AUTOSAVE_DEFAULT

    def set_autosave_minutes(self, n: int) -> None:
        self.settings.setValue("autosave/minutes", n)
        self._apply_autosave_minutes(n)

    def _apply_autosave_minutes(self, n: int) -> None:
        if n > 0:
            self._autosave_save.start(n * 60_000)
        else:
            self._autosave_save.stop()

    def _do_autosave_save(self) -> None:
        d = self.doc
        if not (d and d.path and d.dirty):
            return
        try:
            d.save()
        except Exception as e:
            self.statusBar().showMessage(tr("status.autosave_failed", "Sauvegarde automatique impossible : {e}",
                                            e=e), 10000)
            return
        self._update_title()
        self.statusBar().showMessage(tr("status.autosaved_at", "Enregistré automatiquement à {t}",
                                        t=datetime.now().strftime("%H:%M")), 5000)

    def revert_to_backup(self) -> None:
        d = self.doc
        if not d:
            return
        items = d.backups()
        if not items:
            QMessageBox.information(self, self.tool_name(), tr("backup.none", "Aucune version gardée pour ce projet."))
            return
        labels = [backup_label(p, d.path.stem) for p in items]
        choice, ok = QInputDialog.getItem(self, tr("menu.revert", "Revenir à une version enregistrée…"),
                                          tr("backup.prompt", "Version (la plus récente en haut) :"), labels, 0, False)
        if not ok:
            return
        from ..model import AdProject
        restored = AdProject.load(items[labels.index(choice)])
        d.edit(tr("undo.revert", "Revenir à une version enregistrée"), lambda p: p.__dict__.update(restored.__dict__))

    def quit_all(self) -> bool:
        self._quit_all = True
        closed = self.close()
        if not closed:
            self._quit_all = False
        return closed

    def mouseMoveEvent(self, e):
        if not self.edge_mouse_move(e):
            super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if not self.edge_mouse_press(e):
            super().mousePressEvent(e)

    def changeEvent(self, e):
        self.edge_state_changed(e)
        super().changeEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        self.edge_paint()

    def closeEvent(self, e):
        if not self._confirm_discard():
            e.ignore()
            return
        self.settings.setValue("window/geometry", self.saveGeometry())
        if self.doc:
            self.settings.setValue("window/state", self.saveState(LAYOUT_VERSION))
            self._save_sizes()
            self.settings.setValue("last_project", str(self.doc.path))
        e.accept()
        self.closed.emit(self._quit_all)
