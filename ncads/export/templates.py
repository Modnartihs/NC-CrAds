from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any, Callable, Iterator

from .handles import strip

TEMPLATES_DIR = Path(__file__).with_name("templates")


def _iter_nodes(node: Any, path: str = "") -> Iterator[tuple[str, dict]]:
    if isinstance(node, dict):
        if "$type" in node:
            yield path, node
        for k, v in node.items():
            yield from _iter_nodes(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _iter_nodes(v, f"{path}/{i}")


class Prototypes:
    def __init__(self, directory: Path | str = TEMPLATES_DIR):
        self.directory = Path(directory)
        self.files: list[tuple[str, dict]] = []
        for p in sorted(self.directory.glob("*.json")):
            self.files.append((p.name, json.loads(p.read_text(encoding="utf-8"))))
        if not self.files:
            raise FileNotFoundError(f"aucun gabarit dans {self.directory}")
        self._cache: dict[str, Any] = {}
        self._types: set[str] | None = None

    def first(self, type_name: str, pred: Callable[[str, dict], bool] | None = None,
              kind: str | None = None) -> dict:
        for fname, doc in self.files:
            if kind and f".{kind}." not in fname:
                continue
            for path, node in _iter_nodes(doc):
                if node.get("$type") == type_name and (pred is None or pred(path, node)):
                    return copy.deepcopy(node)
        raise KeyError(f"aucun gabarit ne contient de noeud {type_name}"
                       + (f" ({kind})" if kind else ""))

    def has(self, type_name: str) -> bool:
        if self._types is None:
            self._types = {node["$type"] for _f, doc in self.files for _p, node in _iter_nodes(doc)}
        return type_name in self._types

    def document(self, kind: str) -> dict:
        for fname, doc in self.files:
            if f".{kind}." in fname:
                return copy.deepcopy(doc)
        raise KeyError(f"aucun gabarit .{kind}")

    def header(self, kind: str) -> dict:
        return self.document(kind)["Header"]

    def data_versions(self, kind: str) -> tuple[int, int]:
        d = self.document(kind)["Data"]
        return d["Version"], d["BuildVersion"]

    def library_item_raw(self, name: str | None = None, not_root: bool = False) -> dict:
        def pred(_p: str, n: dict) -> bool:
            nm = (n.get("name") or {}).get("$value")
            if name is not None:
                return nm == name
            return (nm != "Root") if not_root else True
        return self.first("inkWidgetLibraryItem", pred, kind="inkwidget")

    def buffer_types(self, assembly_version: str | None = None) -> tuple[str, str]:
        it = self.library_item_raw(not_root=True)
        t1, t2 = it["package"]["Type"], it["packageData"]["Type"]
        if assembly_version:
            t1 = re.sub(r"Version=[0-9.]+", f"Version={assembly_version}", t1)
            t2 = re.sub(r"Version=[0-9.]+", f"Version={assembly_version}", t2)
        return t1, t2

    def packagedata_meta(self) -> dict:
        it = self.library_item_raw(not_root=True)
        pd = it["packageData"]
        return {"Flags": pd["Flags"], "Version": pd["Data"]["Version"]}

    def proto(self, type_name: str, kind: str | None = None,
              pred: Callable[[str, dict], bool] | None = None, cache_key: str = "") -> dict:
        key = f"{type_name}|{kind}|{cache_key}"
        if pred is not None and not cache_key:
            return strip(self.first(type_name, pred, kind))
        if key not in self._cache:
            self._cache[key] = strip(self.first(type_name, pred, kind))
        return copy.deepcopy(self._cache[key])

    def format_canvas(self) -> dict:
        def pred(path: str, n: dict) -> bool:
            return "/package/" in path and path.endswith("/rootWidget/Data") and bool(n.get("logicController"))
        return self.proto("inkCanvasWidget", "inkwidget", pred, cache_key="format_canvas")

    def image(self) -> dict:
        return self.proto("inkImageWidget", "inkwidget", lambda p, n: "/package/" in p,
                          cache_key="image_package")

    def describe(self) -> str:
        lines = [f"gabarits : {self.directory}"]
        for fname, doc in self.files:
            h = doc.get("Header", {})
            lines.append(f"  {fname} (WolvenKit {h.get('WolvenKitVersion')}, JSON {h.get('WKitJsonVersion')}, "
                         f"jeu {h.get('GameVersion')})")
        return "\n".join(lines)


_DEFAULT: Prototypes | None = None


def default() -> Prototypes:
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = Prototypes()
    return _DEFAULT
