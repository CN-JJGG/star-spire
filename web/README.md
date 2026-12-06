# web/ —— 星际尖塔 React 前端 + Python 后端

把桌面客户端从 Kivy 迁到 WebView(React)，**游戏逻辑一行不动**。

```
SC2 地图(Galaxy) ⇄ SC2 API ⇄ session.py ──JSON Lines──▶ slay_web/{session_proc,fixtures}.py
                                                                  │ WebSocket
                                                          web/frontend (React 18)
```

## 跑起来

```bash
# 1) 后端（离线模式：回放 frontend/src/fixtures/*.json，不需要存档/不需 SC2）
python web/scripts/dev.py --fixtures

# 2) 前端（另一个终端）
pnpm --dir web/frontend dev          # http://127.0.0.1:5184
# 没有后端时也可以：pnpm --dir web/frontend dev:fixtures

# 真实会话（会启动 SC2）
python web/scripts/dev.py --run "Runtime/Archipelago/SlayTheStarCraftPlayers/<存档>"

# 桌面窗口（取代原来的 .NET 外壳）：起后端 + 开 Chrome/Edge --app 窗口，关窗口即收后端
python web/scripts/launch.py --fixtures
python web/scripts/launch.py --self-check    # 不开窗口，只验证后端可连（CI 用）
```

进程谁等谁、单实例、回退路径见 `docs/host.md`。

生产：`pnpm --dir web/frontend build` 后由 `slay_web.server` 直接托管 `dist/` 与
`/assets`(slay_assets) / `/fonts`(slay_fonts) / `/stage`(Theme/Commanders)。

## 门禁（与启动器前端 CI 同一套步骤）

```bash
pnpm --dir web/frontend build      # tsc --noEmit + vite build
python web/scripts/check-protocol.py   # session.py 的 emit/action ↔ protocol/*.ts
python web/scripts/smoke.py            # WS 帧序列 ready→route→shop→briefing
python web/scripts/check-file-size.py  # 行数告警（不拦路）
```

## 不变量

- **快照权威**：后端每次推全量，前端只重建；不做乐观更新。
- **一次性 token**：`buy`/`use_material`/`shop_service` 都带 token，界面必须用后端给的。
- **战斗锁**：`route.running` 为真时商店/设施/存档只读。
- **不改协议语义**：新增字段可以，改名字之前先改 `check-protocol.py` 的白名单并在 PR 里说明。
