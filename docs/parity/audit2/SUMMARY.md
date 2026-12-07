# 20 份一致性审计（audit2）索引

> 每个代理只读、只对比基线（`../基线源代码/Desktop`）与移植实现，报告里每条都要求写明
> 「前端 file:line ↔ 基线 file:line ↔ 应该是什么」。这里是索引，细节看各分册。

| # | 区域 | 报告 | 严重 | 一句话 |
|---|---|---|---|---|
| 01 | home | [01-home.md](01-home.md) | 4 | MenuPlate 完全没移植；按钮前景色用了 MenuLink 的色而非 FactionAccent |
| 02 | setup-lobby | [02-setup-lobby.md](02-setup-lobby.md) | 3 | 8 位 ARGB 直抄成 CSS；1120×746 缩放没做；遗物浮窗缺失 |
| 03 | setup-flow | [03-setup-flow.md](03-setup-flow.md) | 3 | 同上三处红膜色值；遗物/单位详情浮窗缺失；3D 舞台无失败兜底 |
| 04 | saves | [04-saves.md](04-saves.md) | 6 | 槽位路由未注册；槽位从不进入会话；手动存档弹窗无渲染者 |
| 05 | settings | [05-settings.md](05-settings.md) | 5 | 安装目录链路整段断（读→校验→写盘）；旅程内无设置入口；Esc 抢在浮层之前 |
| 06 | console | [06-console.md](06-console.md) | 12 | 控制台/资料库应是浮窗却做成整屏路由；wiki 兜底与基线相反 |
| 07 | route-chart | [07-route-chart.md](07-route-chart.md) | 3 | 滚轮方向反了；running 把平移/缩放一起锁死；自由选关过滤后不重置选中 |
| 08 | route-node | [08-route-node.md](08-route-node.md) | 0 | 几何与六色全对；锁节点无提示、提示皮写死 terran、点击无一次性锁 |
| 09 | route-hud | [09-route-hud.md](09-route-hud.md) | 3 | 设置/资料/静音三入口永久禁用；54 顶栏只在星图与剧情；按钮皮肤用错 |
| 10 | story-encounter | [10-story-encounter.md](10-story-encounter.md) | 2 | 「查看航线/返回事件」做反且隐藏后消失；事件不再是星图叠层 |
| 11 | story-briefing | [11-story-briefing.md](11-story-briefing.md) | 2 | 简报不是全窗模态；战斗锁 deck.SetBattle 没接线 |
| 12 | story-rewards | [12-story-rewards.md](12-story-rewards.md) | 3 | 卡片期间没收起 Route；collect 被改写 choose；缺一帧一命令的锁 |
| 13 | shop-market | [13-shop-market.md](13-shop-market.md) | 1 | 没有 RaceDock 出不去；器官卡多出锁定钮；FitTechCards 基准宽度取错 |
| 14 | shop-developer | [14-shop-developer.md](14-shop-developer.md) | 0 | ComboBox 被换成 7 个页签；单行 TextBox 变 Textarea（回车致搜索为空） |
| 15 | inventory | [15-inventory.md](15-inventory.md) | 2 | 无 RaceDock/顶栏；有缓存帧时进屏不再请求 |
| 16 | facility-core | [16-facility-core.md](16-facility-core.md) | 3 | 无 RaceDock；德哈卡改成独立路由无出口；94px 头部立绘裁剪容器未定位 |
| 17 | facility-others | [17-facility-others.md](17-facility-others.md) | 2 | 无顶栏/底座却空出 54px；德哈卡用 replace 顶掉图层；FactionButton 都先播 Navigation |
| 18 | mengsk | [18-mengsk.md](18-mengsk.md) | 3 | 页签不由帧驱动；底部只剩两枚假钮；帧→面板映射从未接线 |
| 19 | primal | [19-primal.md](19-primal.md) | 2 | 3D 预览用相对路径永远载不进；腔体没让出 54px；按钮被 Fluent 96px 撑宽 |
| 20 | routing | [20-routing.md](20-routing.md) | 7 | 帧路由取错帧；briefing 帧无人消费；读档槽位未交接 |

## 跨屏共性（多个报告指向同一条）

1. **54 顶栏 + 51 RaceDock 只在星图/剧情** → 其余旅程屏进得去出不来（09/13/15/16/17/18/19/20）。
   已用 `shell/SessionChrome` 提升为全局外框。
2. **8 位色值按 WPF ARGB 直抄** → CSS 读成 RGBA，全屏泛红（02/03，实测 29 个唯一值）。
3. **控制器/提示/页签皮肤**：默认 Button 被 BlueAction 顶替（09/13/14）；提示框写死 `tooltip-lobby`（08/15）。
4. **浮窗语义**：控制台/资料库/简报被做成整屏路由（06/11/20）。
5. **一次一帧命令的锁**：多个屏缺 busy，连点会重复发 action（08/12/14）。
