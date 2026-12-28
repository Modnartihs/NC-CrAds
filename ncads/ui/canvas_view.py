from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF,
                           QTransform)
from PySide6.QtWidgets import QGraphicsBlurEffect, QGraphicsItem, QGraphicsScene, QGraphicsView

from .. import geometry as Ge
from ..i18n import tr
from .document import IMAGE_SUFFIXES, Document
from . import theme

ASSET_MIME = "application/x-ncads-asset"
HANDLE_PX = 7
ROT_OFFSET_PX = 28
SNAP_PX = 8
BG = QColor(38, 38, 42)
SIDES = [(0.5, 0.0), (1.0, 0.5), (0.5, 1.0), (0.0, 0.5)]
CORNERS = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]


def tinted(img: QImage, tint) -> QImage:
    r, g, b = (min(1.0, max(0.0, c)) for c in tint[:3])
    out = img.copy()
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
    p.fillRect(out.rect(), QColor.fromRgbF(r, g, b))
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawImage(0, 0, img)
    p.end()
    return out


class LayerItem(QGraphicsItem):
    def __init__(self, doc: Document, layer_id: str):
        super().__init__()
        self.doc, self.layer_id = doc, layer_id
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._w, self._h = 1, 1
        self._img: QImage | None = None
        self._img_src = None
        self._tint = None
        self._wipes: list[tuple[str, float]] = []
        self._glitch = 0.0
        self._sweeps: list[tuple[str, float, float]] = []
        self._blur = 0.0
        self._time = 0.0
        self._fx_sig = None
        self._fx_base: QImage | None = None
        self._fx_src = None

    def _sync_effects(self, layer, pl, pose, size) -> None:
        from ..anim import FX_BASE, fx_prop
        from ..effects import layer_nodes
        nodes = layer_nodes(layer, pl, self.doc.current, size)
        fxv = dict(pose.fx) if pose is not None else {}

        def val(n, param):
            return fxv.get(fx_prop(n.name, param), n.params.get(param, FX_BASE.get(param, 0.0)))
        self._wipes = [(n.direction, val(n, "transition")) for n in nodes if n.type == "LinearWipe"]
        self._glitch = max((val(n, "intensity") for n in nodes if n.type == "Glitch"), default=0.0)
        sweeps = [n for n in nodes if n.type == "LightSweep"]
        moving: set[str] = set()
        if sweeps and self.doc.preview_time is not None:
            from ..anim import sweep_moving
            segs = pl.animation if pl.animation is not None else \
                self.doc.shown.preset_segments(layer, self.doc.current, pl)
            moving = sweep_moving(segs, self.doc.preview_time)
        self._sweeps = [(n.direction, val(n, "positionX"), float(val(n, "intensity")), n.name in moving)
                        for n in sweeps]
        self._blur = sum(float(val(n, "intensity")) for n in nodes
                         if n.type == "BoxBlur" and n.params.get("blurDimension") == "Horizontal")
        self._time = self.doc.preview_time or 0.0
        blur = self.graphicsEffect()
        if self._blur > 0.3:
            if blur is None:
                self.setGraphicsEffect(QGraphicsBlurEffect())
            self.graphicsEffect().setBlurRadius(self._blur * 0.4)
        elif blur is not None:
            self.setGraphicsEffect(None)

    def _processed(self, base: QImage, layer) -> QImage:
        from .fx_preview import apply_static
        key = self.doc.current
        statics = [(e.kind, dict(e.params)) for e in layer.effects
                   if e.kind in ("correct", "fill") and e.active_in(key)]
        sig = repr(statics)
        if sig != self._fx_sig or self._fx_src is not base or self._fx_base is None:
            self._fx_base = apply_static(base, statics)
            self._fx_sig, self._fx_src = sig, base
        return self._fx_base

    def sweep_centers(self) -> list[float]:
        from ..anim import SWEEP_REST
        return [pos / SWEEP_REST for _d, pos, _i, _m in self._sweeps]

    def _paint_sweeps(self, painter: QPainter) -> None:
        w, h = float(self._w), float(self._h)
        for (_d, _pos, inten, moving), c in zip(self._sweeps, self.sweep_centers()):
            if not moving or inten <= 1e-3 or not -0.3 < c < 1.3:
                continue
            band = 0.18 * w
            g = QLinearGradient(-band, 0, band, 0)
            a = int(max(0.0, min(1.0, inten)) * 255)
            g.setColorAt(0.0, QColor(255, 255, 255, 0))
            g.setColorAt(0.5, QColor(255, 255, 255, a))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.save()
            painter.setClipRect(self.visible_rect(), Qt.ClipOperation.IntersectClip)
            painter.translate(c * w, h / 2)
            painter.rotate(30.0)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
            painter.fillRect(QRectF(-band, -h * 1.5, 2 * band, h * 3), g)
            painter.restore()

    def visible_rect(self) -> QRectF:
        w, h = float(self._w), float(self._h)
        r = QRectF(0, 0, w, h)
        for d, v in self._wipes:
            v = max(0.0, min(1.0, v))
            part = {"left": QRectF(0, 0, w * v, h), "right": QRectF(w * (1 - v), 0, w * v, h),
                    "top": QRectF(0, 0, w, h * v), "bottom": QRectF(0, h * (1 - v), w, h * v)}.get(d, r)
            r = r.intersected(part)
        return r

    def sync(self, pose=None) -> None:
        p = self.doc.shown
        layer = p.layer(self.layer_id)
        pl = self.doc.placement(self.layer_id)
        if pl is None:
            self.setVisible(False)
            return
        w, h = self.doc.asset_size(layer.asset)
        if (w, h) != (self._w, self._h):
            self.prepareGeometryChange()
            self._w, self._h = w, h
        base = self.doc.qimage(layer.asset)
        tint = tuple(pose.tint) if pose is not None else tuple(pl.tint)
        if base is not None:
            src = self._processed(base, layer)
            if self._img is None or tint != self._tint or src is not self._img_src:
                self._img = src if tint[:3] == (1.0, 1.0, 1.0) else tinted(src, tint)
                self._tint, self._img_src = tint, src
        f = self.doc.fmt
        m = Ge.widget_affine(pl, w, h, f.width, f.height, pose)
        self.setTransform(QTransform(m.a, m.b, m.c, m.d, m.tx, m.ty))
        op = pose.opacity if pose is not None else pl.opacity
        self.setOpacity(max(0.0, min(1.0, op * tint[3])))
        self.setVisible(pl.visible)
        self._sync_effects(layer, pl, pose, (w, h))
        self.update()

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self._w, self._h)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        if self._img is not None:
            clip = self.visible_rect()
            if clip.isEmpty():
                return
            painter.setClipRect(clip, Qt.ClipOperation.IntersectClip)
            dst, src = QRectF(0, 0, self._w, self._h), QRectF(self._img.rect())
            if self._glitch > 1e-3:
                rnd = random.Random(int(self._time * 24))
                bands = 14
                sy = src.height() / bands
                for i in range(bands):
                    dx = (rnd.random() - 0.5) * 2 * self._glitch * self._w * 0.35
                    by = dst.height() * i / bands
                    painter.drawImage(QRectF(dx, by, dst.width(), dst.height() / bands), self._img,
                                      QRectF(0, sy * i, src.width(), sy))
            else:
                painter.drawImage(dst, self._img, src)
            self._paint_sweeps(painter)
        else:
            painter.fillRect(self.boundingRect(), QColor(90, 90, 110, 160))
            painter.setPen(QPen(QColor(220, 220, 230), 0))
            painter.drawRect(self.boundingRect())


