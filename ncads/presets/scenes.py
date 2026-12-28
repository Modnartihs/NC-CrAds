from __future__ import annotations

from ..recipes import SKIP_DURATION, Recipe, Step
from . import vocab as V
from .families import (T0, Family, _Lib, _grid, _span, _times, blip, fade_move, out, pulse, r4, swing,
                       tremble, twinkle, two_beat)

CATEGORY = "scenes"

ROLL = {"light": 0.9, "medium": 1.8, "strong": 3.2}
LEAN = {"light": 0.03, "medium": 0.06, "strong": 0.11}

CADENCE = {"a": 0.9, "b": 1.15, "c": 1.45}
CADENCE_L = {"a": ("scene.cad_a", "cadence A"), "b": ("scene.cad_b", "cadence B"),
             "c": ("scene.cad_c", "cadence C")}

WHEN = {"tot": 0.0, "mi": 0.25, "tard": 1.0}
WHEN_L = {"tot": ("scene.w_tot", "départ immédiat"), "mi": ("scene.w_mi", "départ en tremblant"),
          "tard": ("scene.w_tard", "départ après")}

FORCE = {"normal": ("scene.f_normal", "normal"), "hard": ("scene.f_hard", "sec"),
         "heavy": ("scene.f_heavy", "lourd"), "soft": ("scene.f_soft", "souple")}

RISE = {"fast": 1.4, "normal": 2.2, "slow": 3.2}
QUINT_IN, BACK_IN, BACK_OUT = ("Quintic", "EasyIn"), ("Back", "EasyIn"), ("Back", "EasyOut")
ELAS_OUT = ("Elastic", "EasyOut")

TIP_DUP = ("scene.t_dup", "Pour un ciel qui vit, dupliquez le calque (Ctrl+J) et posez une cadence "
                          "différente sur chaque copie : elles ne scintillent jamais ensemble.")
TIP_LIT = ("scene.t_lit", "L'image de départ doit être l'étoile ALLUMÉE : la teinte ne peut "
                          "qu'assombrir, jamais éclaircir.")
TIP_EXIT = ("scene.t_exit_note", "Le calque est en place dès le début du cycle et revient à chaque boucle.")
TIP_LOOP = ("scene.t_loop_note", "Remplit tout le cycle ; s'adapte à sa durée au moment où on le pose.")


def _damped(effect: str, t: float, amp: float, n: int = 3, q: float = 0.13, *, direction: str = "top",
            decay: float = 0.5, curve_up=V.QUAD_OUT, curve_down=V.QUAD_IN) -> tuple[Step, ...]:
    pas = r4(2 * q + SKIP_DURATION + 0.01)
    steps: list[Step] = []
    for k in range(n):
        steps += blip(effect, r4(t + k * pas), q, 0.0, q, amount=r4(amp * decay ** k), direction=direction,
                      curve_up=curve_up, curve_down=curve_down)
    return tuple(steps)


def _bursts(effect: str, cycle, every: float, amp, *, up: float = 0.05, down: float = 0.08,
            direction: str = "left", color=None, first: float = 0.3, share: int = 1,
            curve=V.QUAD_OUT) -> tuple[Step, ...]:
    steps: list[Step] = []
    for t in _times(_span(cycle), every, up + down + 0.1, 2 * max(1, share), first=first):
        steps += blip(effect, r4(t), up, 0.0, down, amount=amp, direction=direction, color=color,
                      curve_up=curve, curve_down=curve)
    return tuple(steps)


def _tick(cycle, period: float, amount: float, dur: float, *, share: int = 1,
          curve=V.LINEAR) -> tuple[Step, ...]:
    n, p = _grid(_span(cycle), period, max(1, share))
    d = min(dur, r4(p * 0.6))
    return tuple(Step("rotate", t_in=r4(k * p), d_in=d, never=True, amount_in=amount, curve_in=curve)
                 for k in range(n))


