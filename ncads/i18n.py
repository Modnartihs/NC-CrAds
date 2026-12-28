from __future__ import annotations

import json
from pathlib import Path

DIR = Path(__file__).with_name("i18n")
LANGUAGES = {"fr": "Francais", "en": "English"}
_lang = "fr"
_tables: dict[str, dict[str, str]] = {}


def set_language(lang: str) -> None:
    global _lang
    _lang = lang if lang in LANGUAGES else "fr"


def language() -> str:
    return _lang


def _table(lang: str) -> dict[str, str]:
    if lang not in _tables:
        p = DIR / f"{lang}.json"
        _tables[lang] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _tables[lang]


def tr(key: str, fr: str, **kw) -> str:
    return tr_in(_lang, key, fr, **kw)


def tr_in(lang: str, key: str, fr: str, **kw) -> str:
    s = fr if lang == "fr" else _table(lang).get(key, fr)
    return s.format(**kw) if kw else s
