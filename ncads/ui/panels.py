from __future__ import annotations

from PySide6.QtCore import QMimeData, QModelIndex, QRectF, QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QPushButton, QSpinBox, QStyle,
                               QStyledItemDelegate, QStyleOptionViewItem, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import formats as F
from .. import presets as PR
from ..anim import EFFECTS, animations_overlap, same_property
from ..i18n import tr
from ..model import CENSOR_DEFAULT, FITS, STATIC_FX, auto_scale
from ..timeline import category_of
from .canvas_view import ASSET_MIME
from .document import FX_SEL, GRP_SEL, IMAGE_SUFFIXES, Document
from .labels import (DIR_LABELS, EFFECT_DIRECTIONS, SFX_GLYPHS, SFX_LABELS, anim_name, anim_row_text,
                     anim_tooltip, effect_available, effect_name, group_summary, preset_name, preset_tip,
                     recipe_available, static_available, static_summary)
from . import theme

FIT_LABELS = {"cover": ("fit.cover", "Couvrir"), "contain": ("fit.contain", "Contenir"),
              "free": ("fit.free", "Libre")}
MENU_MAX = 24


def thumb_icon(img: QImage | None, size: int = 40) -> QIcon:
    if img is None:
        pm = QPixmap(size, size)
        pm.fill(QColor(90, 90, 110))
        return QIcon(pm)
    return QIcon(QPixmap.fromImage(img.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                              Qt.TransformationMode.SmoothTransformation)))


def image_filter() -> str:
    pats = " ".join(f"*{s}" for s in IMAGE_SUFFIXES)
    return tr("dlg.images", "Images") + f" ({pats})"


def _shown(keys) -> str:
    return ", ".join(F.get(k).display if k in F.BY_KEY else k for k in keys)


ROLE_LAYER = Qt.ItemDataRole.UserRole
ROLE_ANIM = Qt.ItemDataRole.UserRole + 1
ROLE_COLOR = Qt.ItemDataRole.UserRole + 2


class SquareDelegate(QStyledItemDelegate):
    PAD = "  "

    def initStyleOption(self, opt, index):
        super().initStyleOption(opt, index)
        if index.column() == 0 and index.data(ROLE_COLOR):
            opt.text = self.PAD + opt.text

    def paint(self, painter, opt, index):
        super().paint(painter, opt, index)
        col = index.data(ROLE_COLOR) if index.column() == 0 else None
        if col:
            o = QStyleOptionViewItem(opt)
            self.initStyleOption(o, index)
            style = o.widget.style() if o.widget is not None else QApplication.style()
            r = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, o, o.widget)
            painter.save()
            painter.setPen(QColor(20, 20, 26))
            painter.setBrush(QColor(col))
            painter.drawRect(QRectF(r.left() + 3, r.center().y() - 5, 10, 10))
            painter.restore()


def drop_order(ids: list[str], moving: str, target: str | None, after: bool) -> list[str]:
    if target == moving:
        return list(ids)
    rest = [i for i in ids if i != moving]
    if target is None or target not in rest:
        return rest + [moving]
    k = rest.index(target) + (1 if after else 0)
    return rest[:k] + [moving] + rest[k:]


class LayerTree(QTreeWidget):
    reordered = Signal(list)

    def dropEvent(self, e):
        src = self.currentItem()
        e.setDropAction(Qt.DropAction.IgnoreAction)
        e.accept()
        if src is None or src.parent() is not None:
            return
        pos = e.position().toPoint()
        target = self.itemAt(pos)
        ids = [self.topLevelItem(i).data(0, ROLE_LAYER) for i in range(self.topLevelItemCount())]
        moving = src.data(0, ROLE_LAYER)
        if target is None:
            order = drop_order(ids, moving, None, True)
        elif target.parent() is not None:
            order = drop_order(ids, moving, target.parent().data(0, ROLE_LAYER), True)
        else:
            r = self.visualItemRect(target)
            order = drop_order(ids, moving, target.data(0, ROLE_LAYER), pos.y() > r.center().y())
        if order != ids:
            QTimer.singleShot(0, lambda o=order: self.reordered.emit(o))


