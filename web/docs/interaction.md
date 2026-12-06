# 交互约定（滚轮缩放 / 拖拽平移 / 边缘渐隐）

滚动条在全站被隐藏（`src/styles/base.css`），内容靠**拖拽平移**和**滚轮 / 键盘**移动。
本文是这套交互的约定与实现说明；改 `ui/pan.ts` / `ui/pan.css` / `styles/base.css` 时同步改这里。

## 1. 用户能依赖什么

| 操作 | 结果 |
|---|---|
| 在可滚动区域按住左键拖动 | 内容跟手平移（滚动条方向的反向位移）；拖过 4px 后这次手势**不再触发**任何点击 |
| 在星图视口滚轮向上 / 向下 | 缩放 ×1.12 / ÷1.12，范围 0.05–1.5，百分比显示在「滚轮缩放 · 拖拽平移」右侧 |
| 滚轮缩放时的指针位置 | 指针下的那一点在缩放前后**不动**（以指针为锚点），不必先把鼠标对准节点 |
| PageDown / PageUp / Home / End / 方向键 | 浏览器原生滚动：先在容器里点一下（不用点控件），再按键即可；隐藏滚动条不影响 |
| 触屏 | 不接管，保留原生拖动/惯性；`pointerType === "touch"` 的指针一律不进平移 |
| 在 `<input>` `<textarea>` `<select>` 上按下拖动 | 操作控件本身，不平移画布（滑杆、下拉、文本选择都还能用） |
| 拖到窗口外松手 / 切走窗口 | 平移状态一定收尾（cursor 复原、`is-panning` 摘掉），不会卡住 |

热键（外壳 `App` 注册，弹窗打开时不响应）：

| 键 | 行为 |
|---|---|
| F10 | 打开 / 收起控制台（底部日志条） |
| F2 / F3 | 背包 / 商店 |
| Esc | 关闭当前弹窗（`Sheet`、帮助、事件选项各自监听）；设置页的热键录制里 Esc 是「菜单键」 |

焦点：弹窗打开时焦点进弹窗、Tab 只在弹窗内循环、关闭后还原（`App` 的模态焦点逻辑）；
可聚焦控件用 `:focus-visible` 画描边，鼠标操作不出描边。

## 2. 边缘渐隐（滚动条没了，还得看得出"还有内容"）

可滚动容器由 `ui/pan.ts` 挂状态类，样式在 `ui/pan.css`（纯 CSS，不插 DOM 节点）：

| 类 | 含义 |
|---|---|
| `.is-scrollable-top` | 上面还有内容（`scrollTop > 1`） |
| `.is-scrollable-bottom` | 下面还有内容（`scrollTop < max - 1`） |

两个类都挂时上下两条都有渐隐；到底 / 到顶就摘掉对应的那条 —— 滚动条隐藏后这就是唯一的"还有内容"提示。
实现用 `mask-image`：遮罩挂在容器自己的盒子上、**不随内容滚动**，所以边缘永远在可视区边上，
也不用多一层需要同步滚动的覆盖元素。容器内容变化（换页、日志追加）由 `MutationObserver` 重扫。

> 渐隐只做纵向。横向溢出的容器（星图物资条 `.route-gear__bank`）仍只能滚轮 / 拖拽，没有提示。

## 3. 实现原理

`installDragPan()` 在 `App` 里装一次，返回清理函数（StrictMode 双挂载安全）。
为什么做成全局：待迁移的屏由不同人 / 代理维护，任何新加的 `overflow: auto` 容器自动获得同样手感，
不用逐个屏接线 —— 包括共享区块 `ui/blocks` 的 `.block-grid`（`overflow: auto; min-height: 0`），
商店 / 仓库迁过去后不需要为平移做任何额外接线。

拖动流程（`ui/pan.ts`，window 级监听）：

1. `pointerdown`（捕获阶段）：左键、非 `touch`、目标不在 `input/textarea/select/option/[contenteditable]` 里，
   就沿祖先链找第一个"真的溢出且 `overflow: auto|scroll`"的容器，记住起点与 `scrollLeft/scrollTop`。
2. `pointermove`：位移超过 4px 才进入拖动；**进入拖动的那一刻才 `setPointerCapture`**。
   先捕获会把之后 click 的目标改成容器，普通点击就选不中节点了，所以捕获必须晚于阈值。
   捕获之后指针移出窗口，`pointerup` 仍会回到该容器。
3. 位移直接写 `scrollLeft = 起点 - dx`，并 `preventDefault()`（拖动期间不选字）。
4. 收尾：`pointerup` / `pointercancel` / `lostpointercapture` / `dragstart` / `blur` 都走同一个 `finish()`，
   它是幂等的（先清状态再释放捕获，重入时直接返回）。
   拖过的那一次 `click` 在捕获阶段被吞掉（`once` + 下一轮事件循环移除），
   所以「拖星图」不会顺手选中节点；没拖动时 click 原样放行。

滚轮缩放**不在这里**：星图的最大缩放、锚点公式与百分比显示都在 `screens/route/Route.tsx`
（原生 `wheel` 监听，React 的 `onWheel` 是被动的、`preventDefault` 不生效）。
本模块只负责"拖"，不改滚轮。

