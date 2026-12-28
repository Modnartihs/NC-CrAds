from __future__ import annotations

from .. import formats as F
from ..effects import layer_nodes
from ..model import AdProject, FormatDesign, Layer, Placement
from . import paths
from .common import ExportSettings, cname, depot, depot_empty, document
from .handles import H, Ref, adopt, finalize
from .templates import Prototypes, default

PACKAGE, PACKAGE_DATA = "package", "packageData"


def _backend(P: Prototypes, owner: H, hidden: bool = False) -> H:
    b = P.proto("inkWidgetBackendData", "inkwidget")
    b["isHiddenInEditor"] = 1 if hidden else 0
    b["owner"] = Ref(owner)
    return H(b)


def _set_vec(v: dict, xy) -> None:
    v["X"], v["Y"] = float(xy[0]), float(xy[1])


def _effects(P: Prototypes, layer: Layer, pl: Placement, key: str, size: tuple[int, int]) -> list[H]:
    out = []
    for node in layer_nodes(layer, pl, key, size):
        e = P.proto(f"ink{node.type}Effect", "inkwidget")
        e["effectName"] = cname(node.name)
        e["isEnabled"] = 1
        for k, v in {**node.params, **node.rest}.items():
            e[k] = v if isinstance(v, (str, int)) else float(v)
        out.append(H(e))
    return out


def _pose(d: dict, layer: Layer, pl: Placement) -> None:
    d["name"] = cname(layer.widget_name)
    lay = d["layout"]
    lay["anchor"] = pl.anchor
    _set_vec(lay["anchorPoint"], pl.anchor_point)
    lay["HAlign"], lay["VAlign"] = pl.h_align, pl.v_align
    m = lay["margin"]
    m["left"], m["top"], m["right"], m["bottom"] = pl.x, pl.y, 0, 0
    rt = d["renderTransform"]
    rt["rotation"] = float(pl.rotation)
    _set_vec(rt["scale"], pl.scale)
    _set_vec(rt["shear"], (0, 0))
    _set_vec(rt["translation"], (0, 0))
    _set_vec(d["renderTransformPivot"], pl.pivot)
    d["opacity"] = float(pl.opacity)
    tc = d["tintColor"]
    tc["Red"], tc["Green"], tc["Blue"], tc["Alpha"] = (float(c) for c in pl.tint)
    d["visible"] = 1 if pl.visible else 0


def _image(P: Prototypes, project: AdProject, layer: Layer, pl: Placement, parent: H, copy: str,
           key: str = "") -> H:
    asset = project.asset(layer.asset)
    d = P.image()
    atlas_path, part = paths.atlas(project, asset)
    _pose(d, layer, pl)
    d["fitToContent"] = 1
    d["textureAtlas"] = depot(atlas_path, "Soft" if copy == PACKAGE else "Default")
    d["texturePart"] = cname(part)
    d["effects"] = _effects(P, layer, pl, key, (asset.width, asset.height)) if key else []
    d["parentWidget"] = Ref(parent)
    h = H(d)
    d["backendData"] = None if copy == PACKAGE else _backend(P, h, hidden=not pl.visible)
    return h


def _canvas(P: Prototypes, project: AdProject, fmt: F.AdFormat, design: FormatDesign,
            copy: str, light: tuple[int, int, int, int]) -> H:
    d = P.format_canvas()
    d["name"] = cname(fmt.library_name(project.ad_id))
    _set_vec(d["size"], fmt.size)
    d["parentWidget"] = None
    h = H(d)
    d["backendData"] = None if copy == PACKAGE else _backend(P, h)
    kids = P.proto("inkMultiChildren", "inkwidget")
    kids["children"] = [_image(P, project, layer, pl, h, copy, fmt.key) for layer, pl in project.children(fmt.key)]
    d["children"] = H(kids)
    lc = P.proto("gameuiAdvertLightColorPickerController", "inkwidget")
    lc["lightColor"]["Red"], lc["lightColor"]["Green"], lc["lightColor"]["Blue"], lc["lightColor"]["Alpha"] = (
        int(c) for c in light)
    d["logicController"] = H(lc)
    if project.animated(fmt.key):
        ac = P.proto("inkAnimatedAdvertController", "inkwidget")
        ac["animName"] = cname(fmt.anim_name(project.ad_id))
        ac["loopType"] = "Cycle"
        d["secondaryControllers"] = [H(ac)]
    else:
        d["secondaryControllers"] = []
    d["userData"] = [H(P.proto("inkRootWidgetIdentifier", "inkwidget"))]
    return h


