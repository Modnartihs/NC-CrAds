from __future__ import annotations

from ..i18n import language, tr
from ..model import Animation

EFFECT_LABELS = {"fade": ("fx.fade", "Fondu"), "slide": ("fx.slide", "Glissé"), "arc": ("fx.arc2", "Diagonale"),
                 "zoom": ("fx.zoom", "Zoom"),
                 "rotate": ("fx.rotate", "Rotation"), "color": ("fx.color", "Couleur"),
                 "shear": ("fx.shear", "Inclinaison"), "wipe": ("fx.wipe", "Balayage"),
                 "glitch": ("fx.glitch", "Glitch"), "sweep": ("fx.sweep", "Reflet"),
                 "focus": ("fx.focus", "Mise au point")}
EFFECT_GLYPHS = {"fade": "◐", "slide": "⇄", "arc": "↗", "zoom": "⤢", "rotate": "⟳", "color": "◆", "shear": "▱",
                 "wipe": "▤", "glitch": "≋", "sweep": "✧", "focus": "◎"}
DIR_LABELS = {"left": ("dir.left", "la gauche"), "right": ("dir.right", "la droite"), "top": ("dir.top", "le haut"),
              "bottom": ("dir.bottom", "le bas")}
EFFECT_PROP = {"fade": "opacity", "slide": "translation", "arc": "translation", "zoom": "scale", "rotate": "rotation",
               "color": "color", "shear": "shear"}
FX_TYPES = {"wipe": ("inkanimEffectInterpolator", "inkLinearWipeEffect"),
            "glitch": ("inkanimEffectInterpolator", "inkGlitchEffect"),
            "sweep": ("inkanimEffectInterpolator", "inkLightSweepEffect"),
            "focus": ("inkanimEffectInterpolator", "inkBoxBlurEffect")}
EFFECT_DIRECTIONS = {"slide": ("left", "right", "top", "bottom"), "arc": ("left", "right", "top", "bottom"),
                     "wipe": ("left", "right", "top", "bottom"),
                     "sweep": ("left", "right")}
DIRECTIONAL = tuple(EFFECT_DIRECTIONS)

SFX_LABELS = {"blur": ("sfx.blur", "Flou"), "glow": ("sfx.glow", "Lueur"), "fill": ("sfx.fill", "Remplissage de couleur"),
              "correct": ("sfx.correct", "Correction de couleur")}
SFX_GLYPHS = {"blur": "▒", "glow": "✺", "fill": "■", "correct": "◑"}
SFX_TYPES = {"blur": "inkBoxBlurEffect", "glow": "inkInnerGlowEffect", "fill": "inkColorFillEffect",
             "correct": "inkColorCorrectionEffect"}


def has_template(type_name: str) -> bool:
    from ..export.templates import default
    try:
        return default().has(type_name)
    except Exception:
        return False


def static_available(kind: str) -> bool:
    return has_template(SFX_TYPES[kind])


def recipe_available(recipe) -> bool:
    return all(effect_available(e) for e in {s.effect for s in recipe.steps_for(None)}) and all(
        static_available(k) for k, _p in recipe.statics)


def recipe_display_name(recipe_id: str) -> str:
    from .. import presets
    return presets.display_name(recipe_id)


def preset_name(layer, g) -> str:
    if g.name:
        return g.name
    same = [x.id for x in layer.groups if not x.name and x.recipe == g.recipe]
    base = recipe_display_name(g.recipe)
    return f"{base} {same.index(g.id) + 1}" if len(same) > 1 and g.id in same else base


def preset_tip(g) -> str:
    from .. import presets
    return presets.tip_text(g.recipe)


def group_summary(n_anims: int, n_effects: int) -> str:
    parts = []
    if n_anims:
        parts.append(tr("grp.one_anim", "1 animation") if n_anims == 1
                     else tr("grp.n_anims2", "{n} animations", n=n_anims))
    if n_effects:
        parts.append(tr("grp.one_effect", "1 effet") if n_effects == 1
                     else tr("grp.n_effects2", "{n} effets", n=n_effects))
    return " · ".join(parts)


def static_summary(e) -> str:
    if e.kind == "blur":
        return tr("sfx.sum_blur", "force {v}", v=f"{float(e.param('intensity')):g}")
    if e.kind in ("glow", "fill"):
        r, g, b, _a = (max(0, min(255, round(float(c) * 255))) for c in e.param("color"))
        return f"#{r:02X}{g:02X}{b:02X}"
    return tr("sfx.sum_correct", "lum. {b} · contr. {c} · sat. {s}", b=f"{float(e.param('brightness')):g}",
              c=f"{float(e.param('contrast')):g}", s=f"{float(e.param('saturation')):g}")


def effect_available(effect: str) -> bool:
    from ..export.templates import default
    from ..model import ANIM_PROPS
    try:
        need = FX_TYPES.get(effect) or (ANIM_PROPS[EFFECT_PROP[effect]],)
        return all(default().has(t) for t in need)
    except Exception:
        return False


