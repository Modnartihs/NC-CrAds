from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QComboBox

from ..anim import ease
from ..i18n import tr

CURVE_ORDER = ("Linear", "Sinusoidal", "Quadratic", "Qubic", "Quartic", "Quintic", "Exponential", "Circular",
               "Back", "Elastic")
CURVE_LABELS = {
    "Linear": ("curve.linear", "Linéaire"),
    "Sinusoidal": ("curve.sinusoidal", "Très douce"),
    "Quadratic": ("curve.quadratic", "Douce"),
    "Qubic": ("curve.qubic", "Moyenne"),
    "Quartic": ("curve.quartic", "Marquée"),
    "Quintic": ("curve.quintic", "Très marquée"),
    "Exponential": ("curve.exponential", "Brusque"),
    "Circular": ("curve.circular", "Circulaire"),
    "Back": ("curve.back", "Dépassement"),
    "Elastic": ("curve.elastic", "Élastique"),
}
CURVE_TIPS = {
    "Linear": ("curve.linear_tip", "Vitesse constante, du début à la fin."),
    "Sinusoidal": ("curve.sinusoidal_tip", "Accélération ou ralenti très léger."),
    "Quadratic": ("curve.quadratic_tip", "Accélération ou ralenti doux."),
    "Qubic": ("curve.qubic_tip", "Accélération ou ralenti moyen."),
    "Quartic": ("curve.quartic_tip", "Accélération ou ralenti marqué."),
    "Quintic": ("curve.quintic_tip", "Accélération ou ralenti très marqué : départ vif, arrivée bien posée."),
    "Exponential": ("curve.exponential_tip", "Très brusque : presque immobile, puis tout d'un coup."),
    "Circular": ("curve.circular_tip", "Brusque à un bout, très doux à l'autre."),
    "Back": ("curve.back_tip", "Dépasse la cible puis revient s'y poser (effet « pop »). Au démarrage : "
                               "recule d'abord, puis part."),
    "Elastic": ("curve.elastic_tip", "Oscille comme un ressort avant de se poser."),
}
MODE_ORDER = ("EasyIn", "EasyOut", "EasyInOut")
MODE_LABELS = {
    "EasyIn": ("ease.in", "Démarrage en douceur"),
    "EasyOut": ("ease.out", "Arrivée en douceur"),
    "EasyInOut": ("ease.inout", "Aux deux bouts"),
}
MODE_TIPS = {
    "EasyIn": ("ease.in_tip", "La courbe agit au DÉBUT du mouvement : il démarre lentement puis accélère. "
                              "Convient à une disparition."),
    "EasyOut": ("ease.out_tip", "La courbe agit à la FIN du mouvement : il part vite puis ralentit en "
                                "arrivant. Convient à une apparition."),
    "EasyInOut": ("ease.inout_tip", "La courbe agit aux deux bouts : départ lent, milieu rapide, arrivée lente."),
}

ACCENT = QColor(0, 190, 230)
V_MIN, V_MAX = -0.45, 1.45


def curve_pixmap(kind: str, mode: str, w: int = 44, h: int = 26, color: QColor | None = None) -> QPixmap:
    if color is None:
        from . import theme
        color = theme.c("curve")
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    m = 2.0

    def y(v: float) -> float:
        return h - m - (v - V_MIN) / (V_MAX - V_MIN) * (h - 2 * m)
    p.setPen(QPen(QColor(110, 110, 125), 1, Qt.PenStyle.DotLine))
    p.drawLine(QPointF(m, y(0)), QPointF(w - m, y(0)))
    p.drawLine(QPointF(m, y(1)), QPointF(w - m, y(1)))
    pts = QPolygonF([QPointF(m + i / 40 * (w - 2 * m), y(ease(kind, mode, i / 40))) for i in range(41)])
    p.setPen(QPen(color, 1.6))
    p.drawPolyline(pts)
    p.end()
    return pm


def curve_icon(kind: str, mode: str) -> QIcon:
    return QIcon(curve_pixmap(kind, mode))


def curve_tip(kind: str) -> str:
    return tr(*CURVE_TIPS[kind]) + "\n" + tr("curve.tech", "Nom dans le fichier : {n}", n=kind)


def mode_tip(mode: str) -> str:
    return tr(*MODE_TIPS[mode]) + "\n" + tr("curve.tech", "Nom dans le fichier : {n}", n=mode)


def fill_curve_combo(combo: QComboBox, mode: str = "EasyOut") -> None:
    combo.clear()
    for k in CURVE_ORDER:
        combo.addItem(curve_icon(k, mode), tr(*CURVE_LABELS[k]), k)
        combo.setItemData(combo.count() - 1, curve_tip(k), Qt.ItemDataRole.ToolTipRole)
    combo.setIconSize(curve_pixmap("Linear", mode).size())


def fill_mode_combo(combo: QComboBox, kind: str = "Quintic") -> None:
    combo.clear()
    for md in MODE_ORDER:
        combo.addItem(curve_icon(kind, md), tr(*MODE_LABELS[md]), md)
        combo.setItemData(combo.count() - 1, mode_tip(md), Qt.ItemDataRole.ToolTipRole)
    combo.setIconSize(curve_pixmap(kind, "EasyIn").size())


def refresh_icons(kind_combo: QComboBox, mode_combo: QComboBox) -> None:
    kind = kind_combo.currentData() or "Linear"
    mode = mode_combo.currentData() or "EasyIn"
    for i in range(kind_combo.count()):
        kind_combo.setItemIcon(i, curve_icon(kind_combo.itemData(i), mode))
    for i in range(mode_combo.count()):
        mode_combo.setItemIcon(i, curve_icon(kind, mode_combo.itemData(i)))
