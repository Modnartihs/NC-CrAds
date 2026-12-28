from __future__ import annotations

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDoubleSpinBox, QFormLayout, QFrame, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import presets as PR
from ..i18n import tr
from ..model import CENSOR_DEFAULT, STATIC_DEFAULTS, STATIC_FX
from .document import Document
from .labels import SFX_LABELS, static_available
from . import theme


SPINS = {
    "blur": [("intensity", ("sfx.blur_force", "Force"),
              ("sfx.blur_force_tip", "Force du flou (le vanilla emploie 23). L'éditeur pose un flou horizontal ET "
                                     "un vertical : le flou du jeu n'en fait qu'un à la fois."), 0.0, 200.0, 1.0)],
    "fill": [("amount", ("sfx.fill_force", "Force"),
              ("sfx.fill_force_tip", "Part de la couleur dans l'image : 0 = aucune, 1 = toute la couleur. "
                                     "(Paramètre « saturation » du jeu.)"), 0.0, 1.0, 0.05)],
    "correct": [("brightness", ("sfx.brightness", "Luminosité"),
                 ("sfx.brightness_tip", "1 = inchangée (supposé), 2 = deux fois plus lumineuse (relic_arasaka)."),
                 0.0, 10.0, 0.05),
                ("contrast", ("sfx.contrast", "Contraste"),
                 ("sfx.contrast_tip", "1 = inchangé (supposé)."), 0.0, 10.0, 0.05),
                ("saturation", ("sfx.saturation", "Saturation"),
                 ("sfx.saturation_tip", "1 = inchangée (supposé), 0 = noir et blanc."), 0.0, 10.0, 0.05)],
}
NOTES = {
    "blur": PR.BLUR_NOTE,
    "glow": ("sfx.glow_note2", "En jeu, ne se voit pas sur l'écran : seule la lumière que l'écran projette autour de "
                               "lui prend sa couleur (constat du 1er novembre). L'aperçu ne la dessine donc pas."),
    "fill": ("sfx.fill_note", "Jamais vu actif dans les pubs du jeu : à vérifier en jeu."),
    "correct": ("sfx.correct_note", "Le jeu l'emploie (luminosité 2 sur relic_arasaka)."),
}
COLOR_KINDS = ("glow", "fill")


def _spin(lo, hi, step, tip) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setDecimals(2)
    s.setKeyboardTracking(False)
    s.setToolTip(tip)
    return s


class EffectGroup(QGroupBox):

    def __init__(self, panel: "EffectsPanel", kind: str):
        super().__init__(tr(*SFX_LABELS[kind]))
        self.panel, self.kind = panel, kind
        self.add_btn = QPushButton(tr("sfx.add", "Ajouter au calque"))
        self.add_btn.setToolTip(tr("sfx.add_tip", "Ajoute cet effet au calque, actif dans tous les formats ; la "
                                                  "case « Actif dans ce format » le retire d'un format."))
        self.active = QCheckBox(tr("sfx.active_here", "Actif dans ce format"))
        self.active.setToolTip(tr("sfx.active_here_tip", "Décochée : l'effet est ignoré DANS CE FORMAT (aperçu et "
                                                         "export). Les autres formats ne changent pas."))
        self.remove_btn = QPushButton(tr("sfx.remove", "Retirer l'effet"))
        self.remove_btn.setToolTip(tr("sfx.remove_tip", "Retire cet effet du calque, dans tous les formats."))
        self.spins: dict[str, QDoubleSpinBox] = {}
        self.color_btn = None
        self._color = None
        form = QFormLayout(self)
        top = QHBoxLayout()
        top.addWidget(self.add_btn)
        top.addWidget(self.active)
        top.addStretch(1)
        top.addWidget(self.remove_btn)
        form.addRow(top)
        if kind in COLOR_KINDS:
            self.color_btn = QPushButton()
            self.color_btn.setToolTip(tr("sfx.color_tip", "Couleur de l'effet."))
            self.color_btn.clicked.connect(self._pick_color)
            form.addRow(tr("sfx.color", "Couleur"), self.color_btn)
        for name, label, tip, lo, hi, step in SPINS.get(kind, []):
            s = _spin(lo, hi, step, tr(*tip))
            s.valueChanged.connect(lambda v, n=name: self.panel.set_param(self.kind, n, float(v)))
            s.editingFinished.connect(self.panel.bump)
            self.spins[name] = s
            form.addRow(tr(*label), s)
        self.note = note = QLabel(tr(*NOTES[kind]))
        note.setWordWrap(True)
        theme.mark(note, "hint")
        form.addRow(note)
        self.add_btn.clicked.connect(lambda: self.panel.add(self.kind))
        self.remove_btn.clicked.connect(lambda: self.panel.remove(self.kind))
        self.active.toggled.connect(lambda on: self.panel.set_active(self.kind, on))

    def _show_color(self, rgba) -> None:
        r, g, b = (max(0, min(255, round(float(c) * 255))) for c in rgba[:3])
        fg = "#000" if (r * 0.3 + g * 0.59 + b * 0.11) > 128 else "#fff"
        self.color_btn.setText(f"#{r:02X}{g:02X}{b:02X}")
        self.color_btn.setStyleSheet(f"background-color: rgb({r},{g},{b}); color: {fg};")

    def _pick_color(self) -> None:
        c = QColorDialog.getColor(QColor.fromRgbF(*[float(x) for x in self._color[:3]]), self, self.title())
        if c.isValid():
            self.set_color((c.redF(), c.greenF(), c.blueF(), 1.0))

    def set_color(self, rgba) -> None:
        self._color = tuple(float(x) for x in rgba)
        self._show_color(self._color)
        self.panel.set_param(self.kind, "color", self._color)

    def load(self, effect, key: str, enabled: bool) -> None:
        present = effect is not None
        widgets = [self.active] + list(self.spins.values())
        blockers = [QSignalBlocker(w) for w in widgets]
        self.add_btn.setVisible(not present)
        self.add_btn.setEnabled(enabled and static_available(self.kind))
        self.active.setVisible(present)
        self.remove_btn.setVisible(present)
        self.active.setChecked(bool(present and effect.active_in(key)))
        params = effect.params if present else STATIC_DEFAULTS[self.kind]
        for name, s in self.spins.items():
            s.setValue(float(params.get(name, STATIC_DEFAULTS[self.kind][name])))
            s.setEnabled(present)
        if self.color_btn is not None:
            self._color = tuple(params.get("color", STATIC_DEFAULTS[self.kind]["color"]))
            self._show_color(self._color)
            self.color_btn.setEnabled(present)
        self.setEnabled(enabled)
        del blockers


