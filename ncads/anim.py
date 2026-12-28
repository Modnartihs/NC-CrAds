from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import formats as F
from .geometry import Pose, bounding_box, corners
from .model import Animation, AnimPhase, AnimSegment, Placement, Preset

BACK_S = 1.70158
ELASTIC_P = 0.3


def _in(kind: str, t: float) -> float:
    if kind == "Linear":
        return t
    if kind == "Quadratic":
        return t * t
    if kind == "Qubic":
        return t ** 3
    if kind == "Quartic":
        return t ** 4
    if kind == "Quintic":
        return t ** 5
    if kind == "Sinusoidal":
        return 1 - math.cos(t * math.pi / 2)
    if kind == "Exponential":
        return 0.0 if t <= 0 else 2 ** (10 * (t - 1))
    if kind == "Circular":
        return 1 - math.sqrt(max(0.0, 1 - t * t))
    if kind == "Back":
        return t * t * ((BACK_S + 1) * t - BACK_S)
    if kind == "Elastic":
        if t <= 0 or t >= 1:
            return float(t >= 1)
        return -(2 ** (10 * (t - 1))) * math.sin((t - 1 - ELASTIC_P / 4) * 2 * math.pi / ELASTIC_P)
    return t


def ease(kind: str, mode: str, t: float) -> float:
    t = min(1.0, max(0.0, t))
    if mode == "EasyIn":
        return _in(kind, t)
    if mode == "EasyOut":
        return 1 - _in(kind, 1 - t)
    if t < 0.5:
        return _in(kind, 2 * t) / 2
    return 1 - _in(kind, 2 * (1 - t)) / 2


def _lerp(a, b, k: float):
    if isinstance(a, (list, tuple)):
        return [x + (y - x) * k for x, y in zip(a, b)]
    return a + (b - a) * k


def value_at(segments: list[AnimSegment], t: float, base):
    if not segments:
        return base
    best_before = None
    for s in segments:
        if s.start <= t <= s.end:
            k = 1.0 if s.duration <= 0 else (t - s.start) / s.duration
            return _lerp(s.start_value, s.end_value, ease(s.interp_type, s.interp_mode, k))
        if s.end < t and (best_before is None or s.end >= best_before.end):
            best_before = s
    if best_before is not None:
        return best_before.end_value
    last = max(segments, key=lambda s: s.end)
    return last.end_value


def pose_at(pl: Placement, segments: list[AnimSegment], t: float) -> Pose:
    by = {}
    for s in segments:
        by.setdefault(s.prop, []).append(s)
    tr = value_at(by.get("translation", []), t, [0.0, 0.0])
    sc = value_at(by.get("scale", []), t, list(pl.scale))
    sh = value_at(by.get("shear", []), t, [0.0, 0.0])
    fx = tuple(sorted((prop, float(value_at(segs, t, FX_BASE.get(prop.rsplit(":", 1)[-1], 0.0))))
                      for prop, segs in by.items() if prop.startswith("fx:")))
    return Pose(x=pl.x, y=pl.y, scale=(sc[0], sc[1]),
                rotation=value_at(by.get("rotation", []), t, pl.rotation),
                opacity=value_at(by.get("opacity", []), t, pl.opacity),
                translation=(tr[0], tr[1]),
                tint=tuple(value_at(by.get("color", []), t, list(pl.tint))),
                shear=(sh[0], sh[1]), fx=fx)


