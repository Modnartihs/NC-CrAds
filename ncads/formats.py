from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AdFormat:
    key: str
    enum: str
    suffix: str
    width: int
    height: int

    @property
    def display(self) -> str:
        return self.key

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)

    @property
    def landscape(self) -> bool:
        return self.width >= self.height

    def library_name(self, ad_id: str) -> str:
        return f"{ad_id}_{self.suffix}"

    def anim_name(self, ad_id: str) -> str:
        return f"{self.library_name(ad_id)}_animation"

    def record_id(self, ad_id: str) -> str:
        return f"Adverts.{ad_id}_{self.suffix}"


FORMATS: tuple[AdFormat, ...] = (
    AdFormat("16x9", "Format_16x9", "16x9", 1024, 576),
    AdFormat("21x9", "Format_21x9", "21x9", 1024, 439),
    AdFormat("4x3", "Format_4x3", "4x3", 1024, 768),
    AdFormat("3.3x1", "Format_3_3x1", "3_3x1", 1024, 310),
    AdFormat("1x1", "Format_1x1", "1x1", 1024, 1024),
    AdFormat("3x4", "Format_3x4", "3x4", 768, 1024),
    AdFormat("9x16", "Format_9x16", "9x16", 576, 1024),
    AdFormat("9x21", "Format_9x21", "9x21", 439, 1024),
    AdFormat("1x3.3", "Format_1x3_3", "1x3_3", 310, 1024),
)

BY_KEY: dict[str, AdFormat] = {f.key: f for f in FORMATS}


def unit_scale(fmt: AdFormat) -> float:
    return max(fmt.width, fmt.height) / 1024.0


def get(key: str) -> AdFormat:
    try:
        return BY_KEY[key]
    except KeyError:
        raise KeyError(f"format inconnu : {key!r} (connus : {', '.join(BY_KEY)})") from None


def advert_record_id(ad_id: str) -> str:
    return f"Adverts.{ad_id}"


DISTRICTS: tuple[str, ...] = (
    "AllAdvertisements", "ArasakaWF", "BadLand", "CharterHill", "CityCenter", "Glen",
    "JapanTownCold", "JapanTown", "Kabuki", "LittleChina", "NorthIndustrial", "NorthOak",
    "PacificaCV_WWE", "Rancho", "SantoDomingo", "VistaDelRay", "WellSpring", "Spaceport",
)