def _instance(P: Prototypes, root_widget: H) -> dict:
    inst = P.proto("inkWidgetLibraryItemInstance", "inkwidget")
    inst["gameController"] = None
    inst["rootWidget"] = root_widget
    return inst


def _item(P: Prototypes, project: AdProject, fmt: F.AdFormat, design: FormatDesign, buffer_id: int,
          types: tuple[str, str], light: tuple[int, int, int, int]) -> dict:
    item = P.proto("inkWidgetLibraryItem", "inkwidget")
    item["name"] = cname(fmt.library_name(project.ad_id))
    pkg = item["package"]
    pkg["Type"] = types[0]
    pkg["Data"]["File"]["RootChunk"] = _instance(P, _canvas(P, project, fmt, design, PACKAGE, light))
    pkg["Data"]["File"]["EmbeddedFiles"] = []
    pd = item["packageData"]
    pd["BufferId"] = str(buffer_id)
    pd["Type"] = types[1]
    pd["Data"]["Sections"] = 7 if project.children(fmt.key) else 6
    pd["Data"]["CruidIndex"] = 0
    pd["Data"]["CruidDict"] = {}
    pd["Data"]["Chunks"] = [_instance(P, _canvas(P, project, fmt, design, PACKAGE_DATA, light))]
    return item


def _root_item(P: Prototypes, types: tuple[str, str]) -> H | dict:
    raw = P.library_item_raw(name="Root")
    raw["package"]["Type"] = types[0]
    raw["packageData"]["Type"] = types[1]
    raw["packageData"]["BufferId"] = "0"
    return adopt(raw)


DEFAULT_LIGHT = (255, 255, 255, 255)


def build(project: AdProject, settings: ExportSettings | None = None, P: Prototypes | None = None,
          lights: dict[str, tuple[int, int, int, int]] | None = None) -> dict:
    P = P or default()
    settings = settings or ExportSettings()
    types = P.buffer_types(settings.assembly_version)
    enabled = project.enabled_formats()
    if not enabled:
        raise ValueError("aucun format inclus : rien a exporter")

    res = P.proto("inkWidgetLibraryResource", "inkwidget")
    from .inkanim import needed
    any_anim = needed(project)
    res["animationLibraryResRef"] = depot(paths.inkanim(project)) if any_anim else depot_empty()
    deps: list[str] = []
    for f, _d in enabled:
        for layer, _pl in project.children(f.key):
            a = project.asset(layer.asset)
            ap = paths.atlas(project, a)[0]
            if ap not in deps:
                deps.append(ap)
    res["externalDependenciesForInternalItems"] = [depot(a) for a in deps]
    res["externalLibraries"] = []
    items: list = [_root_item(P, types)]
    for i, (fmt, design) in enumerate(enabled, start=1):
        light = design.light_color or (lights or {}).get(fmt.key) or DEFAULT_LIGHT
        items.append(_item(P, project, fmt, design, i, types, light))
    res["libraryItems"] = items
    res["rootDefinitionIndex"] = 0
    res["sequences"] = []

    archive_file = ""
    if settings.archive_root:
        archive_file = settings.archive_root.rstrip("\\/") + "\\" + paths.inkwidget(project)
    return finalize(document(P, "inkwidget", res, archive_file))