class LayersPanel(QWidget):
    picked = Signal(str)
    show_preset = Signal(str)
    library_changed = Signal()

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._sig = None
        self._expanded: set[str] = set()
        self.colors = None
        t = self.tree = LayerTree()
        t.setItemDelegateForColumn(0, SquareDelegate(t))
        t.setColumnCount(2)
        t.setHeaderHidden(True)
        t.setIconSize(QSize(40, 40))
        t.setIndentation(18)
        t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        t.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        t.setDefaultDropAction(Qt.DropAction.MoveAction)
        hdr = t.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.resizeSection(1, 62)
        t.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        t.customContextMenuRequested.connect(self._menu)
        t.currentItemChanged.connect(self._on_current)
        t.itemClicked.connect(self._on_clicked)
        t.itemChanged.connect(self._on_item_changed)
        t.itemExpanded.connect(lambda it: self._expanded.add(self._exp_key(it)))
        t.itemCollapsed.connect(lambda it: self._expanded.discard(self._exp_key(it)))
        t.reordered.connect(self.apply_order)
        b_import = QPushButton(tr("layers.import", "Importer…"))
        b_import.setToolTip(tr("layers.import_tip", "Importer des images : chacune devient un calque, posé dans les "
                                                    "9 formats."))
        b_import.clicked.connect(self._import)
        b_up = QToolButton(text="▲")
        b_up.setToolTip(tr("layers.up", "Monter (vers l'avant)"))
        b_up.clicked.connect(lambda: self._move_selected(-1))
        b_down = QToolButton(text="▼")
        b_down.setToolTip(tr("layers.down", "Descendre (vers le fond)"))
        b_down.clicked.connect(lambda: self._move_selected(1))
        b_dup = QToolButton(text="⧉")
        b_dup.setToolTip(tr("layers.duplicate_tip", "Dupliquer le calque (Ctrl+J) : même image, même place, mêmes "
                                                    "animations. Pratique pour un motif répété (étoiles…)."))
        b_dup.clicked.connect(lambda: self.doc.selected and self.doc.duplicate_layer(self.doc.selected))
        b_del = QToolButton(text="✕")
        b_del.setToolTip(tr("layers.delete_sel", "Supprimer la ligne sélectionnée (calque ou animation)"))
        b_del.clicked.connect(self.delete_selected)
        self.buttons = (b_import, b_up, b_down, b_dup, b_del)
        row = QHBoxLayout()
        for w in self.buttons:
            row.addWidget(w)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addLayout(row)
        lay.addWidget(t)
        hint = QLabel(tr("layers.hint4", "Case d'un calque : visible dans ce format. Case d'une animation, d'un effet "
                                         "ou d'un préréglage : actif dans ce format. Clic droit : tout ce qu'on "
                                         "peut faire. Haut de liste = premier plan."))
        hint.setWordWrap(True)
        theme.mark(hint, "hint")
        lay.addWidget(hint)
        doc.changed.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _exp_key(it) -> str:
        aid = it.data(0, ROLE_ANIM) or ""
        return f"{it.data(0, ROLE_LAYER)}#{aid}" if aid.startswith(GRP_SEL) else it.data(0, ROLE_LAYER)

    def _signature(self):
        d = self.doc
        rows = []
        for l in d.project.layers:
            pl = d.placement(l.id)
            rows.append((l.id, l.name, l.locked, l.asset, pl.visible if pl else None,
                         pl is not None and pl.animation is not None,
                         tuple((a.id, a.effect, tuple(a.inactive_in), a.group, a.appear.start, a.appear.duration,
                                a.appear.direction,
                                a.disappear.start, a.disappear.duration, a.disappear.direction, a.disappear.never)
                               for a in l.animations),
                         tuple((e.id, tuple(e.inactive_in), e.group, repr(sorted(e.params.items())))
                               for e in l.effects),
                         tuple((g.id, g.recipe, g.name) for g in l.groups),
                         l.censor))
        return d.current, tuple(rows)

    def set_colors(self, scheme) -> None:
        self.colors = scheme
        scheme.changed.connect(self._recolor)
        self._recolor()

    def _recolor(self) -> None:
        self._sig = None
        self.refresh()

    def _color(self, layer_id: str, category: str) -> str | None:
        return self.colors.hex(self.doc.project, layer_id, category) if self.colors is not None else None

    def refresh(self, *_):
        sig = self._signature()
        if sig != self._sig:
            self._sig = sig
            self._rebuild()
        self._sync_current()

    @staticmethod
    def _find(item, aid: str):
        for k in range(item.childCount()):
            ch = item.child(k)
            if ch.data(0, ROLE_ANIM) == aid:
                return ch
            for j in range(ch.childCount()):
                if ch.child(j).data(0, ROLE_ANIM) == aid:
                    return ch.child(j)
        return None

    def _sync_current(self) -> None:
        d = self.doc
        target = None
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.data(0, ROLE_LAYER) != d.selected:
                continue
            target = (self._find(it, d.selected_anim) if d.selected_anim else None) or it
        with QSignalBlocker(self.tree):
            if target is None:
                self.tree.clearSelection()
                self.tree.setCurrentIndex(QModelIndex())
                return
            p = target.parent()
            while p is not None:
                if not p.isExpanded():
                    p.setExpanded(True)
                    self._expanded.add(self._exp_key(p))
                p = p.parent()
            if self.tree.currentItem() is not target:
                self.tree.setCurrentItem(target)

    def _rebuild(self) -> None:
        d = self.doc
        with QSignalBlocker(self.tree):
            self.tree.clear()
            for l in d.project.layers:
                pl = d.placement(l.id)
                it = QTreeWidgetItem([l.widget_name + ("  🔒" if l.locked else "")
                                      + ("  ⊘" if l.censor else ""), ""])
                it.setIcon(0, thumb_icon(d.qimage(l.asset)))
                it.setData(0, ROLE_LAYER, l.id)
                flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsDragEnabled
                if pl is None:
                    f = QFont()
                    f.setItalic(True)
                    it.setFont(0, f)
                    it.setForeground(0, QColor(120, 120, 130))
                    it.setText(0, l.widget_name + "  " + tr("layers.absent", "(absent de ce format)"))
                else:
                    flags |= Qt.ItemFlag.ItemIsUserCheckable
                    it.setCheckState(0, Qt.CheckState.Checked if pl.visible else Qt.CheckState.Unchecked)
                it.setFlags(flags)
                row_tip = tr("layers.row_tip", "Case : visible dans ce format. Glisser pour changer l'ordre "
                                               "(haut = premier plan). Clic droit : plus d'options.")
                if l.censor:
                    row_tip += "\n⊘ " + tr("layers.censor_tip", "Censurable : pixellisé quand la censure du jeu est "
                                                                "active (onglet Effets).")
                it.setToolTip(0, row_tip)
                self.tree.addTopLevelItem(it)
                override = pl is not None and pl.animation is not None
                ids = {g.id for g in l.groups}
                for g in l.groups:
                    anims, fx = l.members(g.id)
                    gi = self._group_item(l, g, anims, fx, pl)
                    it.addChild(gi)
                    for a in anims:
                        gi.addChild(self._anim_item(l, a, pl, override))
                    for e in fx:
                        gi.addChild(self._effect_item(l, e, pl))
                    gi.setExpanded(f"{l.id}#{GRP_SEL}{g.id}" in self._expanded)
                for a in l.animations:
                    if a.group not in ids:
                        ch = self._anim_item(l, a, pl, override)
                        ch.setData(0, ROLE_COLOR, self._color(l.id, "anims"))
                        it.addChild(ch)
                for e in l.effects:
                    if e.group not in ids:
                        it.addChild(self._effect_item(l, e, pl))
                it.setExpanded(l.id in self._expanded)
                self.tree.setItemWidget(it, 1, self._fx_button(l.id))

    _CHECKABLE = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable

    def _anim_item(self, l, a, pl, override: bool) -> QTreeWidgetItem:
        d = self.doc
        ch = QTreeWidgetItem([anim_row_text(l, a), ""])
        ch.setData(0, ROLE_LAYER, l.id)
        ch.setData(0, ROLE_ANIM, a.id)
        ch.setFlags(self._CHECKABLE)
        active = a.active_in(d.current)
        ch.setCheckState(0, Qt.CheckState.Checked if active else Qt.CheckState.Unchecked)
        tip = anim_tooltip(a)
        if a.inactive_in:
            tip += "\n" + tr("layers.anim_off_in", "Désactivée dans : {f}", f=_shown(a.inactive_in))
        if override or not active or pl is None:
            ch.setForeground(0, QColor(120, 120, 130))
        if override:
            tip += "\n" + tr("layers.anim_override", "Dans ce format, l'animation importée de la pub "
                                                     "remplace celle-ci.")
        ch.setToolTip(0, tip)
        return ch

    def _effect_item(self, l, e, pl) -> QTreeWidgetItem:
        d = self.doc
        ch = QTreeWidgetItem([f"{SFX_GLYPHS.get(e.kind, '✦')} {tr(*SFX_LABELS[e.kind])}    {static_summary(e)}", ""])
        ch.setData(0, ROLE_LAYER, l.id)
        ch.setData(0, ROLE_ANIM, FX_SEL + e.id)
        ch.setFlags(self._CHECKABLE)
        active = e.active_in(d.current)
        ch.setCheckState(0, Qt.CheckState.Checked if active else Qt.CheckState.Unchecked)
        tip = (tr("layers.sfx_tip", "Effet fixe (sans animation) : réglages communs à tous les formats. "
                                    "Case : actif dans ce format. Ses réglages : onglet Effets."))
        if e.inactive_in:
            tip += "\n" + tr("layers.sfx_off_in", "Désactivé dans : {f}", f=_shown(e.inactive_in))
        if not active or pl is None:
            ch.setForeground(0, QColor(120, 120, 130))
        ch.setToolTip(0, tip)
        return ch

    def _group_item(self, l, g, anims, fx, pl) -> QTreeWidgetItem:
        d = self.doc
        gi = QTreeWidgetItem([f"★ {preset_name(l, g)}    {group_summary(len(anims), len(fx))}", ""])
        gi.setData(0, ROLE_LAYER, l.id)
        gi.setData(0, ROLE_ANIM, GRP_SEL + g.id)
        gi.setData(0, ROLE_COLOR, self._color(l.id, category_of(g.recipe)))
        gi.setFlags(self._CHECKABLE)
        states = [m.active_in(d.current) for m in [*anims, *fx]]
        gi.setCheckState(0, Qt.CheckState.Checked if all(states) else
                         Qt.CheckState.Unchecked if not any(states) else Qt.CheckState.PartiallyChecked)
        f = QFont()
        f.setBold(True)
        gi.setFont(0, f)
        if not any(states) or pl is None:
            gi.setForeground(0, QColor(120, 120, 130))
        tip = preset_tip(g)
        tip += "\n" + (tr("layers.grp_tip", "Préréglage posé : la flèche déroule ses animations et ses effets. Case : "
                                            "tout le préréglage dans ce format. Clic droit : renommer, dissocier, "
                                            "supprimer…"))
        gi.setToolTip(0, tip)
        return gi

    def _fx_button(self, layer_id: str) -> QToolButton:
        b = QToolButton()
        b.setText("fx ＋")
        b.setAutoRaise(True)
        b.setToolTip(tr("layers.fx_tip2", "Ajouter à ce calque une animation (un effet sur tout son cycle, "
                                          "apparition puis disparition), un effet fixe, ou une combinaison "
                                          "toute prête."))
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0px; }")
        b.setMenu(self.anim_menu(layer_id, b))
        return b

    def anim_menu(self, layer_id: str, parent) -> QMenu:
        m = QMenu(parent)
        m.setToolTipsVisible(True)
        for eff in EFFECTS:
            label = effect_name(eff)
            if not effect_available(eff):
                a = m.addAction(label + " " + tr("anim.soon", "(bientôt : gabarit manquant)"))
                a.setEnabled(False)
            elif eff in EFFECT_DIRECTIONS:
                sub = m.addMenu(label)
                for dname in EFFECT_DIRECTIONS[eff]:
                    a = sub.addAction(tr("anim.from_dir", "depuis {d}", d=tr(*DIR_LABELS[dname])))
                    a.triggered.connect(lambda _=False, dd=dname, ee=eff: self.add_animation(layer_id, ee, dd))
            else:
                a = m.addAction(label)
                if eff == "focus":
                    a.setToolTip(tr(*PR.BLUR_NOTE))
                a.triggered.connect(lambda _=False, e=eff: self.add_animation(layer_id, e))
        m.addSeparator()
        layer = next((l for l in self.doc.project.layers if l.id == layer_id), None)
        have = {e.id for e in layer.effects} if layer is not None else set()
        sub = m.addMenu(tr("fx.static_menu", "Effets fixes"))
        sub.setToolTipsVisible(True)
        for kind in STATIC_FX:
            a = sub.addAction(tr(*SFX_LABELS[kind]) + ("  " + tr("fx.already", "(déjà sur le calque)")
                                                        if kind in have else ""))
            a.setEnabled(static_available(kind) and kind not in have)
            a.setToolTip(tr("fx.static_tip", "Un effet du jeu posé sur l'image, sans animation. Réglages : "
                                             "onglet Effets."))
            a.triggered.connect(lambda _=False, k=kind: self.add_static(layer_id, k))
        self.presets_menu(m, layer_id)
        return m

    def presets_menu(self, parent: QMenu, layer_id: str) -> QMenu:
        sub = parent.addMenu(tr("fx.presets_menu", "Préréglages"))
        sub.setToolTipsVisible(True)
        self._lazy(sub.addMenu("★ " + tr("preset.favorites", "Favoris")),
                   lambda mm: self._fill_ids(mm, layer_id, PR.library().favorites[:MENU_MAX]))
        self._lazy(sub.addMenu(tr("preset.recents", "Récemment utilisés")),
                   lambda mm: self._fill_ids(mm, layer_id, list(PR.library().recents)))
        self._lazy(sub.addMenu(tr(*PR.CUSTOM_LABEL)), lambda mm: self._fill_custom(mm, layer_id))
        sub.addSeparator()
        for cid, label in PR.categories():
            self._lazy(sub.addMenu(label), lambda mm, c=cid: self._fill_category(mm, c, layer_id))
        return sub

    @staticmethod
    def _lazy(menu: QMenu, fill) -> QMenu:
        menu.setToolTipsVisible(True)

        def show() -> None:
            lib = PR.library()
            key = f"{id(lib)}:{lib.revision}"
            if menu.property("ncads_key") == key:
                return
            for a in menu.actions():
                if a.menu() is not None:
                    a.menu().deleteLater()
            menu.clear()
            menu.setProperty("ncads_key", key)
            fill(menu)
        menu.aboutToShow.connect(show)
        return menu

    def _preset_action(self, menu: QMenu, layer_id: str, r):
        a = menu.addAction(PR.display_name(r.id))
        a.setToolTip(PR.tip_text(r.id))
        a.setEnabled(recipe_available(r))
        a.triggered.connect(lambda _=False, rid=r.id: self.apply_recipe(layer_id, rid))
        return a

    def _fill_ids(self, menu: QMenu, layer_id: str, ids) -> None:
        recs = [r for r in (PR.get(i) for i in ids) if r is not None]
        for r in recs:
            self._preset_action(menu, layer_id, r)
        if not recs:
            menu.addAction(tr("preset.none", "(aucun pour l'instant)")).setEnabled(False)

    def _fill_custom(self, menu: QMenu, layer_id: str) -> None:
        recs = PR.custom_presets()
        folders: dict[str, list] = {}
        for r in recs:
            folders.setdefault(r.family, []).append(r)
        for r in folders.pop("", []):
            self._preset_action(menu, layer_id, r)
        for name in sorted(folders):
            fm = menu.addMenu(name)
            fm.setToolTipsVisible(True)
            for r in folders[name]:
                self._preset_action(fm, layer_id, r)
        if not recs:
            menu.addAction(tr("preset.none", "(aucun pour l'instant)")).setEnabled(False)

    def _fill_category(self, menu: QMenu, category: str, layer_id: str) -> None:
        fams = PR.families_of(category)
        if len(fams) == 1:
            for r in PR.presets_in(fams[0].id):
                self._preset_action(menu, layer_id, r)
            return
        for f in fams:
            self._lazy(menu.addMenu(PR.family_label(f)),
                       lambda mm, fid=f.id: [self._preset_action(mm, layer_id, r) for r in PR.presets_in(fid)])

    def save_as_preset(self, layer_id: str, anims, effects, name: str = "") -> str:
        from .. import recipes as R
        from . import presets_dialog
        if not anims and not effects:
            return ""
        layer = self.doc.project.layer(layer_id)
        lines = [anim_row_text(layer, a) for a in anims] + [
            f"{SFX_GLYPHS.get(e.kind, '•')} {tr(*SFX_LABELS[e.kind])}    {static_summary(e)}" for e in effects]
        folders = sorted({c["folder"] for c in PR.library().custom if c["folder"]})
        got = presets_dialog.ask(self, lines, folders, name)
        if not got or not got[0]:
            return ""
        pid = PR.library().add_custom(got[0], [R.step_of(a) for a in anims], [R.static_of(e) for e in effects],
                                      got[1], got[2])
        self.library_changed.emit()
        self._status(tr("pd.saved", "Préréglage perso « {n} » enregistré : onglet Préréglages > Mes préréglages.",
                        n=got[0]))
        return pid

    def _status(self, msg: str) -> None:
        w = self.window()
        if hasattr(w, "statusBar"):
            w.statusBar().showMessage(msg, 8000)

    def add_animation(self, layer_id: str, effect: str, direction: str = "left") -> str:
        self._expanded.add(layer_id)
        aid = self.doc.add_animation(layer_id, effect, direction)
        self.picked.emit("anim")
        return aid

    def add_static(self, layer_id: str, kind: str) -> str:
        self._expanded.add(layer_id)
        eid = self.doc.add_effect(layer_id, kind)
        self.picked.emit("effect")
        return eid

    def apply_recipe(self, layer_id: str, recipe_id: str, stay: bool = False) -> str:
        self._expanded.add(layer_id)
        gid = self.doc.apply_recipe(layer_id, recipe_id, stay)
        if gid:
            self.picked.emit("preset" if (self.doc.selected_anim or "").startswith(GRP_SEL) else "anim")
            layer = self.doc.project.layer(layer_id)
            mine = layer.members(gid)[0]
            hit = [b for b in layer.animations if b.group != gid
                   and any(same_property(a, b) and animations_overlap(a, b) for a in mine)]
            if hit:
                self._status(tr("preset.clash2", "⚠ « {n} » chevauche {a}, déjà sur ce calque : deux animations qui "
                                                 "bougent la même chose ne doivent pas se superposer. Onglet "
                                                 "Animation : "
                                                "« Jamais » sur l'ancienne pour enchaîner une sortie.",
                                n=PR.display_name(recipe_id),
                                a=", ".join(f"« {anim_name(layer, b)} »" for b in hit)))
        else:
            self._status(tr("preset.nothing", "« {n} » n'ajoute rien : ses effets fixes sont déjà sur ce calque, et "
                                              "un préréglage ne remplace jamais un réglage.",
                            n=PR.display_name(recipe_id)))
        return gid

    def _on_current(self, cur, _prev):
        if cur is None:
            self.doc.select(None)
            return
        self.doc.select(cur.data(0, ROLE_LAYER), cur.data(0, ROLE_ANIM))

    def _on_clicked(self, it, _col):
        if it is not None:
            aid = it.data(0, ROLE_ANIM) or ""
            self.picked.emit("layer" if it.parent() is None else "effect" if aid.startswith(FX_SEL)
                             else "preset" if aid.startswith(GRP_SEL) else "anim")

    def _on_item_changed(self, it, _col):
        lid, aid = it.data(0, ROLE_LAYER), it.data(0, ROLE_ANIM)
        on = it.checkState(0) == Qt.CheckState.Checked
        QTimer.singleShot(0, self, lambda: self._apply_check(lid, aid, on))

    def _apply_check(self, lid: str, aid: str | None, on: bool) -> None:
        layer = next((l for l in self.doc.project.layers if l.id == lid), None)
        key = self.doc.current
        if layer is not None and aid and aid.startswith(GRP_SEL):
            gid = aid[len(GRP_SEL):]
            if any(g.id == gid for g in layer.groups):
                self.doc.set_group_active(lid, gid, key, on)
            return
        if layer is not None and aid and aid.startswith(FX_SEL):
            eid = aid[len(FX_SEL):]
            if any(e.id == eid for e in layer.effects):
                self.doc.edit_effect(lid, eid, tr("undo.sfx_active_here", "Activer / désactiver un effet dans "
                                                                          "ce format"),
                                     lambda e: e.set_active(key, on))
            return
        if layer is None or (aid and not any(a.id == aid for a in layer.animations)):
            return
        if aid:
            self.doc.edit_animation(lid, aid, tr("undo.anim_active_here", "Activer / désactiver une animation "
                                                                          "dans ce format"),
                                    lambda a: a.set_active(key, on))
            return

        def fn(p):
            pl = p.formats[key].placements.get(lid)
            if pl is not None:
                pl.visible = on
        self.doc.edit(tr("undo.visible", "Visibilité"), fn)

    def apply_order(self, order: list[str]):
        def fn(p):
            by_id = {l.id: l for l in p.layers}
            p.layers = [by_id[i] for i in order if i in by_id] + [l for l in p.layers if l.id not in order]
        self.doc.edit(tr("undo.reorder", "Réordonner les calques"), fn)

    def _move_selected(self, delta: int):
        if self.doc.selected:
            self.doc.move_layer(self.doc.selected, delta)

    def delete_selected(self):
        d = self.doc
        if d.selected and d.selected_anim and d.selected_anim.startswith(GRP_SEL):
            d.remove_group(d.selected, d.selected_anim[len(GRP_SEL):])
        elif d.selected and d.selected_anim and d.selected_anim.startswith(FX_SEL):
            d.remove_effect(d.selected, d.selected_anim[len(FX_SEL):])
        elif d.selected and d.selected_anim:
            d.remove_animation(d.selected, d.selected_anim)
        elif d.selected:
            d.remove_layer(d.selected)

    def _import(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("dlg.import", "Importer des images"), "", image_filter())
        if files:
            self.doc.import_images(files)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if it:
            self.build_menu(it).exec(self.tree.viewport().mapToGlobal(pos))

    def build_menu(self, it) -> QMenu:
        return self.menu_for(it.data(0, ROLE_LAYER), it.data(0, ROLE_ANIM) or "")

    def menu_for(self, lid: str, aid: str) -> QMenu:
        m = QMenu(self)
        m.setToolTipsVisible(True)
        if aid.startswith(GRP_SEL):
            self._group_menu(m, lid, aid[len(GRP_SEL):])
        elif aid.startswith(FX_SEL):
            self._effect_menu(m, lid, aid[len(FX_SEL):])
        elif aid:
            self._anim_menu_row(m, lid, aid)
        else:
            self._layer_menu(m, lid)
        return m

    def _formats_actions(self, m: QMenu, obj, here_label, set_here, set_all) -> None:
        key = self.doc.current
        here = obj.active_in(key) if obj is not None else False
        m.addAction(here_label(here)).triggered.connect(lambda: set_here(key, not here))
        a = m.addAction(tr("anim.enable_all", "Activer dans tous les formats"))
        a.triggered.connect(lambda: set_all(True))
        a = m.addAction(tr("anim.disable_all", "Désactiver dans tous les formats"))
        a.triggered.connect(lambda: set_all(False))

    def _layer_menu(self, m: QMenu, lid: str) -> None:
        d = self.doc
        layer = d.project.layer(lid)
        pl = d.placement(lid)
        present = pl is not None
        m.addAction(tr("layers.rename", "Renommer…")).triggered.connect(lambda: self.rename_layer_dialog(lid))
        m.addAction(tr("layers.duplicate", "Dupliquer le calque")).triggered.connect(lambda: d.duplicate_layer(lid))
        sub = self.anim_menu(lid, m)
        sub.setTitle(tr("layers.add_fx", "Ajouter une animation, un effet…"))
        m.addMenu(sub)
        a = m.addAction(tr("pd.from_layer", "Créer un préréglage à partir de ce calque…"))
        a.setEnabled(bool(layer.animations or layer.effects))
        a.setToolTip(tr("pd.from_layer_tip", "Enregistre toutes les animations et tous les effets fixes du calque "
                                             "comme un préréglage perso (onglet Préréglages > Mes préréglages)."))
        a.triggered.connect(lambda: self.save_as_preset(lid, list(layer.animations), list(layer.effects),
                                                        layer.widget_name))
        m.addSeparator()
        a = m.addAction(tr("layers.visible_here", "Visible dans ce format"))
        a.setCheckable(True)
        a.setChecked(bool(present and pl.visible))
        a.setEnabled(present)
        a.triggered.connect(lambda on: d.set_visible_here(lid, on))
        here = (tr("layers.remove_here", "Retirer de ce format") if present
                else tr("layers.add_here", "Ajouter à ce format"))
        m.addAction(here).triggered.connect(lambda: d.set_presence(lid, not present))
        pose = m.addMenu(tr("layers.pose_menu", "Pose dans ce format"))
        for how, label in (("cover", tr("fit.cover", "Couvrir")), ("contain", tr("fit.contain", "Contenir")),
                           ("real", tr("props.real_full", "Taille réelle (100 %)")),
                           ("center", tr("props.center", "Centrer"))):
            a = pose.addAction(label)
            a.setEnabled(present and not layer.locked)
            a.triggered.connect(lambda _=False, h=how: d.fit_pose(lid, h))
        pose.addSeparator()
        a = pose.addAction(tr("layers.pose_all", "Reporter la pose sur tous les formats"))
        a.setEnabled(present)
        a.triggered.connect(lambda: d.copy_pose_to_all(lid))
        order = m.addMenu(tr("layers.order_menu", "Ordre"))
        ids = [l.id for l in d.project.layers]
        a = order.addAction(tr("layers.up", "Monter (vers l'avant)"))
        a.setEnabled(ids.index(lid) > 0)
        a.triggered.connect(lambda: d.move_layer(lid, -1))
        a = order.addAction(tr("layers.down", "Descendre (vers le fond)"))
        a.setEnabled(ids.index(lid) < len(ids) - 1)
        a.triggered.connect(lambda: d.move_layer(lid, 1))
        m.addAction(tr("layers.unlock", "Déverrouiller") if layer.locked else tr("layers.lock", "Verrouiller")
                    ).triggered.connect(lambda: d.set_layer_field(lid, "locked", not layer.locked,
                                                                  tr("undo.lock", "Verrouillage")))
        a = m.addAction(tr("sfx.censor_box", "Censurable"))
        a.setCheckable(True)
        a.setChecked(bool(layer.censor))
        a.triggered.connect(lambda on: d.set_layer_field(lid, "censor", CENSOR_DEFAULT if on else "",
                                                         tr("undo.censor", "Censure")))
        m.addSeparator()
        m.addAction(tr("layers.delete", "Supprimer le calque")).triggered.connect(lambda: d.remove_layer(lid))

    def _group_menu(self, m: QMenu, lid: str, gid: str) -> None:
        d = self.doc
        layer = d.project.layer(lid)
        g = layer.group(gid)
        anims, fx = layer.members(gid)
        members = [*anims, *fx]
        here_all = all(x.active_in(d.current) for x in members)
        here = (tr("grp.disable_here", "Désactiver dans ce format") if here_all
                else tr("grp.enable_here", "Activer dans ce format"))
        on_all = tr("anim.enable_all", "Activer dans tous les formats")
        off_all = tr("anim.disable_all", "Désactiver dans tous les formats")
        m.addAction(here).triggered.connect(lambda: d.set_group_active(lid, gid, d.current, not here_all))
        m.addAction(on_all).triggered.connect(lambda: d.set_group_active(lid, gid, None, True))
        m.addAction(off_all).triggered.connect(lambda: d.set_group_active(lid, gid, None, False))
        m.addSeparator()
        m.addAction(tr("grp.rename", "Renommer le préréglage…")).triggered.connect(
            lambda: self.rename_group_dialog(lid, gid))
        a = m.addAction(tr("grp.reset_name", "Rétablir le nom de la bibliothèque"))
        a.setEnabled(bool(g.name))
        a.triggered.connect(lambda: d.rename_group(lid, gid, ""))
        a = m.addAction(tr("grp.dissolve", "Dissocier (garder ses animations et ses effets)"))
        a.setToolTip(tr("grp.dissolve_tip", "Le préréglage disparaît de la liste ; ses animations et ses effets "
                                            "restent sur le calque, comme si on les avait posés un à un."))
        a.triggered.connect(lambda: d.dissolve_group(lid, gid))
        m.addSeparator()
        m.addAction(tr("pd.from_group", "Enregistrer comme préréglage perso…")).triggered.connect(
            lambda: self.save_as_preset(lid, anims, fx, preset_name(layer, g)))
        known = PR.get(g.recipe) is not None
        fav = PR.library().is_favorite(g.recipe)
        a = m.addAction(tr("grp.unfav", "Retirer des favoris") if fav else tr("grp.fav", "Ajouter aux favoris"))
        a.setEnabled(known)
        a.triggered.connect(lambda: (PR.library().set_favorite(g.recipe, not fav), self.library_changed.emit()))
        a = m.addAction(tr("grp.show", "Voir dans la bibliothèque"))
        a.setEnabled(known)
        a.triggered.connect(lambda: self.show_preset.emit(g.recipe))
        m.addSeparator()
        m.addAction(tr("grp.remove", "Supprimer le préréglage (et ses animations)")).triggered.connect(
            lambda: d.remove_group(lid, gid))

    def _anim_menu_row(self, m: QMenu, lid: str, aid: str) -> None:
        d = self.doc
        a_ = d.project.layer(lid).animation(aid)
        m.addAction(tr("anim.edit", "Régler…")).triggered.connect(lambda: self._open(lid, aid, "anim"))
        here_label = (lambda here: tr("anim.disable_here", "Désactiver dans ce format") if here
                      else tr("anim.enable_here", "Activer dans ce format"))
        undo_here = tr("undo.anim_active_here", "Activer / désactiver une animation dans ce format")
        undo_all = tr("undo.anim_active_all", "Activer / désactiver une animation dans tous les formats")
        self._formats_actions(
            m, a_, here_label,
            lambda key, on: d.edit_animation(lid, aid, undo_here, lambda x: x.set_active(key, on)),
            lambda on: d.edit_animation(lid, aid, undo_all, lambda x: x.set_active_everywhere(on, like=d.current)))
        if a_.group:
            m.addAction(tr("grp.leave", "Sortir du préréglage")).triggered.connect(lambda: d.leave_group(lid, aid))
        layer = d.project.layer(lid)
        m.addAction(tr("pd.from_anim", "Créer un préréglage avec cette animation…")).triggered.connect(
            lambda: self.save_as_preset(lid, [a_], [], anim_name(layer, a_)))
        m.addSeparator()
        m.addAction(tr("anim.delete_full", "Supprimer l'animation")).triggered.connect(
            lambda: d.remove_animation(lid, aid))

    def _effect_menu(self, m: QMenu, lid: str, eid: str) -> None:
        d = self.doc
        e = d.project.layer(lid).effect(eid)
        m.addAction(tr("anim.edit", "Régler…")).triggered.connect(lambda: self._open(lid, FX_SEL + eid, "effect"))
        here_label = (lambda here: tr("sfx.disable_here", "Désactiver dans ce format") if here
                      else tr("sfx.enable_here", "Activer dans ce format"))
        undo_here = tr("undo.sfx_active_here", "Activer / désactiver un effet dans ce format")
        undo_all = tr("undo.sfx_active_all", "Activer / désactiver un effet dans tous les formats")
        self._formats_actions(
            m, e, here_label,
            lambda key, on: d.edit_effect(lid, eid, undo_here, lambda x: x.set_active(key, on)),
            lambda on: d.edit_effect(lid, eid, undo_all, lambda x: x.set_active_everywhere(on, like=d.current)))
        if e.group:
            m.addAction(tr("grp.leave", "Sortir du préréglage")).triggered.connect(
                lambda: d.leave_group(lid, FX_SEL + eid))
        m.addSeparator()
        m.addAction(tr("sfx.remove", "Retirer l'effet")).triggered.connect(lambda: d.remove_effect(lid, eid))

    def _open(self, lid: str, aid: str, kind: str) -> None:
        self.doc.select(lid, aid)
        self.picked.emit(kind)

    def rename_layer_dialog(self, lid: str) -> None:
        from PySide6.QtWidgets import QInputDialog
        layer = self.doc.project.layer(lid)
        name, ok = QInputDialog.getText(self, tr("layers.rename", "Renommer…"), tr("layers.name", "Nom du calque :"),
                                        text=layer.widget_name)
        if ok and name.strip():
            self.doc.set_layer_field(lid, "name", name.strip(), tr("undo.rename", "Renommer"))

    def rename_group_dialog(self, lid: str, gid: str) -> None:
        from PySide6.QtWidgets import QInputDialog
        layer = self.doc.project.layer(lid)
        name, ok = QInputDialog.getText(self, tr("grp.rename", "Renommer le préréglage…"),
                                        tr("grp.name", "Nom du préréglage (vide : celui de la bibliothèque) :"),
                                        text=preset_name(layer, layer.group(gid)))
        if ok:
            self.doc.rename_group(lid, gid, name)


