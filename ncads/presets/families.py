from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ..anim import EFFECT_PROPERTY
from ..recipes import SKIP_DURATION, Recipe, Step
from . import vocab as V

T0 = 0.3
LOOP_DEFAULT = 7.0
MAX_LOOP_ANIMS = 48


@dataclass(frozen=True)
class Family:
    id: str
    category: str
    label: tuple[str, str]
    label_kw: tuple = ()
    keywords: tuple[str, ...] = ()


class _Lib:
    def __init__(self) -> None:
        self.families: list[Family] = []
        self.recipes: list[Recipe] = []
        self._fam: Family | None = None

    def family(self, fid: str, category: str, label, kw=(), keywords=()) -> None:
        self._fam = Family(fid, category, label, tuple(kw), tuple(keywords))
        self.families.append(self._fam)

    def add(self, pid: str, label, kw, tip, steps=(), statics=(), tip_kw=(), make=None, keywords=()) -> None:
        f = self._fam
        self.recipes.append(Recipe(pid, label, tip, tuple(steps), tuple(statics), f.category, f.id, tuple(kw),
                                   tuple(tip_kw), make, tuple(keywords) + f.keywords))


def r4(x: float) -> float:
    return round(x, 4)


def mv(effect: str, d: float, style: str = "sharp", t: float = T0, **kw) -> Step:
    ci, co = V.STYLE_CURVES[style]
    return Step(effect, t_in=t, d_in=d, d_out=d, curve_in=ci, curve_out=co, **kw)


def fade(d: float, t: float = T0, curve=V.LINEAR) -> Step:
    return Step("fade", t_in=t, d_in=d, d_out=d, curve_in=curve, curve_out=curve)


FADE_IN = 0.08
FADE_OUT = 0.15


def fade_move(d: float, t: float = T0, d_out: float | None = None, fi: float = FADE_IN, fo: float = FADE_OUT,
              curve=V.LINEAR) -> Step:
    d_out = d if d_out is None else d_out
    fi, fo = min(fi, d), min(fo, d_out)
    return Step("fade", t_in=t, d_in=r4(fi), d_out=r4(fo), curve_in=curve, curve_out=curve,
                out_delay=r4(max(0.0, d_out - fo / 2)))


def out(effect: str, d: float, curve, **kw) -> Step:
    return Step(effect, t_in=None, d_in=SKIP_DURATION, skip=True, d_out=d, curve_out=curve, **kw)


def blip(effect: str, t: float, up: float, hold: float, down: float, *, amount=None, color=None,
         direction="left", curve_up=V.QUAD_OUT, curve_down=V.QUAD_OUT) -> tuple[Step, Step]:
    go = Step(effect, t_in=r4(t - SKIP_DURATION), d_in=SKIP_DURATION, skip=True, t_out=r4(t), d_out=up,
              curve_out=curve_up, amount_out=amount, color_out=color, direction_out=direction)
    back = Step(effect, direction=direction, t_in=r4(t + up + hold), d_in=down, never=True, amount_in=amount,
                color_in=color, curve_in=curve_down)
    return go, back


def _span(cycle: float | None) -> float:
    return float(cycle) if cycle else LOOP_DEFAULT


def _grid(total: float, period: float, per_period: int) -> tuple[int, float]:
    n = max(1, min(MAX_LOOP_ANIMS // per_period, int(total / period + 0.5)))
    return n, math.floor(total / n * 10000) / 10000


def _bounds(start: float, unit: float, count: int) -> list[float]:
    return [r4(start + i * unit) for i in range(count + 1)]


def swing(effect: str, amp: float, period: float, cycle, *, dirs=None) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), period, 2)
    b = _bounds(0.0, p / 4, 4 * n)
    steps = []
    for k in range(2 * n):
        s = 1.0 if k % 2 == 0 else -1.0
        t0, t1, t2 = b[2 * k], b[2 * k + 1], b[2 * k + 2]
        common = dict(t_in=t0, d_in=r4(t1 - t0), t_out=t1, d_out=r4(t2 - t1), curve_in=V.SINE_IN,
                      curve_out=V.SINE_OUT)
        if dirs:
            d_in, d_out = (dirs[0], dirs[1]) if s > 0 else (dirs[1], dirs[0])
            steps.append(Step(effect, direction=d_in, direction_out=d_out, amount_in=amp, amount_out=amp, **common))
        else:
            steps.append(Step(effect, amount_in=s * amp, amount_out=-s * amp, **common))
    return tuple(steps)


def pulse(effect: str, period: float, cycle, *, amount=None, color=None, curve=V.SOFT) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), period, 1)
    b = _bounds(0.0, p / 2, 2 * n)
    return tuple(Step(effect, t_in=b[2 * k], d_in=r4(b[2 * k + 1] - b[2 * k]), t_out=b[2 * k + 1],
                      d_out=r4(b[2 * k + 2] - b[2 * k + 1]), amount_in=amount, amount_out=amount, color_in=color,
                      color_out=color, curve_in=curve, curve_out=curve) for k in range(n))


def jerk(effect: str, amp: float, period: float, cycle, *, dirs, move: float = 0.4) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), period, 2)
    half = p / 2
    m = r4(half * move / 2)
    steps = []
    for k in range(2 * n):
        t0 = r4(k * half)
        d_in, d_out = (dirs[0], dirs[1]) if k % 2 == 0 else (dirs[1], dirs[0])
        steps.append(Step(effect, direction=d_in, direction_out=d_out, amount_in=amp, amount_out=amp, t_in=t0,
                          d_in=m, t_out=r4(t0 + m), d_out=m, curve_in=V.QUAD_IN, curve_out=V.QUAD_OUT))
    return tuple(steps)


def shift_loop(a, b, cycle, d: float = 0.8) -> tuple[Step, ...]:
    span = _span(cycle)
    t1 = r4(max(T0 + d + 0.5, span * 0.45 - d / 2))
    t2 = r4(max(t1 + d + 0.3, span * 0.7))
    t3 = r4(max(t2 + d + 0.3, span - 1.0 - d))
    return (Step("color", t_in=T0, d_in=d, t_out=t1, d_out=d, color_in=a, color_out=b, curve_in=V.QUAD_OUT,
                 curve_out=V.QUAD_IN, mirror=False),
            Step("color", t_in=t2, d_in=d, t_out=t3, d_out=d, color_in=b, color_out=a, curve_in=V.QUAD_OUT,
                 curve_out=V.QUAD_IN, mirror=False))


def heartbeat(amp: float, period: float, cycle) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), max(period, 0.7), 2)
    big, small = 1.0 + amp, 1.0 + amp * 0.7
    steps = []
    for k in range(n):
        t0, t_end = r4(k * p), r4((k + 1) * p)
        a1, a2, a3, a4 = r4(t0 + 0.12), r4(t0 + 0.2), r4(t0 + 0.3), r4(t0 + 0.45)
        last = r4(t_end - 0.1)
        steps.append(Step("zoom", t_in=t0, d_in=r4(a1 - t0), t_out=a2, d_out=r4(a3 - a2), amount_in=big,
                          amount_out=small, curve_in=V.QUAD_OUT, curve_out=V.QUAD_OUT))
        steps.append(Step("zoom", t_in=a3, d_in=r4(a4 - a3), t_out=last, d_out=r4(t_end - last), amount_in=small,
                          amount_out=big, curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN))
    return tuple(steps)


def shake_burst(t: float, amp: float, halves: int = 5, q: float = 0.025, *, axis=("right", "left")) -> list[Step]:
    b = _bounds(t, q, 2 * halves)
    steps = [Step("slide", t_in=r4(t - SKIP_DURATION), d_in=SKIP_DURATION, skip=True, t_out=b[0],
                  d_out=r4(b[1] - b[0]), amount_out=amp, direction_out=axis[0], curve_out=V.SINE_OUT)]
    for j in range(1, halves):
        come, go = (axis[0], axis[1]) if j % 2 == 1 else (axis[1], axis[0])
        i = 2 * j - 1
        last = j == halves - 1
        steps.append(Step("slide", direction=come, t_in=b[i], d_in=r4(b[i + 1] - b[i]), amount_in=amp,
                          t_out=None if last else b[i + 1], d_out=r4(b[i + 2] - b[i + 1]), never=last,
                          amount_out=amp, direction_out=go, curve_in=V.SINE_IN, curve_out=V.SINE_OUT))
    return steps


