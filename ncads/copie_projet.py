from __future__ import annotations

import filecmp
import re
import shutil
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .model import AdProject, is_valid_id, make_id

ASSETS = "assets"
FIELDS = ("file",)


def id_from_name(name: str) -> tuple[str, bool]:
    if is_valid_id(name):
        return name, False
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    base = re.sub(r"[^a-z0-9_]+", "_", plain.lower()).strip("_")
    return (make_id(base, set()) if base else "projet"), True


@dataclass
class Copy:
    src: Path
    dst: Path
    is_dir: bool


@dataclass
class Plan:
    src_dir: Path
    dst_dir: Path
    copies: list[Copy] = field(default_factory=list)
    shared: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    paths: dict[str, str] = field(default_factory=dict)
    renamed: dict[str, str] = field(default_factory=dict)

    @property
    def same_dir(self) -> bool:
        return _same_path(self.src_dir, self.dst_dir)


@dataclass
class Report:
    path: Path
    ad_id: str
    old_id: str
    converted: bool
    plan: Plan
    depot_root: str = ""

    @property
    def copied(self) -> int:
        return len(self.plan.copies)


def _same_path(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def _key(rel: str) -> str:
    return rel.replace("\\", "/").lower()


def _abs(base: Path, rel: str) -> Path:
    p = Path(rel)
    return p if p.is_absolute() else base / p


def _inside(rel: str) -> bool:
    p = PurePosixPath(rel.replace("\\", "/"))
    return not p.is_absolute() and not re.match(r"^[A-Za-z]:", rel) and ".." not in p.parts


def _identical(a: Path, b: Path) -> bool:
    if a.is_dir() != b.is_dir():
        return False
    if a.is_file():
        return filecmp.cmp(a, b, shallow=False)
    fa = {str(p.relative_to(a)).lower(): p for p in a.rglob("*") if p.is_file()}
    fb = {str(p.relative_to(b)).lower(): p for p in b.rglob("*") if p.is_file()}
    if sorted(fa) != sorted(fb):
        return False
    return all(filecmp.cmp(fa[k], fb[k], shallow=False) for k in fa)


def references(project: AdProject) -> list[tuple[str, str, str]]:
    out = []
    for a in project.assets:
        for f in FIELDS:
            v = getattr(a, f, "") or ""
            if v:
                out.append((a.id, f, v))
    return out


def _target_rel(rel: str) -> str:
    if _inside(rel):
        return rel.replace("\\", "/")
    return f"{ASSETS}/{Path(rel).name}"


def _free_name(rel: str, taken: set[str], dst_dir: Path) -> str:
    p = PurePosixPath(rel)
    n = 2
    while True:
        cand = str(p.with_name(f"{p.stem}_{n}{p.suffix}"))
        if _key(cand) not in taken and not (dst_dir / cand).exists():
            return cand
        n += 1


def plan(project: AdProject, src_dir: str | Path, dst_dir: str | Path) -> Plan:
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    out = Plan(src_dir, dst_dir)
    if out.same_dir:
        return out
    refs = references(project)
    taken: set[str] = set()
    todo: list[tuple[str, Path, str]] = []
    conflicts: list[tuple[str, Path, str]] = []

    for _aid, _f, rel in refs:
        s = _abs(src_dir, rel)
        if not s.exists():
            out.missing.append(rel)
            continue
        t = _target_rel(rel)
        d = dst_dir / t
        if d.exists():
            if _identical(s, d):
                out.shared.append(t)
                out.paths[rel] = t
                taken.add(_key(t))
            else:
                conflicts.append((rel, s, t))
            continue
        todo.append((rel, s, t))

    seen: dict[str, Path] = {}
    for rel, s, t in todo:
        k = _key(t)
        if k in seen:
            if _same_path(seen[k], s):
                out.paths[rel] = t
            else:
                conflicts.append((rel, s, t))
            continue
        seen[k] = s
        taken.add(k)
        out.paths[rel] = t
        out.copies.append(Copy(s, dst_dir / t, s.is_dir()))
    for rel, s, t in conflicts:
        if rel in out.paths:
            continue
        nt = _free_name(t, taken, dst_dir)
        taken.add(_key(nt))
        out.paths[rel] = nt
        out.renamed[rel] = nt
        out.copies.append(Copy(s, dst_dir / nt, s.is_dir()))
    out.missing = sorted(set(out.missing))
    out.shared = sorted(set(out.shared))
    return out


def apply_to(project: AdProject, p: Plan) -> None:
    for a in project.assets:
        for f in FIELDS:
            v = getattr(a, f, "") or ""
            if v and v in p.paths:
                setattr(a, f, p.paths[v])


def remove(created: list[Path]) -> None:
    for c in reversed(created):
        try:
            if c.is_dir():
                shutil.rmtree(c)
            else:
                c.unlink(missing_ok=True)
        except OSError:
            pass


def execute(p: Plan) -> list[Path]:
    created: list[Path] = []
    try:
        for c in p.copies:
            if c.dst.exists():
                raise FileExistsError(f"{c.dst} existe deja")
            parents = []
            q = c.dst.parent
            while not q.exists():
                parents.append(q)
                q = q.parent
            for d in reversed(parents):
                d.mkdir()
                created.append(d)
            if c.is_dir:
                shutil.copytree(c.src, c.dst)
            else:
                shutil.copy2(c.src, c.dst)
            created.append(c.dst)
    except BaseException:
        remove(created)
        raise
    return created
