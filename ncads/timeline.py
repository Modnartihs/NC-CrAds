from __future__ import annotations

import math
import zlib
from dataclasses import dataclass

from .model import AdProject, Animation, AnimPhase

EPS = 1e-6
GRID = 0.05
SNAP_PX = 6.0
MIN_PHASE = 0.02
MIN_STRETCH = 0.1

CATEGORY_COLORS = {"entries": "#3ddc84", "exits": "#ff9f1a", "loops": "#4c8dff", "lights": "#ff4fa3",
                   "cyber": "#22d3ee", "reveals": "#a87bff", "colors": "#ffd23f", "styles": "#9aa0aa",
                   "signatures": "#ff5a5a", "scenes": "#c3f53c", "custom": "#e6e6ee",
                   "anims": "#7fb3a6", "fixed": "#6b7280"}
COLOR_KEYS = tuple(CATEGORY_COLORS)
LAYER_PALETTE = ("#ff6b6b", "#ffb84d", "#ffe066", "#8ce99a", "#3bc9db", "#4dabf7", "#9775fa", "#f783ac",
                 "#63e6be", "#ffa94d", "#a9e34b", "#e599f7")


@dataclass(frozen=True)
class Item:
    layer_id: str
    kind: str
    ref: str
    category: str
    start: float = 0.0
    end: float = 0.0
    stays: bool = False
    busy: tuple = ()
    active: bool = True
    anim_ids: tuple = ()
    loop: bool = False
    timeless: bool = False
    hold: tuple | None = None

    @property
    def sel(self) -> str:
        return {"group": "grp:", "static": "fx:"}.get(self.kind, "") + self.ref

    @property
    def key(self) -> tuple:
        return (self.layer_id, self.kind, self.ref)


@dataclass(frozen=True)
class Row:
    kind: str
    layer_id: str = ""
    item: Item | None = None


def _phases(a: Animation) -> list[tuple[str, AnimPhase]]:
    out = [("in", a.appear)]
    if not a.disappear.never:
        out.append(("out", a.disappear))
    return out


def _merge(spans) -> tuple:
    out: list[tuple[float, float]] = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1] + EPS:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return tuple((round(s, 4), round(e, 4)) for s, e in out)


def hold_of(anims) -> tuple[float, float] | None:
    phases = [(p, ph) for a in anims for p, ph in _phases(a)]
    ins = [ph.end for p, ph in phases if p == "in"]
    if not ins:
        return None
    h0 = max(ins)
    later = [ph.start for p, ph in phases if p == "out" and ph.start >= h0 - EPS]
    if not later:
        return None
    h1 = min(later)
    if h1 - h0 <= EPS:
        return None
    if any(ph.start < h0 - EPS and ph.end > h0 + EPS for _p, ph in phases):
        return None
    return (round(h0, 4), round(h1, 4))


def category_of(recipe_id: str) -> str:
    from . import presets as PR
    if PR.is_custom(recipe_id):
        return "custom"
    r = PR.get(recipe_id)
    return r.category if r is not None else "anims"


def stays_of(anims) -> bool:
    if not any(a.disappear.never for a in anims):
        return False
    last_in = max(a.appear.end for a in anims)
    return not any(not a.disappear.never and a.disappear.end > last_in + EPS for a in anims)


def _anim_item(layer, key, kind, ref, anims, category, present, loop=False) -> Item:
    spans = [(ph.start, ph.end) for a in anims for _p, ph in _phases(a)]
    start = min(a.appear.start for a in anims)
    end = max(ph.end for a in anims for _p, ph in _phases(a))
    return Item(layer.id, kind, ref, category, round(start, 4), round(end, 4), stays_of(anims), _merge(spans),
                present and any(a.active_in(key) for a in anims), tuple(a.id for a in anims), loop,
                hold=None if loop else hold_of(anims))


def items(project: AdProject, key: str, statics: bool = True, everywhere: bool = False) -> list[Item]:
    from . import presets as PR
    present = set(project.formats[key].placements)
    out: list[Item] = []
    for layer in project.layers:
        here = layer.id in present
        gids = {g.id for g in layer.groups}
        for g in layer.groups:
            anims, fx = layer.members(g.id)
            cat = category_of(g.recipe)
            if anims:
                r = PR.get(g.recipe)
                out.append(_anim_item(layer, key, "group", g.id, anims, cat, here,
                                      loop=r is not None and r.make is not None))
            elif statics:
                out.append(Item(layer.id, "group", g.id, cat, active=here and any(e.active_in(key) for e in fx),
                                timeless=True))
        for a in layer.animations:
            if a.group not in gids:
                out.append(_anim_item(layer, key, "anim", a.id, [a], "anims", here))
        if statics:
            for e in layer.effects:
                if e.group not in gids:
                    out.append(Item(layer.id, "static", e.id, "fixed", active=here and e.active_in(key),
                                    timeless=True))
    return out if everywhere else [i for i in out if i.active]


