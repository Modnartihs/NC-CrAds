from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

VALID_FORMAT_ENUMS = frozenset({
    "Format_0_7x1", "Format_16x9", "Format_1_5x1", "Format_1x0_7", "Format_1x1", "Format_1x1_5",
    "Format_1x2", "Format_1x3_3", "Format_21x9", "Format_2x1", "Format_3_3x1", "Format_3x4",
    "Format_4x3", "Format_9x16", "Format_9x21"})

ERR, WARN = "ERREUR", "AVERT"

@dataclass
class Bundle:
    inkwidget: dict
    inkwidget_path: str
    records_yaml: str
    districts_yaml: str
    inkanim: dict | None = None
    inkanim_path: str | None = None
    atlases: dict[str, dict] = field(default_factory=dict)
    textures: dict[str, tuple[int, int]] = field(default_factory=dict)
    part_sizes: dict[tuple[str, str], tuple[int, int]] = field(default_factory=dict)
    reference: list[dict] = field(default_factory=list)


def _v(x: Any) -> Any:
    return x.get("$value") if isinstance(x, dict) and "$value" in x else x


def _kind(v: Any) -> str:
    if v is None:
        return "null"
    if isinstance(v, (bool, int, float)):
        return "nombre"
    if isinstance(v, str):
        return "chaine"
    return "objet" if isinstance(v, dict) else "liste"


def _walk_kinds(node: Any, under: str, path: str, visit) -> None:
    if isinstance(node, dict):
        t = node.get("$type")
        ctx = t if isinstance(t, str) else under
        for k, v in node.items():
            visit(ctx, k, _kind(v), f"{path}/{k}")
            _walk_kinds(v, k, f"{path}/{k}", visit)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_kinds(v, under, f"{path}/{i}", visit)


def reference_kinds(docs: list[dict]) -> dict[tuple[str, str], set[str]]:
    ref: dict[tuple[str, str], set[str]] = {}
    for d in docs:
        extracted = isinstance(d.get("Data"), dict) and "Nodes" in d["Data"]

        def add(c, k, kd, _p, extracted=extracted):
            if not (extracted and kd == "null"):
                ref.setdefault((c, k), set()).add(kd)
        _walk_kinds(d, "", "", add)
    return ref


def check_kinds(doc: dict, ref: dict, label: str, out: list, limit: int = 8) -> None:
    bad: dict[tuple, str] = {}

    def visit(c: str, k: str, kd: str, p: str) -> None:
        exp = ref.get((c, k))
        if exp is not None and kd not in exp:
            bad.setdefault((c, k, kd, tuple(sorted(exp))), p)
    _walk_kinds(doc, "", label, visit)
    for (c, k, kd, exp), p in list(bad.items())[:limit]:
        out.append((ERR, f"{label} : {c}.{k} ecrit en {kd}, WolvenKit l'ecrit en {' ou '.join(exp)} ({p})"))


def check_handles(doc: dict, label: str, out: list) -> None:
    ids: list[int] = []
    refs: list[int] = []

    def walk(n: Any) -> None:
        if isinstance(n, dict):
            if "HandleId" in n:
                ids.append(int(n["HandleId"]))
            if "HandleRefId" in n:
                refs.append(int(n["HandleRefId"]))
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)
    walk(doc)
    if ids != list(range(len(ids))):
        out.append((ERR, f"{label} : HandleId pas numerotes 0..N dans l'ordre du document"))
    dangling = sorted(set(refs) - set(ids))
    if dangling:
        out.append((ERR, f"{label} : {len(dangling)} HandleRefId pendant(s) : {dangling[:5]}"))


def _tree_diff(a: Any, b: Any, path: str, diffs: list) -> None:
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            diffs.append(f"{path} : cles differentes {sorted(set(a) ^ set(b))}")
            return
        for k in a:
            if k in ("HandleId", "HandleRefId"):
                continue
            if k == "backendData":
                if a[k] is not None:
                    diffs.append(f"{path}/backendData doit etre null dans package")
                if not (isinstance(b[k], dict) and _v((b[k].get("Data") or {}).get("$type")) == "inkWidgetBackendData"):
                    diffs.append(f"{path}/backendData doit etre un inkWidgetBackendData dans packageData")
                continue
            if k == "textureAtlas":
                if a[k].get("Flags") != "Soft" or b[k].get("Flags") != "Default":
                    diffs.append(f"{path}/{k} : drapeaux attendus Soft / Default")
                if a[k].get("DepotPath") != b[k].get("DepotPath"):
                    diffs.append(f"{path}/{k} : chemins differents entre les deux copies")
                continue
            _tree_diff(a[k], b[k], f"{path}/{k}", diffs)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append(f"{path} : {len(a)} contre {len(b)} elements")
            return
        for i, (x, y) in enumerate(zip(a, b)):
            _tree_diff(x, y, f"{path}/{i}", diffs)
    elif a != b:
        diffs.append(f"{path} : {str(a)[:40]} contre {str(b)[:40]}")


