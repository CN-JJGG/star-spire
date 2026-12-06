"""Journey checkpoints share the immutable seed. Each slot owns its local and AP progress."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import uuid
import zlib
from datetime import datetime, timezone

SERVER_FILES = ("seed.apsave", "server.apsave")
REQUIRED = ("slay_state.json", "run.json", "manifest.json")
SLOTS = "checkpoints"

@contextlib.contextmanager
def exclusive(run):
    import msvcrt
    with (run / ".journey.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("这个旅程已在另一个启动器中打开。") from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

def stamp(path):
    return path.stat().st_mtime_ns if path.is_file() else None

def flush_server(run, server, ctx):
    from Utils import restricted_loads
    files = [run / n for n in SERVER_FILES]
    before = {p: stamp(p) for p in files}
    proc = server.process
    if proc is None or proc.poll() is not None or not ctx.server or not ctx.server.socket.open:
        raise ValueError("旅程连接已断开，请在连接恢复后存档。")
    proc.stdin.write("/save\n")
    proc.stdin.flush()
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        for p in files:
            if stamp(p) == before[p] or not p.exists():
                continue
            raw = p.read_bytes()
            try:
                state = restricted_loads(zlib.decompress(raw))
            except (zlib.error, EOFError):
                continue
            if set(state["location_checks"].get((ctx.team, ctx.slot), ())) != set(ctx.checked_locations):
                raise ValueError("检查点仍在同步，请稍后重试。")
            return p.name, raw
        time.sleep(.02)
    raise ValueError("服务端未确认写入，未创建分存档。")

def capture(run, rules, ctx, server, name, kind, *, battle_mission=None, native_checkpoints=None):
    name = name.strip()[:100]
    if not name:
        raise ValueError("请输入存档名。")
    server_name, server_data = flush_server(run, server, ctx)
    rules._persist_state(ctx)
    files = {key: (run/key).read_bytes() for key in REQUIRED}
    if json.loads(files["slay_state.json"]) != ctx.slay_state:
        # JSON converts integer keys and tuple values on disk.
        if json.loads(files["slay_state.json"]) != json.loads(json.dumps(ctx.slay_state)):
            raise ValueError("旅程进度尚未写入，未创建分存档。")
    files[server_name] = server_data
    folder = run/SLOTS
    folder.mkdir(exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".pending-", dir=folder))
    try:
        key = uuid.uuid4().hex
        meta = dict(id=key, run=run.name, name=name, kind=kind, time=datetime.now(timezone.utc).isoformat(),
                    files={n: hashlib.sha256(data).hexdigest() for n,data in files.items()})
        if battle_mission is not None:
            meta["battle_mission"] = int(battle_mission)
        if native_checkpoints is not None:
            meta["native_checkpoints"] = sorted(native_checkpoints)
        for n,data in files.items():
            (temp/n).write_bytes(data)
        (temp/"slot.json").write_text(json.dumps(meta,ensure_ascii=False),"utf8")
        temp.rename(folder/key)
        return meta
    finally:
        if temp.exists():
            shutil.rmtree(temp)

def restore(run, selected=None):
    marker = run/".restore-journey"
    def apply(key):
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise ValueError("无效的分存档编号。")
        slot = run/SLOTS/key
        meta = json.loads((slot/"slot.json").read_text("utf8"))
        names = set(meta["files"])
        if (meta["run"]!=run.name or meta["id"]!=key or not set(REQUIRED)<=names
                or len(names)!=len(REQUIRED)+1 or not names<=set(REQUIRED+SERVER_FILES)):
            raise ValueError("分存档与当前旅程不匹配。")
        files = {n:(slot/n).read_bytes() for n in names}
        if any(hashlib.sha256(data).hexdigest()!=meta["files"][n] for n,data in files.items()):
            raise ValueError("分存档校验失败。")
        # Leave a redo record until every mutable file has been replaced.
        tmp = marker.with_suffix(".tmp")
        tmp.write_text(key,"ascii")
        tmp.replace(marker)
        for n,data in files.items():
            tmp = run/(n+".restore-tmp")
            tmp.write_bytes(data)
            tmp.replace(run/n)
        for n in set(SERVER_FILES)-names:
            (run/n).unlink(missing_ok=True)
        marker.unlink()
    if marker.exists():
        apply(marker.read_text("ascii"))
    if selected:
        apply(selected)