@dataclass
class _Drag:
    kind: str
    layer: str
    pl0: object
    start: QPointF
    handle: tuple[float, float] = (0.0, 0.0)
    corner: bool = False


class CanvasView(QGraphicsView):
    zoom_changed = Signal(float)
    cursor_moved = Signal(float, float)

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setBackgroundBrush(theme.c("canvas"))
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clip_overflow = False
        self.indicators_on = True
        self.indicators_hidden: set[str] = set()
        self.last_indicators: list = []
        self.last_solid: list = []
        self._items: dict[str, LayerItem] = {}
        self._drag: _Drag | None = None
        self._serial = 0
        self._guides: list[tuple[float, float, float, float]] = []
        self._pan_from: QPointF | None = None
        self._space = False
        self._shown_format = None
        self.auto_fit = True
        self._fitting = False
        doc.changed.connect(self._on_changed)
        self.rebuild()

    def _on_changed(self, kind: str) -> None:
        if kind == "time":
            self._sync_poses()
            self.viewport().update()
            return
        if kind == "view" and self._shown_format == self.doc.current:
            self.viewport().update()
            return
        if self._drag is not None and kind == "project":
            for it in self._items.values():
                it.sync()
        else:
            refit = self._shown_format != self.doc.current
            self.rebuild()
            if refit:
                self.fit()
        self.viewport().update()

    def rebuild(self) -> None:
        scene = self.scene()
        scene.clear()
        self._items = {}
        f = self.doc.fmt
        W, H = f.width, f.height
        scene.setSceneRect(-W * 0.75, -H * 0.75, W * 2.5, H * 2.5)
        canvas = scene.addRect(QRectF(0, 0, W, H), QPen(Qt.PenStyle.NoPen), QBrush(Qt.GlobalColor.black))
        canvas.setZValue(-1e6)
        children = self.doc.shown.children(self.doc.current)
        n = len(children)
        for i, (layer, _pl) in enumerate(children):
            item = LayerItem(self.doc, layer.id)
            item.setZValue(n - i)
            scene.addItem(item)
            item.sync()
            self._items[layer.id] = item
        self._shown_format = self.doc.current
        if self.doc.preview_time is not None:
            self._sync_poses()

    def _sync_poses(self) -> None:
        poses = {}
        if self.doc.preview_time is not None:
            from ..anim import poses_for_format
            poses = poses_for_format(self.doc.shown, self.doc.current, self.doc.preview_time)
        for lid, it in self._items.items():
            it.sync(poses.get(lid))

    def fit(self) -> None:
        self.auto_fit = True
        self._apply_fit()

    def _apply_fit(self) -> None:
        vp = self.viewport().size()
        if self._fitting or vp.width() < 16 or vp.height() < 16:
            return
        self._fitting = True
        try:
            f = self.doc.fmt
            self.fitInView(QRectF(-f.width * 0.04, -f.height * 0.04, f.width * 1.08, f.height * 1.08),
                           Qt.AspectRatioMode.KeepAspectRatio)
        finally:
            self._fitting = False
        self.zoom_changed.emit(self.zoom())

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        if self.auto_fit:
            self._apply_fit()

    def zoom_100(self) -> None:
        self.auto_fit = False
        self.setTransform(QTransform())
        self.zoom_changed.emit(1.0)

    def zoom(self) -> float:
        return self.transform().m11()

    def set_clip(self, on: bool) -> None:
        self.clip_overflow = on
        self.viewport().update()

    def _geom(self, layer_id: str):
        layer = self.doc.project.layer(layer_id)
        pl = self.doc.placement(layer_id)
        w, h = self.doc.asset_size(layer.asset)
        return layer, pl, w, h

    def _hit_layer(self, sp: QPointF) -> str | None:
        f = self.doc.fmt
        for layer, pl in self.doc.project.children(self.doc.current):
            if not pl.visible or layer.locked:
                continue
            w, h = self.doc.asset_size(layer.asset)
            if Ge.contains(pl, w, h, f.width, f.height, sp.x(), sp.y()):
                return layer.id
        return None

    def _handles(self, layer_id: str):
        layer, pl, w, h = self._geom(layer_id)
        if pl is None:
            return []
        f = self.doc.fmt
        m = Ge.widget_affine(pl, w, h, f.width, f.height)
        out = [("corner", fr, m.map(fr[0] * w, fr[1] * h)) for fr in CORNERS]
        out += [("side", fr, m.map(fr[0] * w, fr[1] * h)) for fr in SIDES]
        top = m.map(0.5 * w, 0)
        cx, cy = Ge.pivot_point(pl, w, h, f.width, f.height)
        vx, vy = top[0] - cx, top[1] - cy
        n = math.hypot(vx, vy) or 1.0
        z = self.zoom() or 1.0
        out.append(("rotate", (0.5, 0.0), (top[0] + vx / n * ROT_OFFSET_PX / z, top[1] + vy / n * ROT_OFFSET_PX / z)))
        return out

    def _hit_handle(self, view_pos: QPointF):
        if not self.doc.selected or self.doc.placement(self.doc.selected) is None:
            return None
        if self.doc.project.layer(self.doc.selected).locked:
            return None
        for kind, fr, pt in self._handles(self.doc.selected):
            vp = self.mapFromScene(QPointF(*pt))
            if abs(vp.x() - view_pos.x()) <= HANDLE_PX + 2 and abs(vp.y() - view_pos.y()) <= HANDLE_PX + 2:
                return kind, fr
        return None

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        f = self.doc.fmt
        W, H = f.width, f.height
        outer = QPainterPath()
        outer.addRect(self.sceneRect().united(rect).adjusted(-10, -10, 10, 10))
        inner = QPainterPath()
        inner.addRect(QRectF(0, 0, W, H))
        c = theme.c("canvas")
        c.setAlpha(255 if self.clip_overflow else 175)
        painter.fillPath(outer.subtracted(inner), c)
        painter.setPen(QPen(QColor(110, 110, 125), 0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(QRectF(0, 0, W, H))
        for x1, y1, x2, y2 in self._guides:
            painter.setPen(QPen(QColor(255, 40, 180), 0, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        sel = self.doc.selected
        if self.doc.preview_time is not None:
            sel = None
        if sel and self.doc.placement(sel) is not None:
            layer, pl, w, h = self._geom(sel)
            m = Ge.widget_affine(pl, w, h, W, H)
            poly = QPolygonF([QPointF(*m.map(x * w, y * h)) for x, y in CORNERS])
            painter.setPen(QPen(QColor(0, 0, 0), 0))
            painter.drawPolygon(poly)
            painter.setPen(QPen(theme.c("frame"), 0, Qt.PenStyle.DashLine))
            painter.drawPolygon(poly)
            if not layer.locked:
                z = self.zoom() or 1.0
                r = HANDLE_PX / z
                hs = self._handles(sel)
                top = m.map(0.5 * w, 0)
                painter.setPen(QPen(theme.c("frame"), 0))
                painter.drawLine(QPointF(*top), QPointF(*hs[-1][2]))
                for kind, _fr, (x, y) in hs:
                    painter.setPen(QPen(QColor(0, 0, 0), 0))
                    painter.setBrush(QColor(255, 255, 255))
                    if kind == "rotate":
                        painter.drawEllipse(QPointF(x, y), r, r)
                    else:
                        painter.drawRect(QRectF(x - r * 0.8, y - r * 0.8, r * 1.6, r * 1.6))
        self._paint_indicators(painter)

    def set_indicators(self, on: bool | None = None, hidden=None) -> None:
        if on is not None:
            self.indicators_on = bool(on)
        if hidden is not None:
            self.indicators_hidden = set(hidden)
        self.viewport().update()

    def _paint_indicators(self, painter: QPainter) -> None:
        self.last_indicators = []
        self.last_solid = []
        sel = self.doc.selected
        layer = next((l for l in self.doc.shown.layers if l.id == sel), None) if sel else None
        if not self.indicators_on or layer is None:
            return
        from ..indicators import indicators
        shapes = indicators(self.doc.shown, self.doc.current, sel, self.doc.preview_time, self.indicators_hidden,
                            {layer.asset: self.doc.asset_size(layer.asset)})
        self.last_indicators = shapes
        px = 1.0 / (self.zoom() or 1.0)
        cols = {"in": QColor(61, 220, 132), "out": QColor(255, 159, 26), "fixed": QColor(170, 170, 185)}
        for s in shapes:
            col = cols.get(s.phase, cols["fixed"])
            guide = s.progress is None
            pen = QPen(col, 2.2 * px, Qt.PenStyle.DashLine if guide else Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            pts = [QPointF(*p) for p in s.points]
            if s.kind in ("arrow", "band"):
                a0, a1, tip = pts
                painter.drawLine(a0, a1)
                self._arrow_head(painter, a0, a1, col, px)
                painter.setBrush(col)
                painter.drawEllipse(tip, 5 * px, 5 * px)
            elif s.kind == "curve":
                path, tip = pts[:-1], pts[-1]
                painter.drawPolyline(QPolygonF(path))
                self._arrow_head(painter, path[-2], path[-1], col, px)
                painter.setBrush(col)
                painter.drawEllipse(tip, 5 * px, 5 * px)
            elif s.kind in ("frames", "poly"):
                ghost, solid = (pts[:4], pts[4:8]) if guide else (pts[4:8], pts[8:12])
                painter.setPen(QPen(col, 1.6 * px, Qt.PenStyle.DashLine))
                painter.drawPolygon(QPolygonF(ghost))
                painter.setPen(QPen(col, 2.2 * px))
                painter.drawPolygon(QPolygonF(solid))
                self.last_solid.append((s.family, tuple((q.x(), q.y()) for q in solid)))
            elif s.kind == "arc":
                d0, d1, r = s.values[:3]
                dc = d1 if guide else s.values[3]
                c = pts[0]
                rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
                if not guide:
                    painter.setPen(QPen(col, 1.6 * px, Qt.PenStyle.DashLine))
                    painter.drawArc(rect, int((90 - d0) * 16), int(-(d1 - d0) * 16))
                    painter.setPen(QPen(col, 2.2 * px))
                painter.drawArc(rect, int((90 - d0) * 16), int(-(dc - d0) * 16))
                end = math.radians(dc - 90)
                painter.setBrush(col)
                painter.drawEllipse(QPointF(c.x() + r * math.cos(end), c.y() + r * math.sin(end)), 5 * px, 5 * px)
            elif s.kind == "gauge":
                v0, v1 = s.values
                v = v1 if guide else v0 + (v1 - v0) * s.progress
                x, y = pts[0].x() - 16 * px, pts[0].y()
                painter.drawRect(QRectF(x, y, 8 * px, 60 * px))
                painter.fillRect(QRectF(x, y + 60 * px * (1 - max(0.0, min(1.0, v))), 8 * px,
                                        60 * px * max(0.0, min(1.0, v))), col)
            elif s.kind == "dots":
                p0 = pts[0]
                dots = [(s.values[0], 8), (s.values[1], 8)] if guide else \
                    [(s.values[0], 7), (s.values[2], 10), (s.values[1], 7)]
                for i, (cc, rad) in enumerate(dots):
                    painter.setPen(QPen(QColor(240, 240, 240) if rad > 8 else col, (1.6 if rad > 8 else 1.0) * px))
                    painter.setBrush(QColor.fromRgbF(*(max(0.0, min(1.0, v)) for v in cc[:3])))
                    painter.drawEllipse(QPointF(p0.x() + 12 * px + i * 22 * px, p0.y() - 14 * px), rad * px, rad * px)
            elif s.kind == "edge":
                painter.setPen(QPen(col, 3.5 * px))
                painter.drawLine(pts[0], pts[1])
            elif s.kind == "badge":
                txt = s.label if not s.values or isinstance(s.values[0], str) else (
                    f"{s.label} {(s.values[1] if guide else s.values[0] + (s.values[1] - s.values[0]) * s.progress):.2g}")
                f = painter.font()
                f.setPointSizeF(9 * px)
                painter.setFont(f)
                painter.setBrush(QColor(20, 20, 26, 200))
                rect = QRectF(pts[0].x() + 6 * px, pts[0].y() + 6 * px, (10 + 7 * len(txt)) * px, 18 * px)
                painter.drawRoundedRect(rect, 4 * px, 4 * px)
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, txt)

    @staticmethod
    def _arrow_head(painter: QPainter, a0: QPointF, a1: QPointF, col: QColor, px: float) -> None:
        dx, dy = a1.x() - a0.x(), a1.y() - a0.y()
        n = math.hypot(dx, dy)
        if n < 1e-6:
            return
        ux, uy = dx / n, dy / n
        s = 12 * px
        head = QPolygonF([a1, QPointF(a1.x() - ux * s - uy * s * 0.5, a1.y() - uy * s + ux * s * 0.5),
                          QPointF(a1.x() - ux * s + uy * s * 0.5, a1.y() - uy * s - ux * s * 0.5)])
        painter.setBrush(col)
        painter.drawPolygon(head)

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        if e.button() == Qt.MouseButton.MiddleButton or (e.button() == Qt.MouseButton.LeftButton and self._space):
            self._pan_from = pos
            self.auto_fit = False
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        if self.doc.preview_time is not None:
            return
        self.setFocus()
        sp = self.mapToScene(pos.toPoint())
        self._serial += 1
        hit = self._hit_handle(pos)
        if hit:
            kind, fr = hit
            pl = self.doc.placement(self.doc.selected)
            self._drag = _Drag("rotate" if kind == "rotate" else "scale", self.doc.selected, replace(pl), sp,
                               fr, kind == "corner")
            return
        lid = self._hit_layer(sp)
        self.doc.select(lid, self.doc.selected_anim if lid == self.doc.selected else None)
        if lid:
            self._drag = _Drag("move", lid, replace(self.doc.placement(lid)), sp)

    def mouseMoveEvent(self, e) -> None:
        pos = e.position()
        sp = self.mapToScene(pos.toPoint())
        self.cursor_moved.emit(sp.x(), sp.y())
        if self._pan_from is not None:
            d = pos - self._pan_from
            self._pan_from = pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y()))
            return
        if self._drag is None:
            hit = self._hit_handle(pos)
            if hit:
                self.setCursor(Qt.CursorShape.CrossCursor if hit[0] == "rotate" else Qt.CursorShape.SizeAllCursor)
            else:
                self.setCursor(Qt.CursorShape.OpenHandCursor if self._space else Qt.CursorShape.ArrowCursor)
            return
        self._apply_drag(sp, e.modifiers())

    def mouseReleaseEvent(self, e) -> None:
        if self._pan_from is not None:
            self._pan_from = None
            self.setCursor(Qt.CursorShape.OpenHandCursor if self._space else Qt.CursorShape.ArrowCursor)
            return
        if self._drag is not None:
            self._drag = None
            self._guides = []
            self.doc.changed.emit("view")
        super().mouseReleaseEvent(e)

    def _apply_drag(self, sp: QPointF, mods) -> None:
        d = self._drag
        f = self.doc.fmt
        layer = self.doc.project.layer(d.layer)
        w, h = self.doc.asset_size(layer.asset)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        key = self.doc.current
        if d.kind == "move":
            nx, ny = d.pl0.x + (sp.x() - d.start.x()), d.pl0.y + (sp.y() - d.start.y())
            self._guides = []
            if not mods & Qt.KeyboardModifier.AltModifier:
                nx, ny = self._snap(d.pl0, w, h, nx, ny)

            def fn(p, nx=nx, ny=ny):
                pl = p.formats[key].placements[d.layer]
                pl.x, pl.y = nx, ny
            label = tr("undo.move", "Déplacer")
        elif d.kind == "scale":
            keep = d.corner != shift
            s = Ge.scale_from_handle(d.pl0, w, h, f.width, f.height, d.handle, (sp.x(), sp.y()), keep)

            def fn(p, s=s):
                p.formats[key].placements[d.layer].scale = s
            label = tr("undo.scale", "Redimensionner")
        else:
            r = Ge.rotation_from_handle(d.pl0, w, h, f.width, f.height, (d.start.x(), d.start.y()),
                                        d.pl0.rotation, (sp.x(), sp.y()), snap=15.0 if shift else 0.0)

            def fn(p, r=r):
                p.formats[key].placements[d.layer].rotation = r
            label = tr("undo.rotate", "Tourner")
        self.doc.edit(label, fn, merge_key=f"drag{self._serial}")
        self.viewport().update()

    def _snap(self, pl0, w: float, h: float, nx: float, ny: float) -> tuple[float, float]:
        f = self.doc.fmt
        W, H = f.width, f.height
        tol = SNAP_PX / (self.zoom() or 1.0)
        trial = replace(pl0, x=nx, y=ny)
        x0, y0, x1, y1 = Ge.bounding_box(Ge.corners(trial, w, h, W, H))
        best_x = min(((t - v, t) for v in (x0, (x0 + x1) / 2, x1) for t in (0.0, W / 2, W)),
                     key=lambda c: abs(c[0]))
        best_y = min(((t - v, t) for v in (y0, (y0 + y1) / 2, y1) for t in (0.0, H / 2, H)),
                     key=lambda c: abs(c[0]))
        if abs(best_x[0]) <= tol:
            nx += best_x[0]
            self._guides.append((best_x[1], -H * 0.5, best_x[1], H * 1.5))
        if abs(best_y[0]) <= tol:
            ny += best_y[0]
            self._guides.append((-W * 0.5, best_y[1], W * 1.5, best_y[1]))
        return nx, ny

    def wheelEvent(self, e) -> None:
        steps = e.angleDelta().y() / 120.0
        if not steps:
            return
        factor = 1.15 ** steps
        z = self.zoom()
        new = min(z * factor, 32.0) if factor > 1 else max(z * factor, 0.03)
        if (factor > 1 and new > z) or (factor < 1 and new < z):
            self.auto_fit = False
            self.scale(new / z, new / z)
            self.zoom_changed.emit(self.zoom())

    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            return
        sel = self.doc.selected
        if sel and self.doc.placement(sel) is not None:
            step = 10.0 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
            moves = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0),
                     Qt.Key.Key_Up: (0, -step), Qt.Key.Key_Down: (0, step)}
            if k in moves:
                dx, dy = moves[k]
                key = self.doc.current

                def fn(p, dx=dx, dy=dy):
                    pl = p.formats[key].placements[sel]
                    pl.x, pl.y = pl.x + dx, pl.y + dy
                self.doc.edit(tr("undo.nudge", "Décaler"), fn, merge_key=f"nudge:{sel}:{key}")
                return
            if k in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.doc.remove_layer(sel)
                return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Space and not e.isAutoRepeat():
            self._space = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        super().keyReleaseEvent(e)

    def _accepts(self, md) -> bool:
        if md.hasFormat(ASSET_MIME):
            return True
        return md.hasUrls() and any(Path(u.toLocalFile()).suffix.lower() in IMAGE_SUFFIXES for u in md.urls())

    def dragEnterEvent(self, e) -> None:
        if self._accepts(e.mimeData()):
            e.acceptProposedAction()

    def dragMoveEvent(self, e) -> None:
        if self._accepts(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:
        md = e.mimeData()
        sp = self.mapToScene(e.position().toPoint())
        at = (sp.x(), sp.y())
        if md.hasFormat(ASSET_MIME):
            self.doc.add_layer_from_asset(bytes(md.data(ASSET_MIME)).decode("utf-8"), at=at)
        else:
            files = [u.toLocalFile() for u in md.urls()]
            self.doc.import_images(files, at=at)
        e.acceptProposedAction()
