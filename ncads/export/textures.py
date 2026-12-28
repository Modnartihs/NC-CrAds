from __future__ import annotations

import math
from dataclasses import dataclass

GUTTER = 2
ALIGN_FULL = 8
ALIGN_LOW = 4
SCALES = (1.0, 0.5, 1.0 / 3.0)
MAX_SIDE = 4096


def round_up(n: int, k: int) -> int:
    return ((n + k - 1) // k) * k


@dataclass(frozen=True)
class Level:
    tex_w: int
    tex_h: int
    img_x: int
    img_y: int
    img_w: int
    img_h: int

    @property
    def uv(self) -> dict:
        return {"Left": self.img_x / self.tex_w, "Top": self.img_y / self.tex_h,
                "Right": (self.img_x + self.img_w) / self.tex_w,
                "Bottom": (self.img_y + self.img_h) / self.tex_h}


def plan(w: int, h: int) -> list[Level]:
    if w < 1 or h < 1:
        raise ValueError(f"image vide ({w}x{h})")
    full_w, full_h = round_up(w + 2 * GUTTER, ALIGN_FULL), round_up(h + 2 * GUTTER, ALIGN_FULL)
    levels = [Level(full_w, full_h, GUTTER, GUTTER, w, h)]
    for s in SCALES[1:]:
        iw, ih = max(1, round(w * s)), max(1, round(h * s))
        g = max(1, round(GUTTER * s))
        tw = max(round_up(math.ceil(full_w * s), ALIGN_LOW), round_up(iw + 2 * g, ALIGN_LOW))
        th = max(round_up(math.ceil(full_h * s), ALIGN_LOW), round_up(ih + 2 * g, ALIGN_LOW))
        levels.append(Level(tw, th, g, g, iw, ih))
    return levels


PREMULTIPLY = True


def premultiplied(img):
    from PIL import Image

    return Image.frombytes("RGBA", img.size, img.convert("RGBa").tobytes())


def render(src, levels: list[Level], premultiply: bool = PREMULTIPLY):
    from PIL import Image

    base = src.convert("RGBA")
    out = []
    for lv in levels:
        if (lv.img_w, lv.img_h) == base.size:
            img = base
        else:
            img = base.convert("RGBa").resize((lv.img_w, lv.img_h), Image.Resampling.LANCZOS).convert("RGBA")
        tex = Image.new("RGBA", (lv.tex_w, lv.tex_h), (0, 0, 0, 0))
        tex.paste(img, (lv.img_x, lv.img_y))
        _extend_edges(tex, img, lv)
        out.append(premultiplied(tex) if premultiply else tex)
    return out


def _extend_edges(tex, img, lv: Level) -> None:
    from PIL import Image

    x, y, w, h = lv.img_x, lv.img_y, lv.img_w, lv.img_h
    left, top = x, y
    right, bottom = min(x, lv.tex_w - (x + w)), min(y, lv.tex_h - (y + h))
    N = Image.Resampling.NEAREST
    if left:
        tex.paste(img.crop((0, 0, 1, h)).resize((left, h), N), (x - left, y))
    if right:
        tex.paste(img.crop((w - 1, 0, w, h)).resize((right, h), N), (x + w, y))
    if top:
        tex.paste(img.crop((0, 0, w, 1)).resize((w, top), N), (x, y - top))
    if bottom:
        tex.paste(img.crop((0, h - 1, w, h)).resize((w, bottom), N), (x, y + h))
    for (px, py), (bx, by, bw, bh) in (
            ((0, 0), (x - left, y - top, left, top)),
            ((w - 1, 0), (x + w, y - top, right, top)),
            ((0, h - 1), (x - left, y + h, left, bottom)),
            ((w - 1, h - 1), (x + w, y + h, right, bottom))):
        if bw and bh:
            tex.paste(Image.new("RGBA", (bw, bh), img.getpixel((px, py))), (bx, by))
