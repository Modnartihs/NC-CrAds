from __future__ import annotations

import math
from dataclasses import dataclass

ANCHORS: dict[str, tuple[float, float]] = {
    "TopLeft": (0.0, 0.0), "TopCenter": (0.5, 0.0), "TopRight": (1.0, 0.0),
    "CenterLeft": (0.0, 0.5), "Centered": (0.5, 0.5), "CenterRight": (1.0, 0.5),
    "BottomLeft": (0.0, 1.0), "BottomCenter": (0.5, 1.0), "BottomRight": (1.0, 1.0),
}


@dataclass(frozen=True)
class Affine:
    a: float
    b: float
    c: float
    d: float
    tx: float
    ty: float

    def map(self, x: float, y: float) -> tuple[float, float]:
        return (self.a * x + self.c * y + self.tx, self.b * x + self.d * y + self.ty)

    def inverse(self) -> "Affine":
        det = self.a * self.d - self.b * self.c
        if abs(det) < 1e-12:
            raise ZeroDivisionError("transformation non inversible (echelle nulle)")
        a, b, c, d = self.d / det, -self.b / det, -self.c / det, self.a / det
        return Affine(a, b, c, d, -(a * self.tx + c * self.ty), -(b * self.tx + d * self.ty))


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    scale: tuple[float, float]
    rotation: float
    opacity: float
    translation: tuple[float, float] = (0.0, 0.0)
    tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    shear: tuple[float, float] = (0.0, 0.0)
    fx: tuple[tuple[str, float], ...] = ()


def pose_of(pl) -> Pose:
    return Pose(pl.x, pl.y, tuple(pl.scale), pl.rotation, pl.opacity, (0.0, 0.0), tuple(pl.tint))


def pivot_point(pl, w: float, h: float, canvas_w: float, canvas_h: float,
                pose: Pose | None = None) -> tuple[float, float]:
    p = pose or pose_of(pl)
    fx, fy = ANCHORS.get(pl.anchor, (0.0, 0.0))
    ax, ay = pl.anchor_point
    px, py = pl.pivot
    left = fx * canvas_w + p.x - ax * w
    top = fy * canvas_h + p.y - ay * h
    return (left + px * w + p.translation[0], top + py * h + p.translation[1])


def widget_affine(pl, w: float, h: float, canvas_w: float, canvas_h: float,
                  pose: Pose | None = None) -> Affine:
    p = pose or pose_of(pl)
    cx, cy = pivot_point(pl, w, h, canvas_w, canvas_h, p)
    px, py = pl.pivot[0] * w, pl.pivot[1] * h
    r = math.radians(p.rotation)
    cos, sin = math.cos(r), math.sin(r)
    sx, sy = p.scale
    hx, hy = p.shear
    a, b = sx * (cos - sin * hy), sx * (sin + cos * hy)
    c, d = sy * (cos * hx - sin), sy * (sin * hx + cos)
    return Affine(a, b, c, d, cx - (a * px + c * py), cy - (b * px + d * py))


def corners(pl, w: float, h: float, canvas_w: float, canvas_h: float,
            pose: Pose | None = None) -> list[tuple[float, float]]:
    m = widget_affine(pl, w, h, canvas_w, canvas_h, pose)
    return [m.map(0, 0), m.map(w, 0), m.map(w, h), m.map(0, h)]


def bounding_box(pts) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def contains(pl, w: float, h: float, canvas_w: float, canvas_h: float, x: float, y: float,
             pose: Pose | None = None) -> bool:
    try:
        u, v = widget_affine(pl, w, h, canvas_w, canvas_h, pose).inverse().map(x, y)
    except ZeroDivisionError:
        return False
    return 0 <= u <= w and 0 <= v <= h


def scale_from_handle(pl, w: float, h: float, canvas_w: float, canvas_h: float,
                      handle: tuple[float, float], mouse: tuple[float, float],
                      keep_ratio: bool) -> tuple[float, float]:
    cx, cy = pivot_point(pl, w, h, canvas_w, canvas_h)
    r = math.radians(pl.rotation)
    dx, dy = mouse[0] - cx, mouse[1] - cy
    lx = dx * math.cos(r) + dy * math.sin(r)
    ly = -dx * math.sin(r) + dy * math.cos(r)
    hx = (handle[0] - pl.pivot[0]) * w
    hy = (handle[1] - pl.pivot[1]) * h
    sx, sy = pl.scale
    nsx = lx / hx if abs(hx) > 1e-9 else sx
    nsy = ly / hy if abs(hy) > 1e-9 else sy
    if keep_ratio:
        if abs(hx) > 1e-9 and abs(hy) > 1e-9:
            k = max(nsx / sx if sx else 0, nsy / sy if sy else 0)
        elif abs(hx) > 1e-9:
            k = nsx / sx if sx else 1
        else:
            k = nsy / sy if sy else 1
        nsx, nsy = sx * k, sy * k
    eps = 1e-3
    return (nsx if abs(nsx) > eps else math.copysign(eps, nsx or 1),
            nsy if abs(nsy) > eps else math.copysign(eps, nsy or 1))


def rotation_from_handle(pl, w: float, h: float, canvas_w: float, canvas_h: float,
                         start_mouse: tuple[float, float], start_rotation: float,
                         mouse: tuple[float, float], snap: float = 0.0) -> float:
    cx, cy = pivot_point(pl, w, h, canvas_w, canvas_h)
    a0 = math.degrees(math.atan2(start_mouse[1] - cy, start_mouse[0] - cx))
    a1 = math.degrees(math.atan2(mouse[1] - cy, mouse[0] - cx))
    rot = start_rotation + (a1 - a0)
    rot = (rot + 180.0) % 360.0 - 180.0
    if snap:
        rot = round(rot / snap) * snap
    return rot
