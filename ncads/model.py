from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import formats as F

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
VERSION = 5

ANIM_PROPS: dict[str, str] = {
    "opacity": "inkanimTransparencyInterpolator",
    "translation": "inkanimTranslationInterpolator",
    "scale": "inkanimScaleInterpolator",
    "rotation": "inkanimRotationInterpolator",
    "color": "inkanimColorInterpolator",
    "shear": "inkanimShearInterpolator",
}

INTERP_TYPES = ("Linear", "Quadratic", "Qubic", "Quartic", "Quintic", "Sinusoidal",
                "Exponential", "Elastic", "Circular", "Back")
INTERP_MODES = ("EasyIn", "EasyOut", "EasyInOut")

FITS = ("cover", "contain", "free")


def is_valid_id(s: str) -> bool:
    return bool(ID_RE.match(s or ""))


def make_id(name: str, taken) -> str:
    base = re.sub(r"[^a-z0-9_]+", "_", (name or "").lower()).strip("_") or "calque"
    if not base[0].isalpha():
        base = "c_" + base
    out, n = base, 2
    while out in taken:
        out, n = f"{base}_{n}", n + 1
    return out


@dataclass
class Asset:
    id: str
    file: str = ""
    width: int = 0
    height: int = 0
    atlas_path: str | None = None
    part: str | None = None


@dataclass
class AnimSegment:
    prop: str
    start: float
    duration: float
    start_value: Any
    end_value: Any
    interp_type: str = "Linear"
    interp_mode: str = "EasyIn"
    direction: str = "FromTo"
    additive: bool = False

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass
class Preset:
    effect: str
    phase: str
    start: float
    duration: float
    interp_type: str = "Quintic"
    interp_mode: str = "EasyOut"
    direction: str = "left"
    amount: float | None = None
    color: tuple[float, float, float, float] | None = None
    skip: bool = False


@dataclass
class AnimPhase:
    start: float = 0.3
    duration: float = 0.5
    interp_type: str = "Quintic"
    interp_mode: str = "EasyOut"
    direction: str = "left"
    amount: float | None = None
    never: bool = False
    color: tuple[float, float, float, float] | None = None
    skip: bool = False

    def __post_init__(self) -> None:
        if self.color is not None:
            self.color = tuple(float(c) for c in self.color)

    @property
    def end(self) -> float:
        return self.start + self.duration


class _PerFormat:
    inactive_in: list[str]

    def active_in(self, key: str) -> bool:
        return key not in self.inactive_in

    def set_active(self, key: str, on: bool) -> None:
        off = set(self.inactive_in)
        if on:
            off.discard(key)
        else:
            off.add(key)
        known = {f.key for f in F.FORMATS}
        self.inactive_in = [f.key for f in F.FORMATS if f.key in off] + sorted(k for k in off if k not in known)

    def set_active_everywhere(self, on: bool, like: str | None = None) -> None:
        self.inactive_in = [] if on else [f.key for f in F.FORMATS]

    def set_only_here(self, key: str) -> None:
        self.inactive_in = [f.key for f in F.FORMATS if f.key != key]


@dataclass
class Animation(_PerFormat):
    id: str
    effect: str
    appear: AnimPhase = field(default_factory=AnimPhase)
    disappear: AnimPhase = field(default_factory=lambda: AnimPhase(start=3.3, duration=0.4))
    inactive_in: list[str] = field(default_factory=list)
    group: str = ""

    def phases(self) -> list[Preset]:
        out = [_preset(self.effect, "in", self.appear)]
        if not self.disappear.never:
            out.append(_preset(self.effect, "out", self.disappear, self.out_direction()))
        return out

    def wipe_closes_back(self) -> bool:
        return self.effect == "wipe" and not self.appear.skip

    def out_direction(self) -> str:
        return self.appear.direction if self.wipe_closes_back() else self.disappear.direction

    def presets(self, key: str) -> list[Preset]:
        return self.phases() if self.active_in(key) else []

    def shift(self, dt: float) -> None:
        dt = max(dt, -self.appear.start)
        self.appear.start = round(self.appear.start + dt, 4)
        self.disappear.start = round(self.disappear.start + dt, 4)


