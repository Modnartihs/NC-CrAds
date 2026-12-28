from __future__ import annotations

from .. import formats as F
from ..model import AdProject
from . import paths

HEADER = "# Genere par NC Creator Ads - ne pas editer a la main, regenerer depuis le projet.\n"


def records_yaml(project: AdProject) -> str:
    ad = project.ad_id
    enabled = [f for f, _d in project.enabled_formats()]
    lines = [HEADER.rstrip("\n"),
             f"{F.advert_record_id(ad)}:",
             "  $type: gamedataAdvertisement_Record",
             f"  resource: {paths.inkwidget(project)}",
             "  definitions:"]
    lines += [f"    - {f.record_id(ad)}" for f in enabled]
    for f in enabled:
        lines += ["",
                  f"{f.record_id(ad)}:",
                  "  $type: gamedataAdvertisementFormatDef_Record",
                  f"  format: {f.enum}",
                  f"  libraryName: {f.library_name(ad)}"]
    return "\n".join(lines) + "\n"


def districts_yaml(project: AdProject) -> str:
    rec = F.advert_record_id(project.ad_id)
    lines = [HEADER.rstrip("\n")]
    for dist in project.districts:
        lines += ["", f"Adverts.{dist}.advertisements:", f"  - !prepend {rec}"]
    return "\n".join(lines) + "\n"


def file_names(project: AdProject) -> tuple[str, str]:
    return f"{project.ad_id}_advert.yaml", f"{project.ad_id}_districts.yaml"
