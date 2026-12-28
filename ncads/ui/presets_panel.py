from __future__ import annotations

import html

from PySide6.QtCore import QEvent, QModelIndex, QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import presets as PR
from ..i18n import tr
from .labels import EFFECT_LABELS, SFX_LABELS, recipe_available
from . import theme

ROLE_PID = Qt.ItemDataRole.UserRole
ROLE_KEY = Qt.ItemDataRole.UserRole + 1


class PresetsPanel(QWidget):
    apply_requested = Signal(str, bool)

    def __init__(self, doc, player, settings=None, parent=None):
        super().__init__(parent)
        self.doc, self.player, self.settings = doc, player, settings
        self._sig = None
        self._selected: str | None = None
        self._expanded: set[str] = {"fav", "rec"}
        self._previewing: str | None = None
        self._quiet = False
        self._press_on_selected = False
        self._layer = doc.selected

        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(tr("pp.search", "Rechercher (ex. : glisse gauche rebond)"))
        self.search.setToolTip(tr("pp.search_tip", "Tous les mots doivent y être, dans n'importe quel ordre, sans "
                                                   "tenir compte des accents ni des majuscules. Cherche dans les "
                                                   "noms, les familles et des synonymes (« neon », « tombe », "
                                                   "« slide »…)."))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setToolTip(tr("pp.tree_tip2", "La bibliothèque. Cliquez un préréglage pour le voir joué sur le "
                                                "calque actif, recliquez-le pour l'arrêter ; double-cliquez pour "
                                                "l'appliquer."))
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.RichText)
        self.info.setMinimumHeight(64)
        self.info.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.info.setToolTip(tr("pp.info_tip", "Le préréglage choisi : son nom, ce qu'il fait, et ce qu'il pose sur "
                                               "le calque."))
        self.apply_btn = QPushButton(tr("pp.apply", "Appliquer au calque actif"))
        self.apply_btn.setToolTip(tr("pp.apply_tip", "Pose le préréglage sur le calque sélectionné, en une étape "
                                                     "d'annulation (Ctrl+Z le retire en entier). Double-clic : "
                                                     "de même."))
        self.exit_combo = QComboBox()
        self.exit_combo.addItem(tr("pp.exit_mirror", "Sortie en miroir"), "mirror")
        self.exit_combo.addItem(tr("pp.exit_stay", "Reste affiché"), "stay")
        self.exit_combo.setToolTip(tr("pp.exit_tip", "En miroir : le calque repart comme il est arrivé, avant la fin "
                                                     "du cycle. Reste affiché : il ne repart pas (sa disparition "
                                                     "vaut « Jamais ») - pour enchaîner une sortie."))
        self.fav_btn = QPushButton("★ " + tr("pp.fav", "Favori"))
        self.fav_btn.setCheckable(True)
        self.fav_btn.setToolTip(tr("pp.fav_tip", "Ajoute le préréglage aux Favoris (en tête de cette liste et du "
                                                 "menu fx ＋), ou l'en retire."))
        self.rename_btn = QPushButton(tr("pp.rename", "Renommer…"))
        self.rename_btn.setToolTip(tr("pp.rename_tip", "Donne un autre nom au préréglage, partout. Un préréglage "
                                                       "fourni garde son nom d'origine en réserve (bouton "
                                                       "Rétablir)."))
        self.delete_btn = QPushButton(tr("pp.delete", "Supprimer"))
        self.restore_btn = QPushButton(tr("pp.restore", "Rétablir les noms d'origine"))
        self.restore_btn.setToolTip(tr("pp.restore_tip", "Rend leur nom d'origine à TOUS les préréglages fournis "
                                                         "renommés. Vos préréglages perso gardent le leur."))
        self.preview_box = QCheckBox(tr("pp.preview", "Aperçu à la sélection"))
        self.preview_box.setToolTip(tr("pp.preview_tip", "Le préréglage choisi est joué sur le calque actif, sans rien "
                                                         "modifier : le projet et l'historique ne bougent pas. "
                                                         "Recliquez-le pour l'arrêter."))
        self.preview_mode = QComboBox()
        self.preview_mode.addItem(tr("pp.hover_loop", "en boucle"), "loop")
        self.preview_mode.addItem(tr("pp.hover_once", "une fois"), "once")
        self.preview_mode.setToolTip(tr("pp.preview_mode_tip", "En boucle : l'aperçu tourne tant que le préréglage "
                                                               "est choisi. Une fois : le cycle est joué une fois, "
                                                               "puis le calque revient à sa pose (▶ le rejoue)."))
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        theme.mark(self.hint, "hint")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.search)
        lay.addWidget(self.tree, 1)
        lay.addWidget(self.info)
        row = QHBoxLayout()
        row.addWidget(self.apply_btn, 1)
        row.addWidget(self.exit_combo)
        lay.addLayout(row)
        row = QHBoxLayout()
        for b in (self.fav_btn, self.rename_btn, self.delete_btn):
            row.addWidget(b)
        lay.addLayout(row)
        lay.addWidget(self.restore_btn)
        row = QHBoxLayout()
        row.addWidget(self.preview_box)
        row.addWidget(self.preview_mode)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(self.hint)

        self._load_settings()
        self.search.textChanged.connect(lambda _t: self.refresh())
        self.tree.currentItemChanged.connect(self._on_current)
        self.tree.itemClicked.connect(self._on_click)
        self.tree.itemDoubleClicked.connect(self._on_double)
        self.tree.itemExpanded.connect(lambda it: self._remember(it, True))
        self.tree.itemCollapsed.connect(lambda it: self._remember(it, False))
        self.tree.viewport().installEventFilter(self)
        self.apply_btn.clicked.connect(self._apply)
        self.fav_btn.toggled.connect(self._on_fav)
        self.rename_btn.clicked.connect(self._rename)
        self.delete_btn.clicked.connect(self._delete)
        self.restore_btn.clicked.connect(self._restore_names)
        self.preview_box.toggled.connect(self._on_preview_settings)
        self.preview_mode.currentIndexChanged.connect(lambda _i: self._on_preview_settings())
        doc.changed.connect(self._on_doc)
        self.refresh()

    def _setting(self, key: str, old: str, default: str) -> str:
        if self.settings is None:
            return default
        v = self.settings.value(key)
        return str(v if v is not None else self.settings.value(old, default))

    def _load_settings(self) -> None:
        on = self._setting("presets/preview", "presets/hover", "true").lower() not in ("false", "0")
        mode = self._setting("presets/preview_mode", "presets/hover_mode", "loop")
        with QSignalBlocker(self.preview_box), QSignalBlocker(self.preview_mode):
            self.preview_box.setChecked(on)
            self.preview_mode.setCurrentIndex(max(0, self.preview_mode.findData(mode)))

    def _on_preview_settings(self, *_):
        if self.settings is not None:
            self.settings.setValue("presets/preview", self.preview_box.isChecked())
            self.settings.setValue("presets/preview_mode", self.preview_mode.currentData())
        self._preview(self._selected)

    def refresh(self) -> None:
        lib = PR.library()
        sig = (id(lib), lib.revision, self.search.text().strip())
        if sig != self._sig:
            self._sig = sig
            self._rebuild()
        self._update_state()

    def _folder(self, parent, text: str, key: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([text])
        it.setData(0, ROLE_KEY, key)
        f = it.font(0)
        f.setBold(True)
        it.setFont(0, f)
        it.setFlags(Qt.ItemFlag.ItemIsEnabled)
        (parent.addChild(it) if parent is not None else self.tree.addTopLevelItem(it))
        return it

    def _leaf(self, parent, r, where: str = "") -> QTreeWidgetItem:
        lib = PR.library()
        name = PR.display_name(r.id)
        it = QTreeWidgetItem([("★ " if lib.is_favorite(r.id) else "") + name])
        it.setData(0, ROLE_PID, r.id)
        tip = PR.tip_text(r.id)
        if where:
            tip = f"{where}\n{tip}"
        ok = recipe_available(r)
        if not ok:
            tip += "\n" + tr("pp.unavailable", "(indisponible : un gabarit d'export manque)")
            it.setFlags(Qt.ItemFlag.ItemIsSelectable)
        it.setToolTip(0, tip)
        (parent.addChild(it) if parent is not None else self.tree.addTopLevelItem(it))
        return it

    def _rebuild(self) -> None:
        keep = self._selected
        lib = PR.library()
        self.tree.blockSignals(True)
        self.tree.clear()
        q = self.search.text().strip()
        if q:
            hits = PR.search(q)
            for r in hits:
                f = PR.family(r.family)
                where = (dict(PR.categories()).get(r.category, tr(*PR.CUSTOM_LABEL)) +
                         (" › " + PR.family_label(f) if f is not None else ""))
                self._leaf(None, r, where)
            if not hits:
                none = QTreeWidgetItem([tr("pp.no_hit", "Aucun préréglage ne contient tous ces mots.")])
                none.setFlags(Qt.ItemFlag.NoItemFlags)
                self.tree.addTopLevelItem(none)
        else:
            for key, title, ids in (("fav", "★ " + tr("preset.favorites", "Favoris"), lib.favorites),
                                    ("rec", tr("preset.recents", "Récemment utilisés"), lib.recents)):
                fold = self._folder(None, title, key)
                for pid in ids:
                    r = PR.get(pid)
                    if r is not None:
                        self._leaf(fold, r)
            mine = self._folder(None, tr(*PR.CUSTOM_LABEL), "mine")
            folders: dict[str, QTreeWidgetItem] = {}
            for r in PR.custom_presets():
                parent = mine
                if r.family:
                    parent = folders.get(r.family) or self._folder(mine, r.family, "mine:" + r.family)
                    folders[r.family] = parent
                self._leaf(parent, r)
            for cid, label in PR.categories():
                cat = self._folder(None, label, "cat:" + cid)
                fams = PR.families_of(cid)
                for f in fams:
                    parent = cat if len(fams) == 1 else self._folder(cat, PR.family_label(f), "fam:" + f.id)
                    for r in PR.presets_in(f.id):
                        self._leaf(parent, r)
        self._restore_expansion()
        self.tree.blockSignals(False)
        self._select(keep)

    def _restore_expansion(self) -> None:
        def walk(it):
            key = it.data(0, ROLE_KEY)
            if key and key in self._expanded:
                it.setExpanded(True)
            for i in range(it.childCount()):
                walk(it.child(i))
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

    def _remember(self, it, opened: bool) -> None:
        key = it.data(0, ROLE_KEY)
        if key:
            (self._expanded.add if opened else self._expanded.discard)(key)

    def items(self) -> list[QTreeWidgetItem]:
        out = []

        def walk(it):
            if it.data(0, ROLE_PID):
                out.append(it)
            for i in range(it.childCount()):
                walk(it.child(i))
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))
        return out

    def item_of(self, pid: str) -> QTreeWidgetItem | None:
        found = [it for it in self.items() if it.data(0, ROLE_PID) == pid]
        return found[-1] if found else None

    def _select(self, pid: str | None) -> None:
        it = self.item_of(pid) if pid else None
        self._quiet = True
        try:
            if it is not None:
                p = it.parent()
                while p is not None:
                    p.setExpanded(True)
                    p = p.parent()
                self.tree.setCurrentItem(it)
            else:
                self._selected = None
                self._update_state()
        finally:
            self._quiet = False

    def deselect(self) -> None:
        self._quiet = True
        try:
            self.tree.setCurrentIndex(QModelIndex())
            self.tree.clearSelection()
        finally:
            self._quiet = False
        self._selected = None
        self._end_preview()
        self._update_state()

    def _on_current(self, cur, _prev) -> None:
        self._selected = cur.data(0, ROLE_PID) if cur is not None else None
        self._update_state()
        if not self._quiet:
            self._preview(self._selected)

    def _on_click(self, it, _col) -> None:
        if self._press_on_selected and it is not None and it.data(0, ROLE_PID) and it.data(0, ROLE_PID) == self._selected:
            self.deselect()
        self._press_on_selected = False

    def describe(self, pid: str) -> str:
        r = PR.get(pid)
        if r is None:
            return ""
        steps = r.steps_for(None)
        effects = list(dict.fromkeys(s.effect for s in steps))
        parts = [tr(*EFFECT_LABELS[e]) for e in effects if e in EFFECT_LABELS]
        parts += [tr(*SFX_LABELS[k]) for k, _p in r.statics if k in SFX_LABELS]
        lines = [f"<b>{html.escape(PR.display_name(pid))}</b>", html.escape(PR.tip_text(pid))]
        extra = [tr("pp.contents", "Contenu : {c}", c=", ".join(parts))] if parts else []
        if r.make is not None:
            extra.append(tr("pp.loop_note", "Boucle : s'adapte au cycle de la pub."))
        if steps and all(s.skip for s in steps):
            extra.append(tr("pp.exit_note", "Sortie seule : le calque est en place dès le début du cycle."))
        lib = PR.library()
        if PR.is_builtin(pid) and pid in lib.names:
            extra.append(tr("pp.original", "Nom d'origine : {n}", n=PR.original_name(r)))
        if PR.is_custom(pid):
            extra.append(tr("pp.custom", "Préréglage perso."))
        if extra:
            lines.append(f"<span style='color:{theme.hexa("dim")}'>" + "<br>".join(html.escape(x) for x in extra) + "</span>")
        return "<br>".join(lines)

    def _update_state(self) -> None:
        pid = self._selected
        r = PR.get(pid) if pid else None
        lib = PR.library()
        layer_ok = bool(self.doc.selected) and any(l.id == self.doc.selected for l in self.doc.project.layers)
        self.info.setText(self.describe(pid) if r is not None else
                          tr("pp.pick", "Choisissez un préréglage dans la liste."))
        self.apply_btn.setEnabled(r is not None and layer_ok and recipe_available(r))
        self.fav_btn.blockSignals(True)
        self.fav_btn.setChecked(r is not None and lib.is_favorite(pid))
        self.fav_btn.blockSignals(False)
        for b in (self.fav_btn, self.rename_btn):
            b.setEnabled(r is not None)
        custom = r is not None and PR.is_custom(pid)
        self.exit_combo.setEnabled(not custom)
        self.exit_combo.setToolTip(tr("pp.exit_custom", "Un préréglage perso garde ses temps tels qu'ils ont été "
                                                        "enregistrés, sortie comprise.") if custom else
                                   tr("pp.exit_tip", "En miroir : le calque repart comme il est arrivé, avant la "
                                                     "fin du cycle. Reste affiché : il ne repart pas (sa disparition "
                                                     "vaut « Jamais ») - pour enchaîner une sortie."))
        self.delete_btn.setEnabled(custom)
        self.delete_btn.setToolTip(tr("pp.delete_tip", "Supprime ce préréglage perso de la bibliothèque (ceux déjà "
                                                       "posés restent dans les projets).") if custom else
                                   tr("pp.delete_no", "Seuls vos préréglages perso se suppriment : ceux fournis "
                                                      "avec le logiciel se renomment, mais restent."))
        self.restore_btn.setEnabled(bool(lib.names))
        self.hint.setText("" if layer_ok else tr("pp.no_layer2", "Sélectionnez un calque (dans Calques ou sur "
                                                                 "l'image) pour voir un préréglage joué et "
                                                                 "l'appliquer."))

    def _stay(self) -> bool:
        return self.exit_combo.currentData() == "stay"

    def _apply(self) -> None:
        pid = self._selected
        if pid and PR.get(pid) is not None and self.doc.selected:
            self._end_preview()
            self.apply_requested.emit(pid, self._stay())
            self.deselect()

    def _on_double(self, it, _col) -> None:
        if it is not None and it.data(0, ROLE_PID):
            self._selected = it.data(0, ROLE_PID)
            self._apply()

    def _on_fav(self, on: bool) -> None:
        if self._selected:
            PR.library().set_favorite(self._selected, on)
            self.refresh()

    def _rename(self) -> None:
        pid = self._selected
        if not pid:
            return
        name, ok = QInputDialog.getText(self, tr("pp.rename_title", "Renommer le préréglage"),
                                        tr("pp.rename_label", "Nouveau nom (vide : le nom d'origine) :")
                                        if PR.is_builtin(pid) else tr("pp.rename_label2", "Nouveau nom :"),
                                        text=PR.display_name(pid))
        if ok:
            if not PR.library().rename(pid, name):
                QMessageBox.information(self, "NC Creator Ads", tr("pp.rename_empty", "Un préréglage perso doit "
                                                                                      "garder un nom."))
            self.refresh()

    def _delete(self) -> None:
        pid = self._selected
        if not pid or not PR.is_custom(pid):
            return
        if QMessageBox.question(self, "NC Creator Ads", tr("pp.delete_q", "Supprimer « {n} » de vos préréglages ?",
                                                          n=PR.display_name(pid))) != QMessageBox.StandardButton.Yes:
            return
        PR.library().delete(pid)
        self._selected = None
        self.refresh()

    def _restore_names(self) -> None:
        if QMessageBox.question(self, "NC Creator Ads", tr("pp.restore_q", "Rendre leur nom d'origine à tous les "
                                                                          "préréglages fournis ? Vos préréglages "
                                                                          "perso ne changent pas.")
                                ) != QMessageBox.StandardButton.Yes:
            return
        PR.library().restore_names()
        self.refresh()

    def _preview(self, pid: str | None) -> None:
        self._end_preview()
        r = PR.get(pid) if pid else None
        layer = self.doc.selected
        if r is None or not layer or not self.preview_box.isChecked() or not recipe_available(r):
            return
        if self.doc.preview_preset(layer, pid, self._stay()):
            self._previewing = pid
            self._layer = layer
            if r.steps_for(None):
                self.player.start(loop=self.preview_mode.currentData() == "loop")
            else:
                self.player.stop_preview()

    def _end_preview(self) -> None:
        if self._previewing is not None:
            self._previewing = None
            self.player.stop_preview()
            self.doc.end_preview()

    def eventFilter(self, obj, ev):
        if obj is self.tree.viewport() and ev.type() == QEvent.Type.MouseButtonPress:
            it = self.tree.itemAt(ev.position().toPoint())
            self._press_on_selected = (it is not None and it is self.tree.currentItem() and it.isSelected()
                                       and bool(it.data(0, ROLE_PID)) and it.data(0, ROLE_PID) == self._selected)
        return super().eventFilter(obj, ev)

    def _on_doc(self, kind: str) -> None:
        if kind == "preview" and self.doc.view is None and self._previewing is not None:
            self._previewing = None
            self.player.stop_preview()
            self.deselect()
        if kind == "view" and self.doc.selected != self._layer:
            self._layer = self.doc.selected
            if self._previewing is not None or (self._selected and self.doc.selected):
                self._preview(self._selected)
        if kind in ("view", "project"):
            self.refresh()