class AssetList(QListWidget):
    def mimeData(self, items):
        md = QMimeData()
        if items:
            md.setData(ASSET_MIME, items[0].data(Qt.ItemDataRole.UserRole).encode("utf-8"))
        return md

    def mimeTypes(self):
        return [ASSET_MIME]


class AssetsPanel(QWidget):
    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._sig = None
        self.list = AssetList()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(72, 72))
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.list.itemDoubleClicked.connect(
            lambda it: self.doc.add_layer_from_asset(it.data(Qt.ItemDataRole.UserRole)))
        self.list.setToolTip(tr("assets.list_tip", "Les images importées dans le projet. Double-clic ou glisser "
                                                   "sur le canevas : un nouveau calque avec cette image."))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.list)
        hint = QLabel(tr("assets.hint", "Double-clic ou glisser sur le canevas : nouveau calque."))
        hint.setWordWrap(True)
        theme.mark(hint, "hint")
        lay.addWidget(hint)
        doc.changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        sig = tuple((a.id, a.file, a.width, a.height) for a in self.doc.project.assets)
        if sig == self._sig:
            return
        self._sig = sig
        self.list.clear()
        for a in self.doc.project.assets:
            it = QListWidgetItem(thumb_icon(self.doc.qimage(a.id), 72), f"{a.id}\n{a.width}×{a.height}")
            it.setData(Qt.ItemDataRole.UserRole, a.id)
            it.setToolTip(a.file or a.atlas_path or "")
            self.list.addItem(it)


