from __future__ import annotations

from dataclasses import replace

from ..recipes import Recipe, Step
from . import vocab as V
from .families import T0, Family, _Lib, blip, fade, fade_move, flicker, glitch_burst, mv, r4, sheen_pass

CATEGORY = "signatures"
CYAN, RED, BLACK = (0.0, 1.0, 1.0, 1.0), (1.0, 0.1, 0.1, 1.0), (0.0, 0.0, 0.0, 1.0)
GREEN, MAGENTA, YELLOW = V.COLOR_RGBA["green"], V.COLOR_RGBA["magenta"], V.COLOR_RGBA["yellow"]
PINK = V.COLOR_RGBA["pink"]
_THUNDER = flicker([(0.03, 0.08), (0.05, 0.14)])

DIRECTIONAL: dict[str, dict[str, str]] = {}
ARC_SIDES = {"left": ("top", "bottom"), "right": ("top", "bottom"), "top": ("left", "right"),
             "bottom": ("left", "right")}
ARC_SIGN = {"top": 1.0, "left": 1.0, "bottom": -1.0, "right": -1.0}

N_DIR = ("special.n_dir", "{name} · depuis {dir}")


def _directional(L: _Lib, group: str, name, tip, steps_of, base_dir: str | None = None, base_id: str | None = None,
                 keywords=()) -> None:
    ids = {}
    root = base_id or group
    for d in V.DIRS:
        pid = root if d == base_dir else f"{root}.{d}"
        ids[d] = pid
        L.add(pid, N_DIR, (("name", name), ("dir", V.DIR[d])), tip, steps_of(d), keywords=keywords)
    DIRECTIONAL[group] = ids


def _arc(d: str, d_in: float, d_out: float, amount: float, ci=V.SINE_OUT, co=V.SINE_IN, **kw) -> Step:
    return Step("arc", direction=d, d_in=d_in, d_out=d_out, amount_in=amount, curve_in=ci, curve_out=co, **kw)


def _shake(t: float, effect: str = "slide", a1: float = 10.0, a2: float = 6.0) -> tuple[Step, ...]:
    if effect == "slide":
        return (*blip("slide", t, 0.03, 0.0, 0.03, amount=a1, direction="top", curve_up=V.LINEAR, curve_down=V.LINEAR),
                *blip("slide", r4(t + 0.15), 0.03, 0.0, 0.03, amount=a2, direction="bottom", curve_up=V.LINEAR,
                      curve_down=V.LINEAR))
    return (*blip(effect, t, 0.03, 0.0, 0.03, amount=a1, curve_up=V.LINEAR, curve_down=V.LINEAR),
            *blip(effect, r4(t + 0.15), 0.03, 0.0, 0.03, amount=-a2, curve_up=V.LINEAR, curve_down=V.LINEAR))


