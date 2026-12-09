"""Journey checkpoints share the immutable seed. Each slot owns its local and AP progress."""
import asyncio
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid
import zlib
from datetime import datetime, timezone

SERVER_FILES = ("server.apsave",)
REQUIRED = ("slay_state.json", "run.json", "manifest.json")
SLOTS = "checkpoints"
SAVE_CONFIRM_TIMEOUT = 4

@contextlib.contextmanager
def exclusive(run):
    with (run / ".journey.lock").open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            acquire = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            release = lambda: msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            acquire = lambda: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            release = lambda: fcntl.flock(lock, fcntl.LOCK_UN)
        try:
            acquire()
        except OSError as exc:
            raise ValueError("这个旅程已在另一个启动器中打开。") from exc
        try:
            yield
        finally:
            lock.seek(0)
            release()


def _write(path, data):
    with path.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _digest(data):
    return hashlib.sha256(data).hexdigest()


async def flush_server(run, server, ctx, *, require_goal=False):
    from NetUtils import ClientStatus
    from Utils import restricted_loads
    proc = server.process
    if (proc is None or proc.poll() is not None or proc.stdin is None
            or ctx.slot is None or not ctx.server or not ctx.server.socket.open):
        raise ValueError("旅程连接已断开，请在连接恢复后存档。")
    identity = ctx.team, ctx.slot
    token = uuid.uuid4().hex
    prefix = f"SLAY_SAVE {token} "
    proc.stdin.write(f"/slay-save {token}\n")
    proc.stdin.flush()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SAVE_CONFIRM_TIMEOUT
    while loop.time() < deadline and proc.poll() is None:
        for line in server.output_tail.copy():
            if not line.startswith(prefix):
                continue
            digest = line[len(prefix):]
            if digest == "failed":
                raise ValueError("服务端未能写入旅程进度。")
            raw = (run / SERVER_FILES[0]).read_bytes()
            if _digest(raw) != digest:
                raise ValueError("服务端存档已变化，请重新保存。")
            state = restricted_loads(zlib.decompress(raw), allow_options=False)
            if identity != (ctx.team, ctx.slot):
                raise ValueError("旅程连接已变化，请重新保存。")
            if require_goal and state.get("client_game_state", {}).get(identity) != ClientStatus.CLIENT_GOAL:
                raise ValueError("终局胜利尚未确认。")
            checks = set(state["location_checks"].get(identity, ()))
            if checks != set(ctx.checked_locations) or not set(ctx.locations_checked) <= checks:
                raise ValueError("检查点仍在同步，请稍后重试。")
            return SERVER_FILES[0], raw
        await asyncio.sleep(.02)
    raise ValueError("服务端未确认写入，未创建分存档。")


def _validate_identity(run, files):
    config = json.loads(files["run.json"])
    manifest = json.loads(files["manifest.json"])
    if (config.get("run_id") != run.name or manifest.get("run_id") != run.name
            or config.get("run_seed") != manifest.get("run_seed")
            or config.get("player_name") != manifest.get("player_name")):
        raise ValueError("旅程配置与清单不匹配。")


def _persist_confirmed(run, rules, ctx, receipt):
    server_name, server_data = receipt
    if not rules._persist_state(ctx):
        raise ValueError("旅程进度尚未写入。")
    files = {key: (run / key).read_bytes() for key in REQUIRED}
    _validate_identity(run, files)
    files[server_name] = server_data
    return files


async def finish(run, rules, ctx, server, autosave):
    try:
        failure = await autosave()
        receipt = await flush_server(run, server, ctx)
        _persist_confirmed(run, rules, ctx, receipt)
        if failure is not None:
            raise ValueError(failure)
    except Exception as exc:
        # No confirmed AP snapshot: keep local state, but do not claim a full save.
        try:
            _validate_identity(run, {key: (run / key).read_bytes() for key in ("run.json", "manifest.json")})
            if not rules._persist_state(ctx):
                raise ValueError("本地进度未能写入。")
        except Exception as local_error:
            exc.add_note(f"本地进度补写失败：{local_error}")
        raise


async def capture(run, rules, ctx, server, name, kind, *, battle_mission=None, native_checkpoints=None):
    return capture_confirmed(run, rules, ctx, await flush_server(run, server, ctx), name, kind,
                             battle_mission=battle_mission, native_checkpoints=native_checkpoints)


def capture_confirmed(run, rules, ctx, receipt, name, kind, *, battle_mission=None, native_checkpoints=None):
    name = name.strip()[:100]
    if not name:
        raise ValueError("请输入存档名。")
    files = _persist_confirmed(run, rules, ctx, receipt)
    folder = run / SLOTS
    folder.mkdir(exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".pending-", dir=folder))
    try:
        key = uuid.uuid4().hex
        meta = dict(id=key, run=run.name, name=name, kind=kind, time=datetime.now(timezone.utc).isoformat(),
                    files={n: _digest(data) for n, data in files.items()})
        if battle_mission is not None:
            meta["battle_mission"] = int(battle_mission)
        if native_checkpoints is not None:
            meta["native_checkpoints"] = sorted(native_checkpoints)
        for n, data in files.items():
            _write(temp / n, data)
        _write(temp / "slot.json", json.dumps(meta, ensure_ascii=False).encode("utf8"))
        temp.rename(folder / key)
        return meta
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def restore(run, selected=None):
    marker = run / ".restore-journey"

    def apply(key):
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise ValueError("无效的分存档编号。")
        slot = run / SLOTS / key
        meta = json.loads((slot / "slot.json").read_text("utf8"))
        if (meta["run"] != run.name or meta["id"] != key
                or set(meta["files"]) != set(REQUIRED + SERVER_FILES)):
            raise ValueError("分存档与当前旅程不匹配。")
        files = {n: (slot / n).read_bytes() for n in REQUIRED + SERVER_FILES}
        if any(_digest(data) != meta["files"][n] for n, data in files.items()):
            raise ValueError("分存档校验失败。")
        _validate_identity(run, files)
        if not isinstance(json.loads(files["slay_state.json"]), dict):
            raise ValueError("分存档旅程状态无效。")
        current = {n: (run / n).read_bytes() for n in ("run.json", "manifest.json")}
        _validate_identity(run, current)
        config, current_config = (json.loads(obj["run.json"]) for obj in (files, current))
        if any(config[k] != current_config[k] for k in ("run_seed", "player_name")):
            raise ValueError("分存档与当前种子不匹配。")
        manifest = json.loads(files["manifest.json"])
        manifest["save_name"] = json.loads(current["manifest.json"])["save_name"]
        files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf8")
        # Stage the full restore and rollback before changing any live file.
        recovering = marker.exists()
        with tempfile.TemporaryDirectory(prefix=".restore-", dir=run) as folder:
            stage = Path(folder)
            backups = {}
            for n, data in files.items():
                _write(stage / n, data)
                try:
                    original = (run / n).read_bytes()
                except FileNotFoundError:
                    backups[n] = None
                else:
                    backups[n] = stage / (n + ".old")
                    _write(backups[n], original)
            _write(stage / "journal", key.encode("ascii"))
            (stage / "journal").replace(marker)
            replaced = []
            try:
                for n in files:
                    (stage / n).replace(run / n)
                    replaced.append(n)
                marker.unlink()
            except OSError:
                for n in reversed(replaced):
                    if backups[n] is None:
                        (run / n).unlink()
                    else:
                        backups[n].replace(run / n)
                if not recovering:
                    marker.unlink()
                raise

    if marker.exists():
        pending = marker.read_text("ascii")
        apply(pending)
        if selected == pending:
            return
    if selected:
        apply(selected)