def _widgets(node: Any):
    if isinstance(node, dict):
        t = node.get("$type", "")
        if isinstance(t, str) and t.startswith("ink") and t.endswith("Widget"):
            yield node
        for v in node.values():
            yield from _widgets(v)
    elif isinstance(node, list):
        for v in node:
            yield from _widgets(v)


def _children(widget: dict) -> list[dict]:
    ch = widget.get("children")
    if not isinstance(ch, dict):
        return []
    return [c.get("Data") for c in (ch.get("Data") or {}).get("children", []) if isinstance(c, dict)]


def parse_records(text: str) -> dict[str, dict]:
    recs: dict[str, dict] = {}
    cur: dict | None = None
    cur_list: str | None = None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            key = line.rstrip(":")
            cur = recs.setdefault(key, {"_fields": {}, "_lists": {}})
            cur_list = None
            continue
        s = line.strip()
        if cur is None:
            continue
        if s.startswith("- "):
            if cur_list is None:
                continue
            cur["_lists"].setdefault(cur_list, []).append(s[2:].strip())
        elif s.endswith(":"):
            cur_list = s[:-1]
            cur["_lists"].setdefault(cur_list, [])
        elif ":" in s:
            k, v = s.split(":", 1)
            cur["_fields"][k.strip()] = v.strip()
            cur_list = None
    return recs


