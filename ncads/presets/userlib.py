from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, fields
from pathlib import Path

from ..recipes import Recipe, Step

VERSION = 1
RECENT_MAX = 10
CUSTOM_PREFIX = "perso."
_STEP_FIELDS = {f.name for f in fields(Step)}
_TUPLE_FIELDS = ("color_in", "color_out", "curve_in", "curve_out")


def _step_of(d: dict) -> Step:
    d = {k: v for k, v in d.items() if k in _STEP_FIELDS}
    for k in _TUPLE_FIELDS:
        if isinstance(d.get(k), list):
            d[k] = tuple(d[k])
    return Step(**d)


def _statics_of(raw) -> tuple:
    out = []
    for kind, params in raw:
        out.append((str(kind), tuple((str(n), tuple(v) if isinstance(v, list) else v) for n, v in params)))
    return tuple(out)


class UserLibrary:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self.favorites: list[str] = []
        self.recents: list[str] = []
        self.names: dict[str, str] = {}
        self.custom: list[dict] = []
        self.revision = 0
        self.warning = ""

    @classmethod
    def load(cls, path: str | Path | None) -> "UserLibrary":
        lib = cls(path)
        p = lib.path
        if p is None or not p.exists():
            return lib
        try:
            lib._read(json.loads(p.read_text(encoding="utf-8")))
        except Exception as e:
            bad = p.with_name(p.name + ".abime")
            try:
                os.replace(p, bad)
            except OSError:
                pass
            lib = cls(path)
            lib.warning = f"{type(e).__name__}: {e}"
        return lib

    def _read(self, d) -> None:
        if not isinstance(d, dict):
            raise ValueError("le fichier ne contient pas une bibliotheque")
        self.favorites = [str(x) for x in d.get("favorites", [])]
        self.recents = [str(x) for x in d.get("recents", [])][:RECENT_MAX]
        self.names = {str(k): str(v) for k, v in dict(d.get("names", {})).items()}
        custom = []
        for c in d.get("custom", []):
            if not str(c.get("id", "")).startswith(CUSTOM_PREFIX):
                raise ValueError(f"identifiant perso invalide : {c.get('id')!r}")
            _ = [_step_of(s) for s in c.get("steps", [])]
            _statics_of(c.get("statics", []))
            custom.append({"id": str(c["id"]), "name": str(c.get("name", "")), "tip": str(c.get("tip", "")),
                           "folder": str(c.get("folder", "")), "steps": list(c.get("steps", [])),
                           "statics": list(c.get("statics", []))})
        self.custom = custom

    def to_dict(self) -> dict:
        return {"version": VERSION, "favorites": list(self.favorites), "recents": list(self.recents),
                "names": dict(self.names), "custom": [dict(c) for c in self.custom]}

    def save(self) -> bool:
        self.revision += 1
        if self.path is None:
            return True
        tmp = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(self.to_dict(), ensure_ascii=False, indent=1) + "\n")
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            self.warning = f"{type(e).__name__}: {e}"
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            return False

    def is_favorite(self, pid: str) -> bool:
        return pid in self.favorites

    def set_favorite(self, pid: str, on: bool) -> None:
        if on and pid not in self.favorites:
            self.favorites.append(pid)
        elif not on and pid in self.favorites:
            self.favorites.remove(pid)
        else:
            return
        self.save()

    def touch_recent(self, pid: str) -> None:
        self.recents = [pid] + [x for x in self.recents if x != pid][:RECENT_MAX - 1]
        self.save()

    def rename(self, pid: str, name: str) -> bool:
        name = (name or "").strip()
        if is_custom(pid):
            c = self.custom_entry(pid)
            if c is None or not name:
                return False
            c["name"] = name
        elif name:
            self.names[pid] = name
        else:
            self.names.pop(pid, None)
        self.save()
        return True

    def restore_names(self) -> None:
        self.names.clear()
        self.save()

    def custom_entry(self, pid: str) -> dict | None:
        return next((c for c in self.custom if c["id"] == pid), None)

    def add_custom(self, name: str, steps, statics=(), tip: str = "", folder: str = "") -> str:
        name = (name or "").strip() or "?"
        base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "preset"
        taken = {c["id"] for c in self.custom}
        pid, n = CUSTOM_PREFIX + base, 2
        while pid in taken:
            pid, n = f"{CUSTOM_PREFIX}{base}_{n}", n + 1
        entry = {"id": pid, "name": name, "tip": (tip or "").strip(), "folder": (folder or "").strip(),
                 "steps": [asdict(s) for s in steps],
                 "statics": [[k, [[n_, v] for n_, v in p]] for k, p in statics]}
        self.custom.append(json.loads(json.dumps(entry, ensure_ascii=False)))
        self.save()
        return pid

    def delete(self, pid: str) -> bool:
        c = self.custom_entry(pid)
        if c is None:
            return False
        self.custom.remove(c)
        self.favorites = [x for x in self.favorites if x != pid]
        self.recents = [x for x in self.recents if x != pid]
        self.save()
        return True

    def recipe(self, pid: str) -> Recipe | None:
        c = self.custom_entry(pid)
        if c is None:
            return None
        return Recipe(pid, ("", c["name"]), ("", c["tip"]), tuple(_step_of(s) for s in c["steps"]),
                      _statics_of(c["statics"]), "custom", c["folder"])


def is_custom(pid: str) -> bool:
    return pid.startswith(CUSTOM_PREFIX)
