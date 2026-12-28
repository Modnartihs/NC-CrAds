from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..model import AdProject
from . import inkanim, inkatlas, inkwidget, paths, textures, tweakxl
from .common import ExportSettings
from .templates import Prototypes, default
from .verify import Bundle, ERR, WARN, verify

_JUMP_WHAT = {"translation": "la position", "scale": "la taille", "rotation": "la rotation",
              "shear": "l'inclinaison", "color": "la teinte", "glitch": "le glitch", "focus": "le flou"}


def loop_findings(project: AdProject) -> list:
    from ..anim import jump_effect, loop_jumps
    names = {l.id: l.widget_name for l in project.layers}
    out = []
    for f, _d in project.enabled_formats():
        for j in loop_jumps(project, f.key):
            what = _JUMP_WHAT.get(jump_effect(j.prop) if j.prop.startswith("fx:") else j.prop, j.prop)
            msg = (WARN, f"{f.key} : calque « {names.get(j.layer_id, j.layer_id)} » : au bouclage ({j.t:.2f} s), "
                         f"{what} saute alors que le calque est visible")
            if msg not in out:
                out.append(msg)
    return out


class ExportError(Exception):
    def __init__(self, findings):
        self.findings = findings
        super().__init__("export bloque par le verificateur :\n" +
                         "\n".join(f"  {m}" for lvl, m in findings if lvl == ERR))


@dataclass
class Built:
    bundle: Bundle
    images: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)


def _auto_light(project: AdProject, cache, design) -> tuple[int, int, int, int]:
    from ..compose import light_color

    try:
        return light_color(project, cache, design.key)
    except Exception:
        return inkwidget.DEFAULT_LIGHT


def build(project: AdProject, project_dir: str | Path, settings: ExportSettings | None = None,
          P: Prototypes | None = None) -> Built:
    from PIL import Image

    P = P or default()
    settings = settings or ExportSettings()
    project_dir = Path(project_dir)
    atlases, tex_sizes, images, part_sizes = {}, {}, {}, {}
    for a in paths.used_assets(project):
        if not paths.generated(a):
            continue
        src = Image.open(project_dir / a.file)
        src.load()
        levels = textures.plan(src.width, src.height)
        rendered = textures.render(src, levels)
        tex_paths = paths.textures(project, a)
        ap, part = paths.atlas(project, a)
        atlases[ap] = inkatlas.build(part, tex_paths, levels, settings, P, ap)
        for tp, im in zip(tex_paths, rendered):
            tex_sizes[tp] = im.size
            images[tp] = im
        part_sizes[(ap, part)] = (src.width, src.height)
    from ..compose import ImageCache
    cache = ImageCache(project_dir)
    lights = {f.key: _auto_light(project, cache, d)
              for f, d in project.enabled_formats() if d.light_color is None}
    W = inkwidget.build(project, settings, P, lights)
    A = inkanim.build(project, settings, P) if inkanim.needed(project) else None
    records, second = tweakxl.records_yaml(project), tweakxl.districts_yaml(project)
    bundle = Bundle(inkwidget=W, inkwidget_path=paths.inkwidget(project),
                    records_yaml=records, districts_yaml=second,
                    inkanim=A, inkanim_path=paths.inkanim(project) if A else None,
                    atlases=atlases, textures=tex_sizes, part_sizes=part_sizes,
                    reference=[doc for _name, doc in P.files])
    return Built(bundle=bundle, images=images, findings=verify(bundle) + loop_findings(project))


def _disk(base: Path, depot_path: str, ext_suffix: str = "") -> Path:
    return base.joinpath(*depot_path.split("\\")).with_name(depot_path.split("\\")[-1] + ext_suffix)


NOTICE = """NC Creator Ads - pub « {ad} »  (genere le {date})

A FAIRE DANS WOLVENKIT, projet : {wk}

1. Textures : importer les PNG de ce dossier en .xbm (Tools > Import Tool), avec les
   reglages des pubs vanilla (398 textures sur 405) :
     TextureGroup = TEXG_Generic_UI    Compression = TCM_DXTAlpha
     IsGamma = coche                    GenerateMipMaps = decoche
   Ne PAS redimensionner les PNG : leurs tailles sont deja multiples de 8 (pleine
   resolution) et de 4 (_1080p, _720p), et l'atlas ne vise que l'image, pas la marge.
2. Convertir depuis le JSON (clic droit > Convert from JSON, ou l'Import Tool) :
{json_files}
3. Les scripts TweakXL sont deja en place :
{yaml_files}
4. Install, puis en jeu : chercher un panneau des formats inclus : {formats}.

Districts : {districts}
"""

def wolvenkit_project_of(folder: str | Path) -> Path | None:
    app = Path(__file__).resolve().parents[2]
    try:
        p = Path(folder).resolve()
    except OSError:
        return None
    for d in (p, *p.parents):
        try:
            if any(d.glob("*.cpmodproj")):
                return None if app.is_relative_to(d) else d
        except OSError:
            return None
    return None


def write_json_mode(built: Built, project: AdProject, wk_project: str | Path, force: bool = False) -> list[Path]:
    from datetime import datetime

    if any(lvl == ERR for lvl, _m in built.findings) and not force:
        raise ExportError(built.findings)
    wk = Path(wk_project)
    if not any(wk.glob("*.cpmodproj")):
        raise FileNotFoundError(f"{wk} n'est pas un projet WolvenKit (aucun .cpmodproj)")
    raw = wk / "source" / "raw"
    b = built.bundle
    written: list[Path] = []

    def dump(depot_path: str, doc: dict) -> None:
        p = _disk(raw, depot_path, ".json")
        p.parent.mkdir(parents=True, exist_ok=True)
        doc["Header"]["ArchiveFileName"] = str(_disk(wk / "source" / "archive", depot_path))
        p.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
        written.append(p)

    dump(b.inkwidget_path, b.inkwidget)
    if b.inkanim is not None:
        dump(b.inkanim_path, b.inkanim)
    for ap, doc in b.atlases.items():
        dump(ap, doc)
    for tp, im in built.images.items():
        p = _disk(raw, tp).with_suffix(".png")
        p.parent.mkdir(parents=True, exist_ok=True)
        im.save(p, "PNG")
        written.append(p)
    tw = wk / "source" / "resources" / "r6" / "tweaks" / project.ad_id
    tw.mkdir(parents=True, exist_ok=True)
    names = tweakxl.file_names(project)
    yaml_names = []
    for name, text in zip(names, (b.records_yaml, b.districts_yaml)):
        p = tw / name
        if not text:
            p.unlink(missing_ok=True)
            continue
        p.write_text(text, encoding="utf-8")
        written.append(p)
        yaml_names.append(name)
    json_files = [str(p.relative_to(wk)) for p in written if p.suffix == ".json"]
    notice = NOTICE.format(
        ad=project.ad_id, date=datetime.now().strftime("%Y-%m-%d %H:%M"), wk=wk,
        json_files="\n".join(f"     {f}" for f in json_files),
        yaml_files="\n".join(f"     source\\resources\\r6\\tweaks\\{project.ad_id}\\{n}" for n in yaml_names),
        formats=", ".join(f.display for f, _d in project.enabled_formats()),
        districts=", ".join(project.districts))
    np_ = raw.joinpath(*project.root().split("\\")) / f"LISEZ-MOI_{project.ad_id}.txt"
    np_.write_text(notice, encoding="utf-8")
    written.append(np_)
    return written