EFFECTS = ("fade", "slide", "arc", "zoom", "rotate", "color", "shear", "wipe", "glitch", "sweep", "focus")
DIRECTIONS = ("left", "right", "top", "bottom")
OPPOSITE = {"left": "right", "right": "left", "top": "bottom", "bottom": "top"}
DEFAULT_AMOUNT = {"zoom": 1.5, "rotate": 90.0, "shear": 0.3, "glitch": 0.25, "sweep": 0.3, "focus": 20.0, "arc": 90.0}
SAME_DIRECTION_OUT = {"sweep", "wipe"}
DEFAULT_COLOR = (0.0, 0.0, 0.0, 1.0)
DEFAULT_CURVE = {("fade", "in"): ("Linear", "EasyIn"), ("fade", "out"): ("Linear", "EasyIn"),
                 ("slide", "in"): ("Quintic", "EasyOut"), ("slide", "out"): ("Back", "EasyIn"),
                 ("arc", "in"): ("Quintic", "EasyOut"), ("arc", "out"): ("Quintic", "EasyIn"),
                 ("zoom", "in"): ("Back", "EasyOut"), ("zoom", "out"): ("Quadratic", "EasyIn"),
                 ("rotate", "in"): ("Back", "EasyOut"), ("rotate", "out"): ("Back", "EasyIn"),
                 ("color", "in"): ("Quadratic", "EasyOut"), ("color", "out"): ("Quadratic", "EasyIn"),
                 ("shear", "in"): ("Qubic", "EasyOut"), ("shear", "out"): ("Qubic", "EasyIn"),
                 ("wipe", "in"): ("Exponential", "EasyOut"), ("wipe", "out"): ("Quadratic", "EasyIn"),
                 ("glitch", "in"): ("Linear", "EasyIn"), ("glitch", "out"): ("Quartic", "EasyOut"),
                 ("sweep", "in"): ("Linear", "EasyIn"), ("sweep", "out"): ("Linear", "EasyIn"),
                 ("focus", "in"): ("Quadratic", "EasyOut"), ("focus", "out"): ("Quadratic", "EasyIn")}


FX_EFFECTS = {"wipe": ("LinearWipe", "transition"), "glitch": ("Glitch", "intensity"),
              "sweep": ("LightSweep", "positionX"), "focus": ("BoxBlur", "intensity")}
FX_TYPES = tuple(sorted({t for t, _p in FX_EFFECTS.values()}, key=len, reverse=True))
SWEEP_FROM, SWEEP_REST = 0.0, 2.2
SWEEP_NODE = {"angle": -30.0, "positionY": 0.5, "width": 1.4}
FX_BASE = {"transition": 1.0, "intensity": 0.0, "positionX": SWEEP_REST}
FX_NO_HOLD = {"positionX"}
WIPE_ANGLE = {"left": 0.0, "top": 90.0, "right": 180.0, "bottom": -90.0}


def fx_scope(layer_id: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "", str(layer_id or "").lower())


def fx_node_name(kind: str, scope: str, suffix) -> str:
    return f"{kind}_{scope}_{suffix}" if scope else f"{kind}_{suffix}"


@dataclass
class EffectNode:
    type: str
    name: str
    params: dict
    direction: str = ""
    rest: dict = field(default_factory=dict)


def fx_prop(name: str, param: str) -> str:
    return f"fx:{name}:{param}"


def parse_fx_prop(prop: str) -> tuple[str, str, str] | None:
    if not prop.startswith("fx:"):
        return None
    _fx, name, param = prop.split(":", 2)
    for t in FX_TYPES:
        if name == t or name.startswith(t + "_"):
            return t, name, param
    return name.rsplit("_", 1)[0], name, param


def effect_plan(anims: list[Animation], key: str, size: tuple[float, float] = (0.0, 0.0), scope: str = ""
                ) -> tuple[list[EffectNode], dict[tuple[str, str], list[str]]]:
    nodes: list[EffectNode] = []
    names: dict[tuple[str, str], list[str]] = {}
    n_wipe = n_sweep = 0
    glitch: EffectNode | None = None
    blur: list[EffectNode] = []
    for a in anims:
        if a.effect not in FX_EFFECTS or not a.active_in(key):
            continue
        if a.effect == "wipe":
            phases = [ph for ph, use in (("in", not a.appear.skip), ("out", not a.disappear.never)) if use]
            if not phases:
                continue
            d = a.appear.direction if not a.appear.skip else a.disappear.direction
            node = EffectNode("LinearWipe", fx_node_name("LinearWipe", scope, n_wipe),
                              {"angle": WIPE_ANGLE.get(d, 0.0), "transition": FX_BASE["transition"]}, d,
                              rest={"transition": 0.0 if "in" in phases else 1.0})
            n_wipe += 1
            nodes.append(node)
            for phase in phases:
                names[(a.id, phase)] = [node.name]
        elif a.effect == "sweep":
            for phase, ph in (("in", a.appear), ("out", a.disappear)):
                if (phase == "out" and ph.never) or (phase == "in" and ph.skip):
                    continue
                amt = ph.amount if ph.amount is not None else DEFAULT_AMOUNT["sweep"]
                node = EffectNode("LightSweep", fx_node_name("LightSweep", scope, n_sweep),
                                  {"angle": SWEEP_NODE["angle"], "intensity": float(amt),
                                   "positionX": FX_BASE["positionX"], "positionY": SWEEP_NODE["positionY"],
                                   "width": SWEEP_NODE["width"]}, ph.direction)
                n_sweep += 1
                nodes.append(node)
                names[(a.id, phase)] = [node.name]
        elif a.effect == "glitch":
            if glitch is None:
                glitch = EffectNode("Glitch", fx_node_name("Glitch", scope, 0),
                                    {"intensity": FX_BASE["intensity"], "offsetX": 0.0,
                                     "offsetY": 0.0, "sizeX": float(size[0]), "sizeY": float(size[1])})
                nodes.append(glitch)
            names[(a.id, "in")] = names[(a.id, "out")] = [glitch.name]
        elif a.effect == "focus":
            if not blur:
                blur = [EffectNode("BoxBlur", fx_node_name("BoxBlur", scope, i),
                                   {"blurDimension": dim, "intensity": FX_BASE["intensity"], "samples": 12})
                        for i, dim in enumerate(("Horizontal", "Vertical"))]
                nodes += blur
            names[(a.id, "in")] = names[(a.id, "out")] = [n.name for n in blur]
    return nodes, names