def generate() -> tuple[list[Family], list[Recipe]]:
    L = _Lib()

    L.family("special.impacts", CATEGORY, ("special.fam_impacts", "Impacts"), keywords=("special", "signature"))
    L.add("impact", ("recipe.impact", "Arrivée percutante"), (),
          ("recipe.impact_tip", "Surgit en grand et se pose d'un coup, avec un rebond."),
          (Step("zoom", d_in=0.45, amount_in=1.6), fade_move(0.45, d_out=0.4, fi=0.12)),
          keywords=("zoom", "choc", "pop"))
    L.add("boss", ("recipe.boss", "Entrée du boss"), (),
          ("recipe.boss_tip", "S'écrase depuis l'écran, rougit sous le choc et fait trembler l'image."),
          (Step("zoom", d_in=0.35, d_out=0.4, amount_in=3.0, curve_in=("Quintic", "EasyIn"), curve_out=V.QUAD_IN),
           fade_move(0.35, d_out=0.4, fi=0.1),
           *blip("color", 0.65, 0.02, 0.05, 0.4, color=RED, curve_up=V.LINEAR),
           *_shake(0.65)),
          keywords=("boss", "choc", "impact", "ecrase", "rouge", "slam"))
    L.add("slam", ("recipe.slam", "Coup de tampon"), (),
          ("recipe.slam_tip", "S'abat d'en haut comme un tampon, légèrement de travers, et fait trembler l'image."),
          (Step("zoom", d_in=0.25, d_out=0.3, amount_in=2.0, curve_in=("Quintic", "EasyIn"), curve_out=V.QUAD_IN),
           Step("rotate", d_in=0.25, d_out=0.3, amount_in=-8.0, curve_in=("Quintic", "EasyIn"), curve_out=V.QUAD_IN),
           fade_move(0.25, d_out=0.3, fi=0.05), *glitch_burst(0.6, 0.3)),
          keywords=("tampon", "stamp", "choc", "valide", "approuve"))
    L.add("spotlight", ("recipe.spotlight", "Coup de projecteur"), (),
          ("recipe.spotlight_tip2", "Surgit avec un rebond, puis un reflet appuyé le balaie."),
          (mv("zoom", 0.5, "bounce", amount_in=1.3), fade_move(0.5), sheen_pass(0.9, 0.9, 0.8)),
          keywords=("projecteur", "star", "lumiere", "spotlight"))
    t_hit = r4(T0 + 0.45)

    def meteor(d):
        return (_arc(d, 0.45, 0.4, 60.0, V.QUAD_IN, V.QUAD_IN),
                Step("zoom", d_in=0.45, d_out=0.4, amount_in=1.6, curve_in=V.QUAD_IN, curve_out=V.QUAD_IN),
                fade_move(0.45, d_out=0.4, fi=0.1),
                *blip("color", t_hit, 0.02, 0.05, 0.4, color=RED, curve_up=V.LINEAR),
                *_shake(t_hit, "rotate", 3.0, 2.0))
    _directional(L, "meteor", ("special.meteor", "Météore"),
                 ("special.meteor_tip2", "Plonge en diagonale depuis un bord, grossit et s'écrase : éclat rouge et secousse."),
                 meteor, keywords=("meteore", "chute", "crash", "impact", "arc", "rouge"))
    L.add("shockwave", ("special.shockwave", "Onde de choc"), (),
          ("special.shockwave_tip", "Surgit avec un rebond, puis une onde de choc le secoue et le glitche."),
          (mv("zoom", 0.5, "bounce", amount_in=0.3), fade_move(0.5, fi=0.1), *glitch_burst(0.85, 0.5),
           *_shake(0.85, "slide", 12.0, 8.0)),
          keywords=("onde", "choc", "explosion", "secousse", "glitch", "shockwave"))

    L.family("special.cyber", CATEGORY, ("special.fam_cyber", "Cyber et glitch"), keywords=("special", "signature"))
    L.add("hologram", ("recipe.hologram", "Hologramme"), (),
          ("recipe.hologram_tip", "Apparaît en fondu, glitché et teinté de cyan, puis un reflet le traverse."),
          (fade_move(0.6, d_out=0.4, fi=0.25, fo=0.25),
           Step("glitch", d_in=0.4, amount_in=0.3),
           Step("color", d_in=0.6, color_in=CYAN),
           Step("sweep", t_in=1.0, d_in=1.5, never=True)), keywords=("holo", "projection", "cyber"))
    L.add("corrupt", ("recipe.corrupt", "Signal corrompu"), (),
          ("recipe.corrupt_tip", "Arrive en glitch fort, penché et rougi, puis se stabilise."),
          (Step("glitch", d_in=0.5, amount_in=0.6),
           Step("shear", d_in=0.5, amount_in=0.4),
           Step("color", d_in=0.5, color_in=RED)), keywords=("glitch", "bug", "rouge"))
    L.add("warp", ("recipe.warp", "Distorsion"), (),
          ("recipe.warp_tip", "Arrive tordu et glitché, puis se remet en forme d'un coup élastique."),
          (mv("shear", 0.6, "elastic", amount_in=0.8), mv("zoom", 0.6, "elastic", amount_in=0.7),
           Step("glitch", d_in=0.5, d_out=0.5, amount_in=0.4, curve_in=V.LINEAR, curve_out=V.LINEAR), fade_move(0.6)),
          keywords=("distorsion", "tordu", "elastique", "glitch", "warp"))
    L.add("thunder", ("recipe.thunder", "Coup de tonnerre"), (),
          ("recipe.thunder_tip", "Trois éclairs secs, glitchés et penchés, comme un orage."),
          (*_THUNDER[:-1], replace(_THUNDER[-1], d_out=0.15, out_delay=0.225),
           Step("glitch", t_in=_THUNDER[-1].t_in, d_in=0.3, d_out=0.3, amount_in=0.5, curve_in=V.LINEAR,
                curve_out=V.LINEAR),
           mv("shear", 0.3, "sharp", t=_THUNDER[-1].t_in, amount_in=0.3)),
          keywords=("orage", "eclair", "tonnerre", "storm", "flash"))
    _directional(L, "data_stream", ("recipe.data_stream", "Flux de données"),
                 ("recipe.data_stream_tip2", "Glisse depuis un bord, teinté de vert et parasité, comme un flux de code."),
                 lambda d: (mv("slide", 0.4, "sharp", direction=d),
                            Step("glitch", d_in=0.6, d_out=0.4, amount_in=0.35, curve_in=V.LINEAR, curve_out=V.LINEAR),
                            Step("color", d_in=0.8, d_out=0.4, color_in=GREEN), fade_move(0.4)),
                 base_dir="right", keywords=("donnees", "code", "flux", "vert", "matrix", "data"))
    _directional(L, "matrix", ("recipe.matrix2", "Code vert"),
                 ("recipe.matrix_tip3", "Arrive d'un bord avec un rebond, teinté de vert et glitché."),
                 lambda d: (mv("slide", 0.7, "bounce", direction=d),
                            Step("color", d_in=1.0, d_out=0.5, color_in=GREEN),
                            Step("glitch", d_in=0.6, d_out=0.4, amount_in=0.3, curve_in=V.LINEAR, curve_out=V.LINEAR)),
                 base_dir="top", keywords=("code", "vert", "matrix", "tombe", "hacker", "code qui tombe"))
    L.add("teleport", ("special.teleport", "Téléportation"), (),
          ("special.teleport_tip", "Surgit d'un point, glitché et teinté de cyan, comme une téléportation."),
          (mv("zoom", 0.4, "sharp", amount_in=0.05),
           Step("glitch", d_in=0.5, d_out=0.4, amount_in=0.5, curve_in=V.LINEAR, curve_out=V.LINEAR),
           Step("color", d_in=0.6, d_out=0.4, color_in=CYAN), fade_move(0.4)),
          keywords=("teleportation", "teleport", "point", "cyan", "glitch", "sci-fi"))
    L.add("interference", ("special.interference", "Interférence"), (),
          ("special.interference_tip", "En place, l'image est prise deux fois d'interférences : penchée et glitchée."),
          (fade(0.3),
           *blip("shear", 2.0, 0.04, 0.12, 0.06, amount=0.4, curve_up=V.LINEAR, curve_down=V.LINEAR),
           *blip("glitch", 2.0, 0.04, 0.12, 0.06, amount=0.5, curve_up=V.LINEAR, curve_down=V.LINEAR),
           *blip("shear", 3.0, 0.04, 0.12, 0.06, amount=-0.4, curve_up=V.LINEAR, curve_down=V.LINEAR),
           *blip("glitch", 3.0, 0.04, 0.12, 0.06, amount=0.4, curve_up=V.LINEAR, curve_down=V.LINEAR)),
          keywords=("interference", "parasite", "signal", "glitch", "penche"))

    L.family("special.elegant", CATEGORY, ("special.fam_elegant", "Élégants"), keywords=("special", "signature"))
    _directional(L, "gentle", ("recipe.gentle", "Entrée en douceur"),
                 ("recipe.gentle_tip2", "Arrive doucement d'un bord, en fondu."),
                 lambda d: (fade_move(1.0, d_out=0.4, fi=0.6, fo=0.3, curve=V.SOFT),
                            Step("slide", direction=d, d_in=1.0, amount_in=60.0, curve_in=("Sinusoidal", "EasyInOut"))),
                 base_dir="bottom", keywords=("doux", "monte", "elegant"))
    _directional(L, "corporate", ("recipe.corporate", "Présentation corporate"),
                 ("recipe.corporate_tip2", "Arrive doucement d'un bord en fondu, puis un reflet discret le traverse."),
                 lambda d: (mv("slide", 0.8, "soft", direction=d, amount_in=40.0),
                            fade_move(0.8, fi=0.4, fo=0.4, curve=V.SOFT), sheen_pass(1.3, 1.5, 0.25)),
                 base_dir="bottom", keywords=("corporate", "entreprise", "sobre", "pro", "elegant", "logo"))
    _directional(L, "reveal", ("recipe.reveal", "Révélation"),
                 ("recipe.reveal_tip2", "Se dévoile depuis un bord, puis un reflet le traverse."),
                 lambda d: (Step("wipe", direction=d, d_in=0.8), Step("sweep", t_in=1.2, d_in=1.5, never=True)),
                 base_dir="left", keywords=("devoile", "reflet", "balayage"))

    L.family("special.ambiance", CATEGORY, ("special.fam_ambiance", "Ambiance et cinéma"),
             keywords=("special", "signature"))
    L.add("cinema", ("recipe.cinema", "Générique de cinéma"), (),
          ("recipe.cinema_tip2", "Un fondu lent et un léger recul, comme un titre de film."),
          (fade(1.5, curve=V.SOFT),
           Step("zoom", d_in=3.0, d_out=1.0, amount_in=1.08, curve_in=V.SINE_OUT, curve_out=V.SINE_IN)),
          keywords=("film", "titre", "lent", "elegant", "movie"))
    _directional(L, "ghost", ("recipe.ghost", "Apparition fantôme"),
                 ("recipe.ghost_tip3", "Arrive lentement d'un bord, pâle et bleuté, comme un spectre."),
                 lambda d: (fade_move(1.5, d_out=1.0, fi=0.7, fo=0.4, curve=V.SOFT),
                            Step("color", d_in=1.5, d_out=1.0, color_in=CYAN, curve_in=V.SOFT, curve_out=V.SOFT),
                            mv("slide", 1.5, "soft", direction=d, amount_in=30.0)),
                 base_dir="bottom", keywords=("fantome", "spectre", "flou", "ghost", "brume"))
    L.add("dream", ("special.dream", "Rêverie"), (),
          ("special.dream_tip", "Un fondu lent, un léger zoom et une teinte rose qui s'efface."),
          (fade(1.5, curve=V.SOFT),
           Step("zoom", d_in=3.0, d_out=1.0, amount_in=1.06, curve_in=V.SINE_OUT, curve_out=V.SINE_IN),
           Step("color", d_in=2.0, d_out=1.0, color_in=PINK, curve_in=V.SOFT, curve_out=V.SOFT)),
          keywords=("reve", "doux", "rose", "romantique", "dream"))

    L.family("special.lights", CATEGORY, ("special.fam_lights", "Lumière"), keywords=("special", "signature"))
    L.add("neon", ("recipe.neon", "Néon qui s'allume"), (),
          ("recipe.neon_tip2", "Trois clignotements rapides, puis le calque reste allumé."),
          (Step("fade", t_in=0.30, d_in=0.06, t_out=0.40, d_out=0.05, curve_in=("Linear", "EasyIn")),
           Step("fade", t_in=0.55, d_in=0.06, t_out=0.66, d_out=0.05, curve_in=("Linear", "EasyIn")),
           Step("fade", t_in=0.85, d_in=0.10, curve_in=("Linear", "EasyIn"))),
          keywords=("neon", "allume", "enseigne"))
    L.add("billboard", ("recipe.billboard", "Panneau qui s'allume"), (),
          ("recipe.billboard_tip", "Sort lentement du noir, comme un panneau qui chauffe, puis un reflet passe."),
          (Step("color", d_in=1.2, d_out=0.5, color_in=BLACK, curve_in=V.LINEAR, curve_out=V.LINEAR),
           fade_move(1.2, d_out=0.5, fi=0.1), sheen_pass(1.6, 1.2, 0.4)),
          keywords=("panneau", "affiche", "allume", "noir", "billboard"))
    L.add("flash", ("special.flash", "Flash photo"), (),
          ("special.flash_tip", "Un éclair, un noir bref, puis il s'allume doucement."),
          (Step("fade", t_in=0.30, d_in=0.03, t_out=0.40, d_out=0.06, curve_in=V.LINEAR, curve_out=V.LINEAR),
           Step("fade", t_in=0.70, d_in=0.8, curve_in=V.SOFT, curve_out=V.SOFT)),
          keywords=("flash", "photo", "eclair", "appareil", "camera"))
    L.add("strobe", ("special.strobe", "Stroboscope"), (),
          ("special.strobe_tip", "Six éclairs rapides, puis il reste allumé."),
          tuple(flicker([(0.04, 0.06)] * 6, final_in=0.05)),
          keywords=("stroboscope", "strobe", "clignote", "eclairs", "fete"))

    L.family("special.fun", CATEGORY, ("special.fam_fun", "Fun"), keywords=("special", "signature"))
    L.add("pop", ("recipe.pop", "Pop"), (),
          ("recipe.pop_tip", "Surgit d'un point en tournant, d'un rebond élastique et coloré."),
          (mv("zoom", 0.5, "elastic", amount_in=0.05), mv("rotate", 0.5, "elastic", amount_in=-15.0),
           Step("color", d_in=0.4, d_out=0.3, color_in=MAGENTA)),
          keywords=("pop", "fun", "rebond", "cartoon", "elastique"))
    _directional(L, "drop", ("recipe.drop2", "Arrivée tournoyante"),
                 ("recipe.drop_tip2", "Arrive d'un bord en tournant légèrement, et se pose."),
                 lambda d: (Step("slide", direction=d, d_in=0.6), Step("rotate", d_in=0.6, amount_in=12.0),
                            fade_move(0.6, d_out=0.4, fi=0.12)),
                 base_dir="top", keywords=("tombe", "chute", "glisse", "tombe du ciel", "tourne"))
    L.add("spin", ("special.spin", "Toupie"), (),
          ("special.spin_tip", "Tourne d'un tour complet en grandissant, avec un rebond."),
          (mv("rotate", 0.8, "bounce", amount_in=-360.0), mv("zoom", 0.8, "bounce", amount_in=0.3),
           fade_move(0.8, fi=0.15)),
          keywords=("toupie", "tourne", "tour", "spin", "fun"))
    L.add("jelly", ("special.jelly", "Gelée"), (),
          ("special.jelly_tip", "Arrive en tremblant comme une gelée : penché et élastique."),
          (mv("shear", 0.8, "elastic", amount_in=0.5), mv("zoom", 0.8, "elastic", amount_in=1.3),
           fade_move(0.8, fi=0.1)),
          keywords=("gelee", "jelly", "tremble", "elastique", "fun", "mou"))
    _directional(L, "bounce_in", ("special.bounce_in", "Rebondit"),
                 ("special.bounce_in_tip", "Arrive d'un bord avec un rebond et se dandine en se posant."),
                 lambda d: (mv("slide", 0.7, "bounce", direction=d), mv("rotate", 0.7, "elastic", amount_in=-10.0),
                            fade_move(0.7)),
                 keywords=("rebond", "dandine", "fun", "cartoon"))

    L.family("special.arcs", CATEGORY, ("special.fam_arcs2", "Diagonales"),
             keywords=("special", "signature", "arc", "diagonale", "cercle", "courbe", "coin"))
    for sign_side in ("a", "b"):
        ids = {}
        for d in V.DIRS:
            side = ARC_SIDES[d][0 if sign_side == "a" else 1]
            pid = f"arc.{d}.{side}"
            ids[d] = pid
            L.add(pid, ("special.n_arc2", "Diagonale depuis {dir} · par {side}"),
                  (("dir", V.DIR[d]), ("side", V.DIR[side])),
                  ("special.t_arc2", "Arrive d'un bord en diagonale courbe et repart par le bord opposé, du même "
                                     "côté."),
                  (_arc(d, 0.9, 0.7, ARC_SIGN[side] * 90.0), fade_move(0.9, d_out=0.7)))
        DIRECTIONAL[f"arc_{sign_side}"] = ids
    _directional(L, "throw", ("special.throw", "Lancer"),
                 ("special.throw_tip2", "Arrive d'un bord en diagonale, en faisant un tour sur lui-même, comme lancé."),
                 lambda d: (_arc(d, 0.7, 0.5, 120.0, V.QUAD_OUT, V.QUAD_IN),
                            Step("rotate", d_in=0.7, d_out=0.5, amount_in=-360.0, curve_in=V.QUAD_OUT,
                                 curve_out=V.QUAD_IN),
                            fade_move(0.7, d_out=0.5)),
                 keywords=("lancer", "jete", "tourne", "throw"))
    _directional(L, "boomerang", ("special.boomerang", "Boomerang"),
                 ("special.boomerang_tip2", "Arrive en diagonale en tournoyant, puis repart vers son bord "
                                            "d'entrée par l'autre côté."),
                 lambda d: (_arc(d, 0.8, 0.8, 120.0, direction_out=d, amount_out=-120.0),
                            Step("rotate", d_in=0.8, d_out=0.8, amount_in=-720.0, amount_out=720.0,
                                 curve_in=V.SINE_OUT, curve_out=V.SINE_IN),
                            fade_move(0.8)),
                 keywords=("boomerang", "retour", "boucle", "tourne"))
    _directional(L, "grow_arc", ("special.grow_arc2", "Diagonale qui grandit"),
                 ("special.grow_arc_tip2", "Arrive d'un bord en diagonale, en grandissant depuis tout petit."),
                 lambda d: (_arc(d, 1.0, 0.7, 90.0),
                            Step("zoom", d_in=1.0, d_out=0.7, amount_in=0.2, curve_in=V.SINE_OUT, curve_out=V.SINE_IN),
                            fade_move(1.0, d_out=0.7)),
                 keywords=("grandit", "zoom", "arc", "apparait"))

    L.family("special.arcs_nervous", CATEGORY, ("special.fam_arcs_nervous", "Diagonales nerveuses"),
             keywords=("special", "signature", "arc", "diagonale", "courbe", "nerveux"))
    lean = {"left": -1.0, "right": 1.0, "top": 1.0, "bottom": -1.0}
    for key, s, name, tip in (("arc_lean", 0.8, ("special.arc_lean", "Diagonale penchée"),
                               ("special.arc_lean_tip", "Arrive en diagonale courbe, penché par la vitesse, et se "
                                                        "redresse en se posant.")),
                              ("arc_lean_slow", 1.3, ("special.arc_lean_slow", "Diagonale penchée lente"),
                               ("special.arc_lean_slow_tip", "Comme la diagonale penchée, en plus ample et plus "
                                                             "lent."))):
        _directional(L, key, name, tip,
                     lambda d, s=s: (_arc(d, s, r4(s * 0.75), 90.0),
                                     Step("shear", d_in=s, d_out=r4(s * 0.75), amount_in=lean[d] * 0.4,
                                          curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN),
                                     fade_move(s, d_out=r4(s * 0.75))),
                     keywords=("penche", "vitesse", "arc", "diagonale"))
    _directional(L, "arc_glitch", ("special.arc_glitch", "Diagonale glitchée"),
                 ("special.arc_glitch_tip", "Arrive en diagonale courbe en glitchant, et se stabilise en se posant."),
                 lambda d: (_arc(d, 0.8, 0.6, 90.0),
                            Step("glitch", d_in=0.8, d_out=0.6, amount_in=0.45, curve_in=V.LINEAR, curve_out=V.LINEAR),
                            fade_move(0.8, d_out=0.6)),
                 keywords=("glitch", "bug", "arc", "diagonale", "cyber"))
    _directional(L, "arc_teleport", ("special.arc_teleport", "Téléportation en diagonale"),
                 ("special.arc_teleport_tip", "Surgit en diagonale éclair, glitché et teinté de cyan, comme "
                                              "téléporté."),
                 lambda d: (_arc(d, 0.35, 0.3, 60.0, V.QUAD_OUT, V.QUAD_IN),
                            Step("glitch", d_in=0.5, d_out=0.3, amount_in=0.7, curve_in=V.LINEAR, curve_out=V.LINEAR),
                            Step("color", d_in=0.6, d_out=0.3, color_in=CYAN, curve_in=V.QUAD_OUT, curve_out=V.QUAD_IN),
                            fade_move(0.35, d_out=0.3)),
                 keywords=("teleportation", "surgit", "glitch", "cyan", "arc", "cyber"))
    return L.families, L.recipes


FAMILIES, SPECIALS = generate()
