from __future__ import annotations

import time

from PySide6.QtCore import QSignalBlocker, QSize, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QToolButton,
                               QVBoxLayout, QWidget)

from .. import formats as F
from ..anim import presets_end
from ..i18n import tr
from .document import Document
from .labels import seconds
from .timeline import ColorScheme, ColorsDialog, TimelineView
from . import theme


def cycle_length(doc: Document) -> float:
    p = doc.shown
    c = p.cycle_for(doc.current)
    if c:
        return c
    end = max((s.end for segs in p.segments(doc.current).values() for s in segs), default=0.0)
    if end > 0:
        return end
    ends = [presets_end([ph for a in l.animations for ph in a.phases()]) for l in p.layers]
    return max(ends + [0.0]) + 1.0 if any(ends) else 3.0


def _sep() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.Shape.VLine)
    f.setStyleSheet(f"color: {theme.hexa('sep')};")
    return f


class TransportBar(QWidget):
    def __init__(self, doc: Document, settings=None, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._t0 = 0.0
        self._once = False
        self._serial = 0
        self.colors = ColorScheme(settings, self)
        self.timeline = TimelineView(doc, self, self.colors, settings)
        self.play = QToolButton(text="▶")
        self.play.setCheckable(True)
        self.play.setToolTip(tr("anim.play", "Lecture / pause de l'aperçu") + " (Ctrl+Espace)")
        self.stop = QToolButton(text="■")
        self.stop.setToolTip(tr("anim.stop", "Arrêter l'aperçu et revenir à l'édition") + " (Échap)")
        self.time_lbl = QLabel()
        self.time_lbl.setMinimumWidth(120)
        self.time_lbl.setToolTip(tr("transport.time_tip", "Instant affiché / durée du cycle de la pub."))
        self.ind = QToolButton(text="◇")
        self.ind.setCheckable(True)
        self.ind.setToolTip(tr("transport.ind_tip", "Indicateurs visuels : dessine ce que font les animations du "
                                                    "calque sélectionné (vert : entrée, orange : sortie). Détail "
                                                    "par famille : menu Affichage.") + " (Ctrl+Maj+I)")
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.play.toggled.connect(self._on_play)
        self.stop.clicked.connect(self.stop_preview)
        self.cycle_lbl = QLabel(tr("transport.cycle", "Cycle"))
        self.cycle_auto = QCheckBox(tr("anim.cycle_auto", "Durée automatique"))
        self.cycle_auto.setToolTip(tr("transport.cycle_auto_tip", "Coché : le cycle dure jusqu'à la fin de la "
                                                                  "dernière animation, plus 1 s. Décoché : vous "
                                                                  "fixez sa durée."))
        self.cycle = QDoubleSpinBox()
        self.cycle.setRange(0.5, 120.0)
        self.cycle.setDecimals(2)
        self.cycle.setSuffix(" s")
        self.cycle.setKeyboardTracking(False)
        self.cycle.setToolTip(tr("transport.cycle_tip2", "Durée d'une boucle du FORMAT affiché, en secondes : "
                                                         "chaque format a la sienne. À la fin, tout recommence "
                                                         "depuis le début."))
        self.cycle_all = QToolButton(text=tr("transport.cycle_all", "Tous les formats"))
        self.cycle_all.setToolTip(tr("transport.cycle_all_tip", "Donne à tous les formats la durée de cycle de "
                                                                "celui-ci (fixe ou automatique)."))
        self.cycle_all.clicked.connect(self._on_cycle_all)
        self.pauses = QCheckBox(tr("anim.pauses", "Pauses automatiques (comme le vanilla)"))
        self.pauses.setToolTip(tr("anim.pauses_tip", "Événements de pause des pubs du jeu ; aucun effet visible "
                                                     "observé, gardés par prudence."))
        self.cycle_auto.toggled.connect(self._on_cycle_auto)
        self.cycle.valueChanged.connect(self._on_cycle)
        self.cycle.editingFinished.connect(self._bump)
        self.pauses.toggled.connect(lambda v: self.doc.edit(tr("undo.pauses", "Pauses automatiques"),
                                                            lambda p: setattr(p, "auto_pauses", v)))
        self.expand = QToolButton(text="⇕ " + tr("tl.expand", "Déplier"))
        self.expand.setCheckable(True)
        self.expand.setChecked(self.timeline.expanded)
        self.expand.setToolTip(tr("tl.expand_tip", "Déplier la bande : une ligne par préréglage ou animation, rangée "
                                                   "sous son calque (repliée, tout se superpose sur une ligne)."))
        self.expand.toggled.connect(self.timeline.set_expanded)
        self.color_mode = QComboBox()
        self.color_mode.addItem(tr("tl.by_category", "Couleur par catégorie"), "category")
        self.color_mode.addItem(tr("tl.by_layer", "Couleur par calque"), "layer")
        self.color_mode.setCurrentIndex(max(0, self.color_mode.findData(self.colors.mode)))
        self.color_mode.setToolTip(tr("tl.color_mode_tip", "Par catégorie : entrées, sorties, boucles… chacune sa "
                                                           "couleur. Par calque : tous les blocs d'un calque de la "
                                                           "même couleur. Le carré devant les noms dans Calques suit."))
        self.color_mode.currentIndexChanged.connect(lambda _i: self.colors.set_mode(self.color_mode.currentData()))
        self.colors_btn = QToolButton(text=tr("tl.colors", "Couleurs…"))
        self.colors_btn.setToolTip(tr("tl.colors_tip", "Changer la couleur d'une catégorie."))
        self.colors_btn.clicked.connect(lambda: ColorsDialog(self.colors, self).exec())
        self.magnet = QCheckBox(tr("tl.magnet", "Aimant"))
        self.magnet.setChecked(self.timeline.magnet)
        self.magnet.setToolTip(tr("tl.magnet_tip", "Un bloc glissé s'accroche à la grille de 0,05 s, aux bords des "
                                                   "autres blocs et au curseur de lecture. Alt pendant le glissé : "
                                                   "sans aimant."))
        self.magnet.toggled.connect(self.timeline.set_magnet)

        row = QHBoxLayout()
        row.setContentsMargins(6, 2, 6, 3)
        for w in (self.play, self.stop, self.time_lbl):
            row.addWidget(w)
        row.addWidget(_sep())
        for w in (self.cycle_lbl, self.cycle_auto, self.cycle, self.cycle_all, self.pauses):
            row.addWidget(w)
        row.addWidget(_sep())
        for w in (self.ind, self.expand, self.color_mode, self.colors_btn, self.magnet):
            row.addWidget(w)
        row.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.timeline, 1)
        lay.addLayout(row)
        doc.changed.connect(self.refresh)
        self.refresh()

    def sizeHint(self) -> QSize:
        return QSize(800, self.timeline.sizeHint().height() + 34)

    def _bump(self):
        self._serial += 1

    def cycle_length(self) -> float:
        return cycle_length(self.doc)

    def _on_play(self, on: bool):
        self.play.setText("⏸" if on else "▶")
        if on:
            self._t0 = time.monotonic() - (self.doc.preview_time or 0.0)
            self.timer.start()
        else:
            self.timer.stop()

    def _tick(self):
        elapsed, c = time.monotonic() - self._t0, self.cycle_length()
        if self._once and elapsed >= c:
            self.stop_preview()
            return
        self.doc.set_time(elapsed % c)

    def start(self, loop: bool = True) -> None:
        self.play.setChecked(False)
        self.doc.set_time(0.0)
        self._once = not loop
        self.play.setChecked(True)

    def scrub(self, t: float) -> None:
        self.play.setChecked(False)
        self.doc.set_time(min(max(0.0, t), self.cycle_length()))

    def _show_time(self, t: float | None):
        c = self.cycle_length()
        self.time_lbl.setText(("—" if t is None else seconds(t) + " s") + f" / {seconds(c)} s")

    def stop_preview(self):
        self._once = False
        self.play.setChecked(False)
        self.doc.set_time(None)
        self._show_time(None)

    def refresh(self, kind: str = "project"):
        if kind != "time":
            p = self.doc.project
            fixed = p.fixed_cycle(self.doc.current)
            with QSignalBlocker(self.cycle_auto), QSignalBlocker(self.cycle), QSignalBlocker(self.pauses):
                self.cycle_lbl.setText(tr("transport.cycle_fmt", "Cycle {fmt}", fmt=F.get(self.doc.current).display))
                self.cycle_auto.setChecked(fixed is None)
                self.cycle.setEnabled(fixed is not None)
                self.cycle.setValue(fixed if fixed else self.cycle_length())
                self.pauses.setChecked(p.auto_pauses)
        self._show_time(self.doc.preview_time)

    def _on_cycle_auto(self, auto: bool):
        val = None if auto else round(self.cycle_length(), 2)
        key = self.doc.current
        self.doc.edit(tr("undo.cycle", "Durée du cycle"), lambda p: p.set_format_cycle(key, val))

    def _on_cycle(self, v: float):
        if not self.cycle_auto.isChecked():
            key = self.doc.current
            self.doc.edit(tr("undo.cycle", "Durée du cycle"), lambda p: p.set_format_cycle(key, v),
                          merge_key=f"cycle:{key}:{self._serial}")

    def _on_cycle_all(self):
        val = self.doc.project.fixed_cycle(self.doc.current)
        label = (tr("undo.cycle_all", "Cycle de tous les formats"))
        self.doc.edit(label, lambda p: p.set_all_cycles(val))
