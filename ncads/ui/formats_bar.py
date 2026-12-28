from __future__ import annotations

from PySide6.QtCore import QPoint, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import formats as F
from ..compose import ImageCache, compose
from ..i18n import tr
from .document import Document
from . import theme

THUMB_W, THUMB_H = 112, 64


def pil_to_qimage(img) -> QImage:
    img = img.convert("RGBA")
    return QImage(img.tobytes("raw", "RGBA"), img.width, img.height, QImage.Format.Format_RGBA8888).copy()


def render_fit(doc: Document, cache: ImageCache, key: str, box_w: int, box_h: int,
               t: float | None = None) -> QPixmap:
    f = F.get(key)
    k = min(box_w / f.width, box_h / f.height)
    pose_at = None
    if t is not None:
        from ..anim import poses_for_format
        poses = poses_for_format(doc.project, key, t)
        pose_at = lambda layer, pl: poses.get(layer.id)
    try:
        return QPixmap.fromImage(pil_to_qimage(compose(doc.project, cache, key, k=k, pose_at=pose_at)))
    except Exception:
        pm = QPixmap(max(1, round(f.width * k)), max(1, round(f.height * k)))
        pm.fill(Qt.GlobalColor.black)
        return pm


class FormatTile(QFrame):
    clicked = Signal(str)
    toggled = Signal(str, bool)
    menu_requested = Signal(str, QPoint)

    def __init__(self, fmt: F.AdFormat, parent=None):
        super().__init__(parent)
        self.key = fmt.key
        self.fmt = fmt
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.thumb = QLabel()
        self.thumb.setFixedSize(THUMB_W, THUMB_H)
        self.thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        lay.addWidget(self.thumb, alignment=Qt.AlignmentFlag.AlignCenter)
        self.check = QCheckBox(fmt.display)
        self.check.setToolTip(tr("fmt.include_tip", "Inclure ce format dans l'export ({w} × {h})",
                                 w=fmt.width, h=fmt.height))
        self.check.toggled.connect(lambda v: self.toggled.emit(self.key, v))
        self.setToolTip(tr("fmt.tile_tip", "Format {k} ({w} × {h}). Clic : le travailler. Clic droit : copier la "
                                           "mise en page d'un autre format.", k=fmt.display, w=fmt.width,
                           h=fmt.height))
        lay.addWidget(self.check, alignment=Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.key)
        super().mousePressEvent(e)

    def contextMenuEvent(self, e):
        self.menu_requested.emit(self.key, e.globalPos())

    def set_state(self, current: bool, enabled: bool):
        with QSignalBlocker(self.check):
            self.check.setChecked(enabled)
        border = theme.hexa("tile_current" if current else "tile_on" if enabled else "tile_off")
        self.setStyleSheet(f"FormatTile {{ border: 2px solid {border}; border-radius: 4px; }}")
        self.thumb.setEnabled(enabled)


class FormatsBar(QWidget):
    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.cache = ImageCache(doc.dir)
        self.tiles: dict[str, FormatTile] = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 2, 4, 2)
        row.setSpacing(4)
        for f in F.FORMATS:
            t = FormatTile(f)
            t.clicked.connect(doc.set_current)
            t.toggled.connect(self._on_toggled)
            t.menu_requested.connect(self._menu)
            row.addWidget(t)
            self.tiles[f.key] = t
        row.addStretch(1)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(350)
        self._timer.timeout.connect(self._render)
        doc.changed.connect(self.refresh)
        self.refresh()
        self._render()

    def refresh(self, kind: str = "project"):
        for key, t in self.tiles.items():
            t.set_state(key == self.doc.current, self.doc.project.formats[key].enabled)
        if kind == "project":
            self._timer.start()

    def _render(self):
        if self.cache.dir != self.doc.dir:
            self.cache = ImageCache(self.doc.dir)
        for key, t in self.tiles.items():
            t.thumb.setPixmap(render_fit(self.doc, self.cache, key, THUMB_W, THUMB_H))

    def _on_toggled(self, key: str, on: bool):
        shown = F.get(key).display
        label = (tr("undo.include", "Inclure le format {f}", f=shown) if on
                 else tr("undo.exclude", "Exclure le format {f}", f=shown))
        self.doc.edit(label, lambda p: setattr(p.formats[key], "enabled", on))
        if on:
            self.doc.set_current(key)

    def _menu(self, key: str, gpos: QPoint):
        m = self.build_menu(key)
        m.exec(gpos)

    def build_menu(self, key: str) -> QMenu:
        m = QMenu(self)
        m.setToolTipsVisible(True)
        sub = m.addMenu(tr("fmt.copy_from", "Copier la mise en page depuis…"))
        for f in F.FORMATS:
            if f.key != key and self.doc.project.children(f.key):
                a = sub.addAction(f"{f.display}  ({f.width} × {f.height})")
                a.triggered.connect(lambda _=False, src=f.key: self.doc.copy_layout(src, key))
        sub.setEnabled(not sub.isEmpty())
        return m


class FormatsScroll(QScrollArea):

    def __init__(self, bar: QWidget, parent=None):
        super().__init__(parent)
        self.setWidget(bar)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFixedHeight(bar.sizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        bar = self.widget()
        need = bar.minimumSizeHint().width() > self.width()
        h = bar.sizeHint().height() + (self.horizontalScrollBar().sizeHint().height() if need else 0)
        if self.height() != h:
            self.setFixedHeight(h)


class OverviewPanel(QScrollArea):

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.cache = ImageCache(doc.dir)
        self.setWidgetResizable(True)
        self.inner = QWidget()
        self.grid = QGridLayout(self.inner)
        self.setWidget(self.inner)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self._render)
        self._anim = QTimer(self)
        self._anim.setSingleShot(True)
        self._anim.setInterval(120)
        self._anim.timeout.connect(self._render)
        doc.changed.connect(self._on_changed)
        self._render()

    def _on_changed(self, kind: str):
        if kind == "project":
            self._timer.start()
        elif kind == "time" and self.isVisible() and not self._anim.isActive():
            self._anim.start()

    def _render(self):
        if self.cache.dir != self.doc.dir:
            self.cache = ImageCache(self.doc.dir)
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        enabled = self.doc.project.enabled_formats()
        if not enabled:
            self.grid.addWidget(QLabel(tr("overview.none", "Aucun format inclus.")), 0, 0)
            return
        for i, (f, _d) in enumerate(enabled):
            cell = QWidget()
            v = QVBoxLayout(cell)
            img = QLabel()
            img.setPixmap(render_fit(self.doc, self.cache, f.key, 260, 260, self.doc.preview_time))
            v.addWidget(img, alignment=Qt.AlignmentFlag.AlignCenter)
            v.addWidget(QLabel(f"{f.display}  ·  {f.width} × {f.height}"), alignment=Qt.AlignmentFlag.AlignCenter)
            self.grid.addWidget(cell, i // 3, i % 3)
