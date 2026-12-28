from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import presets as PR
from ..anim import DEFAULT_COLOR, DIRECTIONS, animations_overlap, ease, jump_effects, loop_jumps, same_property
from ..i18n import tr
from ..model import AnimPhase
from . import theme
from .curves import fill_curve_combo, fill_mode_combo, refresh_icons
from .document import Document
from .labels import DIR_LABELS, DIRECTIONAL, EFFECT_DIRECTIONS, anim_name, jump_text, seconds
from .transport import cycle_length

WARN_STYLE = "color: #d9a441; font-size: 11px;"


def _spin(lo: float, hi: float, suffix: str, tip: str) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(2)
    s.setSingleStep(0.05)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    s.setToolTip(tip)
    return s


class CycleBar(QWidget):

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setMinimumHeight(58)
        self.setToolTip(tr("anim.bar_tip", "Le cycle de la pub, de 0 à sa fin. En haut : le calque est dans sa pose "
                                           "(affiché) ; en bas : à son état de départ ou de fin. En couleur, "
                                           "l'animation choisie ; en gris, les autres animations du calque. Le trait "
                                           "blanc : l'instant de l'aperçu."))

    def paintEvent(self, _e):
        doc = self.doc
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 6, -8, -18)
        p.fillRect(r, QColor(30, 30, 36))
        layer = next((l for l in doc.shown.layers if l.id == doc.selected), None)
        c = cycle_length(doc)
        if layer is not None and c > 0:
            def x(t: float) -> float:
                return r.left() + max(0.0, min(1.0, t / c)) * r.width()
            lo, hi = r.bottom() - 6, r.top() + 6

            def y(v: float) -> float:
                return lo + (hi - lo) * v
            for a in sorted(layer.animations, key=lambda an: an.id == doc.selected_anim):
                chosen = a.id == doc.selected_anim
                col = theme.c("curve") if chosen else QColor(125, 125, 140)
                on = a.active_in(doc.current)
                style = Qt.PenStyle.SolidLine if on else Qt.PenStyle.DashLine
                p.setPen(QPen(col if on else QColor(85, 85, 95), 2.2 if chosen else 1.2, style))
                p.drawPolyline(QPolygonF(self.profile(a, c, x, y)))
            if doc.preview_time is not None:
                p.setPen(QPen(QColor(240, 240, 240), 1))
                xt = x(doc.preview_time)
                p.drawLine(QPointF(xt, r.top()), QPointF(xt, r.bottom()))
            p.setPen(QColor(150, 150, 160))
            f = p.font()
            f.setPointSizeF(max(6.5, f.pointSizeF() - 1.0))
            p.setFont(f)
            p.drawText(QRectF(r.left(), r.bottom() + 2, 80, 14), Qt.AlignmentFlag.AlignLeft, "0 s")
            p.drawText(QRectF(r.right() - 100, r.bottom() + 2, 100, 14), Qt.AlignmentFlag.AlignRight,
                       f"{seconds(c)} s")
        p.end()

    @staticmethod
    def profile(a, c: float, x, y) -> list[QPointF]:
        ap, dp = a.appear, a.disappear
        pts = [QPointF(x(0), y(0)), QPointF(x(ap.start), y(0))]
        if ap.skip:
            pts.append(QPointF(x(ap.start), y(1)))
        for i in range(1, 25) if not ap.skip else ():
            k = i / 24
            pts.append(QPointF(x(ap.start + k * ap.duration), y(max(-0.15, min(1.15, ease(ap.interp_type,
                                                                                          ap.interp_mode, k))))))
        if dp.never:
            pts.append(QPointF(x(c), y(1)))
            return pts
        pts.append(QPointF(x(dp.start), y(1)))
        for i in range(1, 25):
            k = i / 24
            pts.append(QPointF(x(dp.start + k * dp.duration),
                               y(1 - max(-0.15, min(1.15, ease(dp.interp_type, dp.interp_mode, k))))))
        pts.append(QPointF(x(c), y(0)))
        return pts