STATIC_FX = ("blur", "glow", "fill", "correct")
STATIC_DEFAULTS: dict[str, dict] = {
    "blur": {"intensity": 10.0},
    "glow": {"color": (0.0, 1.0, 1.0, 1.0)},
    "fill": {"color": (1.0, 0.2, 0.6, 1.0), "amount": 0.5},
    "correct": {"brightness": 1.0, "contrast": 1.0, "saturation": 1.0},
}
CENSOR_FLAGS = ("Censor_Nudity", "Censor_OverSexualised", "Censor_Suggestive", "Censor_Gore", "Censor_Drugs",
                "Censor_Religion", "Censor_Homosexuality")
CENSOR_DEFAULT = "Censor_Nudity"


@dataclass
class LayerEffect(_PerFormat):
    id: str
    kind: str
    params: dict = field(default_factory=dict)
    inactive_in: list[str] = field(default_factory=list)
    group: str = ""

    def __post_init__(self) -> None:
        if isinstance(self.params.get("color"), list):
            self.params["color"] = tuple(float(c) for c in self.params["color"])

    def param(self, name: str):
        return self.params.get(name, STATIC_DEFAULTS.get(self.kind, {}).get(name))


def _preset(effect: str, phase: str, ph: AnimPhase, direction: str | None = None) -> Preset:
    return Preset(effect, phase, ph.start, ph.duration, ph.interp_type, ph.interp_mode,
                  ph.direction if direction is None else direction, ph.amount, ph.color, skip=phase == "in" and ph.skip)


@dataclass
class Placement:
    x: float = 0.0
    y: float = 0.0
    anchor: str = "TopLeft"
    anchor_point: tuple[float, float] = (0.5, 0.5)
    h_align: str = "Center"
    v_align: str = "Center"
    scale: tuple[float, float] = (1.0, 1.0)
    rotation: float = 0.0
    opacity: float = 1.0
    tint: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    pivot: tuple[float, float] = (0.5, 0.5)
    visible: bool = True
    animation: list[AnimSegment] | None = None


@dataclass
class PresetGroup:
    id: str
    recipe: str
    name: str = ""


@dataclass
class Layer:
    id: str
    asset: str
    name: str = ""
    fit: str = "contain"
    locked: bool = False
    animations: list[Animation] = field(default_factory=list)
    effects: list[LayerEffect] = field(default_factory=list)
    censor: str = ""
    groups: list[PresetGroup] = field(default_factory=list)

    @property
    def widget_name(self) -> str:
        return self.name or self.id

    def group(self, group_id: str) -> PresetGroup:
        for g in self.groups:
            if g.id == group_id:
                return g
        raise KeyError(f"prereglage inconnu : {group_id!r}")

    def members(self, group_id: str) -> tuple[list[Animation], list[LayerEffect]]:
        return ([a for a in self.animations if a.group == group_id],
                [e for e in self.effects if e.group == group_id])

    def prune_groups(self) -> None:
        ids = {g.id for g in self.groups}
        for m in [*self.animations, *self.effects]:
            if m.group and m.group not in ids:
                m.group = ""
        used = {m.group for m in [*self.animations, *self.effects] if m.group}
        self.groups = [g for g in self.groups if g.id in used]

    def effect(self, effect_id: str) -> LayerEffect:
        for e in self.effects:
            if e.id == effect_id:
                return e
        raise KeyError(f"effet inconnu : {effect_id!r}")

    def presets_in(self, key: str) -> list[Preset]:
        return [p for a in self.animations for p in a.presets(key)]

    def animation(self, anim_id: str) -> Animation:
        for a in self.animations:
            if a.id == anim_id:
                return a
        raise KeyError(f"animation inconnue : {anim_id!r}")


@dataclass
class FormatDesign:
    key: str
    enabled: bool = False
    placements: dict[str, Placement] = field(default_factory=dict)
    light_color: tuple[int, int, int, int] | None = None
    pause_events: list[float] = field(default_factory=list)
    cycle: float | None = None


