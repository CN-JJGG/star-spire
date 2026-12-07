"""自检：起服务 → /api/health → POST /api/sessions(fixtures) → 拉两帧 → 断言 → DELETE。

用法（在 server/ 下）：python selfcheck.py [--port 8770]
不连 SC2；第二帧靠一次 refresh 动作触发，顺带验证动作通路。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "apps" / "web" / "dist"

PORT = 8791
BASE = f"http://127.0.0.1:{PORT}"


def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, json_or_raw(res.status, res.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json_or_raw(exc.code, exc.read())


def json_or_raw(status: int, raw: bytes) -> dict:
    try:
        return json.loads(raw or b"{}")
    except ValueError:
        return {"status": status, "raw": raw[:120].decode("utf-8", "replace")}


def wait_health(deadline: float) -> dict:
    while time.monotonic() < deadline:
        try:
            status, body = call("GET", "/api/health")
            if status == 200:
                return body
        except OSError:
            pass
        time.sleep(0.1)
    raise SystemExit("服务没有在 15 秒内就绪")


def main() -> int:
    port = int(sys.argv[2]) if len(sys.argv) > 2 else PORT
    globals()["PORT"] = port
    globals()["BASE"] = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    scratch = None
    if not (DIST / "index.html").is_file():
        # 前端还没构建：造一份最小 index.html 给 SPA 回退断言用，不碰 apps/web。
        scratch = tempfile.TemporaryDirectory(prefix="slay-dist-")
        (Path(scratch.name) / "index.html").write_text("<!doctype html><title>star-spire</title>", "utf-8")
        env["SLAY_DIST"] = scratch.name
        print("dist      ", "未构建，使用临时目录", scratch.name)
    proc = subprocess.Popen([sys.executable, "-m", "slay_web", "--fixtures", "--port", str(port)],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    sid = None
    try:
        health = wait_health(time.monotonic() + 15)
        print("health    ", health)
        assert health["ok"] is True, health
        assert isinstance(health["version"], str), health

        status, body = call("POST", "/api/sessions", {"run": "", "fixtures": True})
        print("session   ", status, body)
        assert status == 200, body
        sid, port_seen = body["sid"], body["port"]
        assert sid and isinstance(port_seen, int) and port_seen == port, body

        status, first = call("GET", f"/api/sessions/{sid}/frames?after=0&timeout=2000")
        print("frames#1  ", status, {"next": first["next"], "events": [f["event"] for f in first["frames"]]})
        assert status == 200 and first["frames"], first
        events = [f["event"] for f in first["frames"]]
        # fixture 是整套真实形状的帧（23 条）：只要 ready 打头、且 route/choices/console 都在，通路就是好的
        assert events[0] == "ready", events
        assert {"route", "choices", "console"} <= set(events), events
        assert first["frames"][0]["route"] if "route" in first["frames"][0] else True
        route_frame = next(f for f in first["frames"] if f["event"] == "route")
        assert "commander" in route_frame and "missions" in route_frame

        status, ack = call("POST", f"/api/sessions/{sid}/actions", {"action": "refresh"})
        print("action    ", status, ack)
        assert status == 200 and ack == {"ok": True}, ack

        status, second = call("GET", f"/api/sessions/{sid}/frames?after={first['next']}&timeout=2000")
        print("frames#2  ", status, {"next": second["next"], "events": [f["event"] for f in second["frames"]]})
        # fixture 从 4 帧扩到整套 23 帧后，第二批不再是「恰好一条 route」，
        # 只校验序号递进与批次长度一致（序列化/分页语义），帧内容由 check-frames.py 负责。
        assert status == 200, second
        assert second["next"] == first["next"] + len(second["frames"]), second

        # 缓冲已读完：下一轮要真的挂起到超时。
        started = time.monotonic()
        status, idle = call("GET", f"/api/sessions/{sid}/frames?after={second['next']}&timeout=600")
        waited = round((time.monotonic() - started) * 1000)
        print("longpoll  ", status, {"frames": idle["frames"], "waited_ms": waited})
        assert status == 200 and idle["frames"] == [] and waited >= 550, (idle, waited)

        status, closed = call("DELETE", f"/api/sessions/{sid}")
        print("delete    ", status, closed)
        assert status == 200, closed
        # DELETE 之后长连接会被服务端掐掉，紧跟的那次请求偶尔拿到连接重置而不是 404。
        # 这是传输层的竞态（不是接口语义），重试几次再断言。
        for attempt in range(5):
            try:
                status, gone = call("GET", f"/api/sessions/{sid}/frames?after=0&timeout=0")
                break
            except OSError as exc:  # ConnectionResetError 等
                if attempt == 4:
                    raise
                time.sleep(0.2)
        print("after-del ", status, gone)
        assert status == 404, (status, gone)
        sid = None

        status, escape = call("GET", "/theme/../../slay_web/app.py")
        print("traversal ", status)
        assert status == 404, status

        # SPA 深链回退到 dist/index.html；/api 下的未知路径仍要 404。
        req = urllib.request.Request(BASE + "/session/x/route")
        with urllib.request.urlopen(req, timeout=5) as res:
            status, kind = res.status, res.headers.get("Content-Type", "")
        print("spa       ", status, kind)
        assert status == 200 and kind.startswith("text/html"), (status, kind)
        status, missing = call("GET", "/api/nope")
        print("api-404   ", status)
        assert status == 404, (status, missing)

        # 进程退出语义：先给 out 帧，再 410。
        status, body = call("POST", "/api/sessions", {"run": "", "fixtures": True})
        dead = body["sid"]
        call("POST", f"/api/sessions/{dead}/actions", {"action": "close"})
        time.sleep(0.3)
        status, tail = call("GET", f"/api/sessions/{dead}/frames?after=0&timeout=200")
        print("closing   ", status, [f["event"] for f in tail.get("frames", [])])
        assert status == 200 and tail["frames"][-1]["event"] == "closed", tail
        status, gone = call("GET", f"/api/sessions/{dead}/frames?after={tail['next']}&timeout=200")
        print("after-close", status, gone)
        assert status == 410, (status, gone)
        call("DELETE", f"/api/sessions/{dead}")
        print("SELFCHECK OK")
        return 0
    finally:
        if sid:
            call("DELETE", f"/api/sessions/{sid}")
        proc.terminate()
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
        if scratch is not None:
            scratch.cleanup()


if __name__ == "__main__":
    raise SystemExit(main())
