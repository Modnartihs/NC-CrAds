from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import formats as F
from .geometry import Affine, Pose, widget_affine
from .model import AdProject, Layer, Placement

PoseFn = Callable[[Layer, Placement], "Pose | None"]


class ImageCache:

    def __init__(self, project_dir: str | Path):
        self.dir = Path(project_dir)
        self._img: dict[tuple[str, int], object] = {}

    def get(self, file: str, level: int = 0):
        from PIL import Image

        key = (file, level)
        if key not in self._img:
            if level == 0:
                im = Image.open(self.dir / file)
                im.load()
                self._img[key] = im.convert("RGBA")
            else:
                prev = self.get(file, level - 1)
                self._img[key] = prev.resize((max(1, prev.width // 2), max(1, prev.height // 2)),
                                             Image.Resampling.BOX)
        return self._img[key]


def compose(project: AdProject, cache: ImageCache, key: str, k: float = 0.25,
            pose_at: PoseFn | None = None, background=(0, 0, 0, 255)):
    from PIL import Image

    fmt = F.get(key)
    W, H = max(1, round(fmt.width * k)), max(1, round(fmt.height * k))
    out = Image.new("RGBA", (W, H), background)
    for layer, pl in reversed(project.children(key)):
        if not pl.visible:
            continue
        asset = project.asset(layer.asset)
        if not asset.file:
            continue
        pose = pose_at(layer, pl) if pose_at else None
        opacity = (pose.opacity if pose else pl.opacity)
        if opacity <= 0:
            continue
        try:
            full = cache.get(asset.file)
        except OSError:
            continue
        w, h = asset.width or full.width, asset.height or full.height
        m = widget_affine(pl, w, h, fmt.width, fmt.height, pose)
        sx = max(abs(m.a), abs(m.b), abs(m.c), abs(m.d)) * k
        level = 0
        while level < 6 and sx * (2 ** (level + 1)) <= 0.5:
            level += 1
        src = cache.get(asset.file, level)
        tint = pose.tint if pose else tuple(pl.tint)
        if tint[:3] != (1.0, 1.0, 1.0) or opacity < 1.0 or tint[3] < 1.0:
            src = _tinted(src, tint, opacity)
        mk = Affine(m.a * k, m.b * k, m.c * k, m.d * k, m.tx * k, m.ty * k)
        try:
            inv = mk.inverse()
        except ZeroDivisionError:
            continue
        su, sv = src.width / w, src.height / h
        data = (inv.a * su, inv.c * su, inv.tx * su, inv.b * sv, inv.d * sv, inv.ty * sv)
        layer_img = src.transform((W, H), Image.Transform.AFFINE, data, resample=Image.Resampling.BILINEAR)
        out.alpha_composite(layer_img)
    return out


def _tinted(img, tint, opacity: float):
    r, g, b, a = (min(1.0, max(0.0, c)) for c in tint)
    ch = img.split()
    scaled = [ch[0].point(lambda v: v * r), ch[1].point(lambda v: v * g), ch[2].point(lambda v: v * b),
              ch[3].point(lambda v: v * a * opacity)]
    from PIL import Image
    return Image.merge("RGBA", scaled)


def average_color(img) -> tuple[int, int, int, int]:
    from PIL import Image

    r, g, b = img.convert("RGB").resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return (r, g, b, 255)


def light_color(project: AdProject, cache: ImageCache, key: str) -> tuple[int, int, int, int]:
    return average_color(compose(project, cache, key, k=0.125))
