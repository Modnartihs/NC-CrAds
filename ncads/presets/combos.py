from __future__ import annotations

from ..recipes import Recipe, Step
from . import vocab as V
from .families import (CORRECTIONS, PATTERNS, Family, _Lib, _bounds, _grid, _rgba, _span, _times, blip, failing,
                       fade_move, flicker, glitch_burst, out, r4, swing)
from .specials import ARC_SIDES, ARC_SIGN

LEAN_INTO = {"right": -1.0, "left": 1.0, "top": 1.0, "bottom": -1.0}


def _arc_in(d: str, d_in: float, d_out: float, angle: float, **kw) -> Step:
    return Step("arc", direction=d, d_in=d_in, d_out=d_out, amount_in=angle, curve_in=V.SINE_OUT,
                curve_out=V.SINE_IN, **kw)


def _spin(turn: str, per: float, cycle) -> list[Step]:
    n, p = _grid(_span(cycle), per, 1)
    b = _bounds(0.0, p, n)
    return [Step("rotate", t_in=b[k], d_in=r4(b[k + 1] - b[k]), never=True, amount_in=V.TURN_SIGN[turn] * 360.0,
                 curve_in=V.LINEAR) for k in range(n)]


def _pulse(per: float, cycle, color, start: float = 0.0) -> list[Step]:
    n, p = _grid(_span(cycle) - start, per, 1)
    b = _bounds(start, p / 2, 2 * n)
    return [Step("color", t_in=b[2 * k], d_in=r4(b[2 * k + 1] - b[2 * k]), t_out=b[2 * k + 1],
                 d_out=r4(b[2 * k + 2] - b[2 * k + 1]), color_in=color, color_out=color, curve_in=V.SOFT,
                 curve_out=V.SOFT) for k in range(n)]


