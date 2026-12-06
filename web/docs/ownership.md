# 目录归属（并行开发时不许越界）

| 目录 | 归属 | 允许改 |
|---|---|---|
| `frontend/src/protocol/**` | 集成方 | 只能集成方改（契约） |
| `frontend/src/session/**` | 集成方 | 只能集成方改（连接/状态） |
| `frontend/src/ui/**`, `styles/**` | 集成方 | 只能集成方改（原语/令牌）。`ui/blocks.tsx` 是屏幕级共享控件，屏里必须复用 |
| `frontend/src/fixtures/**` | 集成方 | 加帧可以，改字段要先同步契约 |
| `frontend/src/screens/home|route/**` | 工作流 A | 只在这里写 |
| `frontend/src/screens/shop|inventory|console/**` | 工作流 B | 只在这里写 |
| `frontend/src/screens/facility/**` | 工作流 C | 只在这里写 |
| `frontend/src/screens/story/**` | 工作流 D | 只在这里写 |
| `frontend/src/screens/setup|settings/**` | 工作流 E | 只在这里写 |
| `backend/**`, `scripts/**` | 集成方 | 只能集成方改 |

每个屏目录导出一个 `index.ts`，集成方负责在 `App.tsx` 里挂载。
屏幕之间不互相 import；共享的东西只走 `ui/`、`protocol/`、`session/`。
