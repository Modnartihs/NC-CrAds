from __future__ import annotations

from .anim import EffectNode, effect_plan, fx_node_name, fx_scope
from .model import STATIC_FX, Layer, Placement

GLOW_OFFSET = (0.0, -1.09)
BLUR_SAMPLES = 12
CENSOR_INTENSITY = 2.0


def rgba255(c) -> tuple[int, int, int, int]:
    return tuple(int(round(max(0.0, min(1.0, float(x))) * 255)) for x in c)


def static_nodes(layer: Layer, key: str, size: tuple[float, float], taken: set[str] | None = None) -> list[EffectNode]:
    taken = set(taken or ())
    scope = fx_scope(layer.id)
    out: list[EffectNode] = []
    for e in layer.effects:
        if e.kind not in STATIC_FX or not e.active_in(key):
            continue
        if e.kind == "blur":
            i = float(e.param("intensity"))
            out += [EffectNode("BoxBlur", fx_node_name("BoxBlur", scope, f"s{n}"),
                               {"blurDimension": dim, "intensity": i, "samples": BLUR_SAMPLES})
                    for n, dim in enumerate(("Horizontal", "Vertical"))]
        elif e.kind == "glow":
            r, g, b, a = rgba255(e.param("color"))
            out.append(EffectNode("InnerGlow", fx_node_name("InnerGlow", scope, "s0"),
                                  {"colorR": r, "colorG": g, "colorB": b, "colorA": a,
                                   "offsetX": GLOW_OFFSET[0], "offsetY": GLOW_OFFSET[1]}))
        elif e.kind == "fill":
            r, g, b, a = rgba255(e.param("color"))
            out.append(EffectNode("ColorFill", fx_node_name("ColorFill", scope, "s0"),
                                  {"colorR": r, "colorG": g, "colorB": b, "colorA": a,
                                   "saturation": float(e.param("amount"))}))
        elif e.kind == "correct":
            out.append(EffectNode("ColorCorrection", fx_node_name("ColorCorrection", scope, "s0"),
                                  {"brightness": float(e.param("brightness")), "contrast": float(e.param("contrast")),
                                   "saturation": float(e.param("saturation"))}))
    if layer.censor:
        k = 0
        while fx_node_name("Glitch", scope, k) in taken:
            k += 1
        out.append(EffectNode("Censorship", fx_node_name("Glitch", scope, k), {"censorshipFlags": layer.censor,
                                                            "intensity": CENSOR_INTENSITY, "offsetX": 0.0,
                                                            "offsetY": 0.0, "sizeX": float(size[0]),
                                                            "sizeY": float(size[1])}))
    return out


def layer_nodes(layer: Layer, pl: Placement, key: str, size: tuple[float, float]) -> list[EffectNode]:
    animated = effect_plan(layer.animations, key, size, scope=fx_scope(layer.id))[0] \
        if pl.animation is None else []
    return static_nodes(layer, key, size, {n.name for n in animated}) + animated
