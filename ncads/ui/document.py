from __future__ import annotations

import copy
import json
import shutil
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage, QUndoCommand, QUndoStack

from .. import formats as F
from ..i18n import tr
from ..model import (AdProject, Animation, Asset, Layer, PresetGroup, auto_placement, auto_scale, is_valid_id,
                     make_id, transfer_placement)

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tga", ".tif", ".tiff")
FX_SEL = "fx:"
GRP_SEL = "grp:"
MERGE_ID = 7071
BACKUP_DIR = "sauvegardes"
BACKUP_KEEP = 20


class _Snapshot(QUndoCommand):
    def __init__(self, doc: "Document", label: str, before: str, after: str, merge_key: str | None):
        super().__init__(label)
        self.doc, self.before, self.after, self.merge_key = doc, before, after, merge_key
        self._first = True

    def id(self) -> int:
        return MERGE_ID if self.merge_key else -1

    def mergeWith(self, other) -> bool:
        if isinstance(other, _Snapshot) and other.merge_key and other.merge_key == self.merge_key:
            self.after = other.after
            return True
        return False

    def redo(self) -> None:
        if self._first:
            self._first = False
            return
        self.doc._restore(self.after)

    def undo(self) -> None:
        self.doc._restore(self.before)


class Document(QObject):
    changed = Signal(str)

    def __init__(self, project: AdProject, path: Path | None = None):
        super().__init__()
        self.project = project
        self.path = Path(path) if path else None
        self.undo = QUndoStack(self)
        enabled = project.enabled_formats()
        self.current = enabled[0][0].key if enabled else F.FORMATS[0].key
        self.selected: str | None = None
        self.selected_anim: str | None = None
        self.preview_time: float | None = None
        self.view: AdProject | None = None
        self.view_kind: str | None = None
        self._images: dict[str, QImage | None] = {}

    @property
    def shown(self) -> AdProject:
        return self.view if self.view is not None else self.project

    @property
    def dir(self) -> Path:
        return self.path.parent if self.path else Path.cwd()

    @property
    def dirty(self) -> bool:
        return not self.undo.isClean()

    @classmethod
    def create(cls, parent_folder: str | Path, ad_id: str, author: str = "") -> "Document":
        if not is_valid_id(ad_id):
            raise ValueError(tr("err.ad_id", "Identifiant invalide : lettres minuscules, chiffres et _ "
                                              "(commence par une lettre)."))
        folder = Path(parent_folder) / ad_id
        if (folder / f"{ad_id}.ncads").exists():
            raise FileExistsError(tr("err.exists", "Un projet existe déjà ici : {p}", p=folder))
        (folder / "assets").mkdir(parents=True, exist_ok=True)
        proj = AdProject(ad_id=ad_id, author=author)
        proj.formats[F.FORMATS[0].key].enabled = True
        doc = cls(proj, folder / f"{ad_id}.ncads")
        doc.save()
        return doc

    @classmethod
    def open(cls, path: str | Path) -> "Document":
        return cls(AdProject.load(path), Path(path))

    def save(self, path: str | Path | None = None) -> None:
        if path:
            self.path = Path(path)
        if not self.path:
            raise ValueError("pas de chemin de projet")
        self._keep_previous()
        self.project.save(self.path)
        self.undo.setClean()
        self.autosave_path().unlink(missing_ok=True)

    def save_as(self, path: str | Path):
        from .. import copie_projet as CP
        path = Path(path)
        if self.path is None:
            self.save(path)
            return None
        if path == self.path or (path.exists() and path.resolve() == self.path.resolve()):
            self.save()
            return None
        if not path.parent.is_dir():
            raise FileNotFoundError(tr("err.no_folder", "Dossier introuvable : {p}", p=path.parent))
        self.end_preview()
        ad_id, converted = CP.id_from_name(path.stem)
        plan = CP.plan(self.project, self.dir, path.parent)
        copy_ = AdProject.from_dict(json.loads(self._snapshot()))
        old_id, copy_.ad_id = copy_.ad_id, ad_id
        CP.apply_to(copy_, plan)
        created = CP.execute(plan)
        old_path = self.path
        self.path = path
        try:
            self._keep_previous()
            copy_.save(path)
        except BaseException:
            self.path = old_path
            CP.remove(created)
            raise
        self.path = old_path
        self.keep_recovery()
        self.path = path
        self.keep_recovery()
        self.project = copy_
        self.undo.clear()
        self.undo.setClean()
        self._images.clear()
        self._fix_selection()
        self.changed.emit("project")
        return CP.Report(path=path, ad_id=ad_id, old_id=old_id, converted=converted, plan=plan,
                         depot_root=copy_.depot_root)

    def autosave_path(self) -> Path:
        return self.path.with_name(self.path.name + "~") if self.path else Path("sans_titre.ncads~")

    def backups_dir(self) -> Path:
        return self.dir / BACKUP_DIR

    def backups(self) -> list[Path]:
        d = self.backups_dir()
        if not self.path or not d.is_dir():
            return []
        return sorted(d.glob(f"{self.path.stem}_????-??-??_??-??-??*.ncads"), key=lambda p: p.name[len(self.path.stem):],
                      reverse=True)

    def _backup_name(self, src: Path, suffix: str = "") -> Path:
        ts = datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d_%H-%M-%S")
        return self.backups_dir() / f"{self.path.stem}_{ts}{suffix}.ncads"

    def _keep_previous(self) -> None:
        if not (self.path and self.path.exists()):
            return
        self.backups_dir().mkdir(exist_ok=True)
        dest = self._backup_name(self.path)
        if not dest.exists():
            shutil.copy2(self.path, dest)
        for old in self.backups()[BACKUP_KEEP:]:
            old.unlink(missing_ok=True)

    def keep_recovery(self) -> Path | None:
        auto = self.autosave_path()
        if not auto.exists():
            return None
        self.backups_dir().mkdir(exist_ok=True)
        dest = self._backup_name(auto, "_secours")
        auto.replace(dest)
        return dest

    def autosave(self) -> bool:
        if not self.path or not self.dirty:
            return False
        self.autosave_path().write_text(self.project.to_json(), encoding="utf-8")
        return True

    def _snapshot(self) -> str:
        return json.dumps(asdict(self.project), ensure_ascii=False)

    def _fix_selection(self) -> None:
        if self.selected and not any(l.id == self.selected for l in self.project.layers):
            self.selected = None
        if self.selected_anim and self.selected_anim.startswith(FX_SEL):
            if not (self.selected and any(FX_SEL + e.id == self.selected_anim
                                          for e in self.project.layer(self.selected).effects)):
                self.selected_anim = None
        elif self.selected_anim and self.selected_anim.startswith(GRP_SEL):
            if not (self.selected and any(GRP_SEL + g.id == self.selected_anim
                                          for g in self.project.layer(self.selected).groups)):
                self.selected_anim = None
        elif self.selected_anim and not (self.selected and any(
                a.id == self.selected_anim for a in self.project.layer(self.selected).animations)):
            self.selected_anim = None

    def _restore(self, snap: str) -> None:
        self.end_preview()
        self.project = AdProject.from_dict(json.loads(snap))
        self._fix_selection()
        self.changed.emit("project")

    def edit(self, label: str, fn, merge_key: str | None = None) -> bool:
        self.end_preview()
        before = self._snapshot()
        fn(self.project)
        for layer in self.project.layers:
            layer.prune_groups()
        after = self._snapshot()
        if before == after:
            return False
        self._fix_selection()
        self.undo.push(_Snapshot(self, label, before, after, merge_key))
        self.changed.emit("project")
        return True

    def set_current(self, key: str) -> None:
        if key != self.current:
            self.current = key
            self.changed.emit("view")

    def select(self, layer_id: str | None, anim_id: str | None = None) -> None:
        if layer_id is None:
            anim_id = None
        if (layer_id, anim_id) != (self.selected, self.selected_anim):
            self.selected, self.selected_anim = layer_id, anim_id
            self._fix_selection()
            self.changed.emit("view")

    def set_time(self, t: float | None) -> None:
        if t != self.preview_time:
            self.preview_time = t
            self.changed.emit("time")

    def pose(self, layer_id: str, key: str | None = None):
        if self.preview_time is None:
            return None
        from ..anim import poses_for_format
        return poses_for_format(self.shown, key or self.current, self.preview_time).get(layer_id)

    def preview_preset(self, layer_id: str, recipe_id: str, stay: bool = False) -> bool:
        from .. import presets as PR
        from .. import recipes as R
        recipe = PR.get(recipe_id)
        if recipe is None or layer_id is None or not any(l.id == layer_id for l in self.project.layers):
            return False
        view = AdProject.from_dict(json.loads(self._snapshot()))
        for l in view.layers:
            l.animations, l.groups = [], []
        for d in view.formats.values():
            for pl in d.placements.values():
                pl.animation = None
        cycle = None
        if recipe.make is not None:
            cycle = self.project.fixed_cycle(self.current)
        else:
            view.cycle = None
            for d in view.formats.values():
                d.cycle = None
        layer = view.layer(layer_id)
        anims = R.build(recipe, set(), cycle, stay=stay)
        fx = R.statics(recipe, {e.id for e in layer.effects})
        if not anims and not fx:
            return False
        for m in [*anims, *fx]:
            m.group = "apercu"
        layer.animations, layer.effects = anims, layer.effects + fx
        layer.groups = [PresetGroup("apercu", recipe_id)]
        self.view, self.view_kind = view, "preset"
        self.changed.emit("preview")
        return True

    def show_drag(self, view: AdProject) -> None:
        first = self.view is not view
        self.view, self.view_kind = view, "drag"
        self.changed.emit("preview" if first else "time")

    def end_preview(self) -> None:
        if self.view is not None:
            self.view, self.view_kind = None, None
            self.changed.emit("preview")

    def _preset_parts(self, project: AdProject, layer_id: str, recipe_id: str, stay: bool):
        from .. import presets as PR
        from .. import recipes as R
        recipe = PR.get(recipe_id)
        if recipe is None:
            return None
        layer = project.layer(layer_id)
        cycle = project.fixed_cycle(self.current)
        anims = R.build(recipe, {a.id for a in layer.animations}, cycle, stay=stay, existing=layer.animations)
        fx = R.statics(recipe, {e.id for e in layer.effects})
        return (anims, fx) if anims or fx else None

    @property
    def fmt(self) -> F.AdFormat:
        return F.get(self.current)

    def placement(self, layer_id: str, key: str | None = None):
        return self.project.formats[key or self.current].placements.get(layer_id)

    def qimage(self, asset_id: str) -> QImage | None:
        try:
            a = self.project.asset(asset_id)
        except KeyError:
            return None
        key = f"{asset_id}|{a.file}"
        if key not in self._images:
            img = None
            if a.file:
                q = QImage(str(self.dir / a.file))
                img = None if q.isNull() else q.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            self._images[key] = img
        return self._images[key]

    def asset_size(self, asset_id: str) -> tuple[int, int]:
        a = self.project.asset(asset_id)
        if a.width and a.height:
            return a.width, a.height
        q = self.qimage(asset_id)
        return (q.width(), q.height()) if q else (256, 256)

    def import_images(self, files, at: tuple[float, float] | None = None) -> list[str]:
        from PIL import Image

        assets_dir = self.dir / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        new_assets: list[Asset] = []
        for f in files:
            f = Path(f)
            if f.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            with Image.open(f) as im:
                w, h = im.size
            taken = {a.id for a in self.project.assets} | {a.id for a in new_assets}
            aid = make_id(f.stem, taken)
            dest = assets_dir / f"{aid}{f.suffix.lower()}"
            if f.resolve() != dest.resolve():
                shutil.copy2(f, dest)
            new_assets.append(Asset(id=aid, file=f"assets/{dest.name}", width=w, height=h))
        if not new_assets:
            return []
        return self._add_assets(new_assets, at, tr("undo.import", "Importer des images"))

    def _add_assets(self, new_assets: list[Asset], at: tuple[float, float] | None, label: str) -> list[str]:
        created: list[str] = []

        def apply(p: AdProject) -> None:
            for a in new_assets:
                p.assets.append(a)
                fit = "cover" if not p.layers else "contain"
                lid = make_id(a.id, {l.id for l in p.layers})
                p.layers.insert(0, Layer(id=lid, asset=a.id, name=a.id, fit=fit))
                for f in F.FORMATS:
                    pl = auto_placement(fit, a.width, a.height, f)
                    if fit == "contain":
                        pl.scale = (pl.scale[0] * 0.5, pl.scale[1] * 0.5)
                    pl.visible = f.key == self.current
                    p.formats[f.key].placements[lid] = pl
                created.append(lid)
            if at is not None and created:
                pl = p.formats[self.current].placements[created[0]]
                pl.x, pl.y = at
            if not p.enabled_formats():
                p.formats[self.current].enabled = True

        self.edit(label, apply)
        if created:
            self.select(created[0])
        return created

    def add_layer_from_asset(self, asset_id: str, at: tuple[float, float] | None = None) -> str:
        a = self.project.asset(asset_id)
        lid = make_id(a.id, {l.id for l in self.project.layers})

        def apply(p: AdProject) -> None:
            p.layers.insert(0, Layer(id=lid, asset=a.id, name=lid, fit="contain"))
            for f in F.FORMATS:
                pl = auto_placement("contain", a.width, a.height, f)
                pl.scale = (pl.scale[0] * 0.5, pl.scale[1] * 0.5)
                pl.visible = f.key == self.current
                p.formats[f.key].placements[lid] = pl
            if at is not None:
                pl = p.formats[self.current].placements[lid]
                pl.x, pl.y = at

        self.edit(tr("undo.add_layer", "Ajouter un calque"), apply)
        self.select(lid)
        return lid

    def add_animation(self, layer_id: str, effect: str, direction: str = "left") -> str:
        from ..anim import default_phases
        layer = self.project.layer(layer_id)
        aid = make_id(effect, {a.id for a in layer.animations})
        like = layer.animations[0] if layer.animations else None
        same = [a for a in layer.animations if a.effect == effect]
        after = max(same, key=lambda a: a.appear.end + 1.0 if a.disappear.never else a.disappear.end) if same else None
        appear, disappear = default_phases(effect, direction, like=like, cycle=self.project.fixed_cycle(self.current), after=after)

        def apply(p: AdProject) -> None:
            a = Animation(aid, effect, appear, disappear)
            a.set_only_here(self.current)
            p.layer(layer_id).animations.append(a)
        if not self.edit(tr("undo.add_anim", "Ajouter une animation"), apply):
            return ""
        self.select(layer_id, aid)
        return aid

    def remove_animation(self, layer_id: str, anim_id: str) -> None:
        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            l.animations = [a for a in l.animations if a.id != anim_id]
        self.edit(tr("undo.del_anim", "Supprimer une animation"), apply)

    def edit_animation(self, layer_id: str, anim_id: str, label: str, fn, merge_key: str | None = None) -> bool:
        return self.edit(label, lambda p: fn(p.layer(layer_id).animation(anim_id)), merge_key=merge_key)

    def add_effect(self, layer_id: str, kind: str) -> str:
        from ..model import STATIC_DEFAULTS, LayerEffect

        def add(p: AdProject) -> None:
            e = LayerEffect(kind, kind, dict(STATIC_DEFAULTS[kind]))
            e.set_only_here(self.current)
            p.layer(layer_id).effects.append(e)
        layer = self.project.layer(layer_id)
        if not any(e.id == kind for e in layer.effects):
            self.edit(tr("undo.add_effect", "Ajouter un effet"), add)
        self.select(layer_id, FX_SEL + kind)
        return kind

    def remove_effect(self, layer_id: str, effect_id: str) -> None:
        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            l.effects = [e for e in l.effects if e.id != effect_id]
        self.edit(tr("undo.del_effect", "Retirer un effet"), apply)

    def edit_effect(self, layer_id: str, effect_id: str, label: str, fn, merge_key: str | None = None) -> bool:
        return self.edit(label, lambda p: fn(p.layer(layer_id).effect(effect_id)), merge_key=merge_key)

    def apply_recipe(self, layer_id: str, recipe_id: str, stay: bool = False) -> str:
        from .. import presets as PR
        from ..model import PresetGroup
        self.end_preview()
        parts = self._preset_parts(self.project, layer_id, recipe_id, stay)
        if parts is None:
            return ""
        anims, fx = parts
        layer = self.project.layer(layer_id)
        gid = make_id(recipe_id, {g.id for g in layer.groups})
        name = PR.display_name(recipe_id) if PR.is_custom(recipe_id) else ""
        for m in [*anims, *fx]:
            m.group = gid
            m.set_only_here(self.current)

        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            l.animations.extend(anims)
            l.effects.extend(fx)
            l.groups.append(PresetGroup(gid, recipe_id, name))
        PR.note_used(recipe_id)
        if not self.edit(tr("undo.recipe2", "Préréglage : {n}", n=PR.display_name(recipe_id)), apply):
            return ""
        self.select(layer_id, anims[0].id if anims else GRP_SEL + gid)
        return gid

    def remove_group(self, layer_id: str, group_id: str) -> None:
        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            l.animations = [a for a in l.animations if a.group != group_id]
            l.effects = [e for e in l.effects if e.group != group_id]
        self.edit(tr("undo.group_remove", "Supprimer un préréglage"), apply)

    def dissolve_group(self, layer_id: str, group_id: str) -> None:
        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            for m in [*l.animations, *l.effects]:
                if m.group == group_id:
                    m.group = ""
        self.edit(tr("undo.group_dissolve", "Dissocier un préréglage"), apply)

    def rename_group(self, layer_id: str, group_id: str, name: str) -> None:
        self.edit(tr("undo.group_rename", "Renommer un préréglage"),
                  lambda p: setattr(p.layer(layer_id).group(group_id), "name", name.strip()))

    def set_group_active(self, layer_id: str, group_id: str, key: str | None, on: bool) -> None:
        def apply(p: AdProject) -> None:
            anims, fx = p.layer(layer_id).members(group_id)
            for m in [*anims, *fx]:
                if key is None:
                    m.set_active_everywhere(on, like=self.current)
                else:
                    m.set_active(key, on)
        self.edit(tr("undo.group_active", "Activer / désactiver un préréglage"), apply)

    def leave_group(self, layer_id: str, member: str) -> None:
        def apply(p: AdProject) -> None:
            l = p.layer(layer_id)
            m = l.effect(member[len(FX_SEL):]) if member.startswith(FX_SEL) else l.animation(member)
            m.group = ""
        self.edit(tr("undo.group_leave", "Sortir du préréglage"), apply)

    def fit_pose(self, layer_id: str, how: str) -> None:
        key, f = self.current, self.fmt
        labels = {"cover": tr("fit.cover", "Couvrir"), "contain": tr("fit.contain", "Contenir"),
                  "real": tr("props.real", "100 %"), "center": tr("props.center", "Centrer")}

        def apply(p: AdProject) -> None:
            pl = p.formats[key].placements.get(layer_id)
            if pl is None:
                return
            if how == "real":
                pl.scale = (1.0, 1.0)
                return
            if how in ("cover", "contain"):
                w, h = self.asset_size(p.layer(layer_id).asset)
                s = auto_scale(how, w, h, f.width, f.height)
                pl.scale = (s, s)
            pl.x, pl.y = f.width / 2, f.height / 2
        self.edit(labels.get(how, how), apply)

    def move_layer(self, layer_id: str, delta: int) -> None:
        ids = [l.id for l in self.project.layers]
        if layer_id not in ids:
            return
        i = ids.index(layer_id)
        j = max(0, min(len(ids) - 1, i + delta))
        if i == j:
            return

        def apply(p: AdProject) -> None:
            p.layers.insert(j, p.layers.pop(i))
        self.edit(tr("undo.reorder", "Réordonner les calques"), apply)

    def set_layer_field(self, layer_id: str, field: str, value, label: str) -> None:
        self.edit(label, lambda p: setattr(p.layer(layer_id), field, value))

    def set_visible_here(self, layer_id: str, on: bool) -> None:
        key = self.current

        def apply(p: AdProject) -> None:
            pl = p.formats[key].placements.get(layer_id)
            if pl is not None:
                pl.visible = on
        self.edit(tr("undo.visible", "Visibilité"), apply)

    def duplicate_layer(self, layer_id: str) -> str:
        src = self.project.layer(layer_id)
        ids = {l.id for l in self.project.layers}
        new_id = make_id(src.id, ids)
        widget_names = {l.widget_name for l in self.project.layers}
        new_name = ""
        if src.name or new_id in widget_names:
            n = 2
            new_name = f"{src.widget_name}_{n}"
            while new_name in widget_names or new_name in ids:
                n += 1
                new_name = f"{src.widget_name}_{n}"

        def apply(p: AdProject) -> None:
            s = p.layer(layer_id)
            copy_ = copy.deepcopy(s)
            copy_.id, copy_.name, copy_.locked = new_id, new_name, False
            p.layers.insert(p.layers.index(s), copy_)
            for key, d in p.formats.items():
                if layer_id in d.placements:
                    d.placements[new_id] = copy.deepcopy(d.placements[layer_id])
                    d.placements[new_id].visible = key == self.current
        self.edit(tr("undo.duplicate", "Dupliquer le calque"), apply)
        self.select(new_id)
        return new_id

    def remove_layer(self, layer_id: str) -> None:
        def apply(p: AdProject) -> None:
            p.layers = [l for l in p.layers if l.id != layer_id]
            for d in p.formats.values():
                d.placements.pop(layer_id, None)
        self.edit(tr("undo.remove_layer", "Supprimer le calque"), apply)

    def copy_layout(self, src_key: str, dst_key: str) -> None:
        src, dst = F.get(src_key), F.get(dst_key)

        def apply(p: AdProject) -> None:
            for layer, pl in p.children(src_key):
                w, h = self.asset_size(layer.asset)
                p.formats[dst_key].placements[layer.id] = transfer_placement(pl, layer.fit, w, h, src, dst)
        self.edit(tr("undo.copy_layout", "Copier la mise en page de {src} vers {dst}", src=src.display,
                     dst=dst.display), apply)

    def copy_pose_to_all(self, layer_id: str) -> None:
        src = self.fmt
        layer = self.project.layer(layer_id)
        w, h = self.asset_size(layer.asset)

        def apply(p: AdProject) -> None:
            pl = p.formats[src.key].placements.get(layer_id)
            if pl is None:
                return
            for f in F.FORMATS:
                if f.key != src.key:
                    p.formats[f.key].placements[layer_id] = transfer_placement(pl, layer.fit, w, h, src, f)
        self.edit(tr("undo.pose_all", "Reporter la pose sur tous les formats"), apply)

    def set_presence(self, layer_id: str, present: bool) -> None:
        key = self.current
        layer = self.project.layer(layer_id)
        w, h = self.asset_size(layer.asset)

        def apply(p: AdProject) -> None:
            pls = p.formats[key].placements
            if not present:
                pls.pop(layer_id, None)
                return
            if layer_id in pls:
                return
            for f in F.FORMATS:
                other = p.formats[f.key].placements.get(layer_id)
                if other is not None:
                    pls[layer_id] = transfer_placement(other, layer.fit, w, h, f, F.get(key))
                    return
            pls[layer_id] = auto_placement(layer.fit, w, h, F.get(key))
        self.edit(tr("undo.presence", "Présence du calque dans {f}", f=key), apply)