def _exits(L: _Lib) -> None:
    C = "exits"
    note = (("note", ("preset.t_exit_note", "Le calque est en place dès le début du cycle. Après une entrée posée "
                                            "avec « reste affiché », la sortie s'enchaîne.")),)
    L.family("out.lean", C, ("preset.fam_out_lean", "Départs penchés"),
             keywords=("sortie", "penche", "file", "vitesse", "glisse", "exit", "lean"))
    for d in ("left", "right"):
        for ak, a in (("light", 0.3), ("strong", 0.6)):
            for sp in ("fast", "normal", "slow"):
                s = V.SPEED_S[sp]
                L.add(f"out.lean.{d}.{ak}.{sp}", ("preset.n_out_lean", "Part penché vers {dir} · {amount} · {speed}"),
                      (("dir", V.DIR[d]), ("amount", V.AMOUNT_M[ak]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_out_lean", "File hors de l'image en penchant dans le sens de la course. {note}"),
                      [out("slide", s, V.SHARP_OUT, direction_out=d),
                       out("shear", s, V.QUAD_IN, amount_out=LEAN_INTO[d] * a)], tip_kw=note)

    L.family("out.arc", C, ("preset.fam_out_arc", "Départs en diagonale"),
             keywords=("sortie", "diagonale", "courbe", "arc", "part", "exit"))
    for d in V.DIRS:
        for side in ARC_SIDES[d]:
            for sp in ("normal", "slow"):
                L.add(f"out.arc.{d}.{side}.{sp}", ("preset.n_out_arc", "Part en diagonale vers {dir} · par {side} · "
                                                                      "{speed}"),
                      (("dir", V.DIR[d]), ("side", V.DIR[side]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_out_arc", "Quitte l'image par un bord en suivant une courbe. {note}"),
                      [out("arc", V.SPEED_S[sp] * 1.4, V.QUAD_IN, direction_out=d,
                           amount_out=ARC_SIGN[side] * 90.0)], tip_kw=note)

    L.family("out.tint", C, ("preset.fam_out_tint", "Extinctions colorées"),
             keywords=("sortie", "eteint", "couleur", "teinte", "fondu", "exit", "color"))
    for c in ("red", "orange", "green", "cyan", "blue", "purple", "magenta", "pink"):
        for sp in ("normal", "slow"):
            s = V.SPEED_S[sp]
            L.add(f"out.tint.{c}.{sp}", ("preset.n_out_tint", "S'éteint en couleur · {color} · {speed}"),
                  (("color", V.COLOR[c]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_tint", "Vire à la couleur, puis s'éteint. {note}"),
                  [out("color", s, V.QUAD_OUT, color_out=_rgba(c)), out("fade", s, ("Qubic", "EasyIn"))], tip_kw=note)

    L.family("out.glitchtint", C, ("preset.fam_out_glitchtint", "Sorties en glitch coloré"),
             keywords=("sortie", "glitch", "couleur", "bug", "signal", "exit", "cyber"))
    for c in ("cyan", "magenta", "red", "green"):
        for sp, s in (("fast", 0.3), ("slow", 0.9)):
            L.add(f"out.glitchtint.{c}.{sp}", ("preset.n_out_glitchtint", "Disparaît en glitch coloré · {color} · "
                                                                         "{speed}"),
                  (("color", V.COLOR[c]), ("speed", V.SPEED_M[sp])),
                  ("preset.t_out_glitchtint", "Se dérègle en se teintant, puis disparaît. {note}"),
                  [out("glitch", s, V.LINEAR, amount_out=0.35), out("color", s, V.QUAD_OUT, color_out=_rgba(c)),
                   out("fade", s, ("Qubic", "EasyIn"))], tip_kw=note)

    L.family("out.tumble", C, ("preset.fam_out_tumble", "Culbutes"),
             keywords=("sortie", "culbute", "tombe", "bascule", "tourne", "penche", "exit", "tumble"))
    for d in ("bottom", "left", "right"):
        for turn in ("cw", "ccw"):
            for sp in ("normal", "slow"):
                s = V.SPEED_S[sp]
                L.add(f"out.tumble.{d}.{turn}.{sp}", ("preset.n_out_tumble", "Culbute vers {dir} · {turn} · {speed}"),
                      (("dir", V.DIR[d]), ("turn", V.TURN[turn]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_out_tumble", "Bascule en tournant et en se tordant, puis tombe hors de l'image. "
                                              "{note}"),
                      [out("slide", s, V.QUAD_IN, direction_out=d),
                       out("rotate", s, V.QUAD_IN, amount_out=-V.TURN_SIGN[turn] * 90.0),
                       out("shear", s, V.QUAD_IN, amount_out=-V.TURN_SIGN[turn] * 0.3)], tip_kw=note)


def _entries(L: _Lib) -> None:
    C = "entries"
    L.family("arcback", C, ("preset.fam_arcback", "Diagonales aller-retour"),
             keywords=("diagonale", "arc", "courbe", "aller-retour", "revient", "retour", "entree"))
    for d in V.DIRS:
        for side in ARC_SIDES[d]:
            for sp, s in (("normal", 0.9), ("slow", 1.4)):
                L.add(f"arcback.{d}.{side}.{sp}", ("preset.n_arcback", "Diagonale aller-retour depuis {dir} · par "
                                                                      "{side} · {speed}"),
                      (("dir", V.DIR[d]), ("side", V.DIR[side]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_arcback", "Arrive en diagonale courbe, puis repart par le même chemin."),
                      [_arc_in(d, s, r4(s * 0.8), ARC_SIGN[side] * 90.0, direction_out=d),
                       fade_move(s, d_out=r4(s * 0.8))])

    L.family("arcstay", C, ("preset.fam_arcstay", "Diagonales qui se posent"),
             keywords=("diagonale", "arc", "courbe", "reste", "pose", "entree", "arrive"))
    for d in V.DIRS:
        for side in ARC_SIDES[d]:
            for sp, s in (("normal", 0.9), ("slow", 1.4)):
                L.add(f"arcstay.{d}.{side}.{sp}", ("preset.n_arcstay", "Diagonale qui se pose depuis {dir} · par "
                                                                      "{side} · {speed}"),
                      (("dir", V.DIR[d]), ("side", V.DIR[side]), ("speed", V.SPEED_M[sp])),
                      ("preset.t_arcstay", "Arrive en diagonale courbe et reste affiché jusqu'à la fin du cycle."),
                      [_arc_in(d, s, s, ARC_SIGN[side] * 90.0, never=True),
                       Step("fade", d_in=0.08, never=True, curve_in=V.LINEAR)])


def _loops(L: _Lib) -> None:
    C = "loops"
    note = (("note", ("preset.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")),)

    L.family("loop.arcpass", C, ("preset.fam_loop_arcpass", "Passages en diagonale"),
             keywords=("boucle", "diagonale", "passage", "traverse", "courbe", "arc", "comete", "loop"))
    every_l = {3: ("preset.every3", "toutes les 3 s"), 5: ("preset.every5", "toutes les 5 s")}
    for d in V.DIRS:
        for side in ARC_SIDES[d]:
            for every, elabel in every_l.items():
                def make(cycle, d=d, side=side, every=every):
                    half = 0.8
                    return tuple(Step("arc", direction=d, t_in=t, d_in=half, t_out=r4(t + half), d_out=half,
                                      amount_in=ARC_SIGN[side] * 60.0, direction_out=V.OPPOSITE[d],
                                      curve_in=V.SINE_IN, curve_out=V.SINE_OUT)
                                 for t in _times(_span(cycle), every, 2 * half, 1, first=0.3))
                L.add(f"loop.arcpass.{d}.{side}.{every}", ("preset.n_loop_arcpass", "Passage en diagonale depuis "
                                                                                   "{dir} · par {side} · {every}"),
                      (("dir", V.DIR[d]), ("side", V.DIR[side]), ("every", elabel)),
                      ("preset.t_loop_arcpass", "Traverse l'image en courbe, d'un bord à l'autre, à intervalles "
                                                "réguliers ; hors de l'image entre deux passages. {note}"),
                      tip_kw=note, make=make)

    L.family("loop.spincolor", C, ("preset.fam_loop_spincolor", "Toupies colorées"),
             keywords=("boucle", "tourne", "rotation", "couleur", "toupie", "gyrophare", "spin", "loop"))
    for c in ("red", "cyan", "magenta", "orange"):
        for turn in ("cw", "ccw"):
            for tk, per in (("normal", 3.0), ("fast", 1.5)):
                L.add(f"loop.spincolor.{c}.{turn}.{tk}", ("preset.n_loop_spincolor", "Toupie colorée · {color} · "
                                                                                    "{turn} · {tempo}"),
                      (("color", V.COLOR[c]), ("turn", V.TURN[turn]), ("tempo", V.TEMPO_F[tk])),
                      ("preset.t_loop_spincolor", "Tourne sans s'arrêter en se teintant à chaque tour, comme un "
                                                  "gyrophare. {note}"),
                      tip_kw=note, make=lambda cycle, c=c, turn=turn, per=per: (*_spin(turn, per, cycle),
                                                                               *_pulse(per, cycle, _rgba(c))))

    L.family("loop.cross", C, ("preset.fam_loop_cross", "Va-et-vient en croix"),
             keywords=("boucle", "croix", "va-et-vient", "gauche", "droite", "haut", "bas", "loop"))
    legs = (("left", "right"), ("right", "top"), ("top", "bottom"), ("bottom", "left"))
    for ak, a in (("light", 6.0), ("medium", 12.0), ("strong", 24.0)):
        for tk, per in (("slow", 3.0), ("normal", 2.0), ("fast", 1.2)):
            def make(cycle, a=a, per=per):
                n, p = _grid(_span(cycle), per, 4)
                b = _bounds(0.0, p / 8, 8 * n)
                steps = []
                for k in range(4 * n):
                    t0, t1, t2 = b[2 * k], b[2 * k + 1], b[2 * k + 2]
                    d_in, d_out = legs[k % 4]
                    steps.append(Step("slide", direction=d_in, direction_out=d_out, amount_in=a, amount_out=a, t_in=t0,
                                      d_in=r4(t1 - t0), t_out=t1, d_out=r4(t2 - t1), curve_in=V.SINE_IN,
                                      curve_out=V.SINE_OUT))
                return tuple(steps)
            L.add(f"loop.cross.{ak}.{tk}", ("preset.n_loop_cross", "Va-et-vient en croix · {amount} · {tempo}"),
                  (("amount", V.AMOUNT_M[ak]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_loop_cross", "Gauche-droite, puis haut-bas, en passant par le centre. {note}"),
                  tip_kw=note, make=make)


def _cyber(L: _Lib) -> None:
    C = "cyber"
    note = (("note", ("preset.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")),)
    lin = dict(curve_up=V.LINEAR, curve_down=V.LINEAR)
    freqs = (("rare", 2.5), ("often", 1.2))

    L.family("cyber.twist", C, ("preset.fam_cyber_twist", "Torsions glitchées"),
             keywords=("glitch", "torsion", "tourne", "rotation", "bug", "cyber", "twist", "loop"))
    for ak, deg, g in (("light", 4.0, 0.15), ("medium", 8.0, 0.3), ("strong", 15.0, 0.6)):
        for fk, every in freqs:
            def make(cycle, deg=deg, g=g, every=every):
                steps = []
                for k, t in enumerate(_times(_span(cycle), every, 0.35, 6, first=0.3)):
                    steps += blip("rotate", t, 0.03, 0.05, 0.06, amount=deg if k % 2 == 0 else -deg, **lin)
                    steps += glitch_burst(t, g)
                return tuple(steps)
            L.add(f"cyber.twist.{ak}.{fk}", ("preset.n_cyber_twist", "Torsion glitchée {amount} · {freq}"),
                  (("amount", V.AMOUNT_F[ak]), ("freq", V.FREQ[fk])),
                  ("preset.t_cyber_twist", "Se tord d'un coup en glitchant, à intervalles réguliers. {note}"),
                  tip_kw=note, make=make)

    L.family("cyber.skew", C, ("preset.fam_cyber_skew", "Décrochages penchés"),
             keywords=("glitch", "penche", "decroche", "couleur", "bug", "cyber", "skew", "loop"))
    for c in ("cyan", "magenta", "red"):
        for ak, sh, g in (("light", 0.15, 0.2), ("strong", 0.4, 0.5)):
            def make(cycle, c=c, sh=sh, g=g):
                steps = []
                for k, t in enumerate(_times(_span(cycle), 1.6, 0.35, 8, first=0.4)):
                    steps += blip("shear", t, 0.03, 0.05, 0.05, amount=sh if k % 2 == 0 else -sh, **lin)
                    steps += blip("color", t, 0.02, 0.07, 0.05, color=_rgba(c), **lin)
                    steps += glitch_burst(t, g)
                return tuple(steps)
            L.add(f"cyber.skew.{c}.{ak}", ("preset.n_cyber_skew", "Décrochage penché · {color} · {amount}"),
                  (("color", V.COLOR[c]), ("amount", V.AMOUNT_M[ak])),
                  ("preset.t_cyber_skew", "Penche, se teinte et glitche d'un coup, à intervalles réguliers. {note}"),
                  tip_kw=note, make=make)

    L.family("cyber.zoomjam", C, ("preset.fam_cyber_zoomjam", "Caméras qui décrochent"),
             keywords=("glitch", "zoom", "camera", "decroche", "saute", "cyber", "loop"))
    for ak, z, g in (("light", 1.05, 0.15), ("medium", 1.12, 0.3), ("strong", 1.25, 0.6)):
        for fk, every in freqs:
            def make(cycle, z=z, g=g, every=every):
                steps = []
                for t in _times(_span(cycle), every, 0.35, 6, first=0.3):
                    steps += blip("zoom", t, 0.03, 0.06, 0.08, amount=z, **lin)
                    steps += glitch_burst(t, g)
                return tuple(steps)
            L.add(f"cyber.zoomjam.{ak}.{fk}", ("preset.n_cyber_zoomjam", "Caméra qui décroche · {amount} · {freq}"),
                  (("amount", V.AMOUNT_M[ak]), ("freq", V.FREQ[fk])),
                  ("preset.t_cyber_zoomjam", "Zoome d'un coup en glitchant, comme une caméra qui décroche. {note}"),
                  tip_kw=note, make=make)

    L.family("cyber.twistin", C, ("preset.fam_cyber_twistin", "Arrivées glitchées"),
             keywords=("glitch", "arrive", "tourne", "zoom", "entree", "cyber", "twist"))
    for turn in ("cw", "ccw"):
        for sp, s in (("fast", 0.35), ("normal", 0.6)):
            L.add(f"cyber.twistin.{turn}.{sp}", ("preset.n_cyber_twistin", "Arrivée en torsion glitchée · {turn} · "
                                                                         "{speed}"),
                  (("turn", V.TURN[turn]), ("speed", V.SPEED_F[sp])),
                  ("preset.t_cyber_twistin", "Arrive en tournant un peu, glitché, puis se stabilise."),
                  [Step("rotate", d_in=s, d_out=s, amount_in=V.TURN_SIGN[turn] * 25.0, curve_in=V.QUAD_OUT,
                        curve_out=V.QUAD_IN),
                   Step("glitch", d_in=s, d_out=s, amount_in=0.4, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   fade_move(s)])
    for ak, z in (("medium", 1.4), ("strong", 2.0)):
        for sp, s in (("fast", 0.35), ("normal", 0.6)):
            L.add(f"cyber.zoomin.{ak}.{sp}", ("preset.n_cyber_zoomin", "Arrivée qui décroche · {amount} · {speed}"),
                  (("amount", V.AMOUNT_F[ak]), ("speed", V.SPEED_F[sp])),
                  ("preset.t_cyber_zoomin", "Arrive en zoom arrière, glitché, comme une caméra qui fait le point."),
                  [Step("zoom", d_in=s, d_out=s, amount_in=z, curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN),
                   Step("glitch", d_in=s, d_out=s, amount_in=0.5, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   fade_move(s)])


def _lights(L: _Lib) -> None:
    C = "lights"
    note = (("note", ("preset.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")),)
    L.family("neon.pulse", C, ("preset.fam_neon_pulse", "Néons qui pulsent"),
             keywords=("neon", "allume", "pulse", "couleur", "enseigne", "lumiere", "respire"))
    for c in ("pink", "cyan", "red", "green", "blue"):
        for tk, per in (("slow", 2.0), ("fast", 1.0)):
            def make(cycle, c=c, per=per):
                on = flicker(PATTERNS["classic"])
                on[-1] = Step("fade", t_in=on[-1].t_in, d_in=on[-1].d_in, never=True, curve_in=V.LINEAR)
                lit = r4(on[-1].t_in + on[-1].d_in)
                return (*on, *_pulse(per, cycle, _rgba(c), start=lit))
            L.add(f"neon.pulse.{c}.{tk}", ("preset.n_neon_pulse", "Néon qui pulse · {color} · {tempo}"),
                  (("color", V.COLOR[c]), ("tempo", V.TEMPO_M[tk])),
                  ("preset.t_neon_pulse", "S'allume comme un néon, puis sa couleur respire en rythme. {note}"),
                  tip_kw=note, make=make)

    drops = {"light": [1.6], "medium": [1.5, 1.75, 2.3], "strong": [1.4, 1.55, 1.7, 2.0, 2.15]}
    L.family("neon.failcolor", C, ("preset.fam_neon_failcolor", "Néons défaillants colorés"),
             keywords=("neon", "defaillant", "panne", "couleur", "grésille", "flicker", "broken"))
    for c in ("red", "cyan", "magenta", "green"):
        for ak, ds in drops.items():
            t = r4(ds[0] - 0.2)
            hold = r4(ds[-1] + 0.12 - (t + 0.1))
            steps = [*failing(ds), *blip("color", t, 0.1, hold, 0.3, color=_rgba(c), curve_up=V.QUAD_OUT,
                                         curve_down=V.SOFT)]
            L.add(f"neon.failcolor.{c}.{ak}", ("preset.n_neon_failcolor", "Néon défaillant coloré · {color} · "
                                                                         "{amount}"),
                  (("color", V.COLOR[c]), ("amount", V.AMOUNT_M[ak])),
                  ("preset.t_neon_failcolor2", "S'allume, puis grésille en virant à la couleur, et la perd une fois "
                                               "rallumé."),
                  steps)


def _styles(L: _Lib) -> None:
    C = "styles"
    L.family("style.mood", C, ("preset.fam_style_mood", "Ambiances animées"),
             keywords=("style", "ambiance", "correction", "noir et blanc", "vintage", "flotte", "fondu", "souvenir"))
    picked = [c for c in CORRECTIONS if c[0] in ("bw", "vintage", "dark", "contrast")]
    motions = (("float", ("preset.mo_float", "flottement"),
                dict(make=lambda cycle: swing("slide", 6.0, 3.0, cycle, dirs=("top", "bottom")))),
               ("fadein", ("preset.mo_fadein", "fondu lent"),
                dict(steps=[Step("fade", d_in=V.SPEED_S["vslow"], d_out=V.SPEED_S["slow"], curve_in=V.SOFT,
                                 curve_out=V.SOFT)])))
    for key, label, params in picked:
        for mk, mlabel, kw in motions:
            L.add(f"style.mood.{key}.{mk}", ("preset.n_style_mood", "{style} · {motion}"),
                  (("style", label), ("motion", mlabel)),
                  ("preset.t_style_mood", "Une correction de couleur fixe, avec un mouvement discret."),
                  statics=(("correct", params),), **kw)


def generate() -> tuple[list[Family], list[Recipe]]:
    L = _Lib()
    for part in (_entries, _exits, _loops, _lights, _cyber, _styles):
        part(L)
    return L.families, L.recipes


FAMILIES, COMBOS = generate()
