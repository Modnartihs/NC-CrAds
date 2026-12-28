from __future__ import annotations

import json

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDialogButtonBox, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QToolTip, QVBoxLayout, QWidget)

from .. import formats as F
from .. import presets as PR
from . import theme
from .. import timeline as TL
from ..anim import animations_overlap, jump_effects, loop_jumps, same_property
from ..i18n import tr
from ..model import AdProject
from .document import Document
from .labels import SFX_LABELS, anim_name, preset_name, seconds

COLOR_NAMES = dict(PR.CATEGORIES)
COLOR_NAMES.update({"custom": PR.CUSTOM_LABEL, "anims": ("tl.cat_anims", "Animations seules"),
                    "fixed": ("tl.cat_fixed", "Effets fixes")})


BAND_STYLES = {
    "neon": ("tl.style_neon", "Néon"),
    "neon_soft": ("tl.style_neon_soft", "Néon doux"),
    "flat": ("tl.style_flat", "Plein (ancien)"),
}


def neon(col: QColor) -> QColor:
    h, s, v, a = col.getHsvF()
    if s < 0.18:
        return QColor.fromHsvF(max(h, 0.0), s, 1.0, a)
    return QColor.fromHsvF(h, max(s, 0.88), 1.0, a)


def _alpha(col: QColor, a: int) -> QColor:
    c = QColor(col)
    c.setAlpha(a)
    return c


class ColorScheme(QObject):
    changed = Signal()

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self.settings = settings
        mode = str(self._get("timeline/color_mode", "category"))
        self.mode = mode if mode in ("category", "layer") else "category"
        try:
            raw = json.loads(str(self._get("timeline/colors", "{}")))
            self.overrides = {k: v for k, v in raw.items() if k in TL.CATEGORY_COLORS and QColor(v).isValid()}
        except (ValueError, AttributeError):
            self.overrides = {}
        style = str(self._get("timeline/style", "neon"))
        self.style = style if style in BAND_STYLES else "neon"

    def _get(self, key, default):
        return self.settings.value(key, default) if self.settings is not None else default

    def _save(self) -> None:
        if self.settings is not None:
            self.settings.setValue("timeline/color_mode", self.mode)
            self.settings.setValue("timeline/colors", json.dumps(self.overrides, sort_keys=True))
            self.settings.setValue("timeline/style", self.style)
        self.changed.emit()

    def hex(self, project: AdProject, layer_id: str, category: str) -> str:
        return TL.color_of(project, layer_id, category, self.mode, self.overrides)

    def category_hex(self, category: str) -> str:
        return self.overrides.get(category) or TL.CATEGORY_COLORS[category]

    def set_mode(self, mode: str) -> None:
        if mode in ("category", "layer") and mode != self.mode:
            self.mode = mode
            self._save()

    def set_style(self, style: str) -> None:
        if style in BAND_STYLES and style != self.style:
            self.style = style
            self._save()

    def set_color(self, category: str, value: str) -> None:
        if category in TL.CATEGORY_COLORS and QColor(value).isValid():
            self.overrides[category] = QColor(value).name()
            self._save()

    def reset(self) -> None:
        self.overrides = {}
        self._save()


