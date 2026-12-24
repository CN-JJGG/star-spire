"""Display-only save names; supports fixed pools plus prefix/suffix combos."""
from __future__ import annotations

from pathlib import Path
import json
import secrets


def _pick_from_data(data: dict, lang: str) -> str:
    fixed = [str(x).strip() for x in (data.get(lang) or []) if str(x).strip()]
    combos = [
        (
            [str(x).strip() for x in (group.get("prefix") or []) if str(x).strip()],
            [str(x).strip() for x in (group.get("suffix") or []) if str(x).strip()],
        )
        for group in (data.get(f"{lang}_combos") or [])
        if isinstance(group, dict)
    ]
    combos = [(p, s) for p, s in combos if p and s]

    # Weight fixed curated names alongside combinatorial groups so iconic names
    # remain visible while repeated clicks produce hundreds of fresh combinations.
    buckets: list[tuple[int, str, object]] = []
    if fixed:
        buckets.append((max(1, len(fixed) * 2), "fixed", fixed))
    for prefixes, suffixes in combos:
        buckets.append((max(1, len(prefixes) + len(suffixes)), "combo", (prefixes, suffixes)))
    if not buckets:
        return "星际尖塔之旅" if lang == "zhCN" else "Star Spire Run"

    total = sum(w for w, _, _ in buckets)
    roll = secrets.randbelow(total)
    for weight, kind, payload in buckets:
        if roll < weight:
            if kind == "fixed":
                return secrets.choice(payload)  # type: ignore[arg-type]
            prefixes, suffixes = payload  # type: ignore[misc]
            sep = " " if lang == "enUS" else ""
            return f"{secrets.choice(prefixes)}{sep}{secrets.choice(suffixes)}"
        roll -= weight
    return fixed[0] if fixed else "星际尖塔之旅"


def random_name(previous: str | None = None) -> str:
    from slay_zhcn import LANGUAGE
    lang = "enUS" if LANGUAGE == "enUS" else "zhCN"
    data = json.loads(Path(__file__).with_name("slay_run_names.json").read_text(encoding="utf-8"))
    for _ in range(6):
        candidate = _pick_from_data(data, lang)
        if not previous or candidate != previous:
            return candidate
    return _pick_from_data(data, lang)
