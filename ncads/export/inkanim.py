from __future__ import annotations

from .. import formats as F
from ..anim import parse_fx_prop
from ..model import ANIM_PROPS, AdProject, AnimSegment, FormatDesign
from .common import ExportSettings, cname, document
from .handles import H, finalize
from .templates import Prototypes, default

HOLD_MAX = 0.25


def plays(project: AdProject, key: str) -> bool:
    return project.animated(key)


def _value(proto_value, v):
    if isinstance(proto_value, dict):
        out = dict(proto_value)
        if "X" in out:
            out["X"], out["Y"] = float(v[0]), float(v[1])
        elif "Red" in out:
            out["Red"], out["Green"], out["Blue"], out["Alpha"] = (float(c) for c in v)
        else:
            raise ValueError(f"forme de valeur inconnue dans le gabarit : {proto_value}")
        return out
    return float(v)


def _interpolator(P: Prototypes, seg: AnimSegment) -> H:
    fx = parse_fx_prop(seg.prop)
    type_name = "inkanimEffectInterpolator" if fx else ANIM_PROPS[seg.prop]
    try:
        d = P.proto(type_name, "inkanim")
    except KeyError:
        raise KeyError(f"{type_name} : aucun gabarit .inkanim ne contient ce type. Exporter en "
                       f"JSON une pub vanilla qui l'utilise, puis outils/extraire_gabarits.py") from None
    if fx:
        effect_type, effect_name, param = fx
        d["effectType"] = effect_type
        d["effectName"] = cname(effect_name)
        d["paramName"] = cname(param)
    d["duration"] = float(seg.duration)
    d["startDelay"] = float(seg.start)
    d["startValue"] = _value(d["startValue"], seg.start_value)
    d["endValue"] = _value(d["endValue"], seg.end_value)
    d["interpolationType"] = seg.interp_type
    d["interpolationMode"] = seg.interp_mode
    d["interpolationDirection"] = seg.direction
    d["isAdditive"] = 1 if seg.additive else 0
    d["useRelativeDuration"] = 0
    return H(d)


def _hold_until(project: AdProject, key: str) -> dict[int, list[AnimSegment]]:
    cycle = project.cycle_for(key)
    per_layer = project.segments(key)
    if not cycle or not per_layer:
        return per_layer
    last_i, last = max(((i, s) for i, segs in per_layer.items() for s in segs), key=lambda t: t[1].end)
    gap = cycle - last.end
    if gap > 1e-6:
        dur = min(HOLD_MAX, gap)
        per_layer[last_i].append(AnimSegment(prop=last.prop, start=cycle - dur, duration=dur,
                                             start_value=last.end_value, end_value=last.end_value))
    return per_layer


def _sequence(P: Prototypes, project: AdProject, fmt: F.AdFormat, design: FormatDesign) -> H:
    seq = P.proto("inkanimSequence", "inkanim")
    seq["name"] = cname(fmt.anim_name(project.ad_id))
    defs, targets = [], []
    per_layer = _hold_until(project, fmt.key)
    for i in per_layer:
        d = P.proto("inkanimDefinition", "inkanim")
        d["events"] = []
        d["interpolators"] = [_interpolator(P, s) for s in per_layer[i]]
        defs.append(H(d))
        t = P.proto("inkanimSequenceTargetInfo", "inkanim")
        t["path"] = [i]
        targets.append(H(t))
    pauses = project.pauses_for(fmt.key)
    if pauses:
        d = P.proto("inkanimDefinition", "inkanim")
        evs = []
        for t0 in sorted(pauses):
            e = P.proto("inkanimAdvertPauseEvent", "inkanim")
            e["startTime"] = float(t0)
            evs.append(H(e))
        d["events"] = evs
        d["interpolators"] = []
        defs.append(H(d))
        t = P.proto("inkanimSequenceTargetInfo", "inkanim")
        t["path"] = []
        targets.append(H(t))
    seq["definitions"] = defs
    seq["targets"] = targets
    return H(seq)


def needed(project: AdProject) -> bool:
    return any(plays(project, f.key) for f, _d in project.enabled_formats())


def build(project: AdProject, settings: ExportSettings | None = None, P: Prototypes | None = None) -> dict:
    P = P or default()
    settings = settings or ExportSettings()
    res = P.proto("inkanimAnimationLibraryResource", "inkanim")
    res["sequences"] = [_sequence(P, project, f, d) for f, d in project.enabled_formats() if plays(project, f.key)]
    if not res["sequences"]:
        raise ValueError("aucun format anime : pas de .inkanim a generer")
    from . import paths
    archive_file = ""
    if settings.archive_root:
        archive_file = settings.archive_root.rstrip("\\/") + "\\" + paths.inkanim(project)
    return finalize(document(P, "inkanim", res, archive_file))
