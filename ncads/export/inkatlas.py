from __future__ import annotations

from .common import ExportSettings, cname, depot, document
from .handles import finalize
from .templates import Prototypes, default
from .textures import Level


def build(part: str, texture_paths: list[str], levels: list[Level], settings: ExportSettings | None = None,
          P: Prototypes | None = None, atlas_path: str = "") -> dict:
    P = P or default()
    settings = settings or ExportSettings()
    if len(texture_paths) != len(levels):
        raise ValueError("une texture par niveau")
    atlas = P.proto("inkTextureAtlas", "inkatlas")
    slot_proto = P.proto("inkTextureSlot", "inkatlas")
    mapper_proto = P.proto("inkTextureAtlasMapper", "inkatlas")
    slots = []
    for path, lv in zip(texture_paths, levels):
        s = {k: v for k, v in slot_proto.items()}
        m = {k: v for k, v in mapper_proto.items()}
        m["clippingRectInPixels"] = {"$type": "Rect", "bottom": 0, "left": 0, "right": 0, "top": 0}
        uv = lv.uv
        m["clippingRectInUVCoords"] = {"$type": "RectF", "Bottom": uv["Bottom"], "Left": uv["Left"],
                                       "Right": uv["Right"], "Top": uv["Top"]}
        m["partName"] = cname(part)
        s["parts"] = [m]
        s["slices"] = []
        s["texture"] = depot(path)
        slots.append(s)
    atlas["slots"]["Elements"] = slots
    atlas["parts"] = []
    atlas["slices"] = []
    archive_file = ""
    if settings.archive_root and atlas_path:
        archive_file = settings.archive_root.rstrip("\\/") + "\\" + atlas_path
    return finalize(document(P, "inkatlas", atlas, archive_file))