def rows(project: AdProject, its: list[Item], expanded: bool) -> list[Row]:
    if not expanded:
        return [Row("band")]
    out: list[Row] = []
    for layer in project.layers:
        mine = [i for i in its if i.layer_id == layer.id]
        if mine:
            out.append(Row("layer", layer.id))
            out += [Row("item", layer.id, i) for i in mine]
    return out


def fixed_cycle(project: AdProject, key: str) -> float | None:
    return project.fixed_cycle(key)


def move_bounds(item: Item, cycle: float | None) -> tuple[float, float]:
    hi = math.inf if not cycle else max(0.0, cycle - item.end)
    return (-item.start, hi)


def trim_bounds(item: Item, side: str, cycle: float | None) -> tuple[float, float] | None:
    if item.hold is None or item.timeless:
        return None
    width = item.hold[1] - item.hold[0]
    if side == "left":
        return (-item.start, width)
    return (-width, math.inf if not cycle else max(0.0, cycle - item.end))


def stretch_bounds(project: AdProject, item: Item, side: str, cycle: float | None) -> tuple[float, float] | None:
    length = item.end - item.start
    if item.timeless or length <= EPS:
        return None
    durs = [ph.duration for a in _members(project, item) for p, ph in _phases(a)
            if ph.duration > EPS and not (p == "in" and a.appear.skip)]
    lo = max(MIN_STRETCH, MIN_PHASE / min(durs)) if durs else MIN_STRETCH
    if side == "right":
        hi = math.inf if not cycle else (cycle - item.start) / length
    else:
        hi = item.end / length
    return (min(lo, 1.0), max(hi, 1.0))


def _members(project: AdProject, item: Item) -> list[Animation]:
    layer = project.layer(item.layer_id)
    return [layer.animation(i) for i in item.anim_ids]


def apply_move(project: AdProject, item: Item, dt: float) -> None:
    for a in _members(project, item):
        a.appear.start = round(a.appear.start + dt, 4)
        a.disappear.start = round(a.disappear.start + dt, 4)


def apply_trim(project: AdProject, item: Item, side: str, dt: float) -> None:
    h0, h1 = item.hold
    for a in _members(project, item):
        for p, ph in _phases(a):
            if (side == "left" and ph.end <= h0 + EPS) or (side == "right" and ph.start >= h1 - EPS):
                ph.start = round(ph.start + dt, 4)


def apply_stretch(project: AdProject, item: Item, side: str, k: float) -> None:
    fixed = item.end if side == "left" else item.start
    for a in _members(project, item):
        for p, ph in (("in", a.appear), ("out", a.disappear)):
            ph.start = round(fixed + (ph.start - fixed) * k, 4)
            if not (p == "in" and a.appear.skip):
                ph.duration = round(max(MIN_PHASE, ph.duration * k), 4)


def snap(t: float, targets, px_per_s: float, free: bool = False) -> tuple[float, float | None]:
    if free:
        return round(t, 2), None
    best = min(targets, key=lambda x: abs(x - t), default=None)
    if best is not None and abs(best - t) * px_per_s <= SNAP_PX:
        return best, best
    return round(round(t / GRID) * GRID, 4), None


def snap_targets(its: list[Item], exclude, playhead: float | None = None) -> list[float]:
    out = {0.0}
    for i in its:
        if i.key != exclude and not i.timeless:
            out.update((i.start, i.end))
    if playhead is not None:
        out.add(round(playhead, 4))
    return sorted(out)


def snap_move(item: Item, dt: float, targets, px_per_s: float, free: bool = False) -> tuple[float, float | None]:
    if free:
        return round(dt, 2), None
    s, e = item.start + dt, item.end + dt
    hits = []
    for edge in (s, e):
        t, target = snap(edge, targets, px_per_s)
        if target is not None:
            hits.append((abs(target - edge), target - edge, target))
    if hits:
        _d, shift, target = min(hits)
        return round(dt + shift, 4), target
    return round(round(s / GRID) * GRID - item.start, 4), None


def clamp(v: float, bounds) -> float:
    lo, hi = bounds
    return max(lo, min(hi, v))


def layer_color(project: AdProject, layer_id: str) -> str:
    used: dict[str, str] = {}
    for l in project.layers:
        i = zlib.crc32(l.id.encode("utf-8")) % len(LAYER_PALETTE)
        for _n in range(len(LAYER_PALETTE)):
            if LAYER_PALETTE[i] not in used.values():
                break
            i = (i + 1) % len(LAYER_PALETTE)
        used[l.id] = LAYER_PALETTE[i]
        if l.id == layer_id:
            return used[l.id]
    return LAYER_PALETTE[zlib.crc32(layer_id.encode("utf-8")) % len(LAYER_PALETTE)]


def color_of(project: AdProject, layer_id: str, category: str, mode: str = "category",
             overrides: dict | None = None) -> str:
    if mode == "layer":
        return layer_color(project, layer_id)
    return (overrides or {}).get(category) or CATEGORY_COLORS.get(category, CATEGORY_COLORS["anims"])