def sweep_moving(segs: list[AnimSegment], t: float | None) -> set[str]:
    if t is None:
        return set()
    out = set()
    for s in segs:
        fx = parse_fx_prop(s.prop)
        if fx and fx[0] == "LightSweep" and fx[2] == "positionX" and s.start <= t <= s.end \
                and abs(s.start_value - s.end_value) > 1e-9:
            out.add(fx[1])
    return out


def _fx_segments(a: Animation, presets: list[Preset], names: dict) -> list[tuple[AnimSegment, str]]:
    _etype, param = FX_EFFECTS[a.effect]
    out = []
    for p in presets:
        if p.skip:
            continue
        for name in names.get((a.id, p.phase), []):
            if a.effect == "wipe":
                v0, v1 = (0.0, 1.0) if p.phase == "in" else (1.0, 0.0)
            elif a.effect == "sweep":
                v0, v1 = (SWEEP_REST, SWEEP_FROM) if p.direction == "right" else (SWEEP_FROM, SWEEP_REST)
            else:
                amp = float(p.amount if p.amount is not None else DEFAULT_AMOUNT[a.effect])
                v0, v1 = (amp, 0.0) if p.phase == "in" else (0.0, amp)
            out.append((AnimSegment(prop=fx_prop(name, param), start=p.start, duration=p.duration, start_value=v0,
                                    end_value=v1, interp_type=p.interp_type, interp_mode=p.interp_mode), p.phase))
    return out


def default_phases(effect: str, direction: str = "left", like: Animation | None = None,
                   cycle: float | None = None, after: Animation | None = None) -> tuple[AnimPhase, AnimPhase]:
    ki, mi = DEFAULT_CURVE.get((effect, "in"), ("Quintic", "EasyOut"))
    ko, mo = DEFAULT_CURVE.get((effect, "out"), ("Quintic", "EasyIn"))
    if after is not None:
        ap, dp = after.appear, after.disappear
        base = ap.end + 1.0 if dp.never else dp.end
        a_start = round(base + 0.3, 4)
        hold = 1.0 if dp.never else max(0.2, dp.start - ap.end)
        appear = AnimPhase(a_start, ap.duration, ap.interp_type, ap.interp_mode, direction, ap.amount,
                           color=ap.color)
        disappear = AnimPhase(round(a_start + ap.duration + hold, 4), dp.duration, dp.interp_type, dp.interp_mode,
                              _out_direction(effect, direction), dp.amount, color=dp.color)
        return appear, disappear
    if like is not None:
        a_start, a_dur = like.appear.start, like.appear.duration
        d_start, d_dur, never = like.disappear.start, like.disappear.duration, like.disappear.never
    else:
        a_start, a_dur, d_dur, never = 0.3, 0.5, 0.4, False
        d_start = (cycle - 1.0 - d_dur) if cycle else 3.3
        d_start = max(d_start, a_start + a_dur)
    appear = AnimPhase(a_start, a_dur, ki, mi, direction)
    disappear = AnimPhase(round(d_start, 4), d_dur, ko, mo, _out_direction(effect, direction), never=never)
    return appear, disappear


def _out_direction(effect: str, direction: str) -> str:
    return direction if effect in SAME_DIRECTION_OUT else OPPOSITE.get(direction, direction)