TREMBLE_Q = 0.045
TREMBLE_HALVES_MAX = 14


def tremble(effect: str, t: float, dur: float, amp: float, *, axis=("top", "bottom"), q: float = TREMBLE_Q,
            curve_in=V.SINE_IN, curve_out=V.SINE_OUT, max_halves: int = TREMBLE_HALVES_MAX) -> tuple[Step, ...]:
    if effect not in ("slide", "rotate", "shear"):
        raise ValueError(f"tremble : effet sans tremblement defini ({effect}) - slide, rotate ou shear")
    halves = max(2, min(max_halves, int(round(dur / q))))
    b = _bounds(t, q, 2 * halves)

    def side(k: int):
        if effect == "slide":
            return axis[k % 2], amp
        return "left", (amp if k % 2 == 0 else -amp)
    d0, a0 = side(0)
    steps = [Step(effect, t_in=r4(t - SKIP_DURATION), d_in=SKIP_DURATION, skip=True, t_out=b[0],
                  d_out=r4(b[1] - b[0]), amount_out=a0, direction_out=d0, curve_out=curve_out)]
    for j in range(1, halves):
        d_come, a_come = side(j - 1)
        d_go, a_go = side(j)
        i = 2 * j - 1
        last = j == halves - 1
        steps.append(Step(effect, direction=d_come, amount_in=a_come, t_in=b[i], d_in=r4(b[i + 1] - b[i]),
                          t_out=None if last else b[i + 1], d_out=r4(b[i + 2] - b[i + 1]), never=last,
                          amount_out=a_go, direction_out=d_go, curve_in=curve_in, curve_out=curve_out))
    return tuple(steps)


def shake_loop(cycle, amp: float) -> tuple[Step, ...]:
    t = SKIP_DURATION
    room = _span(cycle) - t - 0.001
    h = MAX_LOOP_ANIMS
    q = math.floor(room / (2 * h - 2) * 10000) / 10000
    if q < TREMBLE_Q:
        q = TREMBLE_Q
        h = max(2, int(room / (2 * q)) + 1)
    return tremble("slide", t, h * q, amp, axis=("right", "left"), q=q, max_halves=h)


def steps_end(steps) -> float:
    return r4(max((s.t_in + s.d_in for s in steps if s.t_in is not None), default=0.0))


def steps_start(steps) -> float:
    return r4(min((s.t_in for s in steps if s.t_in is not None), default=0.0))


def two_beat(trem: tuple[Step, ...], *moves: Step, hold: float = 0.0, at: float | None = None) -> tuple[Step, ...]:
    pt = {EFFECT_PROPERTY.get(s.effect, s.effect) for s in trem}
    for move in moves:
        pm = EFFECT_PROPERTY.get(move.effect, move.effect)
        if pm in pt:
            raise ValueError(f"two_beat : le tremblement et le mouvement ecrivent la meme propriete ({pm}) - "
                             f"trembler en rotation ou en inclinaison quand le mouvement glisse")
    debut, fin = steps_start(trem), steps_end(trem)
    t_out = r4(fin + hold if at is None else debut + max(0.0, min(1.0, at)) * (fin - debut))
    return (*trem, *(replace(m, t_out=t_out) for m in moves))


def twinkle(period: float, cycle, *, color=None, curve=V.SOFT) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), period, 3 if color is not None else 1)
    b = _bounds(0.0, p / 2, 2 * n)
    steps = []
    for k in range(n):
        t0, mid, t1 = b[2 * k], b[2 * k + 1], b[2 * k + 2]
        steps.append(Step("fade", t_in=t0, d_in=r4(mid - t0), t_out=mid, d_out=r4(t1 - mid), curve_in=curve,
                          curve_out=curve))
        if color is not None:
            q = r4(p / 8)
            steps += blip("color", r4(mid - q), q, 0.0, q, color=color, curve_up=curve, curve_down=curve)
    return tuple(steps)