class ColorsDialog(QDialog):

    def __init__(self, scheme: ColorScheme, parent=None):
        super().__init__(parent)
        self.scheme = scheme
        self.setWindowTitle(tr("tl.colors_title", "Couleurs de la timeline"))
        lay = QVBoxLayout(self)
        intro = QLabel(tr("tl.colors_intro", "La couleur de chaque catégorie, dans la timeline et devant les noms dans "
                                             "Calques. Cliquez une couleur pour la changer."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("tl.style", "Style des bandes")))
        self.style_combo = QComboBox()
        for key, (k, fr) in BAND_STYLES.items():
            self.style_combo.addItem(tr(k, fr), key)
        self.style_combo.setCurrentIndex(max(0, self.style_combo.findData(scheme.style)))
        self.style_combo.setToolTip(tr("tl.style_tip", "Néon : intérieur sombre teinté, bord lumineux et halo, comme "
                                                       "un tube. Néon doux : le même, plus discret. Plein : les "
                                                       "bandes remplies d'avant."))
        self.style_combo.currentIndexChanged.connect(lambda _i: scheme.set_style(self.style_combo.currentData()))
        row.addWidget(self.style_combo, 1)
        lay.addLayout(row)
        grid = QGridLayout()
        self.buttons: dict[str, QPushButton] = {}
        for row, key in enumerate(TL.COLOR_KEYS):
            grid.addWidget(QLabel(tr(*COLOR_NAMES[key])), row, 0)
            b = QPushButton()
            b.setFixedWidth(64)
            b.setToolTip(tr("tl.color_btn_tip", "Changer cette couleur."))
            b.clicked.connect(lambda _c=False, k=key: self._pick(k))
            grid.addWidget(b, row, 1)
            self.buttons[key] = b
        lay.addLayout(grid)
        self.reset_btn = QPushButton(tr("tl.colors_reset", "Rétablir les couleurs d'origine"))
        self.reset_btn.setToolTip(tr("tl.colors_reset_tip", "Rend à chaque catégorie sa couleur de départ."))
        self.reset_btn.clicked.connect(scheme.reset)
        lay.addWidget(self.reset_btn)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        box.rejected.connect(self.reject)
        box.accepted.connect(self.accept)
        lay.addWidget(box)
        scheme.changed.connect(self._paint_buttons)
        self._paint_buttons()

    def _paint_buttons(self) -> None:
        for key, b in self.buttons.items():
            b.setStyleSheet(f"background: {self.scheme.category_hex(key)}; border: 1px solid #222;")

    def _pick(self, key: str) -> None:
        c = QColorDialog.getColor(QColor(self.scheme.category_hex(key)), self, tr(*COLOR_NAMES[key]))
        if c.isValid():
            self.scheme.set_color(key, c.name())


