from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from ..i18n import language, tr_in
from ..recipes import Recipe, text
from . import userlib as U
from .combos import COMBOS, FAMILIES as COMBO_FAMILIES
from .families import Family, generate
from .retired import RETIRED
from .scenes import FAMILIES as SCENE_FAMILIES, SCENES
from .specials import FAMILIES as SPECIAL_FAMILIES, SPECIALS

CATEGORIES = (("entries", ("preset.cat_entries", "Entrées")),
              ("exits", ("preset.cat_exits", "Sorties")),
              ("loops", ("preset.cat_loops", "Boucles")),
              ("lights", ("preset.cat_lights", "Néons et lumières")),
              ("cyber", ("preset.cat_cyber", "Glitch et cyber")),
              ("reveals", ("preset.cat_reveals", "Révélations")),
              ("colors", ("preset.cat_colors", "Couleur et ambiance")),
              ("styles", ("preset.cat_styles", "Styles fixes")),
              ("signatures", ("preset.cat_specials", "Spéciaux")),
              ("scenes", ("preset.cat_scenes", "Scènes")))
CATEGORY_LABEL = dict(CATEGORIES)
CUSTOM_LABEL = ("preset.mine", "Mes préréglages")
RETIRED_LABEL = ("preset.retired", "{name} (retiré)")
BLUR_NOTE = ("preset.blur_unusable", "⚠ Inutilisable en jeu : le flou efface l'image et la strie dès que l'opacité "
                                     "change - et elle change au moins au fondu entre deux pubs (mesuré le "
                                     "1er novembre). Aucun préréglage n'en porte.")
_lib = U.UserLibrary()


def configure(path) -> U.UserLibrary:
    global _lib
    _lib = U.UserLibrary.load(path)
    return _lib


def use(lib: U.UserLibrary) -> None:
    global _lib
    _lib = lib


def library() -> U.UserLibrary:
    return _lib


def note_used(pid: str) -> None:
    _lib.touch_recent(pid)


@lru_cache(maxsize=1)
def _builtin() -> tuple[tuple[Family, ...], tuple[Recipe, ...], dict[str, Recipe]]:
    fams, recs = generate()
    fams = [*fams, *COMBO_FAMILIES, *SPECIAL_FAMILIES, *SCENE_FAMILIES]
    recs = [*recs, *COMBOS, *SPECIALS, *SCENES]
    return tuple(fams), tuple(recs), {r.id: r for r in recs}


def builtin() -> tuple[Recipe, ...]:
    return _builtin()[1]


def all_families() -> tuple[Family, ...]:
    return _builtin()[0]


def is_builtin(pid: str) -> bool:
    return pid in _builtin()[2]


def is_custom(pid: str) -> bool:
    return U.is_custom(pid)


def get(pid: str) -> Recipe | None:
    r = _builtin()[2].get(pid)
    return r if r is not None else _lib.recipe(pid)


def custom_presets() -> list[Recipe]:
    return [r for r in (_lib.recipe(c["id"]) for c in _lib.custom) if r is not None]


def categories() -> list[tuple[str, str]]:
    return [(cid, text(label)) for cid, label in CATEGORIES]


def families_of(category: str) -> list[Family]:
    return [f for f in all_families() if f.category == category]


def family(fid: str) -> Family | None:
    return next((f for f in all_families() if f.id == fid), None)


def family_label(f: Family, lang: str | None = None) -> str:
    return text(f.label, f.label_kw, lang)


def presets_in(fid: str) -> list[Recipe]:
    return [r for r in builtin() if r.family == fid]


def original_name(r: Recipe, lang: str | None = None) -> str:
    return text(r.label, r.label_kw, lang)


def display_name(pid: str) -> str:
    if pid in _lib.names and is_builtin(pid):
        return _lib.names[pid]
    r = get(pid)
    if r is not None:
        return original_name(r)
    old = RETIRED.get(pid)
    if old is not None:
        lang = language()
        return tr_in(lang, *RETIRED_LABEL, name=old[0] if lang == "fr" else old[1])
    return pid


def tip_text(pid: str) -> str:
    r = get(pid)
    if r is None:
        return ""
    return text(r.tip, r.tip_kw)


def text_keys(r: Recipe) -> list[tuple[str, str]]:
    out = []

    def walk(t, kw=()):
        if not isinstance(t, str):
            out.append((t[0], t[1]))
        for _n, v in kw:
            walk(v)
    walk(r.label, r.label_kw)
    walk(r.tip, r.tip_kw)
    f = family(r.family)
    if f is not None:
        walk(f.label, f.label_kw)
    walk(CATEGORY_LABEL[r.category])
    return out


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


@lru_cache(maxsize=1)
def _index() -> tuple[tuple[Recipe, str], ...]:
    out = []
    for r in builtin():
        f = family(r.family)
        parts = [original_name(r, lang) for lang in ("fr", "en")]
        if f is not None:
            parts += [family_label(f, lang) for lang in ("fr", "en")]
        parts += [text(CATEGORY_LABEL[r.category], (), lang) for lang in ("fr", "en")]
        parts += list(r.keywords)
        out.append((r, " " + normalize(" ".join(parts)) + " "))
    return tuple(out)


def search(query: str) -> list[Recipe]:
    words = normalize(query).split()
    if not words:
        return []
    hits = []
    for r, hay in _index():
        renamed = _lib.names.get(r.id)
        h = hay + normalize(renamed) + " " if renamed else hay
        if all(w in h for w in words):
            hits.append(r)
    for r in custom_presets():
        c = _lib.custom_entry(r.id) or {}
        h = " " + normalize(" ".join([c.get("name", ""), c.get("tip", ""), c.get("folder", "")])) + " "
        if all(w in h for w in words):
            hits.append(r)
    return hits