def preset_amount(p: Preset, fmt: F.AdFormat) -> float:
    if p.amount is not None:
        return p.amount * F.unit_scale(fmt) if p.effect == "slide" else p.amount
    if p.effect == "slide":
        return float(fmt.width if p.direction in ("left", "right") else fmt.height)
    return DEFAULT_AMOUNT.get(p.effect, 1.0)


ARC_MAX_STEP = 0.125
ARC_MIN_SEGMENTS = 8
ARC_MAX_SEGMENTS = 40


def arc_side(a, b) -> tuple[float, float]:
    cx, cy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(cx, cy) or 1.0
    nx, ny = cy / n, -cx / n
    if abs(cx) >= abs(cy):
        if ny > 0:
            nx, ny = -nx, -ny
    elif nx > 0:
        nx, ny = -nx, -ny
    return nx, ny


def arc_point(a, b, angle: float, s: float) -> tuple[float, float]:
    ax, ay = a
    bx, by = b
    L = math.hypot(bx - ax, by - ay)
    if abs(angle) < 1e-6 or L < 1e-9:
        return ax + (bx - ax) * s, ay + (by - ay) * s
    nx, ny = arc_side(a, b)
    if angle < 0:
        nx, ny = -nx, -ny
    phi = math.radians(min(abs(angle), 340.0))
    r = (L / 2) / math.sin(phi / 2)
    mx, my = (ax + bx) / 2, (ay + by) / 2
    dc = r * math.cos(phi / 2)
    ox, oy = mx - nx * dc, my - ny * dc
    th0 = math.atan2(ay - oy, ax - ox)
    sgn = 1.0
    for sgn in (1.0, -1.0):
        mid = th0 + sgn * phi / 2
        if (ox + r * math.cos(mid) - mx) * nx + (oy + r * math.sin(mid) - my) * ny > 0:
            break
    th = th0 + sgn * phi * s
    return ox + r * math.cos(th), oy + r * math.sin(th)


def arc_breaks(kind: str, mode: str) -> list[float]:
    br = [k / ARC_MIN_SEGMENTS for k in range(ARC_MIN_SEGMENTS + 1)]

    def step(i: int) -> float:
        return abs(ease(kind, mode, br[i + 1]) - ease(kind, mode, br[i]))
    while len(br) - 1 < ARC_MAX_SEGMENTS:
        worst = max(range(len(br) - 1), key=step)
        if step(worst) <= ARC_MAX_STEP:
            break
        br.insert(worst + 1, (br[worst] + br[worst + 1]) / 2)
    return br


def arc_ends(p: Preset, fmt: F.AdFormat) -> tuple[tuple[float, float], tuple[float, float], float]:
    w = float(fmt.width if p.direction in ("left", "right") else fmt.height)
    off = {"left": (-w, 0.0), "right": (w, 0.0), "top": (0.0, -w), "bottom": (0.0, w)}[p.direction]
    ang = p.amount if p.amount else DEFAULT_AMOUNT["arc"]
    return (off, (0.0, 0.0), ang) if p.phase == "in" else ((0.0, 0.0), off, ang)


def _arc_segments(p: Preset, fmt: F.AdFormat) -> list[AnimSegment]:
    if p.skip:
        return [AnimSegment(prop="translation", start=p.start, duration=p.duration, start_value=[0.0, 0.0],
                            end_value=[0.0, 0.0], interp_type=p.interp_type, interp_mode=p.interp_mode)]
    a, b, ang = arc_ends(p, fmt)
    br = arc_breaks(p.interp_type, p.interp_mode)
    times = [round(p.start + p.duration * f, 6) for f in br]
    out = []
    for k, (f0, f1) in enumerate(zip(br, br[1:])):
        s0 = 0.0 if k == 0 else ease(p.interp_type, p.interp_mode, f0)
        s1 = 1.0 if k == len(br) - 2 else ease(p.interp_type, p.interp_mode, f1)
        p0, p1 = arc_point(a, b, ang, s0), arc_point(a, b, ang, s1)
        out.append(AnimSegment(prop="translation", start=times[k], duration=times[k + 1] - times[k],
                               start_value=[round(p0[0], 4), round(p0[1], 4)],
                               end_value=[round(p1[0], 4), round(p1[1], 4)],
                               interp_type="Linear", interp_mode="EasyIn"))
    return out