class TimelineView(QWidget):
    open_item = Signal(str, str)
    menu_requested = Signal(str, str, QPoint)
    height_wanted = Signal()
    message = Signal(str)

    HEADER_W = 170
    BAND_H = 30
    LANE_H = 22
    LAYER_H = 18
    RULER_H = 22
    RIGHT = 14
    EDGE_PX = 6
    MAX_ROWS_H = 230

    def __init__(self, doc: Document, player, colors: ColorScheme, settings=None, parent=None):
        super().__init__(parent)
        self.doc, self.player, self.colors, self.settings = doc, player, colors, settings
        self.expanded = self._flag("timeline/expanded", False)
        self.magnet = self._flag("timeline/magnet", True)
        self._drag: dict | None = None
        self._guide: float | None = None
        self._scroll = 0.0
        self._geom: list = []
        self._n_rows = 0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumHeight(self.BAND_H + self.RULER_H)
        doc.changed.connect(self._on_doc)
        colors.changed.connect(self.update)

    def _flag(self, key: str, default: bool) -> bool:
        if self.settings is None:
            return default
        return str(self.settings.value(key, "true" if default else "false")).lower() not in ("false", "0")

    def set_expanded(self, on: bool) -> None:
        self.expanded = bool(on)
        self._scroll = 0.0
        if self.settings is not None:
            self.settings.setValue("timeline/expanded", self.expanded)
        self.updateGeometry()
        self.update()
        self.height_wanted.emit()

    def set_magnet(self, on: bool) -> None:
        self.magnet = bool(on)
        if self.settings is not None:
            self.settings.setValue("timeline/magnet", self.magnet)

    def items(self) -> list:
        return TL.items(self.doc.shown, self.doc.current, statics=self.expanded)

    def _rows(self, its) -> list:
        return TL.rows(self.doc.shown, its, self.expanded)

    def _row_h(self, row) -> int:
        return self.BAND_H if row.kind == "band" else self.LAYER_H if row.kind == "layer" else self.LANE_H

    def content_height(self) -> int:
        return sum(self._row_h(r) for r in self._rows(self.items()))

    def sizeHint(self) -> QSize:
        return QSize(600, min(self.content_height(), self.MAX_ROWS_H) + self.RULER_H)

    def minimumSizeHint(self) -> QSize:
        return QSize(300, self.BAND_H + self.RULER_H)

    def span(self, its=None) -> float:
        from .transport import cycle_length
        its = self.items() if its is None else its
        end = max((i.end for i in its if not i.timeless), default=0.0)
        return max(1.0, cycle_length(self.doc), end)

    def _area(self) -> tuple[float, float]:
        return float(self.HEADER_W), float(max(1, self.width() - self.HEADER_W - self.RIGHT))

    def x_of(self, t: float, span: float | None = None) -> float:
        left, w = self._area()
        return left + t / (span or self.span()) * w

    def t_of(self, x: float, span: float | None = None) -> float:
        left, w = self._area()
        return (x - left) / w * (span or self.span())

    def px_per_s(self, span: float | None = None) -> float:
        return self._area()[1] / (span or self.span())

    def lanes_h(self) -> float:
        return float(self.height() - self.RULER_H)

    def name_of(self, item) -> str:
        layer = self.doc.shown.layer(item.layer_id)
        if item.kind == "group":
            return preset_name(layer, layer.group(item.ref))
        if item.kind == "anim":
            return anim_name(layer, layer.animation(item.ref))
        return tr(*SFX_LABELS.get(layer.effect(item.ref).kind, ("sfx.blur", item.ref)))

    def _selected_key(self) -> tuple | None:
        d = self.doc
        if not d.selected or not d.selected_anim:
            return None
        sel = d.selected_anim
        try:
            layer = d.shown.layer(d.selected)
        except KeyError:
            return None
        if sel.startswith("grp:"):
            return (d.selected, "group", sel[4:])
        if sel.startswith("fx:"):
            return (d.selected, "static", sel[3:])
        a = next((x for x in layer.animations if x.id == sel), None)
        if a is not None and a.group and any(g.id == a.group for g in layer.groups):
            return (d.selected, "group", a.group)
        return (d.selected, "anim", sel)

    def _marks(self, its) -> tuple[set, set]:
        p = self.doc.shown
        clash, jumps = set(), set()
        by_layer: dict[str, list] = {}
        for i in its:
            if not i.timeless:
                by_layer.setdefault(i.layer_id, []).append(i)
        for lid, mine in by_layer.items():
            layer = p.layer(lid)
            anims = {a.id: a for a in layer.animations}
            for k, a in enumerate(mine):
                for b in mine[k + 1:]:
                    if any(same_property(anims[x], anims[y]) and animations_overlap(anims[x], anims[y])
                           for x in a.anim_ids for y in b.anim_ids):
                        clash.update((a.key, b.key))
        try:
            for j in loop_jumps(p, self.doc.current):
                effs = jump_effects(j.prop)
                layer = p.layer(j.layer_id)
                for i in by_layer.get(j.layer_id, []):
                    if any(layer.animation(x).effect in effs for x in i.anim_ids):
                        jumps.add(i.key)
        except KeyError:
            pass
        return clash, jumps

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, lanes_h = self.width(), self.lanes_h()
        p.fillRect(self.rect(), theme.c("tl_bg"))
        its = self.items()
        rows = self._rows(its)
        self._n_rows = len(rows)
        span = self.span(its)
        cyc = self._cycle()
        sel_key = self._selected_key()
        clash, jumps = self._marks(its)
        self._geom = []
        p.save()
        p.setClipRect(QRectF(0, 0, W, lanes_h))
        y = -self._scroll
        fm = QFontMetrics(p.font())
        for row in rows:
            h = self._row_h(row)
            if row.kind == "band":
                p.setPen(theme.c("tl_dim"))
                n_items = len([i for i in its if not i.timeless])
                shown = F.get(self.doc.current).display
                p.drawText(QRectF(8, y, self.HEADER_W - 12, h), Qt.AlignmentFlag.AlignVCenter,
                           tr("tl.all", "Format {fmt} · {n}", fmt=shown, n=n_items))
                order = sorted((i for i in its if not i.timeless),
                               key=lambda i: (i.layer_id == self.doc.selected, i.key == sel_key))
                for i in order:
                    self._block(p, i, y, h, span, cyc, sel_key, clash, jumps, fm)
            elif row.kind == "layer":
                p.fillRect(QRectF(0, y, W, h), theme.c("tl_lane"))
                f = p.font()
                f.setBold(True)
                p.setFont(f)
                p.setPen(theme.c("tl_text"))
                layer = self.doc.shown.layer(row.layer_id)
                p.drawText(QRectF(6, y, W - 12, h), Qt.AlignmentFlag.AlignVCenter, layer.widget_name)
                f.setBold(False)
                p.setFont(f)
            else:
                i = row.item
                col = QColor(self.colors.hex(self.doc.shown, i.layer_id, i.category))
                p.setPen(QColor(20, 20, 26))
                p.setBrush(col)
                p.drawRect(QRectF(14, y + h / 2 - 5, 10, 10))
                p.setPen(theme.c("tl_layer_on") if i.active else theme.c("tl_layer_off"))
                p.drawText(QRectF(30, y, self.HEADER_W - 36, h), Qt.AlignmentFlag.AlignVCenter,
                           fm.elidedText(self.name_of(i), Qt.TextElideMode.ElideRight, self.HEADER_W - 36))
                self._block(p, i, y, h, span, cyc, sel_key, clash, jumps, fm)
            y += h
        p.restore()
        self._ruler(p, span, cyc, lanes_h)
        if self.doc.preview_time is not None:
            x = self.x_of(self.doc.preview_time, span)
            p.setPen(QPen(QColor(240, 240, 240), 1.4))
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        if self._guide is not None:
            x = self.x_of(self._guide, span)
            p.setPen(QPen(QColor(255, 40, 180), 1.2, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x, 0), QPointF(x, lanes_h))
        if self.doc.view_kind == "preset":
            p.setPen(QColor(255, 210, 120))
            p.drawText(QRectF(self.HEADER_W, 2, W - self.HEADER_W - self.RIGHT, 14), Qt.AlignmentFlag.AlignRight,
                       tr("tl.preview", "Aperçu d'un préréglage : lecture seule"))
        p.end()

    def _block(self, p, item, y, h, span, cyc, sel_key, clash, jumps, fm) -> None:
        col = QColor(self.colors.hex(self.doc.shown, item.layer_id, item.category))
        if self.colors.style != "flat":
            self._neon_block(p, item, y, h, span, cyc, sel_key, clash, jumps, fm, neon(col),
                             soft=self.colors.style == "neon_soft")
            return
        if item.timeless:
            r = QRectF(self.x_of(0.0, span), y + h * 0.4, self.x_of(cyc or span, span) - self.x_of(0.0, span), h * 0.2)
            c = QColor(col)
            c.setAlpha(110 if item.active else 50)
            p.fillRect(r, c)
            self._geom.append((item, QRectF(r.left(), y + 2, r.width(), h - 4)))
            return
        x0, x1 = self.x_of(item.start, span), self.x_of(item.end, span)
        r = QRectF(x0, y + 3, max(4.0, x1 - x0), h - 6)
        if item.stays and cyc and cyc > item.end:
            g = QLinearGradient(r.right(), 0, self.x_of(cyc, span), 0)
            c0 = QColor(col)
            c0.setAlpha(110)
            c1 = QColor(col)
            c1.setAlpha(0)
            g.setColorAt(0, c0)
            g.setColorAt(1, c1)
            p.fillRect(QRectF(r.right(), r.top() + r.height() * 0.3, self.x_of(cyc, span) - r.right(),
                              r.height() * 0.4), QBrush(g))
        fill = QColor(col)
        fill.setAlpha(215 if item.active else 70)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(r, 3, 3)
        if not item.active:
            p.setBrush(QBrush(QColor(20, 20, 26, 160), Qt.BrushStyle.BDiagPattern))
            p.drawRoundedRect(r, 3, 3)
        stripes = QBrush(col.darker(190), Qt.BrushStyle.BDiagPattern)
        for s, e in item.busy:
            p.fillRect(QRectF(self.x_of(s, span), r.top(), max(1.0, self.x_of(e, span) - self.x_of(s, span)),
                              r.height()), stripes)
        if item.key == sel_key:
            p.setPen(QPen(QColor(255, 255, 255), 2.0))
        elif item.key in clash:
            p.setPen(QPen(QColor(255, 60, 60), 2.0))
        else:
            p.setPen(QPen(col.darker(150), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 3, 3)
        if r.width() > 34:
            p.setPen(QColor(20, 20, 26) if col.lightnessF() > 0.55 else QColor(240, 240, 240))
            p.drawText(r.adjusted(5, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(self.name_of(item), Qt.TextElideMode.ElideRight, int(r.width() - 9)))
        if item.key in jumps:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 60, 60))
            p.drawEllipse(QPointF(r.right() - 1, r.top() + 1), 5.5, 5.5)
            p.setPen(QColor(255, 255, 255))
            p.drawText(QRectF(r.right() - 7, r.top() - 5, 12, 12), Qt.AlignmentFlag.AlignCenter, "!")
        self._geom.append((item, r))

    def _glow(self, p, r, col: QColor, levels, radius: float = 3.0) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in levels:
            p.setPen(QPen(_alpha(col, alpha), width))
            p.drawRoundedRect(r, radius, radius)

    def _neon_block(self, p, item, y, h, span, cyc, sel_key, clash, jumps, fm, col: QColor, soft: bool) -> None:
        on = item.active
        glow = ((8.0, 28), (5.0, 60), (2.8, 120)) if not soft else ((4.5, 20), (2.4, 50))
        if not on:
            glow = ()
        if item.timeless:
            r = QRectF(self.x_of(0.0, span), y + h * 0.45, self.x_of(cyc or span, span) - self.x_of(0.0, span),
                       h * 0.1)
            self._glow(p, r, col, glow[1:], 1.0)
            p.fillRect(r, _alpha(col, 200 if on else 70))
            self._geom.append((item, QRectF(r.left(), y + 2, r.width(), h - 4)))
            return
        x0, x1 = self.x_of(item.start, span), self.x_of(item.end, span)
        r = QRectF(x0, y + 3, max(4.0, x1 - x0), h - 6)
        if item.stays and cyc and cyc > item.end:
            g = QLinearGradient(r.right(), 0, self.x_of(cyc, span), 0)
            g.setColorAt(0, _alpha(col, 150 if on else 60))
            g.setColorAt(1, _alpha(col, 0))
            p.fillRect(QRectF(r.right(), r.center().y() - 1.5, self.x_of(cyc, span) - r.right(), 3.0), QBrush(g))
        self._glow(p, r, col, glow)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(col, (80 if soft else 130) if on else 30))
        p.drawRoundedRect(r, 3, 3)
        if not on:
            p.setBrush(QBrush(QColor(20, 20, 26, 160), Qt.BrushStyle.BDiagPattern))
            p.drawRoundedRect(r, 3, 3)
        stripes = QBrush(_alpha(col, 110 if on else 45), Qt.BrushStyle.BDiagPattern)
        for s, e in item.busy:
            p.fillRect(QRectF(self.x_of(s, span), r.top(), max(1.0, self.x_of(e, span) - self.x_of(s, span)),
                              r.height()), stripes)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col if on else _alpha(col, 110), 1.6))
        p.drawRoundedRect(r, 3, 3)
        if on:
            p.setPen(QPen(_alpha(col.lighter(185), 220), 0.9))
            p.drawRoundedRect(r.adjusted(1.2, 1.2, -1.2, -1.2), 2, 2)
        if item.key == sel_key:
            p.setPen(QPen(QColor(255, 255, 255), 2.0))
            p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 4, 4)
        elif item.key in clash:
            p.setPen(QPen(QColor(255, 60, 60), 2.0))
            p.drawRoundedRect(r.adjusted(-1.5, -1.5, 1.5, 1.5), 4, 4)
        if r.width() > 34:
            p.setPen(col.lighter(175) if on else _alpha(col, 140))
            p.drawText(r.adjusted(5, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(self.name_of(item), Qt.TextElideMode.ElideRight, int(r.width() - 9)))
        if item.key in jumps:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 60, 60))
            p.drawEllipse(QPointF(r.right() - 1, r.top() + 1), 5.5, 5.5)
            p.setPen(QColor(255, 255, 255))
            p.drawText(QRectF(r.right() - 7, r.top() - 5, 12, 12), Qt.AlignmentFlag.AlignCenter, "!")
        self._geom.append((item, r))

    def _ruler(self, p, span, cyc, y0) -> None:
        left, w = self._area()
        p.fillRect(QRectF(0, y0, self.width(), self.RULER_H), theme.c("tl_ruler"))
        p.setPen(theme.c("tl_dim"))
        p.drawText(QRectF(8, y0, self.HEADER_W - 12, self.RULER_H), Qt.AlignmentFlag.AlignVCenter,
                   tr("tl.ruler", "Temps du cycle"))
        step = next((s for s in (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0) if s * w / span >= 46), 60.0)
        n = int(span / step + 1e-9)
        for k in range(n + 1):
            t = k * step
            x = self.x_of(t, span)
            p.setPen(theme.c("tl_tick"))
            p.drawLine(QPointF(x, y0), QPointF(x, y0 + 5))
            p.setPen(theme.c("tl_tick_major"))
            p.drawText(QRectF(x + 2, y0 + 3, 60, self.RULER_H - 4), Qt.AlignmentFlag.AlignLeft,
                       seconds(t).rstrip("0").rstrip(",.") + " s")
        if cyc:
            x = self.x_of(cyc, span)
            p.setPen(QPen(QColor(255, 200, 80), 1.4))
            p.drawLine(QPointF(x, 0), QPointF(x, y0 + self.RULER_H))
            p.drawText(QRectF(x - 14, y0 + 3, 12, 14), Qt.AlignmentFlag.AlignCenter, "⟲")

    def _cycle(self) -> float:
        from .transport import cycle_length
        return cycle_length(self.doc)

    def block_rect(self, key) -> QRectF | None:
        return next((r for i, r in reversed(self._geom) if i.key == key), None)

    def hit(self, pos) -> tuple:
        if pos.y() >= self.lanes_h():
            return None, "ruler"
        for item, r in reversed(self._geom):
            if r.contains(pos):
                if item.timeless:
                    return item, "body"
                if r.width() > 3 * self.EDGE_PX:
                    if pos.x() - r.left() <= self.EDGE_PX:
                        return item, "left"
                    if r.right() - pos.x() <= self.EDGE_PX:
                        return item, "right"
                return item, "body"
        return None, "empty"

    def _project_copy(self) -> AdProject:
        return AdProject.from_dict(json.loads(self.doc._snapshot()))

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        item, zone = self.hit(pos)
        if e.button() == Qt.MouseButton.RightButton:
            if item is not None:
                self.doc.select(item.layer_id, item.sel)
                self.menu_requested.emit(item.layer_id, item.sel, e.globalPosition().toPoint())
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        if item is None:
            if pos.x() >= self.HEADER_W - 2:
                self._drag = {"mode": "scrub"}
                self.player.scrub(max(0.0, self.t_of(pos.x())))
            return
        self.doc.select(item.layer_id, item.sel)
        if self.doc.view_kind == "preset":
            self.message.emit(tr("tl.readonly", "Aperçu d'un préréglage en cours : la timeline est en lecture "
                                                "seule (désélectionnez-le dans l'onglet Préréglages)."))
            return
        if item.timeless:
            return
        cyc = TL.fixed_cycle(self.doc.project, self.doc.current)
        mode, side = "move", zone
        if zone in ("left", "right"):
            mode = "stretch" if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else "trim"
            if mode == "trim" and TL.trim_bounds(item, zone, cyc) is None:
                mode = "stretch"
                self.message.emit(tr("tl.no_hold", "Pas de tenue entre l'arrivée et la sortie : le bord étire "
                                                   "tout l'élément."))
        base = self._project_copy()
        layer = base.layer(item.layer_id)
        orig = {a.id: (a.appear.start, a.appear.duration, a.disappear.start, a.disappear.duration)
                for a in layer.animations if a.id in item.anim_ids}
        if mode == "move":
            bounds = TL.move_bounds(item, cyc)
        elif mode == "trim":
            bounds = TL.trim_bounds(item, side, cyc)
        else:
            bounds = TL.stretch_bounds(base, item, side, cyc)
            if bounds is None:
                return
        self._drag = {"mode": mode, "side": side, "item": item, "press_t": self.t_of(pos.x()), "base": base,
                      "orig": orig, "bounds": bounds, "value": 1.0 if mode == "stretch" else 0.0,
                      "good": 1.0 if mode == "stretch" else 0.0,
                      "free": bool(e.modifiers() & Qt.KeyboardModifier.AltModifier),
                      "targets": TL.snap_targets(TL.items(self.doc.project, self.doc.current, statics=False),
                                                 item.key, self.doc.preview_time)}
        self.setCursor(Qt.CursorShape.ClosedHandCursor if mode == "move" else Qt.CursorShape.SizeHorCursor)

    def mouseMoveEvent(self, e) -> None:
        pos = e.position()
        d = self._drag
        if d is None:
            item, zone = self.hit(pos)
            self.setCursor(Qt.CursorShape.SizeHorCursor if zone in ("left", "right") else
                           Qt.CursorShape.OpenHandCursor if item is not None and not item.timeless else
                           Qt.CursorShape.ArrowCursor)
            return
        if d["mode"] == "scrub":
            self.player.scrub(max(0.0, self.t_of(pos.x())))
            return
        item, side = d["item"], d["side"]
        free = d["free"] or bool(e.modifiers() & Qt.KeyboardModifier.AltModifier) or not self.magnet
        delta = self.t_of(pos.x()) - d["press_t"]
        pxs = self.px_per_s()
        guide = None
        if d["mode"] == "move":
            value, guide = TL.snap_move(item, delta, d["targets"], pxs, free)
            value = TL.clamp(value, d["bounds"])
        else:
            edge0 = item.start if side == "left" else item.end
            edge, guide = TL.snap(edge0 + delta, d["targets"], pxs, free)
            if d["mode"] == "trim":
                value = TL.clamp(edge - edge0, d["bounds"])
            else:
                length = item.end - item.start
                k = (edge - item.start) / length if side == "right" else (item.end - edge) / length
                value = TL.clamp(k, d["bounds"])
        d["value"] = value
        self._guide = guide
        self._apply(d["base"], d)
        d["good"] = d["value"]
        self.doc.show_drag(d["base"])
        self.update()

    def _apply(self, project: AdProject, d: dict, restore: bool = True) -> None:
        item = d["item"]
        if restore:
            layer = project.layer(item.layer_id)
            for a in layer.animations:
                if a.id in d["orig"]:
                    a.appear.start, a.appear.duration, a.disappear.start, a.disappear.duration = d["orig"][a.id]
        if d["mode"] == "move":
            TL.apply_move(project, item, d["value"])
        elif d["mode"] == "trim":
            TL.apply_trim(project, item, d["side"], d["value"])
        else:
            TL.apply_stretch(project, item, d["side"], d["value"])

    def mouseReleaseEvent(self, e) -> None:
        d, self._drag, self._guide = self._drag, None, None
        self.unsetCursor()
        if d is None or d["mode"] == "scrub":
            return
        changed = abs(d["value"] - (1.0 if d["mode"] == "stretch" else 0.0)) > 1e-9
        if not changed:
            self.doc.end_preview()
            self.update()
            return
        name = self.name_of(d["item"])
        label = {"move": tr("undo.tl_move", "Déplacer « {n} »", n=name),
                 "trim": tr("undo.tl_trim", "Allonger ou raccourcir « {n} »", n=name),
                 "stretch": tr("undo.tl_stretch", "Étirer « {n} »", n=name)}[d["mode"]]
        self.doc.edit(label, lambda p: self._apply(p, d, restore=False))
        self._report_clash(d["item"])
        self.update()

    def _report_clash(self, item) -> None:
        clash, _jumps = self._marks(TL.items(self.doc.project, self.doc.current, statics=False))
        if item.key in clash:
            self.message.emit(tr("tl.clash", "« {n} » chevauche maintenant le même effet sur son calque : en jeu, "
                                             "l'issue n'est pas garantie.", n=self.name_of(item)))

    def cancel_drag(self) -> None:
        if self._drag is not None and self._drag["mode"] != "scrub":
            self.doc.end_preview()
        self._drag, self._guide = None, None
        self.unsetCursor()
        self.update()

    def mouseDoubleClickEvent(self, e) -> None:
        item, _zone = self.hit(e.position())
        if item is not None:
            self.cancel_drag()
            self.open_item.emit(item.layer_id, item.sel)

    def wheelEvent(self, e) -> None:
        extra = self.content_height() - self.lanes_h()
        if extra <= 0:
            e.ignore()
            return
        self._scroll = max(0.0, min(extra, self._scroll - e.angleDelta().y() / 4))
        self.update()

    def event(self, e) -> bool:
        if e.type() == QEvent.Type.ShortcutOverride and e.key() == Qt.Key.Key_Escape and self._drag is not None:
            e.accept()
            return True
        if e.type() == QEvent.Type.ToolTip:
            item, zone = self.hit(e.position() if hasattr(e, "position") else QPointF(e.pos()))
            if item is None:
                QToolTip.showText(e.globalPos(), tr("tl.tip_empty", "Cliquez ou glissez sur la règle pour placer le "
                                                                    "curseur de lecture.") if zone == "ruler" else "",
                                  self)
            else:
                QToolTip.showText(e.globalPos(), self.tooltip_of(item), self)
            return True
        return super().event(e)

    def tooltip_of(self, item) -> str:
        layer = self.doc.shown.layer(item.layer_id)
        head = f"{self.name_of(item)}  ·  {layer.widget_name}"
        if item.timeless:
            return head + "\n" + tr("tl.tip_static", "Sans temps : il dure tout le cycle.")
        when = (f"{seconds(item.start)} → {seconds(item.end)} s" +
                (" · " + tr("tl.tip_stays", "reste jusqu'au bouclage") if item.stays else ""))
        return "\n".join((head, when, tr("tl.tip_gestures", "Glisser : déplacer (arrivée et sortie ensemble). Un "
                                                            "bord : allonger ou raccourcir ; Maj + un bord : tout "
                                                            "étirer. Alt : sans aimant. Double-clic : régler. "
                                                            "Clic droit : plus d'options.")))

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape and self._drag is not None:
            self.cancel_drag()
            return
        if e.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self.doc.view_kind != "preset":
            key = self._selected_key()
            item = next((i for i in TL.items(self.doc.project, self.doc.current, statics=False) if i.key == key), None)
            if item is not None:
                step = 0.01 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else TL.GRID
                dt = TL.clamp(step if e.key() == Qt.Key.Key_Right else -step,
                              TL.move_bounds(item, TL.fixed_cycle(self.doc.project, self.doc.current)))
                if abs(dt) > 1e-9:
                    self.doc.edit(tr("undo.tl_move", "Déplacer « {n} »", n=self.name_of(item)),
                                  lambda p: TL.apply_move(p, item, dt), merge_key=f"tl-nudge:{item.key}")
                return
        super().keyPressEvent(e)

    def _on_doc(self, kind: str) -> None:
        if kind in ("project", "preview", "view") and self.expanded and self.doc.view is None:
            n = len(self._rows(self.items()))
            if n != self._n_rows:
                self._n_rows = n
                self.updateGeometry()
                self.height_wanted.emit()
        self.update()