def seconds(v: float) -> str:
    s = f"{v:.2f}"
    return s.replace(".", ",") if language() == "fr" else s


def effect_name(effect: str) -> str:
    return tr(*EFFECT_LABELS.get(effect, ("fx.fade", effect)))


JUMP_WHAT = {"translation": ("jump.translation", "la position"), "scale": ("jump.scale", "la taille"),
             "rotation": ("jump.rotation", "la rotation"), "shear": ("jump.shear", "l'inclinaison"),
             "color": ("jump.color", "la teinte"), "glitch": ("jump.glitch", "le glitch"),
             "focus": ("jump.focus", "le flou")}


def _jump_value(prop: str, v) -> str:
    v = v[0] if isinstance(v, (list, tuple)) else v
    if prop == "rotation":
        return f"{v:.0f}°"
    s = f"{v:+.2f}" if prop == "shear" else f"{v:.2f}"
    return s.replace(".", ",") if language() == "fr" else s


def jump_text(j) -> str:
    from ..anim import jump_effect
    key = jump_effect(j.prop) if j.prop.startswith("fx:") else j.prop
    what = tr(*JUMP_WHAT.get(key, ("jump.other", "une propriété")))
    when = tr("jump.when0", "au début du cycle") if j.t <= 1e-9 else tr("jump.when", "à {t} s", t=seconds(j.t))
    if j.prop in ("rotation", "shear") or j.prop.startswith("fx:"):
        head = tr("jump.values", "Saut au bouclage : {what} passe d'un coup de {a} à {b} ({when}), alors que le "
                                 "calque est visible.", what=what, a=_jump_value(j.prop, j.before),
                  b=_jump_value(j.prop, j.after), when=when)
    else:
        head = tr("jump.plain", "Saut au bouclage : {what} change d'un coup ({when}), alors que le calque est "
                                "visible.", what=what, when=when)
    return head + " " + tr("jump.fix", "Sans saut : une sortie qui finit comme l'entrée commence (en miroir), "
                                       "ou un fondu de sortie.")


def anim_summary(a: Animation) -> str:
    ap, dp = a.appear, a.disappear
    out = tr("anim.never_short", "jamais") if dp.never else f"{seconds(dp.start)}→{seconds(dp.end)} s"
    inn = tr("anim.skip_short", "déjà là") if ap.skip else f"{seconds(ap.start)}→{seconds(ap.end)}"
    return f"{inn} · {out}"


def anim_name(layer, a: Animation) -> str:
    same = [x.id for x in layer.animations if x.effect == a.effect]
    name = effect_name(a.effect)
    return f"{name} {same.index(a.id) + 1}" if len(same) > 1 and a.id in same else name


def anim_row_text(layer, a: Animation) -> str:
    return f"{EFFECT_GLYPHS.get(a.effect, '•')} {anim_name(layer, a)}    {anim_summary(a)}"


def anim_tooltip(a: Animation) -> str:
    ap, dp = a.appear, a.disappear
    lines = [tr("anim.tip_skip", "Apparition : aucune, le calque est déjà en place (dès {a} s)", a=seconds(ap.start))
             if ap.skip else
             tr("anim.tip_appear", "Apparition : de {a} à {b} s", a=seconds(ap.start), b=seconds(ap.end))]
    if dp.never:
        lines.append(tr("anim.tip_never", "Disparition : jamais (reste affiché jusqu'à la fin du cycle)"))
    else:
        lines.append(tr("anim.tip_disappear", "Disparition : de {a} à {b} s", a=seconds(dp.start), b=seconds(dp.end)))
    if a.effect == "slide":
        lines.append(tr("anim.tip_slide", "Entre depuis {a}, sort vers {b}", a=tr(*DIR_LABELS[ap.direction]),
                        b=tr(*DIR_LABELS[dp.direction])))
    if a.effect == "arc":
        lines.append(tr("anim.tip_arc2", "Arrive depuis {a} en diagonale, repart vers {b}",
                        a=tr(*DIR_LABELS[ap.direction]), b=tr(*DIR_LABELS[dp.direction])))
    if a.effect == "wipe":
        lines.append(tr("anim.tip_wipe", "Se dévoile depuis {a}, s'efface vers {b}", a=tr(*DIR_LABELS[ap.direction]),
                        b=tr(*DIR_LABELS[a.out_direction()])))
    if a.effect == "sweep":
        lines.append(tr("anim.tip_sweep", "Un reflet traverse le calque depuis {a} (le calque reste affiché)",
                        a=tr(*DIR_LABELS[ap.direction])))
    if a.effect == "color":
        lines.append(tr("anim.tip_color", "Part d'une couleur et revient à la teinte du calque"))
    lines.append(tr("anim.tip_box2", "Case : animation active dans ce format (réglages communs à tous les formats)."))
    return "\n".join(lines)