@dataclass
class AdProject:
    ad_id: str
    author: str = ""
    depot_root: str = ""
    districts: list[str] = field(default_factory=lambda: list(F.DISTRICTS))
    assets: list[Asset] = field(default_factory=list)
    layers: list[Layer] = field(default_factory=list)
    formats: dict[str, FormatDesign] = field(default_factory=dict)
    cycle: float | None = None
    auto_pauses: bool = True
    kind: str = "ad"
    version: int = VERSION

    def __post_init__(self) -> None:
        for f in F.FORMATS:
            self.formats.setdefault(f.key, FormatDesign(key=f.key))

    def asset(self, asset_id: str) -> Asset:
        for a in self.assets:
            if a.id == asset_id:
                return a
        raise KeyError(f"image inconnue : {asset_id!r}")

    def layer(self, layer_id: str) -> Layer:
        for l in self.layers:
            if l.id == layer_id:
                return l
        raise KeyError(f"calque inconnu : {layer_id!r}")

    def enabled_formats(self) -> list[tuple[F.AdFormat, FormatDesign]]:
        return [(f, self.formats[f.key]) for f in F.FORMATS if self.formats[f.key].enabled]

    def children(self, key: str) -> list[tuple[Layer, Placement]]:
        pl = self.formats[key].placements
        return [(l, pl[l.id]) for l in self.layers if l.id in pl]

    def segments(self, key: str) -> dict[int, list[AnimSegment]]:
        out: dict[int, list[AnimSegment]] = {}
        for i, (layer, pl) in enumerate(self.children(key)):
            segs = pl.animation if pl.animation is not None else self.preset_segments(layer, key, pl)
            if segs:
                out[i] = list(segs)
        return out

    def preset_segments(self, layer: Layer, key: str, pl: Placement) -> list[AnimSegment]:
        if not layer.presets_in(key):
            return []
        from .anim import expand_animations, fx_scope
        return expand_animations(layer.animations, pl, F.get(key), scope=fx_scope(layer.id))

    def uses_presets(self, key: str) -> bool:
        return any(pl.animation is None and layer.presets_in(key) for layer, pl in self.children(key))

    def cycle_for(self, key: str) -> float | None:
        d = self.formats[key]
        if d.cycle:
            return d.cycle
        if not self.uses_presets(key):
            return None
        if self.cycle:
            return self.cycle
        from .anim import presets_end
        return round(max(presets_end(l.presets_in(key)) for l, _p in self.children(key)) + 1.0, 3)

    def fixed_cycle(self, key: str) -> float | None:
        return self.formats[key].cycle or self.cycle

    def _explicit(self, key: str) -> bool:
        return any(pl.animation is not None for pl in self.formats[key].placements.values())

    def set_format_cycle(self, key: str, value: float | None) -> None:
        if self.cycle:
            for k, d in self.formats.items():
                if k != key and d.cycle is None and not self._explicit(k):
                    d.cycle = self.cycle
            self.cycle = None
        self.formats[key].cycle = value

    def set_all_cycles(self, value: float | None) -> None:
        self.cycle = None
        for k, d in self.formats.items():
            if not self._explicit(k):
                d.cycle = value

    def pauses_for(self, key: str) -> list[float]:
        d = self.formats[key]
        if d.pause_events:
            return list(d.pause_events)
        if not (self.auto_pauses and self.uses_presets(key)):
            return []
        from .anim import auto_pauses
        presets = [p for l, pl in self.children(key) if pl.animation is None for p in l.presets_in(key)]
        return auto_pauses(presets, self.cycle_for(key) or 0.0)

    def animated(self, key: str) -> bool:
        return bool(self.pauses_for(key)) or bool(self.segments(key))

    def root(self) -> str:
        r = (self.depot_root or f"ncads\\{self.author or 'auteur'}\\{self.ad_id}").replace("/", "\\")
        return r.strip("\\")

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=1)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json(), encoding="utf-8")

    @classmethod
    def from_dict(cls, d: dict) -> "AdProject":
        if d.get("version", 1) < 2:
            d = migrate_v1(d)
        if d.get("version", 1) < 3:
            d = migrate_v2(d)
        known = set(Asset.__dataclass_fields__)
        assets = [Asset(**{k: v for k, v in a.items() if k in known}) for a in d.get("assets", [])]
        layers = []
        for l in d.get("layers", []):
            l = dict(l)
            l["animations"] = [_animation(a) for a in l.get("animations", [])]
            l["effects"] = [LayerEffect(**e) for e in l.get("effects", [])]
            l["groups"] = [PresetGroup(**g) for g in l.get("groups", [])]
            layers.append(Layer(**l))
        fmts: dict[str, FormatDesign] = {}
        for key, fd in (d.get("formats") or {}).items():
            pls = {lid: _placement(p) for lid, p in (fd.get("placements") or {}).items()}
            lc = fd.get("light_color")
            fmts[key] = FormatDesign(key=key, enabled=fd.get("enabled", False), placements=pls,
                                     light_color=tuple(lc) if lc else None,
                                     pause_events=list(fd.get("pause_events", [])),
                                     cycle=fd.get("cycle"))
        kind = str(d.get("kind") or "ad")
        if kind != "ad":
            from .i18n import tr
            raise ValueError(tr("kind.absent", "ce fichier n'est pas un projet NC CrAds"))
        return cls(ad_id=d["ad_id"], author=d.get("author", ""), depot_root=d.get("depot_root", ""),
                   districts=list(d.get("districts", F.DISTRICTS)), assets=assets, layers=layers,
                   formats=fmts, cycle=d.get("cycle"), auto_pauses=d.get("auto_pauses", True),
                   kind=kind, version=VERSION)

    @classmethod
    def load(cls, path: str | Path) -> "AdProject":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