def generate() -> tuple[list[Family], list[Recipe]]:
    L = _Lib()

    L.family("scene.takeoff", CATEGORY, ("scene.fam_takeoff", "Décollages"),
             keywords=("scene", "decollage", "fusee", "rocket", "takeoff", "monte", "lance", "s'eleve"))

    def rocket(d: float, roll: str, when: str):
        return two_beat(tremble("rotate", T0, 0.6, ROLL[roll]),
                        out("slide", d, QUINT_IN, direction_out="top"), at=WHEN[when])
    for sp, roll in (("fast", "medium"), ("normal", "medium"), ("slow", "strong")):
        L.add(f"scenes.takeoff.rocket.{sp}", ("scene.n_rocket", "Fusée qui décolle · {speed}"),
              (("speed", V.SPEED_M[sp]),),
              ("scene.t_rocket", "Tremble sur sa rampe et s'élève en tremblant encore, puis quitte l'image par "
                                 "le haut. {note}"),
              rocket(RISE[sp], roll, "mi"), tip_kw=(("note", TIP_EXIT),),
              keywords=("fusee", "rocket", "decolle", "lancement", "tremble", "monte"))
        for when in ("tot", "tard"):
            L.add(f"scenes.takeoff.rocket.{sp}.{when}", ("scene.n_rocket2", "Fusée qui décolle · {speed} · {when}"),
                  (("speed", V.SPEED_M[sp]), ("when", WHEN_L[when])),
                  ("scene.t_rocket2", "Même décollage, mais la montée part à un autre moment du tremblement. "
                                      "{note}"),
                  rocket(RISE[sp], roll, when), tip_kw=(("note", TIP_EXIT),),
                  keywords=("fusee", "rocket", "decolle", "lancement", "tremble", "monte"))

    for sp, d in (("normal", 3.6), ("slow", 4.4)):
        L.add(f"scenes.takeoff.shuttle.{sp}", ("scene.n_shuttle", "Navette qui s'arrache · {speed}"),
              (("speed", V.SPEED_M[sp]),),
              ("scene.t_shuttle", "Vibre lourdement, s'arrache lentement vers le haut et s'éloigne en "
                                  "rétrécissant. {note}"),
              two_beat(tremble("rotate", T0, 1.0, ROLL["strong"]),
                       out("slide", d, QUINT_IN, direction_out="top"),
                       out("zoom", d, QUINT_IN, amount_out=0.35), at=0.15),
              tip_kw=(("note", TIP_EXIT),),
              keywords=("navette", "shuttle", "lourd", "arrache", "monte", "eloigne", "retrecit"))

    for ak in ("light", "strong"):
        L.add(f"scenes.takeoff.chopper.{ak}", ("scene.n_chopper", "Hélicoptère qui s'envole · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_chopper", "Vibre comme un rotor, puis prend de l'altitude. {note}"),
              two_beat(tremble("shear", T0, 1.3, LEAN[ak], q=0.035),
                       out("slide", 2.8, V.SINE_IN, direction_out="top"), at=0.1),
              tip_kw=(("note", TIP_EXIT),),
              keywords=("helicoptere", "chopper", "rotor", "vibre", "altitude", "envole"))

    for ak, z in (("light", 0.9), ("medium", 0.86), ("strong", 0.8)):
        L.add(f"scenes.takeoff.leap.{ak}", ("scene.n_leap", "Bond vers le haut · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_leap", "S'écrase sur place puis bondit hors de l'image. {note}"),
              (*blip("zoom", T0, 0.12, 0.0, 0.1, amount=z, curve_up=V.QUAD_OUT, curve_down=BACK_OUT),
               out("slide", 0.5, BACK_IN, direction_out="top", t_out=r4(T0 + 0.35))),
              tip_kw=(("note", TIP_EXIT),),
              keywords=("bond", "saut", "leap", "jump", "ecrase", "ressort"))

    L.family("scene.vehicle", CATEGORY, ("scene.fam_vehicle", "Véhicules"),
             keywords=("scene", "voiture", "car", "vehicule", "demarre", "moteur", "trombe", "roule"))

    def car(d: str, lean: str, dur: float):
        return two_beat(tremble("shear", T0, 0.55, LEAN[lean]),
                        out("slide", dur, QUINT_IN, direction_out=d))
    for d in ("left", "right"):
        L.add(f"scenes.vehicle.start.{d}", ("scene.n_car", "Voiture qui démarre · vers {dir}"), (("dir", V.DIR[d]),),
              ("scene.t_car", "Le moteur vibre sur place, puis l'image part en trombe par un côté, de plus en "
                              "plus vite. {note}"),
              car(d, "medium", 1.9), tip_kw=(("note", TIP_EXIT),),
              keywords=("voiture", "car", "demarre", "trombe", "moteur", "vibre", "part"))
        for ak, dur in (("light", 2.6), ("strong", 1.2)):
            L.add(f"scenes.vehicle.start.{d}.{ak}", ("scene.n_car2", "Voiture qui démarre · vers {dir} · {amount}"),
                  (("dir", V.DIR[d]), ("amount", V.AMOUNT_M[ak])),
                  ("scene.t_car2", "Même démarrage, moteur plus ou moins nerveux et départ plus ou moins sec. "
                                   "{note}"),
                  car(d, ak, dur), tip_kw=(("note", TIP_EXIT),),
                  keywords=("voiture", "car", "demarre", "trombe", "moteur", "vibre", "part"))

        for fk, lean in (("normal", "medium"), ("hard", "strong")):
            L.add(f"scenes.vehicle.brake.{d}.{fk}", ("scene.n_brake", "Freinage · vers {dir} · {force}"),
                  (("dir", V.DIR[d]), ("force", FORCE[fk])),
                  ("scene.t_brake", "Arrive à toute vitesse, s'arrête net et plonge sous l'inertie."),
                  (Step("slide", direction=V.OPPOSITE[d], t_in=T0, d_in=0.45, d_out=0.4, curve_in=QUINT_IN,
                        curve_out=V.QUAD_IN),
                   fade_move(0.45, d_out=0.4, fi=0.08),
                   *blip("shear", r4(T0 + 0.47), 0.09, 0.03, 0.22, amount=LEAN[lean],
                         curve_up=V.QUAD_OUT, curve_down=ELAS_OUT)),
                  keywords=("freinage", "frein", "brake", "stop", "arrete", "inertie", "plonge"))

        L.add(f"scenes.vehicle.drift.{d}", ("scene.n_drift", "Dérapage · vers {dir}"), (("dir", V.DIR[d]),),
              ("scene.t_drift", "Glisse de travers en dérapant, puis se redresse."),
              (Step("slide", direction=V.OPPOSITE[d], t_in=T0, d_in=0.7, d_out=0.5, curve_in=V.QUAD_OUT,
                    curve_out=V.QUAD_IN),
               Step("rotate", t_in=T0, d_in=0.7, d_out=0.5, amount_in=(-14.0 if d == "left" else 14.0),
                    curve_in=ELAS_OUT, curve_out=V.QUAD_IN),
               fade_move(0.7, d_out=0.5, fi=0.1)),
              keywords=("derapage", "derape", "drift", "travers", "glisse", "redresse"))

        for sp, dur in (("fast", 0.9), ("flash", 0.5)):
            L.add(f"scenes.vehicle.pass.{d}.{sp}", ("scene.n_pass", "Passage rapide · vers {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("scene.t_pass", "Traverse l'image d'un bord à l'autre sans s'arrêter. {note}"),
                  (Step("slide", direction=V.OPPOSITE[d], t_in=T0, d_in=dur, curve_in=V.LINEAR,
                        t_out=r4(T0 + dur), d_out=dur, direction_out=d, curve_out=V.LINEAR),
                   Step("shear", t_in=T0, d_in=dur, t_out=r4(T0 + dur), d_out=dur,
                        amount_in=LEAN["light"], amount_out=LEAN["light"], curve_in=V.LINEAR, curve_out=V.LINEAR,
                        mirror=False)),
                  tip_kw=(("note", TIP_EXIT),),
                  keywords=("passage", "traverse", "pass", "file", "rapide", "vitesse"))

    L.family("scene.celestial", CATEGORY, ("scene.fam_celestial", "Célestes"),
             keywords=("scene", "etoile", "star", "ciel", "scintille", "twinkle", "nuit", "eclat"))
    for ck, per in CADENCE.items():
        L.add(f"scenes.celestial.twinkle.{ck}", ("scene.n_twinkle", "Scintillement d'étoile · {cad}"),
              (("cad", CADENCE_L[ck]),),
              ("scene.t_twinkle", "L'éclat monte et retombe sans fin, en douceur. {dup}"),
              tip_kw=(("dup", TIP_DUP),), make=lambda cycle, per=per: twinkle(per, cycle),
              keywords=("etoile", "star", "scintille", "twinkle", "eclat", "respire"))
    L.add("scenes.celestial.twinkle.gold", ("scene.n_twinkle_c", "Scintillement doré · {cad}"),
          (("cad", CADENCE_L["b"]),),
          ("scene.t_twinkle_c", "L'éclat monte et retombe, et se teinte à son sommet. {lit} {dup}"),
          tip_kw=(("lit", TIP_LIT), ("dup", TIP_DUP)),
          make=lambda cycle: twinkle(CADENCE["b"], cycle, color=V.COLOR_RGBA["yellow"]),
          keywords=("etoile", "star", "scintille", "dore", "or", "jaune", "couleur", "twinkle"))
    for c in ("red", "orange", "green", "cyan", "blue", "purple", "magenta", "pink"):
        for ck in ("b", "c"):
            L.add(f"scenes.celestial.twinkle.{c}.{ck}", ("scene.n_twinkle_c2",
                                                         "Scintillement coloré · {color} · {cad}"),
                  (("color", V.COLOR[c]), ("cad", CADENCE_L[ck])),
                  ("scene.t_twinkle_c", "L'éclat monte et retombe, et se teinte à son sommet. {lit} {dup}"),
                  tip_kw=(("lit", TIP_LIT), ("dup", TIP_DUP)),
                  make=lambda cycle, c=c, ck=ck: twinkle(CADENCE[ck], cycle, color=V.COLOR_RGBA[c]),
                  keywords=("etoile", "star", "scintille", "couleur", "teinte", "twinkle"))
    for tk, per in (("slow", 1.6), ("normal", 1.1), ("fast", 0.8)):
        L.add(f"scenes.celestial.pulsar.{tk}", ("scene.n_pulsar", "Pulsar · {tempo}"), (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_pulsar", "Un battement de lumière régulier, plus net qu'un scintillement. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: (*_bursts("zoom", cycle, per, 1.22, up=0.1, down=0.22, first=0.15,
                                                    share=2),
                                           *_bursts("color", cycle, per, None, up=0.08, down=0.16, share=2,
                                                    color=V.COLOR_RGBA["cyan"], first=0.15, curve=V.SOFT)),
              keywords=("pulsar", "battement", "pulse", "lumiere", "regulier", "espace"))

    L.family("scene.space", CATEGORY, ("scene.fam_space", "Espace"),
             keywords=("scene", "espace", "space", "orbite", "comete", "satellite", "station"))
    for d in V.DIRS:
        for sp, dur in (("fast", 0.8), ("normal", 1.4)):
            L.add(f"scenes.space.comet.{d}.{sp}", ("scene.n_comet", "Comète · depuis {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("scene.t_comet", "Traverse l'image en diagonale, grossit un peu et repart."),
                  (Step("arc", direction=d, t_in=T0, d_in=dur, d_out=dur, amount_in=70.0, curve_in=V.LINEAR,
                        curve_out=V.LINEAR),
                   Step("zoom", t_in=T0, d_in=dur, d_out=dur, amount_in=0.6, curve_in=V.LINEAR, curve_out=V.LINEAR),
                   fade_move(dur, d_out=dur, fi=0.1)),
                  keywords=("comete", "comet", "diagonale", "traverse", "file", "etoile filante"))
    for d in ("left", "right"):
        L.add(f"scenes.space.satellite.{d}", ("scene.n_satellite", "Satellite qui passe · vers {dir}"),
              (("dir", V.DIR[d]),),
              ("scene.t_satellite", "Dérive lentement d'un bord à l'autre en tournant à peine."),
              (Step("slide", direction=V.OPPOSITE[d], t_in=T0, d_in=2.6, curve_in=V.LINEAR,
                    t_out=r4(T0 + 2.6), d_out=2.6, direction_out=d, curve_out=V.LINEAR),
               Step("rotate", t_in=T0, d_in=2.6, t_out=r4(T0 + 2.6), d_out=2.6, amount_in=6.0, amount_out=-6.0,
                    curve_in=V.LINEAR, curve_out=V.LINEAR, mirror=False)),
              keywords=("satellite", "orbite", "derive", "passe", "lent", "espace"))
    for turn in ("cw", "ccw"):
        L.add(f"scenes.space.station.{turn}", ("scene.n_station", "Station en rotation · {turn}"),
              (("turn", V.TURN[turn]),),
              ("scene.t_station", "Tourne très lentement sur elle-même, en respirant. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, turn=turn: (*swing("rotate", V.TURN_SIGN[turn] * 9.0, 4.0, cycle),
                                             *pulse("zoom", 3.2, cycle, amount=1.04)),
              keywords=("station", "orbite", "tourne", "lent", "respire", "espace"))

    L.family("scene.mechanical", CATEGORY, ("scene.fam_mechanical", "Mécanique"),
             keywords=("scene", "machine", "mecanique", "piston", "ressort", "frappe", "engrenage"))
    for tk, per in (("slow", 0.9), ("normal", 0.55), ("fast", 0.32)):
        L.add(f"scenes.mechanical.typewriter.{tk}", ("scene.n_typewriter", "Machine à écrire · {tempo}"),
              (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_typewriter", "Avance par à-coups secs, comme un chariot qui frappe. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: _bursts("slide", cycle, per, 9.0, up=0.04, down=0.08,
                                                  direction="right", first=0.2, curve=V.LINEAR),
              keywords=("machine a ecrire", "typewriter", "frappe", "chariot", "a-coups", "saccade"))
        L.add(f"scenes.mechanical.piston.{tk}", ("scene.n_piston", "Piston · {tempo}"), (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_piston", "Monte et redescend d'un coup sec, sans fin. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: _bursts("slide", cycle, per, 26.0, up=0.08, down=0.12,
                                                  direction="top", first=0.2, curve=V.QUAD_OUT),
              keywords=("piston", "pompe", "va-et-vient", "mecanique", "coup", "sec"))
        L.add(f"scenes.mechanical.gear.{tk}", ("scene.n_gear", "Engrenage · {tempo}"), (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_gear", "Tourne d'un cran, s'arrête, repart. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: _tick(cycle, max(per, 0.5), 360.0, 0.26),
              keywords=("engrenage", "gear", "cran", "rouage", "tourne", "mecanique"))
    for ak, amp in (("light", 14.0), ("medium", 26.0), ("strong", 44.0)):
        L.add(f"scenes.mechanical.spring.{ak}", ("scene.n_spring", "Ressort · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_spring", "Part d'un coup et oscille de moins en moins, comme un ressort qui se calme."),
              _damped("slide", T0, amp, 4, 0.12, direction="top", decay=0.55),
              keywords=("ressort", "spring", "oscille", "amorti", "rebondit", "elastique"))
    for fk, z in (("normal", 1.9), ("hard", 2.6)):
        L.add(f"scenes.mechanical.stamp.{fk}", ("scene.n_stamp", "Tampon · {force}"), (("force", FORCE[fk]),),
              ("scene.t_stamp", "S'abat d'un coup, de travers, et l'image en tremble."),
              (Step("zoom", t_in=T0, d_in=0.22, d_out=0.3, amount_in=z, curve_in=QUINT_IN, curve_out=V.QUAD_IN),
               Step("rotate", t_in=T0, d_in=0.22, d_out=0.3, amount_in=-7.0, curve_in=QUINT_IN,
                    curve_out=V.QUAD_IN),
               fade_move(0.22, d_out=0.3, fi=0.05),
               *_damped("shear", r4(T0 + 0.24), LEAN["strong"], 3, 0.07, decay=0.5)),
              keywords=("tampon", "stamp", "abat", "valide", "frappe", "tremble"))

    L.family("scene.impact", CATEGORY, ("scene.fam_impact", "Impacts"),
             keywords=("scene", "impact", "choc", "rebond", "tombe", "atterrit", "sol"))
    for ak, amp in (("light", 30.0), ("medium", 60.0), ("strong", 110.0)):
        L.add(f"scenes.impact.bounce.{ak}", ("scene.n_bounce", "Rebond au sol · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_bounce", "Tombe, touche le sol et rebondit de moins en moins haut."),
              (Step("slide", direction="top", t_in=T0, d_in=0.4, never=True, curve_in=QUINT_IN),
               fade_move(0.4, d_out=0.3, fi=0.06, fo=0.12),
               *_damped("slide", r4(T0 + 0.4 + SKIP_DURATION + 0.02), amp, 4, 0.14, direction="top", decay=0.5)),
              keywords=("rebond", "bounce", "sol", "tombe", "amorti", "balle"))
    for fk, z in (("normal", 1.7), ("heavy", 2.4)):
        L.add(f"scenes.impact.anvil.{fk}", ("scene.n_anvil", "Enclume · {force}"), (("force", FORCE[fk]),),
              ("scene.t_anvil", "Une masse qui tombe du ciel et fait trembler toute l'image."),
              (Step("slide", direction="top", t_in=T0, d_in=0.3, never=True, curve_in=QUINT_IN),
               Step("zoom", t_in=T0, d_in=0.3, never=True, amount_in=z, curve_in=QUINT_IN),
               fade_move(0.3, d_out=0.3, fi=0.05, fo=0.12),
               *_damped("rotate", r4(T0 + 0.32), 4.0, 4, 0.08, decay=0.6)),
              keywords=("enclume", "anvil", "masse", "lourd", "tombe", "tremble", "choc"))
    for fk, lean in (("soft", "light"), ("hard", "strong")):
        L.add(f"scenes.impact.landing.{fk}", ("scene.n_landing", "Atterrissage · {force}"), (("force", FORCE[fk]),),
              ("scene.t_landing", "Se pose depuis le haut, encaisse et se stabilise."),
              (Step("slide", direction="top", t_in=T0, d_in=0.8, never=True, curve_in=V.QUAD_IN),
               fade_move(0.8, d_out=0.3, fi=0.1, fo=0.12),
               *blip("zoom", r4(T0 + 0.82), 0.1, 0.0, 0.26, amount=0.92, curve_up=V.QUAD_OUT, curve_down=ELAS_OUT),
               *_damped("shear", r4(T0 + 0.84), LEAN[lean], 3, 0.09, decay=0.5)),
              keywords=("atterrissage", "atterrit", "landing", "pose", "encaisse", "stabilise"))

    L.family("scene.living", CATEGORY, ("scene.fam_living", "Vivant"),
             keywords=("scene", "vivant", "frisson", "sursaut", "respire", "clignement", "organique"))
    for ak, amp in (("light", 0.9), ("medium", 1.8), ("strong", 3.0)):
        L.add(f"scenes.living.shiver.{ak}", ("scene.n_shiver", "Frisson · {amount}"), (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_shiver", "De courts frissons, de temps en temps. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: tuple(s for t in _times(_span(cycle), 2.4, 0.5, 8, first=0.4)
                                                for s in tremble("rotate", r4(t), 0.3, amp, q=0.05)),
              keywords=("frisson", "shiver", "tremble", "froid", "nerveux", "bref"))
    for ak, z in (("light", 1.1), ("strong", 1.3)):
        L.add(f"scenes.living.startle.{ak}", ("scene.n_startle", "Sursaut · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_startle", "Un sursaut net, puis le calme revient. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, z=z: (*_bursts("zoom", cycle, 3.0, z, up=0.05, down=0.3, first=0.5, share=2,
                                                curve=V.QUAD_OUT),
                                       *_bursts("shear", cycle, 3.0, LEAN["medium"], up=0.05, down=0.3,
                                                first=0.5, share=2, curve=V.QUAD_OUT)),
              keywords=("sursaut", "startle", "peur", "net", "surprise", "reaction"))
    for tk, per in (("slow", 2.2), ("normal", 1.4), ("fast", 0.8)):
        L.add(f"scenes.living.blinkeye.{tk}", ("scene.n_blinkeye", "Clignement · {tempo}"),
              (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_blinkeye", "Se ferme et se rouvre très vite, comme une paupière. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: _bursts("fade", cycle, per, None, up=0.04, down=0.07, first=0.25,
                                                  curve=V.LINEAR),
              keywords=("clignement", "paupiere", "blink", "oeil", "ferme", "rouvre"))

    L.family("scene.signal", CATEGORY, ("scene.fam_signal", "Signaux"),
             keywords=("scene", "signal", "radar", "sonar", "ping", "alerte", "balise"))
    for tk, per in (("slow", 2.4), ("normal", 1.5), ("fast", 0.9)):
        L.add(f"scenes.signal.radar.{tk}", ("scene.n_radar", "Radar · {tempo}"), (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_radar", "Un tour complet, puis un temps mort : le balayage d'un radar. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: (*_tick(cycle, per, -360.0, r4(per * 0.55), share=3),
                                           *_bursts("color", cycle, per, None, up=0.06, down=0.2, share=3,
                                                    color=V.COLOR_RGBA["green"], first=0.05, curve=V.LINEAR)),
              keywords=("radar", "balayage", "tour", "scan", "vert", "balise"))
        L.add(f"scenes.signal.ping.{tk}", ("scene.n_ping", "Ping sonar · {tempo}"), (("tempo", V.TEMPO_M[tk]),),
              ("scene.t_ping", "Une onde qui s'ouvre et se referme, à intervalles réguliers. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: _bursts("zoom", cycle, per, 1.45, up=0.07, down=0.35, first=0.2,
                                                  curve=V.QUAD_OUT),
              keywords=("ping", "sonar", "onde", "echo", "impulsion", "regulier"))
    for c in ("red", "orange", "cyan", "magenta"):
        for tk, per in (("slow", 1.8), ("fast", 0.9)):
            L.add(f"scenes.signal.alert.{c}.{tk}", ("scene.n_alert", "Alerte · {color} · {tempo}"),
                  (("color", V.COLOR[c]), ("tempo", V.TEMPO_M[tk])),
                  ("scene.t_alert", "Deux battements de couleur rapprochés, puis une pause. {note}"),
                  tip_kw=(("note", TIP_LOOP),),
                  make=lambda cycle, c=c, per=per: (*_bursts("color", cycle, per, None, up=0.06, down=0.12,
                                                             color=V.COLOR_RGBA[c], first=0.2, share=2,
                                                             curve=V.LINEAR),
                                                    *_bursts("color", cycle, per, None, up=0.06, down=0.12,
                                                             color=V.COLOR_RGBA[c], first=0.46, share=2,
                                                             curve=V.LINEAR)),
                  keywords=("alerte", "alarme", "alert", "battement", "urgence", "clignote"))

    L.family("scene.flight", CATEGORY, ("scene.fam_flight", "Vol"),
             keywords=("scene", "vol", "vole", "flotte", "papillon", "feuille", "plane"))
    for d in ("left", "right"):
        for sp, dur in (("slow", 3.4), ("normal", 2.4)):
            L.add(f"scenes.flight.leaf.{d}.{sp}", ("scene.n_leaf", "Chute de feuille · vers {dir} · {speed}"),
                  (("dir", V.DIR[d]), ("speed", V.SPEED_M[sp])),
                  ("scene.t_leaf", "Descend lentement en se balançant, comme une feuille morte. {note}"),
                  two_beat(tremble("rotate", T0, 2.0, 7.0, q=0.26),
                           out("slide", dur, V.SINE_IN, direction_out="bottom"),
                           out("shear", dur, V.SINE_IN, amount_out=(LEAN["medium"] if d == "left"
                                                                    else -LEAN["medium"])), at=0.0),
                  tip_kw=(("note", TIP_EXIT),),
                  keywords=("feuille", "leaf", "chute", "balance", "descend", "automne"))
    for ak, amp in (("light", 5.0), ("strong", 11.0)):
        L.add(f"scenes.flight.butterfly.{ak}", ("scene.n_butterfly", "Papillon · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_butterfly", "Flotte sans but, en battant des ailes. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*swing("slide", amp, 2.6, cycle, dirs=("top", "bottom")),
                                           *swing("shear", LEAN["light"] * 2, 1.3, cycle)),
              keywords=("papillon", "butterfly", "flotte", "ailes", "errant", "leger"))
    for d in ("left", "right"):
        L.add(f"scenes.flight.glide.{d}", ("scene.n_glide", "Vol plané · vers {dir}"), (("dir", V.DIR[d]),),
              ("scene.t_glide", "Dérive doucement de côté, légèrement penché. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, d=d: (*swing("slide", 22.0, 5.0, cycle, dirs=(d, V.OPPOSITE[d])),
                                       *swing("rotate", (3.0 if d == "left" else -3.0), 5.0, cycle)),
              keywords=("plane", "glide", "derive", "penche", "doux", "vol"))
    for ak, amp in (("light", 4.0), ("medium", 8.0), ("strong", 15.0)):
        L.add(f"scenes.flight.hover.{ak}", ("scene.n_hover", "Vol stationnaire · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_hover", "Tient sa position en flottant, avec un léger roulis. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*swing("slide", amp, 2.1, cycle, dirs=("top", "bottom")),
                                           *swing("rotate", 1.6, 3.1, cycle)),
              keywords=("stationnaire", "hover", "flotte", "tient", "roulis", "drone"))

    L.family("scene.matter", CATEGORY, ("scene.fam_matter", "Matière"),
             keywords=("scene", "matiere", "gelee", "elastique", "bascule", "fond", "souple"))
    for ak, amp in (("light", 0.05), ("medium", 0.1), ("strong", 0.17)):
        L.add(f"scenes.matter.jelly.{ak}", ("scene.n_jelly", "Gelée · {amount}"), (("amount", V.AMOUNT_F[ak]),),
              ("scene.t_jelly", "Tremblote comme un flan, en se déformant un peu. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*swing("shear", amp, 1.1, cycle),
                                           *pulse("zoom", 2.2, cycle, amount=1.0 + amp * 0.4)),
              keywords=("gelee", "jelly", "flan", "tremblote", "souple", "mou"))
    for ak, z in (("light", 1.12), ("strong", 1.3)):
        L.add(f"scenes.matter.rubber.{ak}", ("scene.n_rubber", "Élastique · {amount}"),
              (("amount", V.AMOUNT_M[ak]),),
              ("scene.t_rubber", "S'étire puis revient en claquant. {note}"), tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, z=z: _bursts("zoom", cycle, 2.2, z, up=0.22, down=0.12, first=0.4,
                                              curve=ELAS_OUT),
              keywords=("elastique", "rubber", "etire", "claque", "revient", "tension"))
    for tk, per in (("slow", 3.6), ("normal", 2.2)):
        L.add(f"scenes.matter.seesaw.{tk}", ("scene.n_seesaw", "Bascule · {tempo}"), (("tempo", V.TEMPO_F[tk]),),
              ("scene.t_seesaw", "Penche d'un côté puis de l'autre, en passant par un temps mort. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: swing("rotate", 11.0, per, cycle),
              keywords=("bascule", "seesaw", "penche", "balance", "va-et-vient", "lourd"))
    for sp, dur in (("normal", 1.6), ("slow", 2.6)):
        L.add(f"scenes.matter.melt.{sp}", ("scene.n_melt", "Fonte · {speed}"), (("speed", V.SPEED_F[sp]),),
              ("scene.t_melt", "S'affaisse et coule vers le bas en se déformant. {note}"),
              (out("shear", dur, V.QUAD_IN, amount_out=LEAN["strong"] * 2),
               out("slide", dur, V.QUAD_IN, direction_out="bottom"),
               out("zoom", dur, V.QUAD_IN, amount_out=0.7),
               out("fade", 0.4, V.QUAD_IN, out_delay=r4(dur - 0.4))),
              tip_kw=(("note", TIP_EXIT),),
              keywords=("fonte", "fond", "melt", "affaisse", "coule", "deforme"))

    L.family("scene.weather", CATEGORY, ("scene.fam_weather", "Météo"),
             keywords=("scene", "meteo", "vent", "rafale", "eclair", "orage", "chaleur"))
    for d in V.DIRS:
        for ak, amp in (("light", 12.0), ("strong", 28.0)):
            L.add(f"scenes.weather.gust.{d}.{ak}", ("scene.n_gust", "Rafale · depuis {dir} · {amount}"),
                  (("dir", V.DIR[d]), ("amount", V.AMOUNT_F[ak])),
                  ("scene.t_gust", "Un coup de vent la pousse, puis elle se remet droite. {note}"),
                  tip_kw=(("note", TIP_LOOP),),
                  make=lambda cycle, d=d, amp=amp: (*_bursts("slide", cycle, 2.6, amp, up=0.1, down=0.5,
                                                             direction=V.OPPOSITE[d], first=0.4, share=2,
                                                             curve=V.QUAD_OUT),
                                                    *_bursts("shear", cycle, 2.6, LEAN["medium"], up=0.1,
                                                             down=0.5, first=0.4, share=2, curve=V.QUAD_OUT)),
                  keywords=("rafale", "vent", "gust", "souffle", "pousse", "bourrasque"))
    for fk, every in (("rare", 3.4), ("often", 1.7)):
        L.add(f"scenes.weather.lightning.{fk}", ("scene.n_lightning", "Éclair lointain · {freq}"),
              (("freq", V.FREQ[fk]),),
              ("scene.t_lightning", "Un coup de froid bleu, de loin en loin : la teinte ne peut pas éclaircir, "
                                    "c'est donc un éclat FROID et non blanc. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, every=every: _bursts("color", cycle, every, None, up=0.04, down=0.3,
                                                      color=V.COLOR_RGBA["blue"], first=0.5, curve=V.LINEAR),
              keywords=("eclair", "orage", "lightning", "foudre", "lointain", "bref", "froid"))
    for ak, amp in (("light", 0.025), ("strong", 0.055)):
        L.add(f"scenes.weather.heat.{ak}", ("scene.n_heat", "Ondulation de chaleur · {amount}"),
              (("amount", V.AMOUNT_F[ak]),),
              ("scene.t_heat", "L'air tremble devant l'image, comme au-dessus du bitume. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*swing("shear", amp, 1.2, cycle),
                                           *pulse("zoom", 3.0, cycle, amount=1.012)),
              keywords=("chaleur", "heat", "onde", "air", "bitume", "mirage"))

    L.family("scene.screen", CATEGORY, ("scene.fam_screen", "Écrans"),
             keywords=("scene", "ecran", "screen", "signal", "decroche", "rembobine", "video"))
    for ak, amp in (("light", 0.12), ("strong", 0.25)):
        L.add(f"scenes.screen.loss.{ak}", ("scene.n_loss", "Perte de signal · {amount}"),
              (("amount", V.AMOUNT_F[ak]),),
              ("scene.t_loss", "L'image décroche par instants, puis se rattrape. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*_bursts("glitch", cycle, 2.2, amp, up=0.03, down=0.1, first=0.4,
                                                    share=2, curve=V.LINEAR),
                                           *_bursts("slide", cycle, 2.2, 14.0, up=0.03, down=0.1,
                                                    direction="top", first=0.4, share=2, curve=V.LINEAR)),
              keywords=("perte", "signal", "decroche", "glitch", "interference", "ecran"))
    for ak, amp in (("light", 0.1), ("strong", 0.22)):
        L.add(f"scenes.screen.flicker.{ak}", ("scene.n_flicker", "Écran instable · {amount}"),
              (("amount", V.AMOUNT_F[ak]),),
              ("scene.t_flicker", "Papillote et se brouille par brefs instants. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, amp=amp: (*_bursts("fade", cycle, 1.3, None, up=0.03, down=0.05, first=0.25,
                                                    share=2, curve=V.LINEAR),
                                           *_bursts("glitch", cycle, 1.3, amp, up=0.03, down=0.06, first=0.7,
                                                    share=2, curve=V.LINEAR)),
              keywords=("instable", "papillote", "flicker", "brouille", "ecran", "vacille"))
    for sp, per in (("normal", 1.2), ("fast", 0.8)):
        L.add(f"scenes.screen.rewind.{sp}", ("scene.n_rewind", "Rembobinage · {speed}"),
              (("speed", V.SPEED_M[sp]),),
              ("scene.t_rewind", "Saccade en arrière, comme une bande qu'on rembobine. {note}"),
              tip_kw=(("note", TIP_LOOP),),
              make=lambda cycle, per=per: (*_bursts("slide", cycle, per, 90.0, up=0.04, down=0.1,
                                                    direction="bottom", first=0.15, share=2, curve=V.LINEAR),
                                           *_bursts("glitch", cycle, per, 0.18, up=0.02, down=0.04, first=0.15,
                                                    share=2, curve=V.LINEAR)),
              keywords=("rembobinage", "rembobine", "rewind", "arriere", "bande", "saccade"))
    return L.families, L.recipes


FAMILIES, SCENES = generate()
