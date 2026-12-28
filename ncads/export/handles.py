from __future__ import annotations

import copy
from typing import Any


class H(dict):

    def __init__(self, data: dict):
        super().__init__()
        self["HandleId"] = None
        self["Data"] = data

    @property
    def data(self) -> dict:
        return self["Data"]


class Ref:
    __slots__ = ("target",)

    def __init__(self, target: H):
        if not isinstance(target, H):
            raise TypeError("Ref doit viser un H")
        self.target = target


def _walk_assign(node: Any, ids: dict[int, int], counter: list[int]) -> None:
    if isinstance(node, Ref):
        return
    if isinstance(node, H):
        ids[id(node)] = counter[0]
        counter[0] += 1
        _walk_assign(node["Data"], ids, counter)
        return
    if isinstance(node, dict):
        for v in node.values():
            _walk_assign(v, ids, counter)
    elif isinstance(node, list):
        for v in node:
            _walk_assign(v, ids, counter)


def _emit(node: Any, ids: dict[int, int]) -> Any:
    if isinstance(node, Ref):
        n = ids.get(id(node.target))
        if n is None:
            raise ValueError("reference vers un handle absent du document")
        return {"HandleRefId": str(n)}
    if isinstance(node, H):
        return {"HandleId": str(ids[id(node)]), "Data": _emit(node["Data"], ids)}
    if isinstance(node, dict):
        return {k: _emit(v, ids) for k, v in node.items()}
    if isinstance(node, list):
        return [_emit(v, ids) for v in node]
    if isinstance(node, float) and node.is_integer():
        return int(node)
    return node


def finalize(doc: Any) -> Any:
    ids: dict[int, int] = {}
    _walk_assign(doc, ids, [0])
    return _emit(doc, ids)


def adopt(node: Any) -> Any:
    node = copy.deepcopy(node)
    table: dict[str, H] = {}

    def build(n: Any) -> Any:
        if isinstance(n, dict):
            if "HandleId" in n and "Data" in n:
                h = H({})
                table[str(n["HandleId"])] = h
                h["Data"] = build(n["Data"])
                return h
            if "HandleRefId" in n and len(n) == 1:
                return ("__ref__", str(n["HandleRefId"]))
            return {k: build(v) for k, v in n.items()}
        if isinstance(n, list):
            return [build(v) for v in n]
        return n

    def resolve(n: Any) -> Any:
        if isinstance(n, tuple) and len(n) == 2 and n[0] == "__ref__":
            if n[1] not in table:
                raise ValueError(f"le gabarit reference un handle exterieur ({n[1]})")
            return Ref(table[n[1]])
        if isinstance(n, H):
            n["Data"] = resolve(n["Data"])
            return n
        if isinstance(n, dict):
            for k in list(n):
                n[k] = resolve(n[k])
            return n
        if isinstance(n, list):
            return [resolve(v) for v in n]
        return n

    return resolve(build(node))


def strip(node: Any) -> Any:
    if isinstance(node, dict):
        if "HandleId" in node and "Data" in node:
            return strip(node["Data"])
        return {k: strip(v) for k, v in node.items()}
    if isinstance(node, list):
        return [strip(v) for v in node]
    return copy.deepcopy(node)