_TUPLES = ("anchor_point", "scale", "tint", "pivot")


def _animation(a: dict) -> Animation:
    if "inactive_in" in a:
        off = list(a["inactive_in"])
    else:
        off = [] if a.get("enabled", True) else [f.key for f in F.FORMATS]
    return Animation(id=a["id"], effect=a["effect"], appear=AnimPhase(**a.get("appear", {})),
                     disappear=AnimPhase(**a.get("disappear", {})), inactive_in=off, group=a.get("group", ""))


def _placement(p: dict) -> Placement:
    p = dict(p)
    anim = p.get("animation")
    p["animation"] = None if anim is None else [AnimSegment(**s) for s in anim]
    for k in _TUPLES:
        if p.get(k) is not None:
            p[k] = tuple(p[k])
    return Placement(**p)


_PLACEMENT_KEYS = ("x", "y", "anchor", "anchor_point", "h_align", "v_align", "scale", "rotation",
                   "opacity", "tint", "pivot", "visible")


def merge_orders(orders: list[list[str]]) -> list[str]:
    first: dict[str, int] = {}
    for order in orders:
        for it in order:
            first.setdefault(it, len(first))
    succ: dict[str, set[str]] = {it: set() for it in first}
    indeg = {it: 0 for it in first}
    for order in orders:
        for a, b in zip(order, order[1:]):
            if a != b and b not in succ[a]:
                succ[a].add(b)
                indeg[b] += 1
    ready = sorted((it for it in first if indeg[it] == 0), key=first.get)
    out: list[str] = []
    while ready:
        it = ready.pop(0)
        out.append(it)
        for b in succ[it]:
            indeg[b] -= 1
            if indeg[b] == 0:
                ready.append(b)
        ready.sort(key=first.get)
    out += [it for it in sorted(first, key=first.get) if it not in out]
    return out


def migrate_v1(d: dict) -> dict:
    fmts_in = d.get("formats") or {}
    layers: dict[str, dict] = {}
    alias: dict[tuple[str, str], str] = {}
    orders: list[list[str]] = []
    for key in [f.key for f in F.FORMATS if f.key in fmts_in] + [k for k in fmts_in if k not in F.BY_KEY]:
        order = []
        for l in fmts_in[key].get("layers", []):
            lid = l["id"]
            v2 = lid
            if v2 in layers and layers[v2]["asset"] != l["asset"]:
                v2 = make_id(lid, set(layers))
            layers.setdefault(v2, {"id": v2, "asset": l["asset"], "name": l.get("name", ""),
                                   "fit": "free", "locked": False, "presets": []})
            alias[(key, lid)] = v2
            order.append(v2)
        orders.append(order)
    out_formats = {}
    for key, fd in fmts_in.items():
        pls = {}
        for l in fd.get("layers", []):
            p = {k: l[k] for k in _PLACEMENT_KEYS if k in l}
            p["animation"] = l.get("animation") or None
            pls[alias[(key, l["id"])]] = p
        out_formats[key] = {"enabled": fd.get("enabled", False), "placements": pls,
                            "light_color": fd.get("light_color"), "pause_events": fd.get("pause_events", []),
                            "cycle": fd.get("cycle")}
    new = dict(d)
    new["layers"] = [layers[i] for i in merge_orders(orders)]
    new["formats"] = out_formats
    new["version"] = 2
    return new