def _spin(lo, hi, dec=1, step=1.0, suffix=""):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


class PropertiesPanel(QWidget):

    def __init__(self, doc: Document, parent=None):
        super().__init__(parent)
        self.doc = doc
        self._serial = 0
        self._cache = None
        self._light_timer = QTimer(self)
        self._light_timer.setSingleShot(True)
        self._light_timer.setInterval(300)
        self._light_timer.timeout.connect(self._update_light_button)
        self.name = QLineEdit()
        self.fit = QComboBox()
        for f in FITS:
            self.fit.addItem(tr(*FIT_LABELS[f]), f)
        self.present = QCheckBox(tr("props.present", "Présent dans ce format"))
        self.visible = QCheckBox(tr("props.visible", "Visible"))
        self.locked = QCheckBox(tr("props.locked", "Verrouillé"))
        self.x, self.y = _spin(-20000, 20000), _spin(-20000, 20000)
        self.sx, self.sy = _spin(0.1, 10000, 2, 1.0, " %"), _spin(0.1, 10000, 2, 1.0, " %")
        self.ratio = QToolButton(text="🔗")
        self.ratio.setCheckable(True)
        self.ratio.setChecked(True)
        self.ratio.setToolTip(tr("props.ratio", "Garder les proportions"))
        self.rot = _spin(-360, 360, 1, 1.0, " °")
        self.opacity = QSpinBox()
        self.opacity.setRange(0, 100)
        self.opacity.setSuffix(" %")
        self.opacity.setKeyboardTracking(False)
        self.tint = QPushButton()
        self.tint.setToolTip(tr("props.tint", "Teinte (multipliée à l'image)"))
        self.info = QLabel()
        self.info.setWordWrap(True)
        theme.mark(self.info, "info")
        b_cover = QPushButton(tr("fit.cover", "Couvrir"))
        b_contain = QPushButton(tr("fit.contain", "Contenir"))
        b_real = QPushButton(tr("props.real", "100 %"))
        b_center = QPushButton(tr("props.center", "Centrer"))
        b_all = QPushButton(tr("layers.pose_all", "Reporter la pose sur tous les formats"))
        b_cover.clicked.connect(lambda: self._fit_now("cover"))
        b_contain.clicked.connect(lambda: self._fit_now("contain"))
        b_real.clicked.connect(lambda: self._set_pose(tr("props.real", "100 %"), scale=(1.0, 1.0)))
        b_center.clicked.connect(self._center)
        b_all.clicked.connect(lambda: self.doc.selected and self.doc.copy_pose_to_all(self.doc.selected))
        self.light_auto = QCheckBox(tr("props.light_auto", "Automatique"))
        self.light_btn = QPushButton()
        self.light_btn.setToolTip(tr("props.light_tip", "Couleur de la lumière que le panneau projette dans la rue"))
        for w, tip in (
                (self.name, tr("props.name_tip", "Nom du calque, repris comme nom du widget dans le .inkwidget.")),
                (self.fit, tr("props.fit_tip", "Comment le calque se pose seul dans un format : Couvrir remplit tout "
                                     "le canevas (un fond), Contenir tient entier dedans, Libre garde sa "
                                     "taille réelle.")),
                (self.present, tr("props.present_tip", "Décoché : le calque n'existe pas dans ce format (aucun "
                                         "widget à l'export).")),
                (self.visible, tr("props.visible_tip", "Décoché : le calque existe dans ce format mais reste caché.")),
                (self.locked, tr("props.locked_tip", "Verrouillé : le calque ne bouge plus à la souris dans le "
                                                     "canevas.")),
                (self.x, tr("props.x_tip", "Position horizontale du centre du calque, en unités du canevas "
                                           "(0 = bord gauche).")),
                (self.y, tr("props.y_tip", "Position verticale du centre du calque, en unités du canevas "
                                           "(0 = bord haut).")),
                (self.sx, tr("props.sx_tip", "Échelle horizontale. 100 % = taille réelle de l'image ; au-delà, elle "
                                             "sera floue en jeu.")),
                (self.sy, tr("props.sy_tip", "Échelle verticale. 100 % = taille réelle de l'image ; au-delà, elle "
                                             "sera floue en jeu.")),
                (self.rot, tr("props.rot_tip", "Rotation en degrés, autour du centre du calque.")),
                (self.opacity, tr("props.opacity_tip", "Opacité : 0 % = invisible, 100 % = opaque.")),
                (self.light_auto, tr("props.light_auto_tip", "Coché : la couleur de la lumière projetée est "
                                                             "calculée d'après l'image de ce format.")),
                (b_cover, tr("props.cover_tip", "Agrandir pour couvrir tout le canevas (un fond), et centrer.")),
                (b_contain, tr("props.contain_tip", "Ajuster pour tenir entier dans le canevas, et centrer.")),
                (b_real, tr("props.real_tip", "Taille réelle : 1 pixel de l'image = 1 unité du canevas.")),
                (b_center, tr("props.center_tip", "Centrer dans le canevas de ce format.")),
                (b_all, tr("props.pose_all_tip", "Reporter cette pose dans les 8 autres formats (position "
                                          "proportionnelle, échelle adaptée)."))):
            w.setToolTip(tip)

        g_layer = QGroupBox(tr("props.layer", "Calque"))
        fl = QFormLayout(g_layer)
        fl.addRow(tr("props.name", "Nom"), self.name)
        fl.addRow(tr("props.fit", "Adaptation"), self.fit)
        fl.addRow(self.present)
        fl.addRow(self.visible)
        fl.addRow(self.locked)
        g_pose = QGroupBox(tr("props.pose", "Pose dans ce format"))
        fp = QFormLayout(g_pose)
        fp.addRow(tr("props.x", "Centre X"), self.x)
        fp.addRow(tr("props.y", "Centre Y"), self.y)
        rs = QHBoxLayout()
        rs.addWidget(self.sx)
        rs.addWidget(self.ratio)
        rs.addWidget(self.sy)
        fp.addRow(tr("props.scale", "Échelle"), rs)
        fp.addRow(tr("props.rotation", "Rotation"), self.rot)
        fp.addRow(tr("props.opacity", "Opacité"), self.opacity)
        fp.addRow(tr("props.tint_label", "Teinte"), self.tint)
        row1 = QHBoxLayout()
        for b in (b_cover, b_contain, b_real, b_center):
            row1.addWidget(b)
        fp.addRow(row1)
        fp.addRow(b_all)
        fp.addRow(self.info)
        g_light = QGroupBox(tr("props.light", "Lumière du panneau (ce format)"))
        fli = QHBoxLayout(g_light)
        fli.addWidget(self.light_auto)
        fli.addWidget(self.light_btn)
        self.g_layer, self.g_pose = g_layer, g_pose
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(g_layer)
        lay.addWidget(g_pose)
        lay.addWidget(g_light)
        self.g_light = g_light
        lay.addStretch(1)
        self.name.editingFinished.connect(self._on_name)
        self.fit.currentIndexChanged.connect(self._on_fit)
        self.present.toggled.connect(lambda v: self.doc.selected and self.doc.set_presence(self.doc.selected, v))
        self.visible.toggled.connect(lambda v: self._set_pose(tr("undo.visible", "Visibilité"), visible=v))
        self.locked.toggled.connect(self._on_locked)
        self.x.valueChanged.connect(lambda v: self._set_pose(tr("undo.move", "Déplacer"), "x", x=v))
        self.y.valueChanged.connect(lambda v: self._set_pose(tr("undo.move", "Déplacer"), "y", y=v))
        self.sx.valueChanged.connect(lambda v: self._on_scale(v, None))
        self.sy.valueChanged.connect(lambda v: self._on_scale(None, v))
        self.rot.valueChanged.connect(lambda v: self._set_pose(tr("undo.rotate", "Tourner"), "rot", rotation=v))
        self.opacity.valueChanged.connect(lambda v: self._set_pose(tr("undo.opacity", "Opacité"), "op", opacity=v / 100))
        self.tint.clicked.connect(self._pick_tint)
        self.light_auto.toggled.connect(self._on_light_auto)
        self.light_btn.clicked.connect(self._pick_light)
        for s in (self.x, self.y, self.sx, self.sy, self.rot, self.opacity):
            s.editingFinished.connect(self._bump)
        doc.changed.connect(self.refresh)
        self.refresh()

    def _bump(self):
        self._serial += 1

    def refresh(self, *_):
        d = self.doc
        lid = d.selected
        layer = d.project.layer(lid) if lid else None
        pl = d.placement(lid) if lid else None
        self.g_layer.setEnabled(layer is not None)
        self.g_pose.setEnabled(pl is not None and layer is not None and not layer.locked)
        blockers = [QSignalBlocker(w) for w in (self.name, self.fit, self.present, self.visible, self.locked,
                                                self.x, self.y, self.sx, self.sy, self.rot, self.opacity,
                                                self.light_auto)]
        if layer is not None:
            if not self.name.hasFocus():
                self.name.setText(layer.widget_name)
            self.fit.setCurrentIndex(max(0, self.fit.findData(layer.fit)))
            self.present.setChecked(pl is not None)
            self.locked.setChecked(layer.locked)
        if pl is not None and layer is not None:
            self.visible.setChecked(pl.visible)
            self.x.setValue(pl.x)
            self.y.setValue(pl.y)
            self.sx.setValue(pl.scale[0] * 100)
            self.sy.setValue(pl.scale[1] * 100)
            self.rot.setValue(pl.rotation)
            self.opacity.setValue(round(pl.opacity * 100))
            r, g, b, _a = pl.tint
            self._color_button(self.tint, QColor.fromRgbF(min(1, r), min(1, g), min(1, b)))
            w, h = d.asset_size(layer.asset)
            dw, dh = w * abs(pl.scale[0]), h * abs(pl.scale[1])
            txt = tr("props.info", "Image {w} × {h} px — affichée {dw:.0f} × {dh:.0f} unités.", w=w, h=h, dw=dw, dh=dh)
            if max(abs(pl.scale[0]), abs(pl.scale[1])) > 1.0001:
                txt += "\n⚠ " + tr("props.blurry", "Agrandie au-delà de 100 % : elle sera floue en jeu. Importer une image plus grande.")
            self.info.setText(txt)
        else:
            self.info.setText(tr("props.none", "Aucun calque sélectionné.") if layer is None
                              else tr("props.absent", "Ce calque n'est pas dans ce format."))
        lc = d.project.formats[d.current].light_color
        self.light_auto.setChecked(lc is None)
        if lc is not None:
            self._color_button(self.light_btn, QColor(*lc[:3]))
        else:
            self._light_timer.start()
        del blockers

    def _update_light_button(self):
        if self.doc.project.formats[self.doc.current].light_color is None:
            c = self._auto_light()
            self._color_button(self.light_btn, QColor(*c[:3]) if c else QColor(255, 255, 255))

    def _auto_light(self):
        try:
            from ..compose import ImageCache, light_color
            if self._cache is None or self._cache.dir != self.doc.dir:
                self._cache = ImageCache(self.doc.dir)
            return light_color(self.doc.project, self._cache, self.doc.current)
        except Exception:
            return None

    @staticmethod
    def _color_button(btn: QPushButton, c: QColor):
        btn.setStyleSheet(f"background-color: {c.name()}; min-width: 48px; min-height: 18px;")

    def _set_pose(self, label: str, field: str = "", **values):
        lid, key = self.doc.selected, self.doc.current
        if not lid or self.doc.placement(lid) is None:
            return

        def fn(p):
            pl = p.formats[key].placements[lid]
            for k, v in values.items():
                setattr(pl, k, v)
        merge = f"prop:{field}:{lid}:{key}:{self._serial}" if field else None
        self.doc.edit(label, fn, merge_key=merge)

    def _on_scale(self, sx, sy):
        pl = self.doc.placement(self.doc.selected) if self.doc.selected else None
        if pl is None:
            return
        osx, osy = pl.scale
        if sx is not None:
            nsx = sx / 100
            nsy = osy * (nsx / osx) if self.ratio.isChecked() and osx else osy
        else:
            nsy = sy / 100
            nsx = osx * (nsy / osy) if self.ratio.isChecked() and osy else osx
        self._set_pose(tr("undo.scale", "Redimensionner"), "scale", scale=(nsx, nsy))

    def _fit_now(self, fit: str):
        lid = self.doc.selected
        if not lid or self.doc.placement(lid) is None:
            return
        w, h = self.doc.asset_size(self.doc.project.layer(lid).asset)
        f = self.doc.fmt
        s = auto_scale(fit, w, h, f.width, f.height)
        self._set_pose(tr(*FIT_LABELS[fit]), scale=(s, s), x=f.width / 2, y=f.height / 2)

    def _center(self):
        f = self.doc.fmt
        self._set_pose(tr("props.center", "Centrer"), x=f.width / 2, y=f.height / 2)

    def _on_name(self):
        lid = self.doc.selected
        name = self.name.text().strip()
        if lid and name:
            self.doc.edit(tr("undo.rename", "Renommer"), lambda p: setattr(p.layer(lid), "name", name))

    def _on_fit(self, _i):
        lid = self.doc.selected
        if lid:
            fit = self.fit.currentData()
            self.doc.edit(tr("undo.fit", "Adaptation"), lambda p: setattr(p.layer(lid), "fit", fit))

    def _on_locked(self, v: bool):
        lid = self.doc.selected
        if lid:
            self.doc.edit(tr("undo.lock", "Verrouillage"), lambda p: setattr(p.layer(lid), "locked", v))

    def _pick_tint(self):
        pl = self.doc.placement(self.doc.selected) if self.doc.selected else None
        if pl is None:
            return
        r, g, b, a = pl.tint
        c = QColorDialog.getColor(QColor.fromRgbF(min(1, r), min(1, g), min(1, b)), self,
                                  tr("props.tint_label", "Teinte"))
        if c.isValid():
            self._set_pose(tr("props.tint_label", "Teinte"), tint=(c.redF(), c.greenF(), c.blueF(), a))

    def _on_light_auto(self, auto: bool):
        key = self.doc.current
        if auto:
            self.doc.edit(tr("undo.light", "Lumière"), lambda p: setattr(p.formats[key], "light_color", None))
        else:
            cur = self._auto_light() or (255, 255, 255, 255)
            self.doc.edit(tr("undo.light", "Lumière"), lambda p: setattr(p.formats[key], "light_color", tuple(cur)))

    def _pick_light(self):
        key = self.doc.current
        lc = self.doc.project.formats[key].light_color or self._auto_light() or (255, 255, 255, 255)
        c = QColorDialog.getColor(QColor(*lc[:3]), self, tr("props.light", "Lumière du panneau (ce format)"))
        if c.isValid():
            col = (c.red(), c.green(), c.blue(), 255)
            self.doc.edit(tr("undo.light", "Lumière"), lambda p: setattr(p.formats[key], "light_color", col))
