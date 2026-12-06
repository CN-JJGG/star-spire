# 星际尖塔 · Star Spire

[Slay the StarCraft] 的战役 Mod 与现代化客户端。客户端已从 Kivy 迁移到 **React + Python(aiohttp)**：
浏览器里跑，`/ws` 一条长连接，面板由后端快照推导；桌面入口用 `msedge --app` 承载。

## 仓库里有什么

| 路径 | 内容 |
| --- | --- |
| `web/frontend` | React 18 + TS strict + Vite 客户端（9 屏 + 开发者房间，中英双语） |
| `web/backend` | aiohttp 服务与动作层（`/ws`、静态站、资源路由、旅程生成与换代） |
| `web/scripts` | 八道门禁：契约 / fixture 真实性 / 文档数字 / 冒烟 / 单测 / 端到端 / 视觉基线 / 可达性 |
| `web/docs` | 迁移、契约、测试、打包、对账（含与作者新版的对账） |
| `session.py`、`slay_*.py` | 战役逻辑与 Archipelago 集成层 |
| `metadata.json` | 弥音启动器战役包元数据（`miyin.format = 3`） |

## 仓库里**没有**什么

**Blizzard 素材不随仓库分发**：`Maps/`、`Mods/`、`Theme/` 的模型与贴图属于暴雪版权内容，
仅用于本地前端开发。要完整运行，需要自备正版《星际争霸 II》与对应的 Mod/地图资产。

`scripts/build_package.py` 会把本机的资产目录与你放进来的这些源码打成可被弥音启动器导入的 `.7z` 战役包。

## 快速开始（开发）

```bash
cd web/frontend && pnpm install && pnpm typecheck
cd web && "Runtime/Python/python.exe" -X utf8 scripts/dev.py --fixtures   # 离线：回放 fixtures
```

门禁与真会话玩法见 [`web/docs/testing.md`](web/docs/testing.md)，交接状态见 [`web/docs/HANDOFF.md`](web/docs/HANDOFF.md)。

## 许可

代码以 **MIT** 发布，见 [LICENSE](LICENSE)。上游 Archipelago 为 MIT；星际争霸 II 及其素材版权归 Blizzard Entertainment 所有，
本仓库不分发这些素材。