def _times(span: float, every: float, length: float, per: int, first: float = 0.0) -> list[float]:
    n = max(1, min(MAX_LOOP_ANIMS // per, int((span - first - length) / every) + 1))
    step = every if first + (n - 1) * every + length <= span else (span - first - length) / max(1, n - 1)
    return [r4(first + i * step) for i in range(n)]


def flicker(pattern, factor: float = 1.0, t: float = T0, final_in: float = 0.08) -> list[Step]:
    steps = []
    for on, off in pattern:
        on, off = on * factor, off * factor
        steps.append(Step("fade", t_in=r4(t), d_in=0.02, t_out=r4(t + on), d_out=0.02, curve_in=V.LINEAR,
                          curve_out=V.LINEAR))
        t = t + on + 0.02 + off
    steps.append(Step("fade", t_in=r4(t), d_in=final_in, d_out=0.3, curve_in=V.LINEAR, curve_out=V.LINEAR))
    return steps


def failing(drops, gap: float = 0.05) -> list[Step]:
    steps, t_in, d_in = [], T0, 0.4
    for td in drops:
        steps.append(Step("fade", t_in=t_in, d_in=d_in, t_out=td, d_out=0.02, curve_in=V.LINEAR,
                          curve_out=V.LINEAR))
        t_in, d_in = r4(td + 0.02 + gap), 0.02
    steps.append(Step("fade", t_in=t_in, d_in=d_in, d_out=0.3, curve_in=V.LINEAR, curve_out=V.LINEAR))
    return steps


def glitch_burst(t: float, amp: float) -> tuple[Step, Step, Step, Step]:
    return (*blip("glitch", t, 0.02, 0.04, 0.05, amount=amp, curve_up=V.LINEAR, curve_down=V.LINEAR),
            *blip("glitch", r4(t + 0.16), 0.02, 0.03, 0.06, amount=amp * 0.6, curve_up=V.LINEAR,
                  curve_down=V.LINEAR))


def sheen_pass(t: float, d: float, amp: float, direction: str = "left", never: bool = True) -> Step:
    return Step("sweep", direction=direction, t_in=r4(t), d_in=d, never=never, d_out=d, amount_in=amp,
                curve_in=V.LINEAR, curve_out=V.LINEAR)


def _rgba(c: str) -> tuple:
    return V.COLOR_RGBA[c]


GRAY_LIGHT, GRAY_DEEP = (0.8, 0.8, 0.8, 1.0), (0.5, 0.5, 0.5, 1.0)


def _entries(L: _Lib) -> None:
    C = "entries"
    L.family("fade", C, ("preset.fam_fade", "Fondus"),
             keywords=("fondu", "fade", "apparait", "apparition", "opacite", "entree", "entrance"))
    for sp in ("flash", "fast", "normal", "slow", "vslow"):
        for st, curve in (("linear", V.LINEAR), ("soft", V.SOFT), ("sharp", V.SHARP_IN)):
            co = V.SHARP_OUT if st == "sharp" else curve
            L.add(f"fade.{sp}.{st}", ("preset.n_fade", "Fondu · {speed} · {style}"),
                  (("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                  ("preset.t_fade", "Le calque apparaît en fondu, puis repart de même."),
                  [Step("fade", t_in=T0, d_in=V.SPEED_S[sp], d_out=V.SPEED_S[sp], curve_in=curve, curve_out=co)])

    for d in V.DIRS:
        L.family(f"slide.{d}", C, ("preset.fam_slide", "Glissés depuis {dir}"), (("dir", V.DIR[d]),),
                 keywords=("glisse", "glisser", "slide", "arrive", "entree", "entrance", "mouvement"))
        for sp in ("fast", "normal", "slow"):
            for st in ("sharp", "soft", "bounce", "elastic"):
                L.add(f"slide.{d}.{sp}.{st}", ("preset.n_slide", "Glissé depuis {dir} · {speed} · {style}"),
                      (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_slide", "Entre par le bord, depuis l'extérieur de l'image, et ressort par le bord "
                                         "opposé."),
                      [mv("slide", V.SPEED_S[sp], st, direction=d)])

    L.family("slideshort", C, ("preset.fam_slideshort", "Glissés courts"),
             keywords=("glisse", "court", "monte", "descend", "slide", "short", "fondu", "doux"))
    for d in V.DIRS:
        for sp in ("fast", "normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"slideshort.{d}.{sp}", ("preset.n_slideshort", "Glissé court depuis {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_slideshort", "Glisse sur une courte distance en apparaissant en fondu."),
                  [mv("slide", s, "soft", direction=d, amount_in=80.0), fade_move(s, fi=r4(s * 0.5), fo=r4(s * 0.5), curve=V.SOFT)])

    for d in V.DIRS:
        L.family(f"slideback.{d}", C, ("preset.fam_slideback", "Allers-retours par {dir}"), (("dir", V.DIR[d]),),
                 keywords=("glisse", "glisser", "slide", "aller-retour", "revient", "repart", "retour", "entree",
                           "back"))
        for sp in ("fast", "normal", "slow"):
            for st in ("sharp", "soft", "bounce", "elastic"):
                L.add(f"slideback.{d}.{sp}.{st}", ("preset.n_slideback", "Aller-retour par {dir} · {speed} · {style}"),
                      (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_slideback", "Entre par le bord, depuis l'extérieur de l'image, et repart par ce "
                                             "même bord."),
                      [mv("slide", V.SPEED_S[sp], st, direction=d, direction_out=d)])
        for sp in ("fast", "normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"slideback.{d}.short.{sp}", ("preset.n_slideback_short", "Aller-retour court par {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_slideback_short", "Glisse sur une courte distance en apparaissant en fondu, puis "
                                               "repart du même côté."),
                  [mv("slide", s, "soft", direction=d, direction_out=d, amount_in=80.0),
                   fade_move(s, fi=r4(s * 0.5), fo=r4(s * 0.5), curve=V.SOFT)])

    zin = {"dot": (0.05, ("preset.zin_dot", "depuis un point")), "half": (0.5, ("preset.zin_half", "depuis la moitié")),
           "light": (0.85, ("preset.am_light", "léger"))}
    L.family("zoomin", C, ("preset.fam_zoomin", "Zooms avant"),
             keywords=("zoom", "grandit", "grossit", "agrandit", "surgit", "pop", "scale", "zoom in"))
    for ak, (a, alabel) in zin.items():
        for sp in ("fast", "normal", "slow"):
            for st in ("sharp", "bounce"):
                s = V.SPEED_S[sp]
                steps = [mv("zoom", s, st, amount_in=a)]
                if a > 0.1:
                    steps.append(fade_move(s))
                L.add(f"zoomin.{ak}.{sp}.{st}", ("preset.n_zoomin", "Zoom avant {amount} · {speed} · {style}"),
                      (("amount", alabel), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_zoomin", "Grandit jusqu'à sa taille, puis repart en rétrécissant."), steps)

    zout = {"screen": (3.0, ("preset.zout_screen", "depuis l'écran")), "big": (1.6, ("preset.zout_big", "depuis grand")),
            "light": (1.15, ("preset.am_light", "léger"))}
    L.family("zoomout", C, ("preset.fam_zoomout", "Zooms arrière"),
             keywords=("zoom", "retrecit", "arriere", "recule", "tombe", "scale", "zoom out"))
    for ak, (a, alabel) in zout.items():
        for sp in ("fast", "normal", "slow"):
            for st in ("sharp", "soft"):
                s = V.SPEED_S[sp]
                L.add(f"zoomout.{ak}.{sp}.{st}", ("preset.n_zoomout", "Zoom arrière {amount} · {speed} · {style}"),
                      (("amount", alabel), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_zoomout", "Arrive trop grand et se pose à sa taille, en fondu."),
                      [mv("zoom", s, st, amount_in=a), fade_move(s)])

    L.family("rotate", C, ("preset.fam_rotate", "Rotations"),
             keywords=("rotation", "tourne", "pivote", "rotate", "spin", "angle"))
    for deg in (15, 45, 90, 180):
        for turn in ("cw", "ccw"):
            for sp in ("fast", "normal"):
                s = V.SPEED_S[sp]
                L.add(f"rotate.{deg}.{turn}.{sp}", ("preset.n_rotate", "Rotation de {deg} · {turn} · {speed}"),
                      (("deg", f"{deg}°"), ("turn", V.TURN[turn]), ("speed", V.SPEED_F[sp])),
                      ("preset.t_rotate", "Tourne jusqu'à sa pose en apparaissant, avec un léger rebond."),
                      [mv("rotate", s, "bounce", amount_in=V.TURN_SIGN[turn] * deg), fade_move(s)])

    L.family("spin", C, ("preset.fam_spin", "Tourbillons"),
             keywords=("tourbillon", "tourne", "vrille", "spin", "rotation", "tour", "zoom"))
    for turns, tlabel in ((1, ("preset.turn1", "1 tour")), (2, ("preset.turn2", "2 tours"))):
        for turn in ("cw", "ccw"):
            for sp in ("normal", "slow"):
                s = V.SPEED_S[sp] * (1.0 + 0.4 * (turns - 1))
                L.add(f"spin.{turns}.{turn}.{sp}", ("preset.n_spin", "Tourbillon · {turns} · {turn} · {speed}"),
                      (("turns", tlabel), ("turn", V.TURN[turn]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_spin", "Surgit d'un point en tournant sur lui-même."),
                      [mv("rotate", s, "sharp", amount_in=V.TURN_SIGN[turn] * 360.0 * turns),
                       mv("zoom", s, "sharp", amount_in=0.05)])

    L.family("lean", C, ("preset.fam_lean", "Inclinaisons"),
             keywords=("inclinaison", "penche", "biais", "incline", "lean", "shear", "skew"))
    for ak, a in (("light", 0.3), ("medium", 0.6), ("strong", 1.0)):
        for side in ("left", "right"):
            for sp in ("fast", "normal"):
                s = V.SPEED_S[sp]
                L.add(f"lean.{ak}.{side}.{sp}", ("preset.n_lean", "Inclinaison {amount} {side} · {speed}"),
                      (("amount", V.AMOUNT_F[ak]), ("side", V.LEAN[side]), ("speed", V.SPEED_F[sp])),
                      ("preset.t_lean", "Arrive penché et se redresse en apparaissant."),
                      [mv("shear", s, "sharp", amount_in=V.LEAN_SIGN[side] * a), fade_move(s)])

    L.family("wipe", C, ("preset.fam_wipe", "Balayages"),
             keywords=("balayage", "devoile", "wipe", "masque", "revele", "volet", "rideau"))
    for d in V.DIRS:
        for sp in ("fast", "normal", "slow"):
            for st, (ci, co) in (("sharp", (("Exponential", "EasyOut"), ("Quadratic", "EasyIn"))),
                                 ("soft", (V.SOFT, V.SOFT))):
                s = V.SPEED_S[sp]
                L.add(f"wipe.{d}.{sp}.{st}", ("preset.n_wipe", "Balayage depuis {dir} · {speed} · {style}"),
                      (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_wipe2", "Se dévoile progressivement depuis un bord, puis se referme vers ce "
                                         "même bord."),
                      [Step("wipe", direction=d, t_in=T0, d_in=s, d_out=s, curve_in=ci, curve_out=co)])

    L.family("colorin", C, ("preset.fam_colorin", "Apparitions colorées"),
             keywords=("couleur", "teinte", "colore", "color", "tint", "ombre", "fondu"))
    for c in V.COLORS:
        for sp in ("fast", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"colorin.{c}.{sp}", ("preset.n_colorin", "Apparition colorée · {color} · {speed}"),
                  (("color", V.COLOR[c]), ("speed", V.SPEED_F[sp])),
                  ("preset.t_colorin", "Apparaît teinté de couleur, puis retrouve sa teinte."),
                  [fade_move(s * 2, d_out=s), Step("color", t_in=T0, d_in=s * 2, d_out=s, color_in=_rgba(c),
                                           curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN)])

    L.family("glitchin", C, ("preset.fam_glitchin", "Entrées glitchées"),
             keywords=("glitch", "bug", "numerique", "cyber", "parasite", "interference"))
    for ak, a in (("light", 0.2), ("medium", 0.4), ("strong", 0.8)):
        for sp in ("fast", "normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"glitchin.{ak}.{sp}", ("preset.n_glitchin", "Glitch d'entrée {amount} · {speed}"),
                  (("amount", V.AMOUNT_M[ak]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_glitchin", "Apparaît glitché, puis se stabilise."),
                  [Step("glitch", t_in=T0, d_in=s, d_out=s, amount_in=a, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   fade_move(s)])

    combos = (("spinin", ("preset.fam_spinin", "Arrivées en tournant"),
               ("preset.n_spinin", "Arrive en tournant depuis {dir} · {speed}"),
               ("preset.t_spinin", "Glisse depuis un bord en tournant, et se pose."),
               ("tourne", "roule", "glisse", "rotation", "spin", "roll")),
              ("grow", ("preset.fam_grow", "Glissés qui grandissent"),
               ("preset.n_grow", "Glisse et grandit depuis {dir} · {speed}"),
               ("preset.t_grow", "Glisse depuis un bord en grandissant jusqu'à sa taille."),
               ("glisse", "grandit", "zoom", "slide", "grow")),
              ("leanslide", ("preset.fam_leanslide", "Glissés penchés"),
               ("preset.n_leanslide", "Glissé penché depuis {dir} · {speed}"),
               ("preset.t_leanslide", "Glisse depuis un bord, penché par la vitesse, et se redresse."),
               ("glisse", "penche", "vitesse", "slide", "lean")))
    for key, flabel, nlabel, tlabel, kws in combos:
        L.family(f"combo.{key}", C, flabel, keywords=kws + ("combine", "combo"))
        for d in V.DIRS:
            for sp in ("normal", "slow"):
                s = V.SPEED_S[sp]
                if key == "spinin":
                    sign = -1.0 if d in ("left", "top") else 1.0
                    steps = [mv("slide", s, "sharp", direction=d), mv("rotate", s, "sharp", amount_in=sign * 20.0),
                             fade_move(s)]
                elif key == "grow":
                    steps = [mv("slide", s, "sharp", direction=d), mv("zoom", s, "sharp", amount_in=0.6),
                             fade_move(s)]
                elif key == "blurslide":
                    steps = [mv("slide", s, "soft", direction=d, direction_out=d, amount_in=120.0),
                             Step("focus", t_in=T0, d_in=s, d_out=s, amount_in=20.0, curve_in=V.QUAD_OUT,
                                  curve_out=V.QUAD_IN)]
                else:
                    sign = 1.0 if d in ("right", "bottom") else -1.0
                    steps = [mv("slide", s, "sharp", direction=d), mv("shear", s, "bounce", amount_in=sign * 0.4),
                             fade_move(s)]
                L.add(f"combo.{key}.{d}.{sp}", nlabel, (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])), tlabel, steps)


def _exits(L: _Lib) -> None:
    C = "exits"
    tip_alone = ("preset.t_exit_note", "Le calque est en place dès le début du cycle. Après une entrée posée avec "
                                       "« reste affiché », la sortie s'enchaîne.")
    L.family("out.slide", C, ("preset.fam_out_slide", "Sorties glissées"),
             keywords=("sortie", "part", "quitte", "glisse", "exit", "leave", "slide"))
    for d in V.DIRS:
        for sp in ("fast", "normal", "slow"):
            for st, curve in (("sharp", V.SHARP_OUT), ("recoil", V.BOUNCE_OUT)):
                L.add(f"out.slide.{d}.{sp}.{st}", ("preset.n_out_slide", "Part vers {dir} · {speed} · {style}"),
                      (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp]), ("style", V.STYLE_M[st])),
                      ("preset.t_out_slide", "Sort de l'image par un bord. {note}"),
                      [out("slide", V.SPEED_S[sp], curve, direction_out=d)], tip_kw=(("note", tip_alone),))

    L.family("out.fall", C, ("preset.fam_out_fall", "Chutes"),
             keywords=("sortie", "tombe", "chute", "gravite", "exit", "fall", "drop"))
    for turn in ("cw", "ccw"):
        for sp in ("normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"out.fall.{turn}.{sp}", ("preset.n_out_fall", "Tombe en tournant · {turn} · {speed}"),
                  (("turn", V.TURN[turn]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_fall", "Tombe hors de l'image en basculant. {note}"),
                  [out("slide", s, V.QUAD_IN, direction_out="bottom"),
                   out("rotate", s, V.QUAD_IN, amount_out=-V.TURN_SIGN[turn] * 25.0)], tip_kw=(("note", tip_alone),))

    L.family("out.vortex", C, ("preset.fam_out_vortex", "Aspirations"),
             keywords=("sortie", "aspire", "tourbillon", "vortex", "trou", "exit", "spin"))
    for turn in ("cw", "ccw"):
        for sp in ("fast", "normal"):
            s = V.SPEED_S[sp]
            L.add(f"out.vortex.{turn}.{sp}", ("preset.n_out_vortex", "Aspiré · {turn} · {speed}"),
                  (("turn", V.TURN[turn]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_vortex", "Disparaît en tournant, aspiré vers un point. {note}"),
                  [out("zoom", s, V.SHARP_OUT, amount_out=0.05),
                   out("rotate", s, V.SHARP_OUT, amount_out=-V.TURN_SIGN[turn] * 180.0)], tip_kw=(("note", tip_alone),))

    L.family("out.shrink", C, ("preset.fam_out_shrink", "Rétrécissements"),
             keywords=("sortie", "retrecit", "rapetisse", "disparait", "exit", "shrink"))
    for sp in ("fast", "normal", "slow"):
        L.add(f"out.shrink.{sp}", ("preset.n_out_shrink", "Rétrécit · {speed}"), (("speed", V.SPEED_M[sp]),),
              ("preset.t_out_shrink", "Rétrécit jusqu'à disparaître. {note}"),
              [out("zoom", V.SPEED_S[sp], V.BOUNCE_OUT, amount_out=0.05)], tip_kw=(("note", tip_alone),))

    L.family("out.burst", C, ("preset.fam_out_burst", "Explosions"),
             keywords=("sortie", "explose", "eclate", "souffle", "exit", "burst", "explode"))
    for sp in ("fast", "normal"):
        s = V.SPEED_S[sp]
        L.add(f"out.burst.{sp}", ("preset.n_out_burst", "Explose · {speed}"), (("speed", V.SPEED_M[sp]),),
              ("preset.t_out_burst", "Grossit d'un coup en s'effaçant. {note}"),
              [out("zoom", s, V.QUAD_OUT, amount_out=2.5), out("fade", s, V.QUAD_IN)], tip_kw=(("note", tip_alone),))
        L.add(f"out.burstglitch.{sp}", ("preset.n_out_burstglitch", "Explose en glitch · {speed}"),
              (("speed", V.SPEED_M[sp]),), ("preset.t_out_burstglitch", "Grossit d'un coup, glitché, en s'effaçant. "
                                                                        "{note}"),
              [out("zoom", s, V.QUAD_OUT, amount_out=2.5), out("fade", s, V.QUAD_IN),
               out("glitch", s, V.LINEAR, amount_out=0.7)], tip_kw=(("note", tip_alone),))

    L.family("out.fade", C, ("preset.fam_out_fade", "Extinctions"),
             keywords=("sortie", "eteint", "fondu", "disparait", "exit", "fade out"))
    for sp in ("flash", "fast", "normal", "slow", "vslow"):
        L.add(f"out.fade.{sp}", ("preset.n_out_fade", "S'éteint · {speed}"), (("speed", V.SPEED_M[sp]),),
              ("preset.t_out_fade", "Disparaît en fondu. {note}"),
              [out("fade", V.SPEED_S[sp], V.LINEAR)], tip_kw=(("note", tip_alone),))

    L.family("out.glitch", C, ("preset.fam_out_glitch", "Sorties en glitch"),
             keywords=("sortie", "glitch", "bug", "coupe", "signal", "exit"))
    for ak, a in (("medium", 0.4), ("strong", 0.8)):
        for sp in ("fast", "normal"):
            s = V.SPEED_S[sp]
            L.add(f"out.glitch.{ak}.{sp}", ("preset.n_out_glitch", "Disparaît en glitch · {amount} · {speed}"),
                  (("amount", V.AMOUNT_M[ak]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_glitch", "Se dérègle puis disparaît. {note}"),
                  [out("glitch", s, V.LINEAR, amount_out=a), out("fade", s, V.QUAD_IN)], tip_kw=(("note", tip_alone),))


    L.family("out.wipe", C, ("preset.fam_out_wipe", "Effacements"),
             keywords=("sortie", "efface", "balayage", "masque", "exit", "wipe"))
    for d in V.DIRS:
        for sp in ("fast", "normal"):
            L.add(f"out.wipe.{d}.{sp}", ("preset.n_out_wipe", "S'efface vers {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_wipe", "S'efface progressivement, comme un balayage de sortie. {note}"),
                  [out("wipe", V.SPEED_S[sp], V.QUAD_IN, direction_out=d)], tip_kw=(("note", tip_alone),))


def _loops(L: _Lib) -> None:
    C = "loops"
    note = ("preset.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")
    tempo3 = (("slow", 2.0), ("normal", 1.2), ("fast", 0.6))

    L.family("loop.pulse", C, ("preset.fam_loop_pulse", "Pulsations"),
             keywords=("boucle", "pulse", "pulsation", "respire", "zoom", "loop", "battement"))
    for ak, a in (("light", 0.04), ("medium", 0.08), ("strong", 0.15)):
        for tk, per in tempo3:
            L.add(f"loop.pulse.{ak}.{tk}", ("preset.n_loop_pulse", "Pulsation {amount} · {tempo}"),
                  (("amount", V.AMOUNT_F[ak]), ("tempo", V.TEMPO_F[tk])),
                  ("preset.t_loop_pulse", "Grossit et revient, en rythme. {note}"), tip_kw=(("note", note),),
                  make=lambda cycle, a=a, per=per: pulse("zoom", per, cycle, amount=1.0 + a))

    L.family("loop.heart", C, ("preset.fam_loop_heart", "Battements de cœur"),
             keywords=("boucle", "coeur", "battement", "heartbeat", "pulse", "loop"))
    for ak, a in (("light", 0.05), ("medium", 0.1), ("strong", 0.18)):
        for tk, per in (("slow", 1.6), ("fast", 1.0)):
            L.add(f"loop.heart.{ak}.{tk}", ("preset.n_loop_heart", "Battement de cœur {amount} · {tempo}"),
                  (("amount", V.AMOUNT_M[ak]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_loop_heart", "Deux battements rapprochés, puis un repos. {note}"), tip_kw=(("note", note),),
                  make=lambda cycle, a=a, per=per: heartbeat(a, per, cycle))

    L.family("loop.sway", C, ("preset.fam_loop_sway", "Balancements"),
             keywords=("boucle", "balance", "pendule", "oscille", "rotation", "sway", "swing", "loop"))
    for ak, a in (("light", 3.0), ("medium", 8.0), ("strong", 15.0)):
        for tk, per in (("slow", 3.0), ("normal", 2.0), ("fast", 1.2)):
            L.add(f"loop.sway.{ak}.{tk}", ("preset.n_loop_sway", "Balancement {amount} · {tempo}"),
                  (("amount", V.AMOUNT_M[ak]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_loop_sway", "Se balance de part et d'autre, comme un pendule. {note}"),
                  tip_kw=(("note", note),), make=lambda cycle, a=a, per=per: swing("rotate", a, per, cycle))

    L.family("loop.wobble", C, ("preset.fam_loop_wobble", "Oscillations"),
             keywords=("boucle", "oscille", "ondule", "penche", "gelatine", "wobble", "jelly", "loop"))
    for ak, a in (("light", 0.1), ("medium", 0.2), ("strong", 0.35)):
        for tk, per in (("slow", 2.4), ("normal", 1.4), ("fast", 0.8)):
            L.add(f"loop.wobble.{ak}.{tk}", ("preset.n_loop_wobble", "Oscillation {amount} · {tempo}"),
                  (("amount", V.AMOUNT_F[ak]), ("tempo", V.TEMPO_F[tk])),
                  ("preset.t_loop_wobble", "Penche d'un côté puis de l'autre, comme une gelée. {note}"),
                  tip_kw=(("note", note),), make=lambda cycle, a=a, per=per: swing("shear", a, per, cycle))

    L.family("loop.shake", C, ("preset.fam_loop_shake", "Tremblements"),
             keywords=("boucle", "tremble", "secoue", "vibre", "shake", "vibration", "loop"))
    for ak, a in (("light", 3.0), ("medium", 6.0), ("strong", 12.0)):
        for fk, every in (("rare", 2.0), ("often", 1.0)):
            def make(cycle, a=a, every=every):
                steps = []
                for t in _times(_span(cycle), every, 0.3, 5, first=0.1):
                    steps += shake_burst(t, a)
                return tuple(steps)
            L.add(f"loop.shake.{ak}.{fk}", ("preset.n_loop_shake", "Tremblement {amount} · {freq}"),
                  (("amount", V.AMOUNT_M[ak]), ("freq", V.FREQ[fk])),
                  ("preset.t_loop_shake", "Des salves de secousses, à intervalles réguliers. {note}"),
                  tip_kw=(("note", note),), make=make)
        L.add(f"loop.shake.{ak}.continuous", ("preset.n_loop_shake", "Tremblement {amount} · {freq}"),
              (("amount", V.AMOUNT_M[ak]), ("freq", V.FREQ["continuous"])),
              ("preset.t_loop_shake_cont", "Tremble sans arrêt, sur tout le cycle. Plus le cycle est long, plus "
                                           "le tremblement est lent. {note}"),
              tip_kw=(("note", note),), make=lambda cycle, a=a: shake_loop(cycle, a))

    L.family("loop.float", C, ("preset.fam_loop_float", "Flottements"),
             keywords=("boucle", "flotte", "plane", "monte", "descend", "float", "hover", "loop"))
    for ak, a in (("light", 6.0), ("medium", 12.0), ("strong", 24.0)):
        for tk, per in (("slow", 3.0), ("normal", 2.0)):
            L.add(f"loop.float.{ak}.{tk}", ("preset.n_loop_float", "Flottement {amount} · {tempo}"),
                  (("amount", V.AMOUNT_M[ak]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_loop_float", "Monte et descend doucement, comme en apesanteur. {note}"),
                  tip_kw=(("note", note),),
                  make=lambda cycle, a=a, per=per: swing("slide", a, per, cycle, dirs=("top", "bottom")))

    rub_tempo = {"smooth": (("slow", 0.8), ("normal", 0.5), ("fast", 0.3)),
                 "jerky": (("slow", 1.6), ("normal", 1.0), ("fast", 0.6))}
    for axis, dirs, flabel, nlabel in (
            ("h", ("left", "right"), ("preset.fam_loop_rub_h", "Frottements gauche-droite"),
             ("preset.n_loop_rub_h", "Frottement gauche-droite {mode} · {amount} · {tempo}")),
            ("v", ("top", "bottom"), ("preset.fam_loop_rub_v", "Frottements haut-bas"),
             ("preset.n_loop_rub_v", "Frottement haut-bas {mode} · {amount} · {tempo}"))):
        L.family(f"loop.rub.{axis}", C, flabel,
                 keywords=("boucle", "frotte", "frottement", "va-et-vient", "saccade", "secoue", "rub", "scrub", "loop"))
        for mode in ("smooth", "jerky"):
            for ak, a in (("light", 4.0), ("medium", 10.0), ("strong", 20.0)):
                for tk, per in rub_tempo[mode]:
                    if mode == "smooth":
                        make = (lambda cycle, a=a, per=per, dirs=dirs: swing("slide", a, per, cycle, dirs=dirs))
                        tip = ("preset.t_loop_rub_smooth", "Va-et-vient court et régulier, comme un frottement. {note}")
                    else:
                        make = (lambda cycle, a=a, per=per, dirs=dirs: jerk("slide", a, per, cycle, dirs=dirs))
                        tip = ("preset.t_loop_rub_jerky", "Va-et-vient par à-coups : un coup sec, un arrêt, un coup "
                                                          "sec dans l'autre sens. {note}")
                    L.add(f"loop.rub.{axis}.{mode}.{ak}.{tk}", nlabel,
                          (("mode", V.RUB_MODE[mode]), ("amount", V.AMOUNT_M[ak]), ("tempo", V.TEMPO_M[tk])),
                          tip, tip_kw=(("note", note),), make=make)

    L.family("loop.spin", C, ("preset.fam_loop_spin", "Rotations continues"),
             keywords=("boucle", "tourne", "rotation", "continue", "roue", "spin", "loop"))
    for turn in ("cw", "ccw"):
        for tk, per in (("slow", 6.0), ("normal", 3.0), ("fast", 1.5)):
            def make(cycle, turn=turn, per=per):
                n, p = _grid(_span(cycle), per, 1)
                b = _bounds(0.0, p, n)
                return tuple(Step("rotate", t_in=b[k], d_in=r4(b[k + 1] - b[k]), never=True,
                                  amount_in=V.TURN_SIGN[turn] * 360.0, curve_in=V.LINEAR) for k in range(n))
            L.add(f"loop.spin.{turn}.{tk}", ("preset.n_loop_spin", "Rotation continue · {turn} · {tempo}"),
                  (("turn", V.TURN[turn]), ("tempo", V.TEMPO_F[tk])),
                  ("preset.t_loop_spin", "Tourne sans s'arrêter, d'un nombre entier de tours par cycle. {note}"),
                  tip_kw=(("note", note),), make=make)

    L.family("loop.blink", C, ("preset.fam_loop_blink", "Clignotements"),
             keywords=("boucle", "clignote", "flash", "intermittent", "blink", "loop"))
    for st in ("sharp", "soft"):
        for tk, per in (("slow", 1.0), ("normal", 0.5), ("fast", 0.25)):
            def make(cycle, st=st, per=per):
                n, p = _grid(_span(cycle), per, 1)
                f = min(0.04, p / 4) if st == "sharp" else p / 4
                curve = V.LINEAR if st == "sharp" else V.SOFT
                steps = []
                for k in range(n):
                    t0, mid = r4(k * p), r4(k * p + p / 2)
                    steps.append(Step("fade", t_in=t0, d_in=r4(f), t_out=mid, d_out=r4(f), curve_in=curve,
                                      curve_out=curve))
                return tuple(steps)
            L.add(f"loop.blink.{st}.{tk}", ("preset.n_loop_blink", "Clignotement {style} · {tempo}"),
                  (("style", V.STYLE_M[st]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_loop_blink", "S'allume et s'éteint en rythme. {note}"), tip_kw=(("note", note),),
                  make=make)

    L.family("loop.glitch", C, ("preset.fam_loop_glitch", "Glitchs en boucle"),
             keywords=("boucle", "glitch", "bug", "parasite", "instable", "loop"))
    for ak, a in (("light", 0.15), ("medium", 0.3), ("strong", 0.6)):
        for fk, every in (("rare", 3.0), ("often", 1.0)):
            def make(cycle, a=a, every=every):
                steps = []
                for t in _times(_span(cycle), every, 0.35, 4, first=0.2):
                    steps += glitch_burst(t, a)
                return tuple(steps)
            L.add(f"loop.glitch.{ak}.{fk}", ("preset.n_loop_glitch", "Glitch en boucle {amount} · {freq}"),
                  (("amount", V.AMOUNT_M[ak]), ("freq", V.FREQ[fk])),
                  ("preset.t_loop_glitch", "De brèves secousses de glitch, à intervalles réguliers. {note}"),
                  tip_kw=(("note", note),), make=make)

    L.family("loop.sheen", C, ("preset.fam_loop_sheen", "Reflets réguliers"),
             keywords=("boucle", "reflet", "brille", "lumiere", "eclat", "sheen", "shine", "loop"))
    every_l = {2: ("preset.every2", "toutes les 2 s"), 3: ("preset.every3", "toutes les 3 s"),
               5: ("preset.every5", "toutes les 5 s")}
    for ak, a, alabel in (("soft", 0.3, ("preset.am_discreet", "discret")),
                          ("bright", 0.8, ("preset.am_bright", "éclatant"))):
        for every, elabel in every_l.items():
            def make(cycle, a=a, every=every):
                d = min(1.2, every * 0.6)
                return tuple(sheen_pass(t, d, a) for t in _times(_span(cycle), every, d, 1, first=0.5))
            L.add(f"loop.sheen.{ak}.{every}", ("preset.n_loop_sheen", "Reflet régulier {amount} · {every}"),
                  (("amount", alabel), ("every", elabel)),
                  ("preset.t_loop_sheen", "Un reflet traverse le calque à intervalles réguliers. {note}"),
                  tip_kw=(("note", note),), make=make)

    L.family("loop.colorpulse", C, ("preset.fam_loop_colorpulse", "Couleurs pulsées"),
             keywords=("boucle", "couleur", "pulse", "teinte", "ambiance", "color", "loop"))
    for c in ("red", "orange", "green", "cyan", "blue", "magenta"):
        for tk, per in (("slow", 2.0), ("fast", 1.0)):
            L.add(f"loop.colorpulse.{c}.{tk}", ("preset.n_loop_colorpulse", "Couleur pulsée · {color} · {tempo}"),
                  (("color", V.COLOR[c]), ("tempo", V.TEMPO_F[tk])),
                  ("preset.t_loop_colorpulse", "Se teinte et revient à sa couleur, en rythme. {note}"),
                  tip_kw=(("note", note),), make=lambda cycle, c=c, per=per: pulse("color", per, cycle, color=_rgba(c)))

    L.family("loop.breath", C, ("preset.fam_loop_breath", "Respirations"),
             keywords=("boucle", "respire", "assombrit", "lent", "calme", "breathe", "loop"))
    for ak, g in (("light", GRAY_LIGHT), ("deep", GRAY_DEEP)):
        for tk, per in (("slow", 4.0), ("normal", 2.5)):
            L.add(f"loop.breath.{ak}.{tk}", ("preset.n_loop_breath", "Respiration {amount} · {tempo}"),
                  (("amount", V.AMOUNT_F[ak]), ("tempo", V.TEMPO_F[tk])),
                  ("preset.t_loop_breath", "S'assombrit doucement et revient, comme une respiration. {note}"),
                  tip_kw=(("note", note),), make=lambda cycle, g=g, per=per: pulse("color", per, cycle, color=g))


PATTERNS = {"short": [(0.06, 0.15)],
            "classic": [(0.05, 0.1), (0.05, 0.2)],
            "hard": [(0.04, 0.1), (0.08, 0.3), (0.04, 0.06), (0.12, 0.4)]}
PATTERN_LABEL = {"short": ("preset.pat_short", "court"), "classic": ("preset.pat_classic", "classique"),
                 "hard": ("preset.pat_hard", "laborieux")}


def _lights(L: _Lib) -> None:
    C = "lights"
    L.family("neon.on", C, ("preset.fam_neon_on", "Allumages"),
             keywords=("neon", "allume", "clignote", "enseigne", "lumiere", "flicker", "switch"))
    for pk, pat in PATTERNS.items():
        for sk, factor, slabel in (("brisk", 1.0, ("preset.sp_brisk", "vif")), ("slow", 2.0, V.SPEED_M["slow"])):
            L.add(f"neon.on.{pk}.{sk}", ("preset.n_neon_on", "Allumage {pattern} · {speed}"),
                  (("pattern", PATTERN_LABEL[pk]), ("speed", slabel)),
                  ("preset.t_neon_on", "S'allume comme un néon : quelques éclairs, puis il reste allumé."),
                  flicker(pat, factor))

    drops = {"light": [1.6], "medium": [1.5, 1.75, 2.3], "strong": [1.4, 1.55, 1.7, 2.0, 2.15]}
    L.family("neon.fail", C, ("preset.fam_neon_fail", "Néons défaillants"),
             keywords=("neon", "defaillant", "grésille", "panne", "coupe", "flicker", "broken"))
    for ak, ds in drops.items():
        L.add(f"neon.fail.{ak}", ("preset.n_neon_fail", "Néon défaillant · {amount}"), (("amount", V.AMOUNT_M[ak]),),
              ("preset.t_neon_fail", "S'allume, puis grésille : de brèves coupures après l'entrée."), failing(ds))

    L.family("light.sheen", C, ("preset.fam_light_sheen", "Reflets"),
             keywords=("reflet", "brille", "lumiere", "eclat", "vitre", "sheen", "shine"))
    for ak, a, alabel in (("soft", 0.3, ("preset.am_discreet", "discret")), ("medium", 0.6, ("preset.am_frank", "franc")),
                          ("bright", 1.0, ("preset.am_bright", "éclatant"))):
        for d in ("left", "right"):
            for sp, dur in (("fast", 0.8), ("normal", 1.5), ("slow", 2.5)):
                L.add(f"light.sheen.{ak}.{d}.{sp}", ("preset.n_light_sheen", "Reflet {amount} depuis {dir} · {speed}"),
                      (("amount", alabel), ("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_light_sheen", "Un reflet traverse le calque une fois par cycle."),
                      [sheen_pass(0.8, dur, a, d)])


def _cyber(L: _Lib) -> None:
    C = "cyber"
    L.family("cyber.corrupt", C, ("preset.fam_cyber_corrupt", "Signaux corrompus"),
             keywords=("glitch", "corrompu", "signal", "bug", "cyber", "pirate", "corrupt"))
    for c in ("red", "cyan", "green", "magenta"):
        for ak, g, sh in (("moderate", 0.35, 0.25), ("strong", 0.75, 0.5)):
            L.add(f"cyber.corrupt.{c}.{ak}", ("preset.n_cyber_corrupt", "Signal corrompu · {color} · {amount}"),
                  (("color", V.COLOR[c]), ("amount", V.AMOUNT_M[ak])),
                  ("preset.t_cyber_corrupt", "Arrive en glitch, penché et teinté, puis se stabilise."),
                  [Step("glitch", d_in=0.45, d_out=0.45, amount_in=g, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   Step("shear", d_in=0.45, d_out=0.45, amount_in=sh),
                   Step("color", d_in=0.45, d_out=0.45, color_in=_rgba(c)), fade_move(0.45)])

    L.family("cyber.holo", C, ("preset.fam_cyber_holo", "Hologrammes"),
             keywords=("hologramme", "holo", "projection", "cyber", "futur", "hologram"))
    for c in ("cyan", "blue", "green", "purple", "magenta"):
        base = [fade_move(0.6), Step("glitch", d_in=0.4, d_out=0.4, amount_in=0.2, curve_in=V.LINEAR, curve_out=V.LINEAR),
                Step("color", d_in=0.6, d_out=0.6, color_in=_rgba(c)), sheen_pass(1.2, 1.4, 0.4)]
        L.add(f"cyber.holo.{c}", ("preset.n_cyber_holo", "Hologramme · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_cyber_holo", "Apparaît comme un hologramme : fondu, glitch, teinte, puis un reflet."), base)
        L.add(f"cyber.holounstable.{c}", ("preset.n_cyber_holounstable", "Hologramme instable · {color}"),
              (("color", V.COLOR[c]),),
              ("preset.t_cyber_holounstable", "Un hologramme qui saute encore deux fois après son arrivée."),
              base + list(glitch_burst(1.8, 0.35)))

    L.family("cyber.jam", C, ("preset.fam_cyber_jam", "Brouillages"),
             keywords=("brouillage", "interference", "parasite", "glitch", "tremble", "jam", "noise"))
    for ak, g, px in (("light", 0.15, 3.0), ("medium", 0.3, 6.0), ("strong", 0.6, 12.0)):
        L.add(f"cyber.jam.{ak}", ("preset.n_cyber_jam", "Brouillage {amount}"), (("amount", V.AMOUNT_M[ak]),),
              ("preset.t_cyber_jam", "Apparaît, puis le signal se brouille : glitch et secousses."),
              [fade(0.3), *glitch_burst(1.2, g), *glitch_burst(2.0, g * 0.7), *shake_burst(1.2, px)])

    L.family("cyber.hack", C, ("preset.fam_cyber_hack", "Piratages"),
             keywords=("piratage", "hack", "terminal", "code", "vert", "cyber", "glitch"))
    for d in V.DIRS:
        L.add(f"cyber.hack.{d}", ("preset.n_cyber_hack", "Piratage depuis {dir}"), (("dir", V.DIR[d]),),
              ("preset.t_cyber_hack", "Se dévoile en vert, glitché, comme un écran piraté."),
              [Step("wipe", direction=d, d_in=0.6, d_out=0.6, curve_in=V.LINEAR, curve_out=V.LINEAR),
               Step("glitch", d_in=0.6, d_out=0.6, amount_in=0.5, curve_in=V.LINEAR, curve_out=V.LINEAR),
               Step("color", d_in=0.8, d_out=0.8, color_in=_rgba("green"))])

    L.family("cyber.transmit", C, ("preset.fam_cyber_transmit", "Transmissions"),
             keywords=("transmission", "message", "scan", "ecran", "signal", "cyber", "broadcast"))
    for c in ("cyan", "green"):
        for sp, s in (("fast", 0.4), ("slow", 1.0)):
            L.add(f"cyber.transmit.{c}.{sp}", ("preset.n_cyber_transmit", "Transmission · {color} · {speed}"),
                  (("color", V.COLOR[c]), ("speed", V.SPEED_F[sp])),
                  ("preset.t_cyber_transmit", "Arrive ligne par ligne depuis le haut, teinté et parasité."),
                  [Step("wipe", direction="top", d_in=s, d_out=s, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   Step("glitch", d_in=s, d_out=s, amount_in=0.3, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   Step("color", d_in=r4(s * 1.5), d_out=s, color_in=_rgba(c))])

    L.family("cyber.jump", C, ("preset.fam_cyber_jump", "Écrans qui sautent"),
             keywords=("saute", "ecran", "image", "decroche", "glitch", "jump", "vhs"))
    for ak, px, g in (("light", 8.0, 0.15), ("medium", 16.0, 0.3), ("strong", 32.0, 0.6)):
        steps = [fade(0.2)]
        for t in (1.0, 1.5, 2.1):
            steps += blip("slide", t, 0.02, 0.04, 0.02, amount=px, direction="top", curve_up=V.LINEAR,
                          curve_down=V.LINEAR)
            steps += blip("glitch", t, 0.02, 0.04, 0.06, amount=g, curve_up=V.LINEAR, curve_down=V.LINEAR)
        L.add(f"cyber.jump.{ak}", ("preset.n_cyber_jump", "Écran qui saute · {amount}"), (("amount", V.AMOUNT_M[ak]),),
              ("preset.t_cyber_jump", "Apparaît, puis l'image saute trois fois, comme une vieille cassette."), steps)

    L.family("cyber.bug", C, ("preset.fam_cyber_bug", "Bugs d'affichage"),
             keywords=("bug", "affichage", "erreur", "glitch", "penche", "couleur", "error"))
    for ak, sh, c in (("light", 0.15, "cyan"), ("medium", 0.3, "magenta"), ("strong", 0.6, "red")):
        steps = [fade(0.2)]
        for t in (1.2, 1.9):
            steps += blip("shear", t, 0.03, 0.05, 0.04, amount=sh, curve_up=V.LINEAR, curve_down=V.LINEAR)
            steps += blip("color", t, 0.02, 0.08, 0.05, color=_rgba(c), curve_up=V.LINEAR, curve_down=V.LINEAR)
        L.add(f"cyber.bug.{ak}", ("preset.n_cyber_bug", "Bug d'affichage · {amount}"), (("amount", V.AMOUNT_M[ak]),),
              ("preset.t_cyber_bug", "Apparaît, puis l'affichage se dérègle deux fois : penché et teinté."), steps)

    L.family("cyber.lost", C, ("preset.fam_cyber_lost", "Signaux perdus"),
             keywords=("sortie", "signal", "perdu", "coupe", "glitch", "lost", "exit"))
    for c in ("red", "cyan", "green"):
        L.add(f"cyber.lost.{c}", ("preset.n_cyber_lost", "Signal perdu · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_cyber_lost", "Sortie : le signal se dérègle, se teinte et se coupe. Le calque est en place "
                                      "dès le début du cycle."),
              [out("glitch", 0.5, V.LINEAR, amount_out=0.6), out("color", 0.5, V.QUAD_IN, color_out=_rgba(c)),
               out("fade", 0.5, ("Qubic", "EasyIn"))])

    L.family("cyber.boot", C, ("preset.fam_cyber_boot", "Démarrages"),
             keywords=("demarrage", "boot", "systeme", "ecran", "allumage", "terminal", "cyber"))
    for c in ("green", "cyan"):
        L.add(f"cyber.boot.{c}", ("preset.n_cyber_boot", "Démarrage système · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_cyber_boot2", "S'affiche comme un écran qui démarre : balayage, parasites et teinte."),
              [Step("wipe", direction="top", d_in=0.3, d_out=0.3, curve_in=V.LINEAR, curve_out=V.LINEAR),
               Step("glitch", d_in=0.5, d_out=0.3, amount_in=0.25, curve_in=V.LINEAR, curve_out=V.LINEAR),
               Step("color", d_in=0.8, d_out=0.3, color_in=_rgba(c))])


def _reveals(L: _Lib) -> None:
    C = "reveals"
    L.family("reveal.curtain", C, ("preset.fam_reveal_curtain", "Rideaux"),
             keywords=("rideau", "devoile", "revele", "balayage", "glisse", "curtain", "reveal"))
    for d in V.DIRS:
        for sp in ("normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"reveal.curtain.{d}.{sp}", ("preset.n_reveal_curtain", "Rideau depuis {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_reveal_curtain", "Se dévoile en glissant un peu, comme un rideau qu'on tire."),
                  [Step("wipe", direction=d, d_in=s, d_out=s, curve_in=V.SOFT, curve_out=V.SOFT),
                   mv("slide", s, "soft", direction=d, direction_out=d, amount_in=40.0)])

    L.family("reveal.shutter", C, ("preset.fam_reveal_shutter", "Volets"),
             keywords=("volet", "devoile", "revele", "balayage", "zoom", "shutter", "reveal"))
    for d in V.DIRS:
        for sp in ("normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"reveal.shutter.{d}.{sp}", ("preset.n_reveal_shutter", "Volet depuis {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_reveal_shutter", "Se dévoile en reculant légèrement, comme un volet qui s'ouvre."),
                  [Step("wipe", direction=d, d_in=s, d_out=s, curve_in=("Exponential", "EasyOut"),
                        curve_out=V.QUAD_IN),
                   Step("zoom", d_in=s, d_out=s, amount_in=1.1, curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN),
                   fade_move(s)])

    L.family("reveal.scan", C, ("preset.fam_reveal_scan", "Scanners"),
             keywords=("scanner", "scan", "analyse", "balayage", "reflet", "laser", "reveal"))
    for d in ("top", "bottom"):
        for c in ("cyan", "green", "red"):
            L.add(f"reveal.scan.{d}.{c}", ("preset.n_reveal_scan", "Scanner depuis {dir} · {color}"),
                  (("dir", V.DIR[d]), ("color", V.COLOR[c])),
                  ("preset.t_reveal_scan", "Apparaît ligne par ligne, teinté, puis un reflet le parcourt."),
                  [Step("wipe", direction=d, d_in=0.8, d_out=0.5, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   Step("color", d_in=1.0, d_out=0.5, color_in=_rgba(c)), sheen_pass(1.2, 1.0, 0.4)])


    L.family("reveal.shine", C, ("preset.fam_reveal_shine", "Dévoilements lumineux"),
             keywords=("devoile", "reflet", "brille", "revele", "lumiere", "reveal", "shine"))
    for d in V.DIRS:
        L.add(f"reveal.shine.{d}", ("preset.n_reveal_shine", "Dévoilement lumineux depuis {dir}"), (("dir", V.DIR[d]),),
              ("preset.t_reveal_shine", "Se dévoile depuis un bord, puis un reflet appuyé le traverse."),
              [Step("wipe", direction=d, d_in=0.6, d_out=0.6, curve_in=("Exponential", "EasyOut"), curve_out=V.QUAD_IN),
               sheen_pass(1.0, 1.2, 0.5, "right" if d == "right" else "left")])


SHIFTS = (("red", "blue"), ("blue", "red"), ("cyan", "magenta"), ("magenta", "cyan"), ("orange", "purple"),
          ("purple", "orange"), ("yellow", "blue"), ("blue", "yellow"), ("green", "magenta"), ("magenta", "green"),
          ("red", "yellow"), ("yellow", "red"), ("cyan", "orange"), ("orange", "cyan"), ("pink", "cyan"),
          ("cyan", "pink"), ("black", "red"), ("red", "black"), ("black", "cyan"), ("cyan", "black"))


def _colors(L: _Lib) -> None:
    C = "colors"
    note = ("preset.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")
    L.family("color.shift", C, ("preset.fam_color_shift", "Virages de couleur"),
             keywords=("couleur", "virage", "teinte", "change", "color", "shift", "tint"))
    for a, b in SHIFTS:
        L.add(f"color.shift.{a}.{b}", ("preset.n_color_shift", "Virage · {a} → {b}"),
              (("a", V.COLOR[a]), ("b", V.COLOR[b])),
              ("preset.t_color_shift2", "Passe de la première couleur à la sienne, puis à la seconde, et revient : "
                                        "une boucle de couleur, sans saut. {note}"),
              tip_kw=(("note", note),), make=lambda cycle, a=a, b=b: shift_loop(_rgba(a), _rgba(b), cycle))

    L.family("color.mood", C, ("preset.fam_color_mood", "Ambiances"),
             keywords=("ambiance", "chaud", "froid", "couleur", "teinte", "mood", "warm", "cold"))
    for c in ("orange", "red", "yellow", "pink"):
        L.add(f"color.warm.{c}", ("preset.n_color_warm", "Ambiance chaude · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_color_mood", "Sort très lentement d'une teinte, comme une lumière qui change."),
              [Step("color", d_in=1.8, d_out=1.8, color_in=_rgba(c), curve_in=V.SOFT, curve_out=V.SOFT)])
    for c in ("cyan", "blue", "purple", "green"):
        L.add(f"color.cold.{c}", ("preset.n_color_cold", "Ambiance froide · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_color_mood", "Sort très lentement d'une teinte, comme une lumière qui change."),
              [Step("color", d_in=1.8, d_out=1.8, color_in=_rgba(c), curve_in=V.SOFT, curve_out=V.SOFT)])

    L.family("color.flash", C, ("preset.fam_color_flash", "Éclats de couleur"),
             keywords=("eclat", "flash", "couleur", "teinte", "vif", "color"))
    for c in ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "magenta"):
        L.add(f"color.flash.{c}", ("preset.n_color_flash", "Éclat de couleur · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_color_flash", "Un éclat de couleur bref à l'arrivée et au départ."),
              [Step("color", d_in=0.15, d_out=0.15, color_in=_rgba(c), curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN)])


CORRECTIONS = (("bw", ("preset.n_style_bw", "Noir et blanc"), (("saturation", 0.0),)),
               ("desat", ("preset.n_style_desat", "Désaturé"), (("saturation", 0.5),)),
               ("sat", ("preset.n_style_sat", "Saturé"), (("saturation", 1.6),)),
               ("contrast", ("preset.n_style_contrast", "Contrasté"), (("contrast", 1.5),)),
               ("soft", ("preset.n_style_soft", "Adouci"), (("contrast", 0.7),)),
               ("dark", ("preset.n_style_dark", "Assombri"), (("brightness", 0.6),)),
               ("bright", ("preset.n_style_bright", "Éclairci"), (("brightness", 1.3),)),
               ("vintage", ("preset.n_style_vintage", "Vintage"),
                (("saturation", 0.6), ("contrast", 0.85), ("brightness", 1.1))))
def _styles(L: _Lib) -> None:
    C = "styles"
    L.family("style.correct", C, ("preset.fam_style_correct", "Corrections"),
             keywords=("correction", "couleur", "luminosite", "contraste", "saturation", "fixe", "style", "filtre"))
    for key, label, params in CORRECTIONS:
        L.add(f"style.correct.{key}", label, (),
              ("preset.t_style_correct", "Une correction de couleur fixe : luminosité, contraste, saturation."),
              statics=(("correct", params),))

    L.family("style.fill", C, ("preset.fam_style_fill", "Remplissages"),
             keywords=("remplissage", "couleur", "teinte", "aplat", "fill", "fixe", "style"))
    for c in V.COLORS:
        L.add(f"style.fill.{c}", ("preset.n_style_fill", "Remplissage · {color}"), (("color", V.COLOR[c]),),
              ("preset.t_style_fill", "Recouvre l'image d'une couleur, à moitié, sans animation."),
              statics=(("fill", (("color", _rgba(c)), ("amount", 0.5))),))


def generate() -> tuple[list[Family], list[Recipe]]:
    L = _Lib()
    for part in (_entries, _exits, _loops, _lights, _cyber, _reveals, _colors, _styles):
        part(L)
    return L.families, L.recipes