def migrate_v2(d: dict) -> dict:
    from .anim import OPPOSITE, default_phases
    new = dict(d)
    layers = []
    for l in d.get("layers", []):
        l = dict(l)
        presets = l.pop("presets", None) or []
        by_effect: dict[str, list[dict]] = {}
        for p in presets:
            by_effect.setdefault(p["effect"], []).append(p)
        anims, taken = [], set()
        for effect, group in by_effect.items():
            ins = sorted((p for p in group if p.get("phase") == "in"), key=lambda p: p["start"])
            outs = sorted((p for p in group if p.get("phase") != "in"), key=lambda p: p["start"])
            for k in range(max(len(ins), len(outs))):
                pin = ins[k] if k < len(ins) else None
                pout = outs[k] if k < len(outs) else None
                if pin:
                    def_in, def_out = default_phases(effect, pin.get("direction", "left"))
                else:
                    d_out = pout.get("direction", "right")
                    def_in, def_out = default_phases(effect, OPPOSITE.get(d_out, d_out))
                appear = _phase_of(pin) if pin else def_in
                if pout:
                    disappear = _phase_of(pout)
                else:
                    disappear = def_out
                    disappear.start = round(max(disappear.start, appear.end), 4)
                    disappear.never = True
                aid = make_id(effect, taken)
                taken.add(aid)
                anims.append(asdict(Animation(aid, effect, appear, disappear)))
        l["animations"] = anims
        layers.append(l)
    new["layers"] = layers
    new["version"] = VERSION
    return new


def _phase_of(p: dict) -> AnimPhase:
    return AnimPhase(start=p["start"], duration=p["duration"], interp_type=p.get("interp_type", "Quintic"),
                     interp_mode=p.get("interp_mode", "EasyOut"), direction=p.get("direction", "left"),
                     amount=p.get("amount"))


def auto_scale(fit: str, img_w: int, img_h: int, canvas_w: int, canvas_h: int) -> float:
    if img_w <= 0 or img_h <= 0:
        return 1.0
    cover = max(canvas_w / img_w, canvas_h / img_h)
    contain = min(canvas_w / img_w, canvas_h / img_h)
    if fit == "cover":
        return cover
    if fit == "contain":
        return contain
    return min(1.0, contain)


def auto_placement(fit: str, img_w: int, img_h: int, fmt: F.AdFormat) -> Placement:
    s = auto_scale(fit, img_w, img_h, fmt.width, fmt.height)
    return Placement(x=fmt.width / 2, y=fmt.height / 2, scale=(s, s))


def transfer_placement(p: Placement, fit: str, img_w: int, img_h: int,
                       src: F.AdFormat, dst: F.AdFormat) -> Placement:
    k = min(dst.width / src.width, dst.height / src.height)
    if fit == "cover":
        base_src = auto_scale("cover", img_w, img_h, src.width, src.height)
        base_dst = auto_scale("cover", img_w, img_h, dst.width, dst.height)
        ratio = base_dst / base_src if base_src else 1.0
        scale = (p.scale[0] * ratio, p.scale[1] * ratio)
    else:
        scale = (p.scale[0] * k, p.scale[1] * k)
    q = Placement(**{f: getattr(p, f) for f in p.__dataclass_fields__})
    q.x = p.x * dst.width / src.width
    q.y = p.y * dst.height / src.height
    q.scale = scale
    q.anchor, q.anchor_point = p.anchor, p.anchor_point
    q.animation = None if p.animation is None else list(p.animation)
    return q
