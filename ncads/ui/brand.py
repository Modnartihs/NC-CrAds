from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap

from .. import edition

LOGO = Path(__file__).resolve().parents[1] / edition.LOGO
_cache: dict[str, QImage | None] = {}


def _cropped(path: Path) -> QImage | None:
    if not path.exists():
        return None
    try:
        from PIL import Image
        im = Image.open(path).convert("RGBA")
        box = im.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        if box:
            im = im.crop(box)
        data = im.tobytes("raw", "RGBA")
        return QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888).copy()
    except Exception:
        return None


def logo_image() -> QImage | None:
    if "logo" not in _cache:
        _cache["logo"] = _cropped(LOGO)
    return _cache["logo"]


def app_icon() -> QIcon:
    img = logo_image()
    if img is None:
        return QIcon()
    side = max(img.width(), img.height())
    square = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    square.fill(Qt.GlobalColor.transparent)
    p = QPainter(square)
    p.drawImage((side - img.width()) // 2, (side - img.height()) // 2, img)
    p.end()
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(QPixmap.fromImage(square.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatio,
                                                       Qt.TransformationMode.SmoothTransformation)))
    return icon
