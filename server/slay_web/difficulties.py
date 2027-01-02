"""自定义难度文件的格式校验与合并规则。"""
from __future__ import annotations

import json
import unicodedata

CONFIG_NAME = "desktop-difficulties"
FILE_FORMAT = "star-spire-custom-difficulties"
FILE_VERSION = 1
DOWNLOAD_NAME = "star-spire-difficulties.json"
MAX_FILE_BYTES = 512 * 1024
MAX_PRESETS = 256
MODES = ("adventure", "expedition", "endless")

# v1 的 Index 对应 Runtime/Archipelago/slay_run_options.py 的 PRESETS 顺序。
BUILTINS = ("休闲", "简单", "标准", "困难", "残酷", "梦魇")
DIFFICULTIES = ("easy", "medium", "hard", "brutal")
SWITCHES = {"developer_mode", "developer_events_enabled", "developer_skip_battles", "developer_free_select", "developer_all_units"}
MULTIPLIERS = {"mutation_frequency", "blessing_frequency", "victory_credit_reward_multiplier"}
CREDITS = {"starting_credits", "item_credit_reward"}
MINIMUMS = {"minimum_mutators", "minimum_blessings"}
ACT_COUNTS = {f"act_{kind}_{i}" for kind in ("mutations", "blessings") for i in range(1, 5)}
QUALITY = {"mutation_quality", "blessing_quality"}


class InvalidFile(ValueError):
    pass


class InvalidContentType(InvalidFile):
    pass


class FileTooLarge(InvalidFile):
    pass


class InvalidStore(ValueError):
    pass


def _unique_keys(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidFile(f"JSON 字段重复：{key!r}。")
        result[key] = value
    return result


def read_json(raw: bytes) -> object:
    if len(raw) > MAX_FILE_BYTES:
        raise FileTooLarge("自定义难度文件不得超过 512 KiB。")
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_keys)
    except InvalidFile:
        raise
    except (ValueError, RecursionError) as exc:
        raise InvalidFile("自定义难度文件须为有效的 UTF-8 JSON。") from exc


def decode(raw: bytes) -> list[dict]:
    data = read_json(raw)
    if not isinstance(data, dict) or set(data) != {"format", "version", "items"}:
        raise InvalidFile("自定义难度文件须包含 format、version 和 items。")
    if data["format"] != FILE_FORMAT or type(data["version"]) is not int or data["version"] != FILE_VERSION:
        raise InvalidFile("自定义难度文件的标识或版本无效。")
    return _validate_items(data["items"], require_mode=True)


def config_items(data: object) -> list[dict]:
    if not isinstance(data, dict) or set(data) != {"items"}:
        raise InvalidFile("自定义难度配置须为包含 items 数组的 JSON 对象。")
    return _validate_items(data["items"], require_mode=False)


def _validate_items(data: object, *, require_mode: bool) -> list[dict]:
    if not isinstance(data, list) or len(data) > MAX_PRESETS:
        raise InvalidFile(f"预设须为数组，每个列表最多保存 {MAX_PRESETS} 条。")

    presets = []
    keys = set()
    for index, item in enumerate(data, 1):
        try:
            preset = validate_preset(item, require_mode=require_mode)
            key = (preset["Mode"], preset["Name"])
            if key in keys:
                raise InvalidFile("同一模式下的预设名称重复。")
        except InvalidFile as exc:
            raise InvalidFile(f"第 {index} 条预设：{exc}") from exc
        keys.add(key)
        presets.append(preset)
    return presets


