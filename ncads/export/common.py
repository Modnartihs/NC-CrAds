from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone

from .templates import Prototypes


def cname(value: str) -> dict:
    return {"$type": "CName", "$storage": "string", "$value": value}


def depot(path: str, flags: str = "Soft") -> dict:
    return {"DepotPath": {"$type": "ResourcePath", "$storage": "string", "$value": path},
            "Flags": flags}


def depot_empty(flags: str = "Soft") -> dict:
    return {"DepotPath": {"$type": "ResourcePath", "$storage": "uint64", "$value": "0"},
            "Flags": flags}


@dataclass
class ExportSettings:
    assembly_version: str | None = None
    archive_root: str = ""


def now_iso() -> str:
    d = datetime.now(timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond:06d}0Z"


def header(P: Prototypes, kind: str, archive_file: str = "") -> dict:
    h = copy.deepcopy(P.header(kind))
    h["ExportedDateTime"] = now_iso()
    h["ArchiveFileName"] = archive_file
    return h


def document(P: Prototypes, kind: str, root_chunk: dict, archive_file: str = "") -> dict:
    version, build = P.data_versions(kind)
    return {"Header": header(P, kind, archive_file),
            "Data": {"Version": version, "BuildVersion": build, "RootChunk": root_chunk,
                     "EmbeddedFiles": []}}