React 会重渲容器（星图切缩放、控制台追加日志）：`className` 属性没变时 React 不覆盖外部加的类；
元素真被替换时 `lostpointercapture` 收掉拖动状态，`MutationObserver` 重算渐隐。

## 4. 已知限制

- **横向渐隐**没做（见上）。
- **真实"窗口外松手"**靠 `setPointerCapture` + `blur` 兜底：headless 里能验证"拖出容器后在 HUD 上松手"与
  "捕获被浏览器收回"，操作系统级鼠标移出窗口只能靠捕获语义保证。
  Chrome 的 `lostpointercapture` 会延迟到下一个指针事件才派发（`finish` 幂等，不影响结果）。
- **面板（Sheet）里的网格在矮窗口下滚不起来** —— 不是 pan 的问题，是布局没有可收缩的约束：
  `.sheet__body` 只有一行 auto 行，行高取 max-content，面板被撑到内容高度（实测 1600×900 下
  `.sheet__body` 524 高、`.shop` 841 高）后被 sheet 裁掉，里面的 `overflow:auto` 永远不触发。
  探针逐条试过（窗口 1200×560、商店补到 8 张卡）：
  - 给 `.sheet__body` 补 `grid-template-rows: minmax(0, 1fr)`（`ui/ui.css`）→ 仓库网格可滚 **198px**，拖拽 / PageDown 正常；
  - 商店还需要屏内那一层可收缩（`.shop__center { min-height: 0 }` + `.shop__body { grid-template-rows: minmax(0, 1fr) }`
    + `.shop { min-height: 0 }`）→ 可滚 **319px**。
  这两条都在本次禁改范围（`ui/ui.css`、`screens/**`），只作为结论交回；pan 本身对"能滚的容器"已经工作。
- **阈值吞 click**：拖动过 4px 的那次手势不会有任何点击落到下面的节点/按钮（这是有意的）；
  想"点"就按下-松开，不要拖。
- **无惯性**：松手即停，不做 fling；触屏的原生惯性不受影响。
- **`mask-image`** 需要 Chromium 120+；更老的内核只是没有渐隐，其他交互不受影响。
- 触摸板的**双指缩放（pinch）**没有接，星图缩放只认滚轮 / 触控板滚动。
- headless 里 `Input.synthesizeScrollGesture`（mouse 与 touch 两种）都不产生滚动，所以"触屏原生滚动"只能验证到
  "没有被我们拦下"（`is-panning` 从不出现），真机惯性仍待手测。

## 5. 验证方式（真事件，不是模拟调用）

CDP 探针（headless Chrome + `Input.dispatchMouseEvent` / `dispatchTouchEvent` / `dispatchKeyEvent`）：
`.tmp-pan-interaction/probe.py`（一次性脚本，不随仓库保留；要留就挪到 `web/scripts/`）。

```bash
# 在项目根
"Runtime/Python/python.exe" -X utf8 .tmp-pan-interaction/probe.py --dist web/frontend/dist-pan
```

最近一次（37/37 通过，窗口 1600×900；缩放锚点与画布拖拽用 800×800 视口，让星图两轴都溢出；
面板交互用 1200×560）：

| 检查 | 实测 |
|---|---|
| 滚轮缩放 | 100% → 上滚 112% → 下滚 100% → 再下滚 89% |
| 缩放锚点（节点中心） | 放大漂移 dx=+0.0 dy=−0.1px；缩小漂移 dx=+0.0 dy=+0.1px（容差 2px） |
| 拖画布空白处 | scrollLeft 75→15，scrollTop 227→167（各 −60），发出的动作 `[]` |
| 从节点上拖 | scrollLeft 75→145，scrollTop 114→184，动作 `[]` |
| 不拖动单击节点 | 动作 `["select"]`（阈值没有把点击写死成永远吞掉） |
| 商店网格 | 拖拽 +120px、PageDown +59px（需上面的 `.sheet__body` + 屏内 `min-height` 修复） |
| 仓库网格（共享 `CardGrid`） | 拖拽 +120px、PageDown +41px（只需 `.sheet__body` 那条修复） |
| 控制台日志 | 拖拽 +120px、PageDown +26px |
| 设置内容区 | 拖拽 +49px、PageDown +10px |
| `<select>` 上拖动 | scrollTop 0→0（不动）；同屏空白处拖 0→49 |
| `<input>` 上拖动 | scrollTop 0→0；按下后仍聚焦到 `setup__input` |
| 触屏拖动 | 全程无 `.is-panning`，收尾后 `body.cursor === ""` |
| 捕获被收回 / 拖到容器外松手 | 都收尾：`is-panning` 摘掉、cursor 复原、平移生效（scrollTop 273→327） |
| 渐隐类 | 商店 / 仓库网格、控制台、设置：在顶只有下边、到底只有上边、中间两边都有 |

截图（`web/_shots/`）：`pan-shot-route.png` `pan-shot-shop.png` `pan-shot-console.png`
`pan-shot-settings.png`（`web/scripts/shot.py --dist frontend/dist-pan`），以及 CDP 现场图
`pan-shop.png` `pan-inventory.png` `pan-console-log-mid.png` `pan-settings-content-mid.png`
`pan-block-grid-mid.png`（中间位置时上下两边都在渐隐）。
