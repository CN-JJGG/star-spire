# server —— 星际尖塔 HTTP 后端

把 `session.py` 的 **JSON Lines** 原样搬到 HTTP 上（PORT-CONTRACT §2）。帧、动作、字段名一个都不改，只换传输层。

```
server/
├── slay_web/
│   ├── __main__.py     python -m slay_web [--fixtures] [--host 127.0.0.1] [--port 8770]
│   ├── app.py          aiohttp 路由、长轮询、静态托管（含路径穿越拦截）
│   ├── session.py      会话：子进程 + 每会话帧缓冲（上限 5000，丢最旧、seq 不回退）
│   ├── process.py      起 session.py / generate.py（根目录脚本走 runpy 引导），环境变量照 CampaignRuntime.Start()
│   ├── store.py        旅程列表（CampaignRuntime.Saves）、存档槽、Config/*.json、安装探测
│   ├── layout.py       目录约定（SLAY_PORTABLE_ROOT、apps/web/dist、public/theme|assets）
│   └── fixtures/session.jsonl   离线回放帧（--fixtures 用，供前端联调）
├── selfcheck.py        自检：起服务 → health → 开会话 → 拉两帧 → 动作 → 长轮询 → 410 → DELETE → 穿越
└── README.md
```

## 快速开始

```bash
cd server
python -m slay_web --fixtures                  # 不连 SC2，/api/health 与 /api/sessions 都能用
python selfcheck.py                            # 自检（全绿打印 SELFCHECK OK）
python -m slay_web                             # 真会话：用仓库自带的 ../runtime/，无需任何安装
```

根目录（与 `CampaignRuntime.Root` 同构：`Runtime/Archipelago`、`Runs/`、`Config/`）的查找顺序：
`SLAY_PORTABLE_ROOT` → `../runtime/`（完整时）→ `../_素材库` → 本机已装的完整副本。
Python 优先用 `SLAY_PYTHON`，其次 `<root>/Runtime/Python/python.exe`，都没有就用当前解释器。

## 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `{ok, version, fixtures, sessions}` |
| POST | `/api/sessions` | body `{run, slot?, fixtures?}` → `{sid, port}`；`--fixtures` 或 `fixtures:true` 时不起 SC2 |
| GET | `/api/sessions/{sid}/frames?after=&timeout=` | 长轮询，`{next, frames[]}`；timeout 默认 20000，上限 25000 |
| POST | `/api/sessions/{sid}/actions` | body 是一个动作对象 → `{ok:true}` |
| DELETE | `/api/sessions/{sid}` | 发 `{"action":"close"}` 等 2 秒，不走就终止进程 |
| GET | `/api/journeys` | `{items:[…]}`，同 `CampaignRuntime.Saves()` |
| POST | `/api/journeys` | body 是 generate.py 的 setup 请求 → `{id}`（stdout 最后一行） |
| GET | `/api/journeys/{id}/slots` | 存档槽（`checkpoints/*/slot.json`） |
| GET/PUT | `/api/config/{file}` | `Config/<file>.json`，只认 slay_display / slay_language / slay_install / slay_hotkeys |
| GET | `/api/install` | 安装目录探测（同 `CampaignRuntime.GameDirectory`） |
| GET | `/`、`/static/*` | `apps/web/dist`（`SLAY_DIST` 可覆盖） |
| GET | 其它非 `/api`、`/static`、`/theme`、`/assets` 路径 | SPA 回退到 `dist/index.html`（200），供 BrowserRouter 深链 |
| GET | `/theme/*`、`/assets/*` | `apps/web/public/theme`、`apps/web/public/assets` |

- JSON 响应统一 `Cache-Control: no-store`；图片/音频/glb/字体不设。MIME 按扩展名查表（`.glb` 是 `model/gltf-binary`）。
- 会话进程退出：`/frames` 最后一轮交出 `{event:"closed", code:n}`，之后返回 **410**。
- 帧缓冲 5000 帧；超了丢最旧，但 `next` 只增不减——`after` 落在丢弃区之前时从最早的帧开始补。
- session.py 的 **stdout 是协议**（一行一个 JSON），**stderr 是日志**，日志会被包成 `{"event":"console"}` 帧。

## 环境变量（`process.environment`，照 CampaignRuntime.Start）

`SLAY_PORTABLE_ROOT` `SLAY_LAUNCHER_MODE=1` `SKIP_REQUIREMENTS_UPDATE=1` `SLAY_MANAGED_SC2_DATA=1`
`KIVY_HOME=<root>/Runtime/KivyHome` `SC2PATH=<探测到的安装目录>` `PYTHONIOENCODING=utf-8`，
另有会话时追加 `SLAY_DESKTOP_RUN=<root>/Runs/<id>`。

## 安全

`/`、`/static/`、`/theme/`、`/assets/` 四条静态路由都把路径 `resolve()` 后要求仍在根目录之内，
`..`、URL 编码的 `%2f`、Windows 反斜杠都拦；只绑 `127.0.0.1`。
