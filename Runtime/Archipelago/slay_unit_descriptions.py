from __future__ import annotations

import json
from pathlib import Path
from typing import Any


_CACHE: dict[str, str] | None = None


def _load_descriptions() -> dict[str, str]:
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    path = Path(__file__).resolve().parent / "slay_assets" / "unit_descriptions_zhcn.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        _CACHE = {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        _CACHE = {}
    return _CACHE


def install(slay: Any) -> None:
    if getattr(slay, "_slay_unit_descriptions_installed", False):
        return
    slay._slay_unit_descriptions_installed = True
    old_desc = slay.shop_entry_description

    def description(item_name: str, *args: Any, **kwargs: Any) -> str:
        zh = __import__("slay_zhcn")
        if getattr(zh, "LANGUAGE", "zhCN") == "zhCN":
            text = _load_descriptions().get(str(item_name or ""))
            if text:
                protect = getattr(zh, "protect_display_text", None)
                return protect(text) if callable(protect) else text
        return old_desc(item_name, *args, **kwargs)

    slay.shop_entry_description = description
