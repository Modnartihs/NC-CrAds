from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Union

from .anim import DEFAULT_CURVE, _out_direction
from .i18n import language, tr_in
from .model import STATIC_DEFAULTS, AnimPhase, Animation, LayerEffect, make_id

SKIP_DURATION = 0.05

Text = Union[tuple, str]


@dataclass(frozen=True)
class Step:
    effect: str
    direction: str = "left"
    t_in: float | None = 0.3
    d_in: float = 0.5
    t_out: float | None = None
    d_out: float = 0.4
    never: bool = False
    amount_in: float | None = None
    amount_out: float | None = None
    color_in: tuple | None = None
    color_out: tuple | None = None
    curve_in: tuple[str, str] | None = None
    curve_out: tuple[str, str] | None = None
    direction_out: str | None = None
    skip: bool = False
    mirror: bool = True
    out_delay: float = 0.0


@dataclass(frozen=True)
class Recipe:
    id: str
    label: tuple[str, str]
    tip: tuple[str, str]
    steps: tuple[Step, ...] = ()
    statics: tuple[tuple[str, tuple], ...] = ()
    category: str = "signatures"
    family: str = ""
    label_kw: tuple[tuple[str, Text], ...] = ()
    tip_kw: tuple[tuple[str, Text], ...] = ()
    make: Callable[[float | None], tuple[Step, ...]] | None = field(default=None, compare=False)
    keywords: tuple[str, ...] = ()

    def steps_for(self, cycle: float | None) -> tuple[Step, ...]:
        return self.make(cycle) if self.make is not None else self.steps


def text(t: Text, kw: tuple = (), lang: str | None = None) -> str:
    if isinstance(t, str):
        return t
    lang = lang or language()
    args = {name: text(v, (), lang) for name, v in kw}
    return tr_in(lang, t[0], t[1], **args) if args else tr_in(lang, t[0], t[1])


def place(steps: tuple[Step, ...], existing=()) -> tuple[Step, ...]:
    out = []
    for s in steps:
        if s.t_in is None:
            ends = [a.appear.end for a in existing if a.effect == s.effect]
            s = replace(s, t_in=round(max([0.0, *ends]), 4), d_in=SKIP_DURATION if s.skip else s.d_in)
        out.append(s)
    return tuple(out)


def step_of(a: Animation) -> Step:
    ap, dp = a.appear, a.disappear
    return Step(a.effect, direction=ap.direction, t_in=ap.start, d_in=ap.duration, t_out=dp.start,
                d_out=dp.duration, never=dp.never, amount_in=ap.amount, amount_out=dp.amount,
                color_in=tuple(ap.color) if ap.color else None, color_out=tuple(dp.color) if dp.color else None,
                curve_in=(ap.interp_type, ap.interp_mode), curve_out=(dp.interp_type, dp.interp_mode),
                direction_out=dp.direction, skip=ap.skip, mirror=False)


def static_of(e: LayerEffect) -> tuple:
    return (e.kind, tuple(sorted(e.params.items())))


PRESENCE = 2.5


def exit_time(cycle: float | None, steps: tuple[Step, ...], existing=()) -> float:
    d_out = max((s.out_delay + s.d_out for s in steps if s.t_out is None and not s.never), default=0.4)
    end_in = max((s.t_in + s.d_in for s in steps), default=0.0)
    outs = [a.disappear.start for a in existing if not a.disappear.never] if any(s.skip for s in steps) else []
    if outs:
        t = min(max(outs), cycle - d_out) if cycle else max(outs)
    elif cycle:
        t = cycle - 1.0 - d_out
    else:
        t = max(3.3, end_in + PRESENCE)
    return round(max(t, end_in + 0.5), 4)


def build(recipe: Recipe, taken: set[str], cycle: float | None = None, stay: bool = False,
          existing=()) -> list[Animation]:
    steps = place(recipe.steps_for(cycle), existing)
    out_t = exit_time(cycle, steps, existing)
    anims, taken = [], set(taken)
    for s in steps:
        if stay and s.t_out is None and not s.skip:
            s = replace(s, never=True)
        ki, mi = s.curve_in or DEFAULT_CURVE.get((s.effect, "in"), ("Quintic", "EasyOut"))
        ko, mo = s.curve_out or DEFAULT_CURVE.get((s.effect, "out"), ("Quintic", "EasyIn"))
        appear = AnimPhase(s.t_in, s.d_in, ki, mi, s.direction, s.amount_in, color=s.color_in, skip=s.skip)
        t_out = s.t_out if s.t_out is not None else round(out_t + s.out_delay, 4)
        amount_out = s.amount_out if s.amount_out is not None or not s.mirror else s.amount_in
        color_out = s.color_out if s.color_out is not None or not s.mirror else s.color_in
        disappear = AnimPhase(round(max(t_out, s.t_in + s.d_in), 4), s.d_out, ko, mo,
                              s.direction_out or _out_direction(s.effect, s.direction), amount_out,
                              never=s.never, color=color_out)
        aid = make_id(s.effect, taken)
        taken.add(aid)
        anims.append(Animation(aid, s.effect, appear, disappear))
    return anims


def statics(recipe: Recipe, existing: set[str]) -> list[LayerEffect]:
    out = []
    for kind, params in recipe.statics:
        if kind in existing:
            continue
        p = dict(STATIC_DEFAULTS[kind])
        p.update(dict(params))
        out.append(LayerEffect(kind, kind, p))
    return out