class PhaseEditor(QGroupBox):
    edited = Signal(str, object)

    def __init__(self, phase: str, parent=None):
        appear = phase == "in"
        super().__init__(tr("anim.in", "Apparition") if appear else tr("anim.out", "Disparition"), parent)
        self.phase = phase
        form = QFormLayout(self)
        self.never = None
        self.skip = None
        if appear:
            self.skip = QCheckBox(tr("anim.skip", "Aucune : le calque est déjà en place"))
            self.skip.setToolTip(tr("anim.skip_tip", "Pas d'apparition : le calque est dans sa pose dès « Début » "
                                                     "(préréglages de sortie). Seule compte la disparition ; à "
                                                     "chaque boucle, le calque revient à ce moment-là."))
            self.skip.toggled.connect(lambda v: self.edited.emit("skip", v))
            form.addRow(self.skip)
        if not appear:
            self.never = QCheckBox(tr("anim.never", "Jamais : reste affiché jusqu'à la fin du cycle"))
            self.never.setToolTip(tr("anim.never_tip", "Le calque ne disparaît pas : il reste dans sa pose jusqu'à "
                                                      "la fin du cycle, puis tout recommence avec l'apparition."))
            self.never.toggled.connect(lambda v: self.edited.emit("never", v))
            form.addRow(self.never)
        self.start = _spin(0.0, 600.0, " s",
                           tr("anim.start_tip_in", "Moment où l'apparition commence, en secondes depuis le début "
                                                   "du cycle.") if appear else
                           tr("anim.start_tip_out", "Moment où la disparition commence, en secondes depuis le "
                                                    "début du cycle."))
        self.dur = _spin(0.01, 120.0, " s", tr("anim.duration_tip", "Durée du mouvement, en secondes."))
        self.kind = QComboBox()
        fill_curve_combo(self.kind)
        self.kind.setToolTip(tr("anim.curve_tip", "Forme du mouvement : vitesse constante, accélération plus ou "
                                                  "moins marquée, dépassement, rebond. L'icône dessine la courbe."))
        self.mode = QComboBox()
        fill_mode_combo(self.mode)
        self.mode.setToolTip(tr("anim.ease_tip", "De quel côté la courbe agit : au démarrage, à l'arrivée, ou aux "
                                                 "deux bouts. Sans effet sur une courbe linéaire."))
        self.dir_lbl = QLabel(tr("anim.from", "Depuis") if appear else tr("anim.to", "Vers"))
        self.dir = QComboBox()
        for d in DIRECTIONS:
            self.dir.addItem(tr(*DIR_LABELS[d]), d)
        self.dir.setToolTip(tr("anim.dir_tip_in", "Bord de l'image par lequel le calque arrive.") if appear else
                            tr("anim.dir_tip_out", "Bord de l'image vers lequel le calque repart."))
        self.amount_lbl = QLabel()
        self.amount = _spin(0.0, 100000.0, "", tr("anim.amount_tip", "Ampleur de l'effet. 0 = valeur par défaut."))
        self._color = DEFAULT_COLOR
        self.color_lbl = QLabel(tr("anim.color", "Couleur"))
        self.color_btn = QPushButton()
        self.color_btn.setToolTip(tr("anim.color_tip_in", "La couleur d'où part le calque avant de retrouver sa "
                                                          "teinte. La teinte multiplie l'image : le noir la fait "
                                                          "sortir de l'ombre, le blanc ne change rien.") if appear else
                                  tr("anim.color_tip_out", "La couleur vers laquelle le calque repart. La teinte "
                                                           "multiplie l'image : le noir l'éteint, le blanc ne change "
                                                           "rien."))
        self.color_btn.clicked.connect(self._pick_color)
        form.addRow(tr("anim.start", "Début"), self.start)
        form.addRow(tr("anim.duration", "Durée"), self.dur)
        form.addRow(tr("anim.curve", "Courbe"), self.kind)
        form.addRow(tr("anim.ease_label", "Douceur"), self.mode)
        form.addRow(self.dir_lbl, self.dir)
        form.addRow(self.amount_lbl, self.amount)
        form.addRow(self.color_lbl, self.color_btn)
        self.start.valueChanged.connect(lambda v: self.edited.emit("start", v))
        self.dur.valueChanged.connect(lambda v: self.edited.emit("duration", v))
        self.kind.currentIndexChanged.connect(lambda _i: self._on_curve("interp_type", self.kind.currentData()))
        self.mode.currentIndexChanged.connect(lambda _i: self._on_curve("interp_mode", self.mode.currentData()))
        self.dir.currentIndexChanged.connect(lambda _i: self.edited.emit("direction", self.dir.currentData()))
        self.amount.valueChanged.connect(lambda v: self.edited.emit("amount", v if abs(v) > 1e-9 else None))
        self.spins = (self.start, self.dur, self.amount)

    def _show_color(self, rgba) -> None:
        r, g, b = (max(0, min(255, round(c * 255))) for c in rgba[:3])
        self.color_btn.setText(f"#{r:02X}{g:02X}{b:02X}")
        fg = "#000" if (r * 0.3 + g * 0.59 + b * 0.11) > 128 else "#fff"
        self.color_btn.setStyleSheet(f"background-color: rgb({r},{g},{b}); color: {fg};")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(QColor.fromRgbF(*self._color[:3]), self,
                                  tr("anim.color_dlg", "Couleur de l'animation"))
        if c.isValid():
            self.set_color((c.redF(), c.greenF(), c.blueF(), 1.0))

    def set_color(self, rgba) -> None:
        self._color = tuple(float(x) for x in rgba)
        self._show_color(self._color)
        self.edited.emit("color", self._color)

    def _on_curve(self, field: str, value: str) -> None:
        refresh_icons(self.kind, self.mode)
        self.mode.setEnabled(self.kind.isEnabled() and self.kind.currentData() != "Linear")
        self.edited.emit(field, value)

    def load(self, effect: str, ph: AnimPhase, locked_dir: str | None = None) -> None:
        widgets = [self.start, self.dur, self.kind, self.mode, self.dir, self.amount, self.color_btn]
        blockers = [QSignalBlocker(w) for w in widgets + [c for c in (self.never, self.skip) if c is not None]]
        self.start.setValue(ph.start)
        self.dur.setValue(ph.duration)
        self.kind.setCurrentIndex(max(0, self.kind.findData(ph.interp_type)))
        self.mode.setCurrentIndex(max(0, self.mode.findData(ph.interp_mode)))
        refresh_icons(self.kind, self.mode)
        allowed = list(EFFECT_DIRECTIONS.get(effect, DIRECTIONS))
        if [self.dir.itemData(i) for i in range(self.dir.count())] != allowed:
            self.dir.clear()
            for d in allowed:
                self.dir.addItem(tr(*DIR_LABELS[d]), d)
        self.dir.setCurrentIndex(max(0, self.dir.findData(ph.direction)))
        if effect == "shear":
            self.amount.setRange(-3.0, 3.0)
        elif effect == "rotate":
            self.amount.setRange(-7200.0, 7200.0)
        elif effect == "arc":
            self.amount.setRange(-340.0, 340.0)
        else:
            self.amount.setRange(0.0, 100000.0)
        self.amount.setValue(ph.amount or 0.0)
        directional = effect in DIRECTIONAL
        self.dir.setVisible(directional)
        self.dir_lbl.setVisible(directional)
        has_amount = effect not in ("fade", "color", "wipe")
        self.amount.setVisible(has_amount)
        self.amount_lbl.setVisible(has_amount)
        self.amount_lbl.setText({"slide": tr("anim.amount_slide", "Distance (0 = hors de l'image)"),
                                 "arc": tr("anim.amount_arc2", "Courbure en degrés (0 = 90 ; négatif : de "
                                                               "l'autre côté)"),
                                 "zoom": tr("anim.amount_zoom", "Facteur de zoom (0 = 1,5)"),
                                 "rotate": tr("anim.amount_rotate2", "Angle en degrés (0 = 90 ; négatif : dans "
                                                                     "l'autre sens)"),
                                 "shear": tr("anim.amount_shear", "Inclinaison (0 = 0,3 ; négatif : de l'autre "
                                                                  "côté)"),
                                 "glitch": tr("anim.amount_glitch", "Intensité (0 = 0,25)"),
                                 "sweep": tr("anim.amount_sweep", "Intensité du reflet (0 = 0,3)"),
                                 "focus": tr("anim.amount_focus", "Force du flou (0 = 20)")}.get(
            effect, tr("anim.amount", "Amplitude")))
        is_color = effect == "color"
        self.color_btn.setVisible(is_color)
        self.color_lbl.setVisible(is_color)
        self._color = tuple(ph.color) if ph.color else DEFAULT_COLOR
        self._show_color(self._color)
        never = bool(self.never is not None and ph.never)
        if self.never is not None:
            self.never.setChecked(ph.never)
        skip = bool(self.skip is not None and ph.skip)
        if self.skip is not None:
            self.skip.setChecked(ph.skip)
        for w in widgets:
            w.setEnabled(not never and not skip)
        self.start.setEnabled(not never)
        self.mode.setEnabled(not never and not skip and ph.interp_type != "Linear")
        if locked_dir is not None:
            self.dir.setCurrentIndex(max(0, self.dir.findData(locked_dir)))
            self.dir.setEnabled(False)
            self.dir.setToolTip(tr("anim.dir_tip_wipe", "Un balayage se referme vers le bord par lequel il "
                                                        "s'est dévoilé : un seul masque pour l'entrée et la "
                                                        "sortie, comme dans les pubs du jeu (avec deux masques, "
                                                        "l'entrée ne se jouait pas en jeu)."))
        else:
            self.dir.setToolTip(tr("anim.dir_tip_in", "Bord de l'image par lequel le calque arrive.")
                                if self.phase == "in" else
                                tr("anim.dir_tip_out", "Bord de l'image vers lequel le calque repart."))
        del blockers


