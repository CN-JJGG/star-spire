# 交接文档（HANDOFF）—— 2026-12-06 收尾

> 迁移主体完成；本轮目标是「分步提交 + 完全验证 + 补完缺失」。仓库有 45 个本地提交，工作区干净。

## 1. 门禁（最近一次全绿，均单跑）

| 门禁 | 结果 |
|---|---|
| `pnpm -C web/frontend typecheck` / `build` | ✅ |
| `check-protocol.py` | ✅ 16 events / 53 actions 四方对齐 |
| `check-fixtures.py`（含 `--selftest`） | ✅ `FIXTURES_OK` |
| `check-docs.py` | ✅ `DOCS_OK` |
| `smoke.py` | ✅ ready→route→shop→briefing |
| `unittest discover -s web/tests` | ✅ **189 条** |
| `acceptance.py` | ✅ **5/5**（53 action：接线 49 / 白名单 4 / 未处理 0） |
| `e2e.py` | ✅ **15/15** |
| `baseline.py --check` | ✅ **10/10** |
| `kivy_reachability.py --actions` | ✅ `ACTIONS_KIVY_FREE` |

**两条操作纪律**（都踩过）：
1. `baseline.py --update` 与 `e2e.py` **不能同程序跑**（前者连开 10 个 Chrome，会抢资源让 e2e 假红）。
2. 用 `frontend/dist` 跑任何脚本前先 `pnpm -C web/frontend build`，否则是旧产物假红（我遇到过一次）。

## 2. 本轮补完的（都有 Kivy 行号与 CDP/截图）

- 旅程生成/读档/关闭（真生成 5s、会话换代、`close_run` 软关闭不删存档）
- 创建页六项选项 + 随机命名；选择页指挥官卡 + 全屏立绘 + 「确认 · 开始旅程」
- 星图：锁定节点原因卡、迷雾拦截、HUD 直开装备详情、右键直启、tooltip 8 处 markup
- 商店/仓库：视图切换、持有·等级·来源（同一份 `holding_text`）、分解、冒险总结真帧
- 进化腔：拖拽换槽/右键清槽/基因链/DNA 拖动/动画/幼体↔巨兽/德哈卡指挥官卡
- 外壳：Esc 三层、事件效果面板、error 正文、热键从设置生效、BGM、练习模式

## 3. 仍然缺的（可做，未做）

1. `launch` 遮罩的阶段帧（后端缺“游戏已连上”状态）
2. 英文单复数（「1 items」）
3. 窄屏另一套排布（Kivy 有，我们只到“不破版”）
4. `background_<theme>.png` 未用（立绘已盖满右侧）
5. 真机全链路（没有存档、没跑通 `--record`，所有“真帧”结论仍来自源码 + L2 + fixture）

## 4. 下一轮建议

```bash
cd web
PYTHONUTF8=1 ../Runtime/Python/python.exe -X utf8 -m unittest discover -s tests
../Runtime/Python/python.exe -X utf8 scripts/e2e.py          # 单独跑
../Runtime/Python/python.exe -X utf8 scripts/baseline.py --check
```

拿到真存档后：`dev.py --run "<存档>" --record web/_captures/x`，用真帧替换手写 fixture（今天已出现 6 次 fixture 与真机不符的教训）。## 5. 作者 1.3.0 移植（2026-12-06 晚）

| 项 | 结果 |
|---|---|
| 作者新增文件（不含 logs） | 447 → 已进 **446**，剩下 1 个 `slay_primal_desktop.py` 是主动退役的 Kivy 入口 |
| 作者改过的 32 个文件 | 全部合并；`slay_imperial.py` 是唯一“两边都改”的文件，作者 4 个修改块逐块在位 |
| 漏合审计 | **0**（三方 sha256 + 行级块校验，见审计报告） |
| 帝国阵营 | 133 个资产（90 MB）+ 10 件物品进商店帧 |
| boss 变异 Omen | 15 个文件；`native_files` 打 13 个（含 `APLastBastion.galaxy`）；组扫描改为白名单+目录 |
| 虚空诅咒 | 新参数 `act/adaptive` 随 `SpireVoidCurse.galaxy` 一起同步；无 UI 面（Kivy 也没有） |
| Wiki | 1095 文件与作者逐字节相同；`/wiki` 的 403 修好 |
| 图标 404 | 归一抽成 `assets_url.py`，覆盖 shop/inventory/facility/route/briefing/event_detail/赠礼/primal；fixture 洗值 |

**仍无法显示**：`/assets` 只挂 `slay_assets`，`slay_stukov_heart`、`slay_protoss_expansion` 的 62 个图标需要新静态路由；
`briefing.events` 里两个写死的图标名在 `slay_assets` 下不存在（内容 bug）。

**下一步**：前端美化（此时移植已封版，基线 10/10 是干净起点）。SLAYEOF
echo appended