class EffectsPanel(QWidget):
    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._serial = 0
        self.head = QLabel()
        self.head.setWordWrap(True)
        self.groups = {k: EffectGroup(self, k) for k in STATIC_FX}
        self.g_censor = QGroupBox(tr("sfx.censor", "Censure"))
        self.censor = QCheckBox(tr("sfx.censor_box", "Censurable"))
        self.censor.setToolTip(tr("sfx.censor_tip2", "Coché : le jeu pixellise ce calque dans ses versions "
                                                     "censurées. En temps normal, rien ne change. Vaut pour tous "
                                                     "les formats."))
        fc = QHBoxLayout(self.g_censor)
        fc.addWidget(self.censor)
        fc.addStretch(1)
        self.note = QLabel(tr("sfx.note", "Aperçu approché : le rendu exact de ces effets est celui du jeu."))
        self.note.setWordWrap(True)
        theme.mark(self.note, "hint")
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(4, 4, 4, 4)
        bl.addWidget(self.head)
        for g in self.groups.values():
            bl.addWidget(g)
        bl.addWidget(self.g_censor)
        bl.addWidget(self.note)
        bl.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(scroll)
        self.censor.toggled.connect(lambda _on: self._on_censor())
        doc.changed.connect(self.refresh)
        self.refresh()

    def bump(self) -> None:
        self._serial += 1

    def layer(self):
        d = self.doc
        return next((l for l in d.project.layers if l.id == d.selected), None) if d.selected else None

    def refresh(self, kind: str = "project") -> None:
        if kind == "time":
            return
        layer = self.layer()
        enabled = layer is not None
        if not enabled:
            head = tr("sfx.none", "Choisissez un calque dans la liste des calques.")
        else:
            head = tr("sfx.head", "Effets fixes du calque « {n} » : réglages communs à tous les formats, "
                                  "activation format par format.", n=layer.widget_name)
        self.head.setText(head)
        for k, g in self.groups.items():
            eff = next((e for e in layer.effects if e.id == k), None) if enabled else None
            g.load(eff, self.doc.current, enabled)
        with QSignalBlocker(self.censor):
            self.censor.setChecked(bool(enabled and layer.censor))
        self.g_censor.setEnabled(enabled)

    def add(self, kind: str) -> None:
        layer = self.layer()
        if layer is not None:
            self.doc.add_effect(layer.id, kind)

    def remove(self, kind: str) -> None:
        layer = self.layer()
        if layer is not None and any(e.id == kind for e in layer.effects):
            self.doc.remove_effect(layer.id, kind)

    def set_active(self, kind: str, on: bool) -> None:
        layer, key = self.layer(), self.doc.current
        if layer is not None and any(e.id == kind for e in layer.effects):
            label = (tr("undo.sfx_active_here", "Activer / désactiver un effet dans ce format"))
            self.doc.edit_effect(layer.id, kind, label, lambda e: e.set_active(key, on))

    def set_param(self, kind: str, name: str, value) -> None:
        layer = self.layer()
        if layer is None or not any(e.id == kind for e in layer.effects):
            return
        merge = f"sfx:{layer.id}:{kind}:{name}:{self._serial}" if name != "color" else None
        self.doc.edit_effect(layer.id, kind, tr("undo.sfx_edit", "Régler un effet"),
                             lambda e: e.params.__setitem__(name, value), merge_key=merge)

    def _on_censor(self) -> None:
        layer = self.layer()
        if layer is None:
            return
        on = self.censor.isChecked()
        if on == bool(layer.censor):
            return
        flag = CENSOR_DEFAULT if on else ""
        lid = layer.id
        self.doc.edit(tr("undo.censor", "Censure"), lambda p: setattr(p.layer(lid), "censor", flag))