class AnimationPanel(QWidget):
    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._serial = 0
        self._picker_sig = None
        self.picker = QComboBox()
        self.picker.setPlaceholderText(tr("anim.pick", "Choisir une animation…"))
        self.picker.setToolTip(tr("anim.pick_tip", "L'animation à régler : toutes celles de la pub, calque par "
                                                   "calque. On peut aussi la cliquer dans la liste des calques."))
        self.picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.picker.setMinimumContentsLength(12)
        self.picker.activated.connect(self._on_pick)
        self.active = QCheckBox(tr("anim.active_here", "Active dans ce format"))
        self.active.setToolTip(tr("anim.active_here_tip", "Décochée : l'animation est ignorée DANS CE FORMAT, dans "
                                                          "l'aperçu comme à l'export (sans être supprimée). Les "
                                                          "autres formats ne changent pas. Clic droit sur "
                                                          "l'animation dans Calques : tous les formats d'un coup."))
        self.delete = QPushButton(tr("anim.delete", "Supprimer"))
        self.delete.setToolTip(tr("anim.delete_tip", "Supprimer cette animation du calque."))
        self.shift = _spin(-60.0, 60.0, " s", tr("anim.shift_tip", "Avance (valeur négative) ou retarde toute "
                                                                   "l'animation, apparition et disparition "
                                                                   "ensemble, sans changer les durées. Pratique "
                                                                   "pour désynchroniser des copies (étoiles…)."))
        self.shift.setValue(0.3)
        self.shift_btn = QPushButton(tr("anim.shift", "Décaler"))
        self.shift_btn.setToolTip(self.shift.toolTip())
        self.shift_btn.clicked.connect(self._on_shift)
        self.bar = CycleBar(doc)
        self.appear = PhaseEditor("in")
        self.disappear = PhaseEditor("out")
        self.warn = QLabel()
        self.warn.setWordWrap(True)
        self.warn.setStyleSheet(WARN_STYLE)
        self.loop_warn = QLabel()
        self.loop_warn.setWordWrap(True)
        self.loop_warn.setStyleSheet(WARN_STYLE)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet(WARN_STYLE)
        self.hint = QLabel(tr("anim.hint", "Ajoutez une animation avec le bouton fx ＋ d'un calque, ou "
                                           "choisissez-en une dans la liste ci-dessus."))
        self.hint.setWordWrap(True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        theme.mark(self.hint, "dim")

        head = QHBoxLayout()
        head.setContentsMargins(4, 4, 4, 0)
        head.addWidget(self.picker, 1)
        head.addWidget(self.active)
        head.addWidget(self.delete)
        shift_row = QHBoxLayout()
        shift_row.addWidget(QLabel(tr("anim.shift_label", "Décaler l'animation de")))
        shift_row.addWidget(self.shift)
        shift_row.addWidget(self.shift_btn)
        shift_row.addStretch(1)
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.addWidget(self.bar)
        bl.addWidget(self.loop_warn)
        bl.addLayout(shift_row)
        bl.addWidget(self.appear)
        bl.addWidget(self.disappear)
        bl.addWidget(self.warn)
        bl.addWidget(self.note)
        bl.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(self.body)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(head)
        lay.addWidget(self.scroll, 1)
        lay.addWidget(self.hint, 1)

        self.appear.edited.connect(lambda f, v: self._set("appear", f, v))
        self.disappear.edited.connect(lambda f, v: self._set("disappear", f, v))
        for s in self.appear.spins + self.disappear.spins:
            s.editingFinished.connect(self._bump)
        self.active.toggled.connect(self._on_active)
        self.delete.clicked.connect(self._on_delete)
        doc.changed.connect(self.refresh)
        self.refresh()

    def _bump(self):
        self._serial += 1

    def current(self):
        d = self.doc
        if not d.selected or not d.selected_anim:
            return None, None
        layer = next((l for l in d.project.layers if l.id == d.selected), None)
        a = next((x for x in layer.animations if x.id == d.selected_anim), None) if layer else None
        return (layer, a) if a is not None else (None, None)

    def _fill_picker(self) -> None:
        d = self.doc
        entries = [(f"{l.id}/{a.id}", f"{l.widget_name} › {anim_name(l, a)}")
                   for l in d.project.layers for a in l.animations]
        with QSignalBlocker(self.picker):
            if tuple(entries) != self._picker_sig:
                self._picker_sig = tuple(entries)
                self.picker.clear()
                for key, text in entries:
                    self.picker.addItem(text, key)
            self.picker.setCurrentIndex(self.picker.findData(f"{d.selected}/{d.selected_anim}")
                                        if d.selected and d.selected_anim else -1)

    def _on_pick(self, index: int) -> None:
        key = self.picker.itemData(index)
        if key:
            lid, aid = key.split("/", 1)
            self.doc.select(lid, aid)

    def refresh(self, kind: str = "project"):
        if kind == "time":
            self.bar.update()
            return
        self._fill_picker()
        layer, a = self.current()
        self.hint.setVisible(a is None)
        self.scroll.setVisible(a is not None)
        self.active.setEnabled(a is not None)
        self.delete.setEnabled(a is not None)
        if a is None:
            return
        d = self.doc
        with QSignalBlocker(self.active):
            self.active.setChecked(a.active_in(d.current))
        self.appear.load(a.effect, a.appear)
        self.disappear.load(a.effect, a.disappear, a.out_direction() if a.wipe_closes_back() else None)
        warns = []
        if not a.disappear.never and a.disappear.start < a.appear.end - 1e-9:
            warns.append("⚠ " + tr("anim.overlap", "La disparition commence avant la fin de l'apparition."))
        for b in layer.animations:
            if (b is not a and same_property(a, b) and b.active_in(d.current) and a.active_in(d.current)
                    and animations_overlap(a, b)):
                warns.append("⚠ " + tr("anim.clash2", "Chevauche « {n} » : deux animations qui bougent la même "
                                                       "chose (un glissé et un arc, par exemple) ne doivent pas se "
                                                       "superposer dans le temps.",
                                       n=anim_name(layer, b)))
        if a.effect == "focus":
            warns.append(tr(*PR.BLUR_NOTE))
        fixed = d.project.fixed_cycle(d.current)
        end = a.appear.end if a.disappear.never else max(a.appear.end, a.disappear.end)
        if fixed and end > fixed + 1e-9:
            warns.append("⚠ " + tr("anim.beyond", "L'animation finit à {e} s, après la fin du cycle fixé ({c} s) : "
                                                  "en jeu, la boucle durera {e} s.", e=seconds(end), c=seconds(fixed)))
        self.warn.setText("\n".join(warns))
        self.warn.setVisible(bool(warns))
        loops: list[str] = []
        if a.active_in(d.current):
            for j in loop_jumps(d.project, d.current):
                text = "⚠ " + jump_text(j)
                if j.layer_id == layer.id and a.effect in jump_effects(j.prop) and text not in loops:
                    loops.append(text)
        self.loop_warn.setText("\n".join(loops))
        self.loop_warn.setVisible(bool(loops))
        pl = d.placement(layer.id)
        override = pl is not None and pl.animation is not None
        self.note.setText(tr("anim.override", "Ce calque a une animation explicite dans ce format (pub importée) : "
                                              "ses animations n'y sont pas appliquées.") if override else "")
        self.note.setVisible(override)
        self.bar.update()

    def _set(self, phase: str, field: str, value) -> None:
        layer, a = self.current()
        if a is None:
            return
        merge = f"anim:{layer.id}:{a.id}:{phase}:{field}:{self._serial}" if field in ("start", "duration",
                                                                                       "amount") else None
        self.doc.edit_animation(layer.id, a.id, tr("undo.edit_anim", "Modifier une animation"),
                                lambda an: setattr(getattr(an, phase), field, value), merge_key=merge)

    def _on_active(self, on: bool) -> None:
        layer, a = self.current()
        if a is not None:
            key = self.doc.current
            label = (tr("undo.anim_active_here", "Activer / désactiver une animation dans ce format"))
            self.doc.edit_animation(layer.id, a.id, label, lambda an: an.set_active(key, on))

    def _on_delete(self) -> None:
        layer, a = self.current()
        if a is not None:
            self.doc.remove_animation(layer.id, a.id)

    def _on_shift(self) -> None:
        layer, a = self.current()
        dt = round(self.shift.value(), 4)
        if a is not None and dt:
            self.doc.edit_animation(layer.id, a.id, tr("undo.shift_anim", "Décaler une animation"),
                                    lambda an: an.shift(dt))
