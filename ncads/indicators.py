from __future__ import annotations

from dataclasses import dataclass

from . import formats as F
from .anim import DEFAULT_AMOUNT, DEFAULT_COLOR, arc_ends, arc_point, ease, preset_amount
from .geometry import corners, pivot_point, pose_of

FAMILIES = ("slide", "arc", "zoom", "rotate", "shear", "fade", "color", "wipe", "sweep", "glitch", "focus", "static")
ARC_PATH = 24


@dataclass(frozen=True)
class Shape:
    family: str
    kind: str
    phase: str
    points: tuple = ()
    progress: float | None = None
    values: tuple = ()
    label: str = ""


def _lerp(a, b, k):
    return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)


def _mix(a, b, k: float):
    if isinstance(a, (tuple, list)):
        return tuple(x + (y - x) * k for x, y in zip(a, b))
    return a + (b - a) * k


def _size(project, layer, sizes) -> tuple[float, float]:
    if sizes and layer.asset in sizes:
        return sizes[layer.asset]
    try:
        a = project.asset(layer.asset)
        if a.width and a.height:
            return float(a.width), float(a.height)
    except KeyError:
        pass
    return 200.0, 200.0


def indicators(project, key: str, layer_id: str, t: float | None = None, hidden=frozenset(),
               sizes: dict | None = None) -> list[Shape]:
    found = next(((l, pl) for l, pl in project.children(key) if l.id == layer_id), None)
    if found is None:
        return []
    layer, pl = found
    fmt = F.get(key)
    w, h = _size(project, layer, sizes)
    cs = corners(pl, w, h, fmt.width, fmt.height)
    center = pivot_point(pl, w, h, fmt.width, fmt.height, pose_of(pl))
    out: list[Shape] = []
    for a in layer.animations:
        if not a.active_in(key):
            continue
        for p in a.presets(key):
            if p.skip:
                continue
            if t is not None and not (p.start - 1e-9 <= t <= p.start + p.duration + 1e-9):
                continue
            k = None if t is None else (1.0 if p.duration <= 0 else
                                        ease(p.interp_type, p.interp_mode, (t - p.start) / p.duration))
            out += _shapes(a.effect, p, k, pl, fmt, cs, center)
    for e in layer.effects:
        if e.active_in(key):
            out.append(Shape("static", "badge", "fixed", (cs[0],), None, (e.kind,), e.kind))
    return [s for s in out if s.family not in hidden]


def _shapes(effect, p, k, pl, fmt, cs, center) -> list[Shape]:
    ph = p.phase
    amp = preset_amount(p, fmt)
    if effect == "arc":
        a0, a1, ang = arc_ends(p, fmt)

        def at(s):
            x, y = arc_point(a0, a1, ang, s)
            return center[0] + x, center[1] + y
        path = tuple(at(i / ARC_PATH) for i in range(ARC_PATH + 1))
        tip = path[-1] if k is None else at(k)
        return [Shape("arc", "curve", ph, path + (tip,), k, (ang,))]
    if effect == "slide":
        off = {"left": (-amp, 0.0), "right": (amp, 0.0), "top": (0.0, -amp), "bottom": (0.0, amp)}[p.direction]
        far = (center[0] + off[0], center[1] + off[1])
        a0, a1 = (far, center) if ph == "in" else (center, far)
        tip = a1 if k is None else _lerp(a0, a1, k)
        return [Shape("slide", "arrow", ph, (a0, a1, tip), k)]
    if effect == "zoom":
        def scaled(f):
            return tuple((center[0] + (x - center[0]) * f, center[1] + (y - center[1]) * f) for x, y in cs)
        f0, f1 = (amp, 1.0) if ph == "in" else (1.0, amp)
        if k is None:
            return [Shape("zoom", "frames", ph, scaled(f0) + scaled(f1), k, (f0, f1))]
        fc = _mix(f0, f1, k)
        return [Shape("zoom", "frames", ph, scaled(f0) + scaled(f1) + scaled(fc), k, (f0, f1, fc))]
    if effect == "rotate":
        d0, d1 = (pl.rotation + amp, pl.rotation) if ph == "in" else (pl.rotation, pl.rotation + amp)
        r = max(abs(cs[0][0] - cs[2][0]), abs(cs[0][1] - cs[2][1])) * 0.6
        values = (d0, d1, r) if k is None else (d0, d1, r, _mix(d0, d1, k))
        return [Shape("rotate", "arc", ph, (center,), k, values)]
    if effect == "shear":
        s0, s1 = (amp, 0.0) if ph == "in" else (0.0, amp)
        top = min(y for _x, y in cs)
        bottom = max(y for _x, y in cs)
        mid = (top + bottom) / 2

        def lean(s):
            return tuple((x + s * (y - mid), y) for x, y in cs)
        if k is None:
            return [Shape("shear", "poly", ph, lean(s0) + lean(s1), k, (s0, s1))]
        sc = _mix(s0, s1, k)
        return [Shape("shear", "poly", ph, lean(s0) + lean(s1) + lean(sc), k, (s0, s1, sc))]
    if effect == "fade":
        o0, o1 = (0.0, float(pl.opacity)) if ph == "in" else (float(pl.opacity), 0.0)
        return [Shape("fade", "gauge", ph, (cs[0],), k, (o0, o1))]
    if effect == "color":
        c = tuple(p.color or DEFAULT_COLOR)
        c0, c1 = (c, tuple(pl.tint)) if ph == "in" else (tuple(pl.tint), c)
        values = (c0, c1) if k is None else (c0, c1, _mix(c0, c1, k))
        return [Shape("color", "dots", ph, (cs[1],), k, values)]
    if effect == "wipe":
        d = p.direction
        x0, y0 = min(x for x, _ in cs), min(y for _, y in cs)
        x1, y1 = max(x for x, _ in cs), max(y for _, y in cs)
        v = 1.0 if k is None else (k if ph == "in" else 1.0 - k)
        if d in ("left", "right"):
            x = x0 + (x1 - x0) * v if d == "left" else x1 - (x1 - x0) * v
            edge = ((x, y0), (x, y1))
        else:
            y = y0 + (y1 - y0) * v if d == "top" else y1 - (y1 - y0) * v
            edge = ((x0, y), (x1, y))
        return [Shape("wipe", "edge", ph, edge, k, (d,))]
    if effect == "sweep":
        x0, x1 = min(x for x, _ in cs), max(x for x, _ in cs)
        yc = (min(y for _, y in cs) + max(y for _, y in cs)) / 2
        a0, a1 = ((x0, yc), (x1, yc)) if p.direction != "right" else ((x1, yc), (x0, yc))
        tip = a1 if k is None else _lerp(a0, a1, k)
        return [Shape("sweep", "band", ph, (a0, a1, tip), k)]
    if effect in ("glitch", "focus"):
        amt = float(p.amount if p.amount is not None else DEFAULT_AMOUNT[effect])
        v0, v1 = (amt, 0.0) if ph == "in" else (0.0, amt)
        return [Shape(effect, "badge", ph, (cs[2],), k, (v0, v1), effect)]
    return []