def verify(b: Bundle) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    W = b.inkwidget
    check_handles(W, "inkwidget", out)
    if b.reference:
        ref = reference_kinds(b.reference)
        check_kinds(W, ref, "inkwidget", out)
        if b.inkanim is not None:
            check_kinds(b.inkanim, ref, "inkanim", out)
        for ap, doc in b.atlases.items():
            check_kinds(doc, ref, ap.split("\\")[-1], out)
    else:
        out.append((WARN, "aucun export de reference : types JSON non controles"))
    rc = (W.get("Data") or {}).get("RootChunk") or {}
    if rc.get("$type") != "inkWidgetLibraryResource":
        out.append((ERR, "inkwidget : RootChunk n'est pas un inkWidgetLibraryResource"))
        return out
    items = rc.get("libraryItems") or []
    names = [_v(it.get("name")) for it in items]
    if not names or names[0] != "Root":
        out.append((ERR, "inkwidget : le premier library item doit etre Root"))
    if len(set(names)) != len(names):
        out.append((ERR, "inkwidget : noms de library items en double"))

    deps = {_v((d.get("DepotPath") or {})) for d in rc.get("externalDependenciesForInternalItems") or []}
    used_atlases: set[str] = set()
    anim_names: dict[str, str] = {}
    trees: dict[str, dict] = {}
    for i, it in enumerate(items):
        nm = names[i]
        pkg = (((it.get("package") or {}).get("Data") or {}).get("File") or {}).get("RootChunk") or {}
        pd_all = (it.get("packageData") or {})
        chunks = ((pd_all.get("Data") or {}).get("Chunks")) or []
        if pkg.get("$type") != "inkWidgetLibraryItemInstance" or len(chunks) != 1:
            out.append((ERR, f"{nm} : copies package / packageData incompletes"))
            continue
        if pd_all.get("BufferId") != str(i):
            out.append((ERR, f"{nm} : BufferId {pd_all.get('BufferId')!r} au lieu de la CHAINE {str(i)!r}"))
        diffs: list[str] = []
        _tree_diff(pkg, chunks[0], nm, diffs)
        for d in diffs[:5]:
            out.append((ERR, f"copies package / packageData : {d}"))
        root_w = (pkg.get("rootWidget") or {}).get("Data") or {}
        trees[nm] = root_w
        if i > 0 and _v(root_w.get("name")) != nm:
            out.append((ERR, f"{nm} : le canevas racine s'appelle {_v(root_w.get('name'))}"))
        for sc in root_w.get("secondaryControllers") or []:
            dd = sc.get("Data") or {}
            if dd.get("$type") == "inkAnimatedAdvertController":
                anim_names[_v(dd.get("animName"))] = nm
        for w in _widgets(root_w):
            if w.get("$type") != "inkImageWidget":
                continue
            ap = _v((w.get("textureAtlas") or {}).get("DepotPath"))
            part = _v(w.get("texturePart"))
            used_atlases.add(ap)
            if ap not in deps:
                out.append((ERR, f"{nm}/{_v(w.get('name'))} : atlas {ap} absent de externalDependencies"))
            atlas = b.atlases.get(ap)
            if atlas is not None:
                parts = set()
                for slot in ((atlas["Data"]["RootChunk"].get("slots") or {}).get("Elements") or []):
                    parts |= {_v(m.get("partName")) for m in slot.get("parts") or []}
                if part not in parts:
                    out.append((ERR, f"{nm}/{_v(w.get('name'))} : part {part!r} absente de {ap} -> image VIDE"))
    for d in sorted(deps - used_atlases):
        out.append((WARN, f"inkwidget : dependance inutilisee {d}"))
    anim_ref = _v((rc.get("animationLibraryResRef") or {}).get("DepotPath"))
    if anim_names:
        if b.inkanim is None:
            out.append((ERR, "des formats sont animes mais aucun .inkanim n'est fourni"))
        elif anim_ref != b.inkanim_path:
            out.append((ERR, f"animationLibraryResRef vise {anim_ref}, l'inkanim est {b.inkanim_path}"))
    elif anim_ref not in ("0", None, ""):
        out.append((ERR, "pub statique mais animationLibraryResRef n'est pas vide"))

    seen_dup: set[str] = set()
    for w in _widgets(W):
        fx_names = [_v((e.get("Data") or {}).get("effectName")) for e in (w.get("effects") or [])
                    if isinstance(e, dict) and "Data" in e]
        dup = sorted({n for n in fx_names if fx_names.count(n) > 1})
        if dup and _v(w.get("name")) not in seen_dup:
            seen_dup.add(_v(w.get("name")))
            out.append((ERR, f"widget {_v(w.get('name'))} : effets du meme nom {dup}"))

    for nm, tree in sorted(trees.items()):
        par_nom: dict[str, list[str]] = {}
        for w in _widgets(tree):
            for e in (w.get("effects") or []):
                if isinstance(e, dict) and "Data" in e:
                    par_nom.setdefault(_v((e.get("Data") or {}).get("effectName")), []).append(_v(w.get("name")))
        homonymes = {n: v for n, v in par_nom.items() if len(v) > 1}
        if homonymes:
            det = ", ".join(f"{n} sur {sorted(set(v))}" for n, v in sorted(homonymes.items())[:3])
            out.append((ERR, f"{nm} : effets du meme nom sur des widgets differents -> cible ambigue ({det})"))

    if b.inkanim is not None:
        check_handles(b.inkanim, "inkanim", out)
        seqs = (b.inkanim["Data"]["RootChunk"].get("sequences")) or []
        seq_names = [_v((s.get("Data") or {}).get("name")) for s in seqs]
        if len(set(seq_names)) != len(seq_names):
            out.append((ERR, "inkanim : sequences en double"))
        for an in anim_names:
            if an not in seq_names:
                out.append((ERR, f"animName {an} : aucune sequence de ce nom dans l'inkanim"))
        for s in seqs:
            S = s.get("Data") or {}
            sn = _v(S.get("name"))
            item = anim_names.get(sn)
            if item is None:
                out.append((WARN, f"inkanim : sequence {sn} jouee par aucun format"))
                continue
            defs, targets = S.get("definitions") or [], S.get("targets") or []
            if len(defs) != len(targets):
                out.append((ERR, f"{sn} : {len(defs)} definitions pour {len(targets)} cibles"))
            paths = [tuple((t.get("Data") or {}).get("path") or []) for t in targets]
            for p in sorted({p for p in paths if paths.count(p) > 1}):
                out.append((ERR, f"{sn} : la cible {list(p)} est visee par {paths.count(p)} definitions - le jeu "
                                 f"n'en applique qu'une"))
            for d, t in zip(defs, targets):
                path = (t.get("Data") or {}).get("path") or []
                w = trees.get(item)
                for idx in path:
                    kids = _children(w or {})
                    if not isinstance(idx, int) or idx >= len(kids):
                        out.append((ERR, f"{sn} : cible {path} introuvable dans {item}"))
                        w = None
                        break
                    w = kids[idx]
                D = d.get("Data") or {}
                for ip in D.get("interpolators") or []:
                    I = ip.get("Data") or {}
                    if I.get("duration", 0) < 0 or I.get("startDelay", 0) < 0:
                        out.append((ERR, f"{sn} : interpolateur a duree ou debut negatif"))
                    if I.get("$type") == "inkanimEffectInterpolator" and w is not None:
                        en, et = _v(I.get("effectName")), I.get("effectType")
                        effs = [(e.get("Data") or {}) for e in (w.get("effects") or []) if isinstance(e, dict)]
                        hit = [e for e in effs if _v(e.get("effectName")) == en]
                        if not hit:
                            out.append((ERR, f"{sn} : l'effet {en} anime n'existe pas sur la cible {path}"))
                        elif hit[0].get("$type") != f"ink{et}Effect":
                            out.append((ERR, f"{sn} : l'effet {en} est un {hit[0].get('$type')}, l'animation "
                                             f"attend ink{et}Effect"))
                        elif _v(I.get("paramName")) not in hit[0]:
                            out.append((ERR, f"{sn} : le parametre {_v(I.get('paramName'))} n'existe pas sur "
                                             f"l'effet {en}"))
                if D.get("events") and path:
                    out.append((WARN, f"{sn} : evenements de pause sur une cible non racine {path}"))
    recs = parse_records(b.records_yaml)
    adverts = [k for k, r in recs.items() if r["_fields"].get("$type") == "gamedataAdvertisement_Record"]
    if len(adverts) != 1:
        out.append((ERR, f"TweakXL : {len(adverts)} record(s) Advertisement au lieu de 1"))
    else:
        adv = recs[adverts[0]]
        if adv["_fields"].get("resource") != b.inkwidget_path:
            out.append((ERR, f"TweakXL : resource {adv['_fields'].get('resource')} != {b.inkwidget_path}"))
        seen_fmt = set()
        for ref in adv["_lists"].get("definitions", []):
            r = recs.get(ref)
            if r is None:
                out.append((ERR, f"TweakXL : definitions vise {ref}, record NON DECLARE (le bug de Licks Club)"))
                continue
            f = r["_fields"]
            if f.get("$type") != "gamedataAdvertisementFormatDef_Record":
                out.append((ERR, f"TweakXL : {ref} n'est pas un FormatDef"))
            if f.get("format") not in VALID_FORMAT_ENUMS:
                out.append((ERR, f"TweakXL : {ref} : format inconnu {f.get('format')}"))
            if f.get("format") in seen_fmt:
                out.append((WARN, f"TweakXL : format {f.get('format')} defini deux fois"))
            seen_fmt.add(f.get("format"))
            if f.get("libraryName") not in names:
                out.append((ERR, f"TweakXL : {ref} : libraryName {f.get('libraryName')} absent du .inkwidget"))
        declared_defs = {k for k, r in recs.items() if r["_fields"].get("$type") == "gamedataAdvertisementFormatDef_Record"}
        for k in sorted(declared_defs - set(adv["_lists"].get("definitions", []))):
            out.append((WARN, f"TweakXL : {k} declare mais jamais reference"))
        for i, nm in enumerate(names[1:], start=1):
            if not any(recs[r]["_fields"].get("libraryName") == nm for r in adv["_lists"].get("definitions", []) if r in recs):
                out.append((WARN, f"TweakXL : le format {nm} n'est vise par aucune definition"))
        dist = re.findall(r"^(Adverts\.[A-Za-z0-9_]+)\.advertisements:\s*\n\s*- !prepend (\S+)", b.districts_yaml, re.M)
        if not dist:
            out.append((ERR, "TweakXL : aucune liste de districts"))
        for lst, rec in dist:
            if rec != adverts[0]:
                out.append((ERR, f"TweakXL : {lst} recoit {rec} au lieu de {adverts[0]}"))

    for ap, doc in b.atlases.items():
        slots = (doc["Data"]["RootChunk"].get("slots") or {}).get("Elements") or []
        if len(slots) != 3:
            out.append((WARN, f"{ap} : {len(slots)} slot(s) au lieu de 3"))
        for si, slot in enumerate(slots):
            tp = _v((slot.get("texture") or {}).get("DepotPath"))
            size = b.textures.get(tp)
            if size is None:
                out.append((ERR, f"{ap} slot {si} : texture {tp} non produite"))
                continue
            tw, th = size
            align = 8 if si == 0 else 4
            if tw % align or th % align:
                out.append((ERR, f"{tp} : {tw}x{th} n'est pas multiple de {align}"))
            if max(tw, th) > 4096:
                out.append((WARN, f"{tp} : {tw}x{th} depasse 4096 px"))
            for m in slot.get("parts") or []:
                uv = m.get("clippingRectInUVCoords") or {}
                l, t, r, bo = uv.get("Left", 0), uv.get("Top", 0), uv.get("Right", 0), uv.get("Bottom", 0)
                if not (0 <= l < r <= 1 and 0 <= t < bo <= 1):
                    out.append((ERR, f"{ap} slot {si} : UV hors de [0,1] ou vides"))
                    continue
                exp = b.part_sizes.get((ap, _v(m.get("partName"))))
                if si == 0 and exp:
                    pw, ph = (r - l) * tw, (bo - t) * th
                    if abs(pw - exp[0]) > 0.01 or abs(ph - exp[1]) > 0.01:
                        out.append((ERR, f"{ap} : la part couvre {pw:.2f}x{ph:.2f} px au lieu de {exp[0]}x{exp[1]}"))
    return out


def errors(findings: list[tuple[str, str]]) -> list[str]:
    return [m for lvl, m in findings if lvl == ERR]
