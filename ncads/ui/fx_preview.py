from __future__ import annotations

from PIL import Image, ImageEnhance
from PySide6.QtGui import QImage


def to_pil(q: QImage) -> Image.Image:
    q = q.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombuffer("RGBA", (q.width(), q.height()), bytes(q.constBits()), "raw", "RGBA",
                            q.bytesPerLine(), 1).copy()


def to_qimage(im: Image.Image) -> QImage:
    im = im.convert("RGBA")
    data = im.tobytes("raw", "RGBA")
    q = QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888)
    return q.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def _rgb255(c) -> tuple[int, int, int]:
    return tuple(int(round(max(0.0, min(1.0, float(x))) * 255)) for x in c[:3])


def apply_static(q: QImage, statics: list[tuple[str, dict]]) -> QImage:
    if not statics:
        return q
    im = to_pil(q)
    rgb, alpha = im.convert("RGB"), im.getchannel("A")
    for kind, p in statics:
        if kind == "correct":
            rgb = ImageEnhance.Brightness(rgb).enhance(float(p.get("brightness", 1.0)))
            rgb = ImageEnhance.Contrast(rgb).enhance(float(p.get("contrast", 1.0)))
            rgb = ImageEnhance.Color(rgb).enhance(float(p.get("saturation", 1.0)))
        elif kind == "fill":
            col = Image.new("RGB", rgb.size, _rgb255(p.get("color", (1, 1, 1, 1))))
            rgb = Image.blend(rgb, col, max(0.0, min(1.0, float(p.get("amount", 0.5)))))
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return to_qimage(out)
