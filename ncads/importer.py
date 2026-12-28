from __future__ import annotations

import json
from pathlib import Path

from . import formats as F
from .model import (ANIM_PROPS, AdProject, AnimSegment, Asset, FormatDesign, Layer, Placement,
                    make_id, merge_orders)

PROP_OF = {v: k for k, v in ANIM_PROPS.items()}


def _v(x):
    return x.get("$value") if isinstance(x, dict) and "$value" in x else x


def _vec(d) -> tuple[float, float]:
    return (d["X"], d["Y"])


def _value(v):
    if isinstance(v, dict):
        if "X" in v:
            return [v["X"], v["Y"]]
        if "Red" in v:
            return [v["Red"], v["Green"], v["Blue"], v["Alpha"]]
    return v


def format_of(library_name: str) -> tuple[str, F.AdFormat] | None:
    for f in F.FORMATS:
        for suf in {f.suffix, f.key}:
            if library_name.endswith("_" + suf):
                return library_name[: -len(suf) - 1], f
    return None


def from_wolvenkit_json(inkwidget_json: dict, inkanim_json: dict | None = None,
                        ad_id: str | None = None) -> tuple[AdProject, list[str]]:
    warnings: list[str] = []
    rc = inkwidget_json["Data"]["RootChunk"]
    seqs: dict[str, dict] = {}
    if inkanim_json is not None:
        for s in inkanim_json["Data"]["RootChunk"].get("sequences") or []:
            S = s["Data"]
            nm = _v(S["name"])
            if nm in seqs:
                warnings.append(f"sequence en double ignoree : {nm}")
                continue
            seqs[nm] = S
    assets: dict[str, Asset] = {}
    layers: dict[str, Layer] = {}
    designs: dict[str, FormatDesign] = {}
    orders: list[list[str]] = []
    prefix = None
    for it in rc["libraryItems"]:
        name = _v(it["name"])
        if name == "Root":
            continue
        fo = format_of(name)
        if fo is None:
            warnings.append(f"library item hors format ignore : {name}")
            continue
        pre, fmt = fo
        prefix = prefix or pre
        root = it["package"]["Data"]["File"]["RootChunk"]["rootWidget"]["Data"]
        if (root["size"]["X"], root["size"]["Y"]) != fmt.size:
            warnings.append(f"{name} : canevas {root['size']['X']}x{root['size']['Y']} au lieu de {fmt.width}x{fmt.height}")
        slots: list[str | None] = []
        placements: dict[str, Placement] = {}
        for ch in (root.get("children") or {}).get("Data", {}).get("children", []):
            w = ch["Data"]
            if w.get("$type") != "inkImageWidget":
                warnings.append(f"{name} : {w.get('$type')} '{_v(w.get('name'))}' non pris en charge, ignore")
                slots.append(None)
                continue
            atlas = _v(w["textureAtlas"]["DepotPath"])
            part = _v(w["texturePart"])
            key = f"{atlas}|{part}"
            if key not in assets:
                aid = make_id(str(part), {a.id for a in assets.values()})
                assets[key] = Asset(id=aid, atlas_path=atlas, part=part)
            wname = _v(w["name"])
            lid = next((l.id for l in layers.values()
                        if l.name == wname and l.asset == assets[key].id and l.id not in placements), None)
            if lid is None:
                lid = make_id(wname, set(layers))
                layers[lid] = Layer(id=lid, asset=assets[key].id, name=wname, fit="free")
            lay = w["layout"]
            m = lay["margin"]
            if m.get("right") or m.get("bottom"):
                warnings.append(f"{name}/{wname} : marge droite/bas non nulle, ignoree")
            rt = w["renderTransform"]
            tc = w["tintColor"]
            placements[lid] = Placement(
                x=m["left"], y=m["top"], anchor=lay["anchor"], anchor_point=_vec(lay["anchorPoint"]),
                h_align=lay["HAlign"], v_align=lay["VAlign"], scale=_vec(rt["scale"]),
                rotation=rt["rotation"], opacity=w["opacity"],
                tint=(tc["Red"], tc["Green"], tc["Blue"], tc["Alpha"]),
                pivot=_vec(w["renderTransformPivot"]), visible=bool(w["visible"]))
            slots.append(lid)
        lc = (root.get("logicController") or {}).get("Data") or {}
        light = None
        if lc.get("$type") == "gameuiAdvertLightColorPickerController":
            c = lc["lightColor"]
            light = (c["Red"], c["Green"], c["Blue"], c["Alpha"])
        design = FormatDesign(key=fmt.key, enabled=True, light_color=light, placements=placements)
        anim_name = None
        for sc in root.get("secondaryControllers") or []:
            if sc["Data"].get("$type") == "inkAnimatedAdvertController":
                anim_name = _v(sc["Data"]["animName"])
        if anim_name and anim_name in seqs:
            S = seqs[anim_name]
            for d, t in zip(S["definitions"], S["targets"]):
                path = t["Data"]["path"]
                D = d["Data"]
                if not path:
                    design.pause_events += [e["Data"]["startTime"] for e in D.get("events") or []
                                            if e["Data"].get("$type") == "inkanimAdvertPauseEvent"]
                    if D.get("interpolators"):
                        warnings.append(f"{anim_name} : interpolateurs sur le canevas racine ignores")
                    continue
                if len(path) != 1 or path[0] >= len(slots) or slots[path[0]] is None:
                    warnings.append(f"{anim_name} : cible {path} non prise en charge")
                    continue
                pl = placements[slots[path[0]]]
                for ip in D.get("interpolators") or []:
                    I = ip["Data"]
                    prop = PROP_OF.get(I["$type"])
                    if prop is None:
                        warnings.append(f"{anim_name} : {I['$type']} non pris en charge en V1")
                        continue
                    if pl.animation is None:
                        pl.animation = []
                    pl.animation.append(AnimSegment(
                        prop=prop, start=I["startDelay"], duration=I["duration"],
                        start_value=_value(I["startValue"]), end_value=_value(I["endValue"]),
                        interp_type=I["interpolationType"], interp_mode=I["interpolationMode"],
                        direction=I["interpolationDirection"], additive=bool(I["isAdditive"])))
        elif anim_name:
            warnings.append(f"{name} : animName {anim_name} introuvable dans l'inkanim")
        orders.append([lid for lid in slots if lid is not None])
        designs[fmt.key] = design
    order = merge_orders(orders)
    proj = AdProject(ad_id=ad_id or prefix or "pub", assets=list(assets.values()),
                     layers=[layers[i] for i in order], formats=designs)
    return proj, warnings


def load(inkwidget_path: str | Path, inkanim_path: str | Path | None = None, ad_id: str | None = None):
    W = json.loads(Path(inkwidget_path).read_text(encoding="utf-8"))
    A = json.loads(Path(inkanim_path).read_text(encoding="utf-8")) if inkanim_path else None
    return from_wolvenkit_json(W, A, ad_id)
