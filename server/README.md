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
│   ├── layout.py       目录约定（SLAY_PORTABLE_ROOT、apps/web/dist、运行时主题和图集）
│   └── fixtures/session.jsonl   离线回放帧（--fixtures 用，供前端联调）
├── selfcheck.py        自检：起服务 → health → 开会话 → 拉两帧 → 动作 → 长轮询 → 410 → DELETE → 穿越
├── test_difficulties.py 自定义难度 HTTP 导入导出测试
└── README.md
```

## 快速开始

```bash
cd server
python -m slay_web --fixtures                  # 不连 SC2，/api/health 与 /api/sessions 都能用
python selfcheck.py                            # 自检（全绿打印 SELFCHECK OK）
python -m unittest test_difficulties           # 自定义难度接口测试
python -m slay_web                             # 真会话：用仓库自带的 ../runtime/，无需任何安装
```

根目录（与 `CampaignRuntime.Root` 同构：`Runtime/Archipelago`、`Saves/`、`Config/`）的查找顺序：
`SLAY_PORTABLE_ROOT` 显式覆盖，否则使用仓库自带的 `../runtime/`。
Python 优先用 `SLAY_PYTHON`，其次 `<root>/Runtime/Python/python.exe`，都没有就用当前解释器。

## 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `{ok, version, fixtures, sessions, pid}` |
| GET | `/api/sessions/active` | `{run, slot}`：后端当前已打开的存档（新前端启动时据此直接进入存档页面），没有则 `run` 为 `null` |
| POST | `/api/sessions` | body `{run, slot?, fixtures?}` → `{sid, port}`；`--fixtures` 或 `fixtures:true` 时不起 SC2。同一存档已有会话时，相同续接键复用现有会话，新窗口直接接管（旧窗口的后续请求返回 409 `SESSION_SUPERSEDED`） |
| GET | `/api/sessions/{sid}/frames?after=&timeout=` | 长轮询，`{next, frames[]}`；timeout 默认 20000，上限 25000。`after=0` 的新连接直接返回当前状态快照（每种事件最近一帧，不含提示、结算等瞬时帧） |
| POST | `/api/sessions/{sid}/actions` | body 是一个动作对象 → `{ok:true}` |
| DELETE | `/api/sessions/{sid}` | 发 `{"action":"close"}`，正常退出预算 120 秒，超时强制收尾并返回 504 |
| GET | `/api/progression` | `{clears, cleared, unlocked}`：各主线指挥官通关一周目的次数与由此解锁的指挥官（雷诺默认，之后依次解锁凯瑞甘 / 阿塔尼斯 / 蒙斯克） |
| GET | `/api/journeys` | `{items:[…]}`，同 `CampaignRuntime.Saves()` |
| POST | `/api/journeys` | body 是 generate.py 的 setup 请求 → `{id}`（stdout 最后一行）；未解锁的主线指挥官回 403 `COMMANDER_LOCKED` |
| GET | `/api/journeys/{id}/slots` | 存档槽（`checkpoints/*/slot.json`） |
| POST | `/api/journeys/import` | 请求体为 `application/zip`（最大 64 MiB）；成功 201，返回旅程摘要 |
| GET | `/api/journeys/{id}/export` | 下载当前旅程与所属分档的 ZIP |
| PATCH | `/api/journeys/{id}` | JSON `{ "name": "新名称" }`；只改显示名，保留 ID |
| DELETE | `/api/journeys/{id}` | 删除整个旅程及其分档；成功 204 |
| GET/PUT | `/api/config/{file}` | `Config/<file>.json`，包括 `desktop_profile` 和 `desktop-difficulties`。难度预设的 GET 返回 `{items}`，PUT 保留整表替换语义 |
| PUT | `/api/difficulties/preset` | 保存单条自定义预设，按模式和名称更新 |
| POST | `/api/difficulties/resolve` | 计算指定难度的生效值和可保存的覆盖值 |
| POST | `/api/difficulties/import` | 上传 JSON，合并自定义预设 |
| GET | `/api/difficulties/export` | 下载全部或指定的自定义预设 JSON |
| GET | `/api/install` | 安装目录探测（同 `CampaignRuntime.GameDirectory`） |
| GET | `/`、`/static/*` | `apps/web/dist`（`SLAY_DIST` 可覆盖） |
| GET | 其它非 `/api`、`/static`、`/theme`、`/assets` 路径 | SPA 回退到 `dist/index.html`（200），供 BrowserRouter 深链 |
| GET | `/theme/*`、`/assets/*` | `<安装根>/Theme`、`<安装根>/Runtime/Archipelago/slay_assets` |

会话请求（frames、actions、DELETE）携带 `X-Session-Resume-Key` 时须与会话当前续接键一致，否则返回 409 `SESSION_SUPERSEDED`。

- 浏览器按标签页和旅程在 `sessionStorage` 保存随机的 32 位小写十六进制键，打开会话时通过 `X-Session-Resume-Key` 提交。活跃旅程收到原键和原 `slot`（也可省略 `slot`）时返回原 `sid`。首次打开未收到回复时，可用原键和原分档重试。确认打开后的刷新省略 `slot`，这样服务端重启后也会从主档继续。
- 明确重读分档时，先等待旧会话关闭，再用新键和所选 `slot` 打开。真实旅程已有会话且分档兼容时，新窗口直接接管现有会话，旧窗口后续请求返回 `409 SESSION_SUPERSEDED`；分档不兼容、会话正在关闭或 fixture 模式不一致时仍返回 `409 SAVE_BUSY`。旧客户端仍可省略键打开空闲旅程。无键的 fixture 回放保留独立实例。
- 成功打开或续接、读取帧和提交动作都会刷新活跃时间。服务端每 10 秒检查一次，挂起的长轮询受保护。最后一次客户端活动满 120 秒后，服务端发出正常的 `close` 动作，等待进程写完存档并退出，再释放旅程。
- JSON 响应统一 `Cache-Control: no-store`；图片/音频/glb/字体不设。MIME 按扩展名查表（`.glb` 是 `model/gltf-binary`）。
- 会话进程退出：`/frames` 最后一轮交出 `{event:"closed", code:n}`，之后返回 **410**。
- 帧缓冲 5000 帧；超了丢最旧，但 `next` 只增不减——`after` 落在丢弃区之前时从最早的帧开始补。
- session.py 的 **stdout 是协议**（一行一个 JSON），**stderr 是日志**，日志会被包成 `{"event":"console"}` 帧。

## 存档目录与管理

旅程位于 `<运行时根>/Saves/<id>/`，分档在其 `checkpoints/` 下。旧 `Runs/` 不扫描、不迁移、不删除。导入只接受本版导出的存档包，不覆盖同 ID 存档。正在使用的旅程不能导出、重命名或删除（409）；删除前请先导出所需备份。

## Web 自定义难度预设

导出文件使用 UTF-8 JSON，文件名为 `star-spire-difficulties.json`。单条与批量导出共用同一种格式。

```json
{
  "format": "star-spire-custom-difficulties",
  "version": 1,
  "items": [
    {
      "Name": "星区自定义",
      "Mode": "expedition",
      "Index": 2,
      "Data": {
        "difficulty": "hard",
        "starting_credits": 800,
        "victory_credit_reward_multiplier": 1.25,
        "act_mutations_1": 1
      }
    }
  ]
}
```

- `Mode` 必填，接受 `expedition`（冒险）、`adventure`（标准）、`endless`（无尽）。目前 Web 指挥官页开放冒险和标准两种模式。
- `Index` 为内置档下标，从 0 到 4 依次是休闲、简单、标准、困难、残酷。`Name` 去除首尾空白后须为 1–100 个 Unicode 码点，不能使用内置档名称或包含控制字符。
- `Data.difficulty` 必填，接受 `easy`、`medium`、`hard`、`brutal`。其余字段可省略，由选定内置档或旅程生成器提供默认值。

| `Data` 可选字段 | 适用模式 | 取值 |
|---|---|---|
| `victory_credit_reward_multiplier`、`mutation_frequency`、`blessing_frequency` | 全部 | 0–1000000 的有限数值 |
| `starting_credits`、`item_credit_reward` | 全部 | 0–1000000 的整数 |
| `developer_mode`、`developer_events_enabled`、`developer_skip_battles`、`developer_free_select` | 全部 | 布尔值 |
| `act_mutations_1` 至 `act_mutations_4`、`act_blessings_1` 至 `act_blessings_4` | 冒险 | 0–20 的整数 |
| `mutation_quality`、`blessing_quality` | 冒险 | 0–5 的整数 |
| `minimum_mutators`、`minimum_blessings` | 标准、无尽 | 0–20 的整数 |

### Web 编辑器接入

1. 用 `GET /api/config/desktop-difficulties` 读取原始 `items`。选择预设后，以 JSON 向 `POST /api/difficulties/resolve` 提交 `{Mode, Index, Data}`。选中内置档时省略 `Data`。响应为 `{data, values}`，`values` 按运行时生成规则计算，用于显示。冒险模式的分区数值是普通战斗的基础数量。显式设置的分区数量直接作为该区的基础数量，其余分区仍按底档和倍率计算。
2. 保存时以返回的 `data` 为底，仅覆盖用户编辑过的字段。把结果作为 `Data`，随 `Name`、`Mode` 和 `Index` 一起提交到 `PUT /api/difficulties/preset`。这会保留已有的隐含默认值和表单未显示的倍率。复制内置冒险档时，`data` 带有对应的分区基础数量，以保留原档的难度曲线。
3. 保存按 `(Mode, Name)` 新增或替换一条，成功时返回 `{items, added, updated, unchanged}`。用返回的 `items` 刷新列表。若返回校验或写入错误，保留表单并展示错误。选择自定义预设开始旅程时，从保存后的条目取 `Mode`、`Index` 和 `Data`，分别作为 `POST /api/journeys` 的 `mode`、`preset` 和 `custom`。

### 导入与导出

上传使用 `Content-Type: application/json`，请求体为上面的带版本 JSON 文件内容。文件上限为 512 KiB，每个列表最多保存 256 条。接口按 `(Mode, Name)` 合并到 `Config/desktop-difficulties.json`。内容相同计入 `unchanged`。同名且内容不同返回 `409 DIFFICULTY_CONFLICT`，并附 `conflicts: [{Name, Mode}]`。整批文件在全部通过校验后原子写入。明确选择覆盖时，带 `?overwrite=true` 重发同一文件。成功返回合并后的 `{items, added, updated, unchanged}`，可直接刷新指挥官页预设列表。

导出默认包含所有已保存的自定义预设。传入经 URL 编码的 `mode` 和 `name` 可下载单条。导出使用 `Content-Disposition: attachment`。无效文件返回 `400`，超过大小上限返回 `413`，非 JSON 类型返回 `415`，指定的预设不存在返回 `404`。

## 环境变量（`process.environment`，照 CampaignRuntime.Start）

`SLAY_PORTABLE_ROOT` `SLAY_DATA_DIR=<数据根>` `SLAY_LAUNCHER_MODE=1` `SKIP_REQUIREMENTS_UPDATE=1` `SLAY_MANAGED_SC2_DATA=1`
`SC2PATH=<探测到的安装目录>` `PYTHONIOENCODING=utf-8`，
会话以 `<数据根>/Saves/<id>` 作为启动参数，并将该路径传给群岛运行时。

## 安全

`/`、`/static/`、`/theme/`、`/assets/` 四条静态路由都把路径 `resolve()` 后要求仍在根目录之内，
`..`、URL 编码的 `%2f`、Windows 反斜杠都拦；只绑 `127.0.0.1`。