def expand_presets(presets: list[Preset], pl: Placement, fmt: F.AdFormat) -> list[AnimSegment]:
    return [s for s, _ph in _expand_tagged(presets, pl, fmt)]


def _expand_tagged(presets: list[Preset], pl: Placement, fmt: F.AdFormat) -> list[tuple[AnimSegment, str]]:
    out: list[tuple[AnimSegment, str]] = []
    for p in presets:
        if p.effect == "arc":
            out += [(s, p.phase) for s in _arc_segments(p, fmt)]
            continue
        a = preset_amount(p, fmt)
        if p.effect == "fade":
            v0, v1, prop = 0.0, float(pl.opacity), "opacity"
        elif p.effect == "slide":
            d = {"left": (-a, 0.0), "right": (a, 0.0), "top": (0.0, -a), "bottom": (0.0, a)}[p.direction]
            v0, v1, prop = list(d), [0.0, 0.0], "translation"
        elif p.effect == "zoom":
            v0, v1, prop = [pl.scale[0] * a, pl.scale[1] * a], list(pl.scale), "scale"
        elif p.effect == "rotate":
            v0, v1, prop = float(pl.rotation + a), float(pl.rotation), "rotation"
        elif p.effect == "color":
            v0, v1, prop = [float(c) for c in (p.color or DEFAULT_COLOR)], [float(c) for c in pl.tint], "color"
        elif p.effect == "shear":
            v0, v1, prop = [float(a), 0.0], [0.0, 0.0], "shear"
        else:
            continue
        if p.phase == "out":
            v0, v1 = v1, v0
        elif p.skip:
            v0 = _copy(v1)
        out.append((AnimSegment(prop=prop, start=p.start, duration=p.duration, start_value=v0, end_value=v1,
                                interp_type=p.interp_type, interp_mode=p.interp_mode), p.phase))
    return out


def _copy(v):
    return list(v) if isinstance(v, (list, tuple)) else v


def expand_animations(anims: list[Animation], pl: Placement, fmt: F.AdFormat,
                      scope: str = "") -> list[AnimSegment]:
    tagged: list[tuple[AnimSegment, str]] = []
    _nodes, fx_names = effect_plan(anims, fmt.key, scope=scope)
    for a in anims:
        presets = a.presets(fmt.key)
        if a.effect in FX_EFFECTS:
            tagged += _fx_segments(a, presets, fx_names)
            continue
        tagged += _expand_tagged(presets, pl, fmt)
    holds: dict[str, AnimSegment] = {}
    for prop in dict.fromkeys(s.prop for s, _ph in tagged):
        mine = [(s, ph) for s, ph in tagged if s.prop == prop]
        last, last_phase = max(mine, key=lambda x: (x[0].end, x[1] != "in"))
        first = min((s for s, _ph in mine), key=lambda s: s.start)
        if prop.startswith("fx:"):
            need = first.start_value != last.end_value and prop.rsplit(":", 1)[-1] not in FX_NO_HOLD
        else:
            need = last_phase == "in"
        if need and first.start > 1e-9:
            holds[prop] = AnimSegment(prop=prop, start=0.0, duration=first.start,
                                      start_value=_copy(first.start_value), end_value=_copy(first.start_value))
    out: list[AnimSegment] = []
    for s, _ph in tagged:
        h = holds.pop(s.prop, None)
        if h is not None:
            out.append(h)
        out.append(s)
    return out


def phase_spans(a: Animation) -> list[tuple[float, float]]:
    spans = [(a.appear.start, a.appear.end)]
    if not a.disappear.never:
        spans.append((a.disappear.start, a.disappear.end))
    return spans


def animations_overlap(a: Animation, b: Animation) -> bool:
    return any(s0 < e1 - 1e-9 and s1 < e0 - 1e-9 for s0, e0 in phase_spans(a) for s1, e1 in phase_spans(b))


def presets_end(presets: list[Preset]) -> float:
    return max((p.start + p.duration for p in presets), default=0.0)


def auto_pauses(presets: list[Preset], cycle: float) -> list[float]:
    ins = [p.start + p.duration for p in presets if p.phase == "in"]
    outs = [p for p in presets if p.phase == "out"]
    pauses = []
    if ins:
        end_in = max(ins)
        first_out = min((p.start for p in outs), default=cycle)
        pauses.append(round((end_in + first_out) / 2, 3))
    if outs:
        end_out = max(p.start + p.duration for p in outs)
        pauses.append(round((end_out + cycle) / 2, 3))
    return [t for t in pauses if 0 <= t <= cycle]


