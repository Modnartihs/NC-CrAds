from __future__ import annotations

from ..model import AdProject, Asset

LEVEL_SUFFIXES = ("", "_1080p", "_720p")


def inkwidget(p: AdProject) -> str:
    return f"{p.root()}\\{p.ad_id}.inkwidget"


def inkanim(p: AdProject) -> str:
    return f"{p.root()}\\{p.ad_id}_animations.inkanim"


def generated(asset: Asset) -> bool:
    return not asset.atlas_path


def atlas(p: AdProject, asset: Asset) -> tuple[str, str]:
    if asset.atlas_path:
        return asset.atlas_path, asset.part or asset.id
    return f"{p.root()}\\{asset.id}.inkatlas", asset.id


def textures(p: AdProject, asset: Asset) -> list[str]:
    return [f"{p.root()}\\{asset.id}{s}.xbm" for s in LEVEL_SUFFIXES]


def used_assets(p: AdProject) -> list[Asset]:
    seen: list[str] = []
    for f, _d in p.enabled_formats():
        for layer, _pl in p.children(f.key):
            if layer.asset not in seen:
                seen.append(layer.asset)
    return [p.asset(a) for a in seen]
