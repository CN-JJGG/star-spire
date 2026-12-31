"""旅程列表（CampaignRuntime.Saves 的移植）与存档槽列表。"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from . import difficulties, layout, save_archive


def console_security():
    """口令授权模块（runtime/Runtime/Archipelago/slay_console_security.py），server 与运行时共用一份。"""
    module = sys.modules.get("slay_console_security")
    if module is not None:
        return module
    for folder in (layout.ap_dir(), layout.REPO_RUNTIME / "Runtime" / "Archipelago"):
        entry = str(folder)
        if entry not in sys.path:
            sys.path.append(entry)
    import slay_console_security
    return slay_console_security


def _text(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    return "" if value is None else str(value)


def _read_metadata(path: Path) -> dict[str, object] | None:
    try:
        data = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def saves() -> list[dict]:
    runs = layout.saves_dir()
    if not runs.is_dir():
        return []
    items = []
    for entry in runs.iterdir():
        try:
            folder = save_archive.save_path(runs, entry.name)
            manifest = folder / "manifest.json"
            modified = manifest.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        data = _read_metadata(manifest)
        if data is None or not isinstance(data.get("save_name"), str) or not isinstance(data.get("game_mode"), str):
            continue
        commander = _text(data, "commander_id")
        if not commander:
            # Old manifests may store the commander only in run.json.
            run = _read_metadata(folder / "run.json")
            if run is not None:
                commander = str(run.get("commander_id") or "")
        items.append((modified, {
            "id": folder.name,
            "name": data["save_name"],
            "mode": data["game_mode"],
            "player": _text(data, "player_name"),
            "avatar": save_archive.saved_avatar(data),
            "seed": _text(data, "run_seed"),
            "lastPlayed": _text(data, "last_played_utc"),
            "created": _text(data, "created_utc"),
            "commander": commander,
        }))
    return [row for _, row in sorted(items, key=lambda entry: entry[0], reverse=True)]


def slots(run_id: str) -> list[dict]:
    folder = save_archive.save_path(layout.saves_dir(), run_id)
    # 旅程不存在/没有存档目录时返回空列表：前端槽位列表本来就按「只有继续当前进度」渲染
    if not (folder / "manifest.json").is_file():
        return []
    found = []
    for meta in (folder / "checkpoints").glob("*/slot.json"):
        data = _read_metadata(meta)
        if data is None:
            continue
        time = data.get("time")
        if time is not None and not isinstance(time, str):
            continue
        row = {k: data.get(k) for k in ("id", "name", "kind", "time", "battle_mission")}
        found.append((time or "", row))
    return [row for _, row in sorted(found, key=lambda entry: entry[0], reverse=True)]


def _difficulty_path() -> Path:
    return layout.config_dir() / f"{difficulties.CONFIG_NAME}.json"


def _read_difficulties(path: Path) -> list[dict]:
    try:
        with path.open("rb") as source:
            data = difficulties.read_json(source.read(difficulties.MAX_FILE_BYTES + 1))
        # Web 之前也会读到直接保存在运行目录里的预设数组。
        return difficulties.config_items({"items": data} if isinstance(data, list) else data)
    except FileNotFoundError:
        return []
    except difficulties.InvalidFile as exc:
        raise difficulties.InvalidStore(f"已保存的自定义难度无法读取：{exc}") from exc


def difficulty_presets() -> list[dict]:
    return _read_difficulties(_difficulty_path())


def merge_difficulties(items: list[dict], *, overwrite: bool) -> dict:
    path = _difficulty_path()
    result = difficulties.merge(_read_difficulties(path), items, overwrite=overwrite)
    if result.get("added") or result.get("updated"):
        _write_json(path, {"items": result["items"]})
    return result


def delete_difficulty(mode: str, name: str) -> list[dict] | None:
    path = _difficulty_path()
    items = _read_difficulties(path)
    remaining = [item for item in items if (item["Mode"], item["Name"]) != (mode, name)]
    if len(remaining) == len(items):
        return None
    _write_json(path, {"items": remaining})
    return remaining


def _write_json(path: Path, data: dict) -> None:
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False)
    temp_path = Path(temp.name)
    try:
        with temp:
            temp.write(encoded)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def read_config(name: str) -> dict:
    if name not in layout.CONFIG_FILES:
        raise LookupError(name)
    if name == difficulties.CONFIG_NAME:
        return {"items": difficulty_presets()}
    path = layout.config_dir() / f"{name}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text("utf-8"))


def write_config(name: str, data) -> None:
    if name not in layout.CONFIG_FILES:
        raise LookupError(name)
    if name == difficulties.CONFIG_NAME:
        _write_json(_difficulty_path(), {"items": difficulties.config_items(data)})
        return
    if not isinstance(data, dict):
        raise ValueError("配置文件必须是 JSON 对象。")
    _write_json(layout.config_dir() / f"{name}.json", data)


# One value per node, paired meshes cannot be split in saved plans.
_ABATHUR_NODES = {"head": ("crest", "jaws"), "arms": ("blades", "sickles", "claws", "hooks"), "legs": ("legs",),
                  "back": ("wings", "brood","optic"), "flanks": ("acid",), "spine": ("wings","brood","optic"),
                  "crown": ("crest",), "extra": ("blades","tusks")}


def _abathur_plan(data: dict) -> dict:
    name, parts = data.get("name"), data.get("parts")
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 16
            or not name.isprintable() or any(c in name for c in "<>")):
        raise ValueError("单位名称需为 1 至 16 个可见字符，不能含尖括号。")
    if (not isinstance(parts, dict) or any(v not in _ABATHUR_NODES.get(k, ())
                                          for k, v in parts.items())):
        raise ValueError("组件与节点不匹配。")
    if data.get("body","scout") not in "scout bulwark roach hydralisk ravager mutalisk broodlord viper guardian devourer lurker leviathan brutalisk overlord drone swarmhost".split():
        raise ValueError("无效的躯体。")
    return {"name": name.strip(), "parts": parts, **({"body":data["body"]} if "body" in data else {})}


def abathur_lab() -> dict:
    config = layout.config_dir()
    # 解锁只看签名授权；abathur_lab.json 只承载装配方案（旧版只存 version 的文件不再算解锁）。
    unlocked = console_security().has_valid_grant(config, "experiment:abathur")
    data = _read_metadata(config / "abathur_lab.json") or {}
    try:
        plan = _abathur_plan(data) if data else None
    except ValueError:
        plan = None
    return {"unlocked": unlocked, "plan": plan}


def save_abathur(data: dict) -> None:
    _write_json(layout.config_dir() / "abathur_lab.json", {"version": 1, **_abathur_plan(data)})


def dehaka_lab_unlocked() -> bool:
    return console_security().has_valid_grant(layout.config_dir(), "experiment:dehaka")


def stukov_lab_unlocked() -> bool:
    return console_security().has_valid_grant(layout.config_dir(), "experiment:stukov")


# 主线指挥官的解锁链：前一位通关一周目（完成一次完整旅程）后解锁下一位。
PROGRESSION_FILE = "commander_progression.json"
UNLOCK_CHAIN = {"kerrigan": "raynor", "artanis": "kerrigan", "mengsk": "artanis"}
CHAIN_ORDER = ("raynor", "kerrigan", "artanis", "mengsk")


def _progression_path() -> Path:
    return layout.config_dir() / PROGRESSION_FILE


def _progression_clears() -> dict[str, int]:
    data = _read_metadata(_progression_path()) or {}
    raw = data.get("clears")
    if not isinstance(raw, dict):
        return {}
    return {key: value for key, value in raw.items()
            if key in CHAIN_ORDER and isinstance(value, int) and not isinstance(value, bool) and value > 0}


def write_console_grant(scope: str, grant: dict) -> None:
    """原子写入签名授权文件；凭证无效时抛 ValueError（不会落盘）。"""
    console_security().write_grant(layout.config_dir(), scope, grant)


def has_console_grant(scope: str) -> bool:
    return console_security().has_valid_grant(layout.config_dir(), scope)


def progression() -> dict:
    """主线指挥官的解锁状态：clears 是各指挥官通关一周目的次数，unlocked 是由此解锁的指挥官。

    解锁来源只有两条：上一位指挥官通关一周目，或持有该指挥官的签名授权。
    旧版明文解锁留下的 <commander>_code_unlock.json 没有签名，一律不算数。
    """
    clears = _progression_clears()
    unlocked = ["raynor"]
    for commander in CHAIN_ORDER[1:]:
        if clears.get(UNLOCK_CHAIN[commander], 0) > 0 or has_console_grant("commander:" + commander):
            unlocked.append(commander)
    return {"clears": clears, "cleared": [c for c in CHAIN_ORDER if clears.get(c, 0) > 0], "unlocked": unlocked}


def commander_unlocked(commander: str) -> bool:
    return commander in progression()["unlocked"]


def commander_available(commander: str) -> bool:
    """该指挥官能否新建旅程：主线看解锁链/授权，实验版看实验授权，未知指挥官一律拒绝。"""
    return console_security().commander_available(layout.config_dir(), commander)


def record_clear(commander: str) -> bool:
    """记录一次通关（一周目）。非主线指挥官不计入解锁链。"""
    if commander not in CHAIN_ORDER:
        return False
    clears = _progression_clears()
    clears[commander] = clears.get(commander, 0) + 1
    _write_json(_progression_path(), {"version": 1, "clears": clears})
    return True


def install(candidate: str | None = None) -> dict:
    """不带 candidate：探测已保存/自动发现的安装目录。
    带 candidate：只校验那个目录（OptionsDialog.cs:66-72 的「请选择含有 Versions 和 SC2_x64.exe 的游戏目录」），
    不写盘、不改变已保存路径。"""
    from . import process

    if candidate:
        path = Path(candidate)
        found = path.is_dir()
        sc2 = found and any((path / "Versions").glob("Base*/SC2_x64.exe"))
        return {"ok": bool(sc2), "path": str(path), "gameDirectory": str(path),
                "found": bool(found), "sc2X64": bool(sc2), "version": "", "branch": "",
                "validated": True}

    root = layout.portable_root()
    game = process.game_directory(root)
    # path / version 是前端（screens/settings）与 PORT-CONTRACT §2 用的名字，和 gameDirectory 同值。
    version = ""
    try:
        info = game / ".build.info"
        if info.is_file():
            for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("Version|") or line.startswith("Version="):
                    version = line.split("|")[-1] if "|" in line else line.split("=", 1)[-1]
                    break
    except OSError:
        version = ""
    try:
        session_script = str(process.resolve_script("session.py")[1])
    except process.RuntimeMissing:
        session_script = ""      # 运行时缺失时返回空串而非不存在的路径（设置页据此判断）
    return {
        "ok": True,
        "path": str(game),
        "root": str(root),
        "gameDirectory": str(game),
        "found": (game / "Versions").is_dir(),
        "version": version,
        "branch": "",
        "archipelago": str(layout.ap_dir()),
        "session": session_script,
        "runtime": bool(session_script),
    }
