# 渲染验收报告（headless Chrome 实测）

拍照方式与启动器一致：本地服务 + headless Chrome。

```bash
python web/scripts/shot.py --screen home     --out dev/shots/home.png
python web/scripts/shot.py --panel shop      --out dev/shots/shop.png
python web/scripts/shot.py --panel facility  --out dev/shots/facility.png
python web/scripts/shot.py --panel console   --out dev/shots/console.png   # 底部抽屉
python web/scripts/shot.py --screen settings --out dev/shots/settings.png
```

`shot.py` 起后端（fixture 模式）→ 打印实际端口 → Chrome headless 截图 → 关服务。
`?panel=x` 让后端只给这个连接补推那块面板的帧，`?screen=x` 切换基底屏。

## 已实测通过（1600×900）

| 屏 | 结果 | 观察到的要点 |
|---|---|---|
| 主菜单 | ✅ | SC2 标题图 / 星野 / 5 颗行星 / 菜单细线+指示灯 / 前言框九宫格边框；地球贴图上的菜单已加左侧压暗，文字可读 |
| 星图 | ✅ | 节点 205×165 按层排布、星球贴图、光环、高危红弧、状态色、图例条、缩放滑杆、星区页签 |
| 商店 | ✅ | 分类页签、搜索、卡片（图标/标题/正文/操作行）、右侧检视栏、翻页，面板不透明 |
| 仓库 | ✅ | 同上 + 使用/丢弃（带 token） |
| 控制台 | ✅ | 底部抽屉、日志区、命令帮助、收起（F10） |
| 设施 | ✅ | HUD、三块卡片、服务行（图标/价格/购买）；`TODO(protocol)` 占位可见（预期的诚实占位） |
| 简报 | ✅ | 双栏、星球、页签、军费拆解、底部「返回航线 / 开始任务」 |
| 事件场景 | ✅ | 插画 + CRT 扫描带、叙事、选项行、不可用原因红字 |
| 设置 | ✅ | 五个页签、下拉、复选框、页脚说明 |

## 修掉的实际缺陷（都是截图才发现的）

1. **整站白屏**：Vite 产物落在 `/assets/`，与后端给 SC2 图标的 `/assets` 静态路由撞车 → 改成 `assetsDir: "static"`，前端走 `/static`。
2. **面板半透明**：`Sheet` 没有底色，星图从商店/设施面板里透出来 → 给 `sheet__body` 实底 + 描边 + 阴影。
3. **破图**：帧里的图标名可能指向不存在的文件 → `Icon` 加 `onError` 回落。
4. **主菜单文字压在地球亮部**：加左侧压暗渐变 + 文字投影；副标题与标题图重叠 → 上移 2%。
5. **主菜单仍然显示"返回星图"栏**：BackBar 只对 setup/settings 显示。

## 仍未对齐（需要后端字段或真机帧）

- 主菜单「前言」正文：Kivy 有 `manager.slay_briefing_text`，协议没有 → 现在显示「等待战役简介…」。
- 星图节点 `selected/abandoned` 状态、富 tooltip（事件记录/馈赠提示）、26 张任务→星球映射、航线连线、无尽分页。
- 设施/蒙斯克/进化腔的多数明细字段（`TODO(protocol)` 占位）；进化腔的拖拽换槽未迁移。
- 奖励帧（`choices.command === "reward"`）没有 fixture，未单独截图。
- 逐像素 diff：没有 Kivy 侧同步截图做对比，本轮是"同一素材 + 同一套令牌 + 同组 dp 数值"的结构对齐。

## 视觉回归基线（`dev/shots/baseline/`）

`shot.py --check` 截图后与 `dev/shots/baseline/<panel|screen>.png` 逐像素比较：
任一 RGB 通道不同的像素数 ÷ 总像素；两图尺寸不同按 100% 计；**默认阈值 0.2%**，超过即非零退出。
比较用 PIL（项目 `Runtime/Python` 自带 Pillow），未新增依赖。

```bash
python web/scripts/baseline.py --update      # 重截并写入 10 张基线（dist 变更后必跑）
python web/scripts/baseline.py --check       # 重截 10 张并逐张比对
python web/scripts/shot.py --check --panel shop --out dev/shots/_tmp.png   # 单屏
```

`home` 与 story 屏（briefing / choices）带无限旋转 / CRT 动画，截图相位随机会让像素差飘到 0.65%；
`baseline.py` 生成与比对时统一传 `--freeze`（停 CSS 动画/过渡），单屏复测这三块也要加 `--freeze`，静态屏加不加一样。

| 基线 | 驱动 | 尺寸 | 阈值 | 冻结后实测 |
|---|---|---|---|---|
| route | `?screen=route` | 1600×900 | 0.2% | 0.0000% |
| home | `?screen=home` | 1600×900 | 0.2% | 0.0000% |
| setup | `?screen=setup` | 1600×900 | 0.2% | 0.0000% |
| settings | `?screen=settings` | 1600×900 | 0.2% | 0.0000% |
| shop | `?panel=shop` | 1600×900 | 0.2% | 0.0000%（验收命令实测） |
| inventory | `?panel=inventory` | 1600×900 | 0.2% | 0.0000% |
| console | `?panel=console` | 1600×900 | 0.2% | 0.0000% |
| facility | `?panel=facility` | 1600×900 | 0.2% | 0.0000% |
| briefing | `?panel=briefing` | 1600×900 | 0.2% | 0.0000% |
| choices | `?panel=choices` | 1600×900 | 0.2% | 0.0000% |

基线图在 `dev/shots/` 下（已 gitignore），不入库；CI 的「视觉基线」步骤 `continue-on-error`，主要供本机跑，见 `.github/workflows/frontend.yml`。