def validate_preset(item: object, *, require_mode: bool = True) -> dict:
    required = {"Name", "Index", "Data"}
    if require_mode:
        required.add("Mode")
    if not isinstance(item, dict) or not required <= item.keys() <= (required | {"Mode"}):
        raise InvalidFile(f"预设字段无效，须包含 {'、'.join(sorted(required))}。")
    name = item["Name"]
    name = name.strip() if isinstance(name, str) else ""
    if not 1 <= len(name) <= 100:
        raise InvalidFile("Name 须为 1 至 100 个字符的预设名称。")
    if name in BUILTINS or any(unicodedata.category(char) in ("Cc", "Cs") for char in name):
        raise InvalidFile("Name 须使用独立的预设名称，且不得包含控制字符。")
    index, data = item["Index"], item["Data"]
    mode = item.get("Mode")
    if mode is None and not require_mode and isinstance(data, dict):
        # 已保存的 Web 预设曾允许省略 Mode，沿用指挥官页 presetMode 的推断。
        mode = "expedition" if (ACT_COUNTS | QUALITY).intersection(data) else "adventure"
    data = validate_selection(mode, index, data)
    if data is None:
        raise InvalidFile("预设的 Data 须包含战斗难度。")
    return {"Name": name, "Mode": mode, "Index": index, "Data": data}


def validate_selection(mode: object, index: object, data: object) -> dict | None:
    """Validate and return the active settings without changing the source preset."""
    if mode not in MODES:
        raise InvalidFile("Mode 须为 adventure、expedition 或 endless。")
    if type(index) is not int or not 0 <= index < len(BUILTINS):
        raise InvalidFile(f"Index 须为 0 至 {len(BUILTINS) - 1} 的内置难度下标。")
    if data is None:
        return
    if not isinstance(data, dict) or data.get("difficulty") not in DIFFICULTIES:
        raise InvalidFile("Data.difficulty 须为 easy、medium、hard 或 brutal。")

    # Nova missions now belong to the normal pool. Older v1 presets saved this switch.
    if "developer_nova_campaign" in data:
        data = data.copy()
        if type(data.pop("developer_nova_campaign")) is not bool:
            raise InvalidFile("Data.developer_nova_campaign 须为布尔值。")

    limits = {key: 1_000_000 for key in CREDITS}
    limits["tech_draw_limit"] = 20
    if mode == "expedition":
        limits.update(dict.fromkeys(ACT_COUNTS, 20))
        limits.update(dict.fromkeys(QUALITY, 5))
    else:
        limits.update(dict.fromkeys(MINIMUMS, 20))
    for key, value in data.items():
        if key == "difficulty":
            continue
        if key in SWITCHES:
            if type(value) is not bool:
                raise InvalidFile(f"Data.{key} 须为布尔值。")
        elif key in MULTIPLIERS:
            if type(value) not in (int, float) or not 0 <= value <= 1_000_000:
                raise InvalidFile(f"Data.{key} 须为 0 至 1000000 的有限数值。")
        elif key in {f"tech_price_{i}" for i in range(1,6)}:
            if type(value) is not int or not 1 <= value <= 1_000_000:
                raise InvalidFile(f"Data.{key} 须为 1 至 1000000 的整数。")
        elif key in limits:
            if type(value) is not int or not 0 <= value <= limits[key]:
                raise InvalidFile(f"Data.{key} 须为 0 至 {limits[key]} 的整数。")
        else:
            raise InvalidFile(f"当前模式不支持 Data 字段 {key!r}。")
    return data


def document(items: list[dict]) -> dict:
    return {"format": FILE_FORMAT, "version": FILE_VERSION, "items": items}


def merge(current: list[dict], incoming: list[dict], *, overwrite: bool) -> dict:
    by_key = {(item["Mode"], item["Name"]): item for item in current}
    added = updated = unchanged = 0
    conflicts = []
    for item in incoming:
        key = (item["Mode"], item["Name"])
        prior = by_key.get(key)
        if prior is None:
            by_key[key] = item
            added += 1
        elif prior == item:
            unchanged += 1
        elif overwrite:
            by_key[key] = item
            updated += 1
        else:
            conflicts.append({"Name": item["Name"], "Mode": item["Mode"]})
    if conflicts:
        return {"conflicts": conflicts}
    if len(by_key) > MAX_PRESETS:
        raise InvalidFile(f"合并后最多可保存 {MAX_PRESETS} 条自定义难度。")
    return {"items": list(by_key.values()), "added": added, "updated": updated, "unchanged": unchanged}