def poses_for_format(project, key: str, t: float) -> dict[str, Pose]:
    segs = project.segments(key)
    return {layer.id: pose_at(pl, segs.get(i, []), t) for i, (layer, pl) in enumerate(project.children(key))}


JUMP_PROPS = ("translation", "scale", "rotation", "shear", "color")
JUMP_TOL = {"translation": 0.5, "scale": 0.005, "rotation": 0.1, "shear": 0.005, "color": 0.01, "fx": 0.01}
VISIBLE_OPACITY = 0.05
VISIBLE_SCALE = 0.1
JUMP_FX = ("Glitch", "BoxBlur")


@dataclass(frozen=True)
class LoopJump:
    layer_id: str
    prop: str
    t: float
    before: object
    after: object


EFFECT_PROPERTY = {"fade": "opacity", "slide": "translation", "arc": "translation", "zoom": "scale",
                   "rotate": "rotation", "color": "color", "shear": "shear"}


def same_property(a: Animation, b: Animation) -> bool:
    return EFFECT_PROPERTY.get(a.effect, a.effect) == EFFECT_PROPERTY.get(b.effect, b.effect)


def jump_effects(prop: str) -> tuple[str, ...]:
    if prop == "translation":
        return ("slide", "arc")
    e = jump_effect(prop)
    return (e,) if e else ()


def jump_effect(prop: str) -> str:
    if prop.startswith("fx:"):
        etype = (parse_fx_prop(prop) or ("", "", ""))[0]
        return {"Glitch": "glitch", "BoxBlur": "focus"}.get(etype, "")
    return {"translation": "slide", "scale": "zoom", "rotation": "rotate", "shear": "shear", "color": "color"}[prop]


def _differs(a, b, tol: float, prop: str = "") -> bool:
    if isinstance(a, (list, tuple)):
        return any(abs(float(x) - float(y)) > tol for x, y in zip(a, b))
    if prop == "rotation":
        return abs((float(a) - float(b) + 180.0) % 360.0 - 180.0) > tol
    return abs(float(a) - float(b)) > tol


def _visible(pose: Pose, pl: Placement, w: float, h: float, fmt) -> bool:
    if pose.opacity <= VISIBLE_OPACITY or min(abs(pose.scale[0]), abs(pose.scale[1])) < VISIBLE_SCALE:
        return False
    if any(v <= VISIBLE_OPACITY for prop, v in pose.fx if prop.endswith(":transition")):
        return False
    x0, y0, x1, y1 = bounding_box(corners(pl, w, h, fmt.width, fmt.height, pose))
    return x1 > 1.0 and y1 > 1.0 and x0 < fmt.width - 1.0 and y0 < fmt.height - 1.0


def loop_jumps(project, key: str) -> list[LoopJump]:
    fmt = F.get(key)
    segs_by = project.segments(key)
    out: list[LoopJump] = []
    for i, (layer, pl) in enumerate(project.children(key)):
        segs = segs_by.get(i, [])
        if not segs or not pl.visible:
            continue
        try:
            a = project.asset(layer.asset)
            w, h = (float(a.width), float(a.height)) if a.width and a.height else (200.0, 200.0)
        except KeyError:
            w, h = 200.0, 200.0
        by: dict[str, list[AnimSegment]] = {}
        for s in segs:
            by.setdefault(s.prop, []).append(s)
        end_t = max(s.end for s in segs) + 1e-3
        for prop, ps in by.items():
            if prop in JUMP_PROPS:
                tol = JUMP_TOL[prop]
            elif prop.startswith("fx:") and prop.endswith(":intensity") and \
                    (parse_fx_prop(prop) or ("",))[0] in JUMP_FX:
                tol = JUMP_TOL["fx"]
            else:
                continue
            first = min(ps, key=lambda s: s.start)
            last = max(ps, key=lambda s: s.end)
            if not _differs(first.start_value, last.end_value, tol, prop):
                continue
            tj = first.start
            before = pose_at(pl, segs, end_t if tj <= 1e-9 else tj - 1e-4)
            after = pose_at(pl, segs, tj + 1e-4)
            if _visible(before, pl, w, h, fmt) and _visible(after, pl, w, h, fmt):
                out.append(LoopJump(layer.id, prop, round(tj, 4), _copy(last.end_value), _copy(first.start_value)))
    return out
