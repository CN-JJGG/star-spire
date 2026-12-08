# Star Spire 指挥官预加载接入教程

面向接入六人全身舞台的前端开发者。本文以当前工作区的代码为基线。资产包现有舞台支持选人、播放、限帧和截图。下面的常驻宿主、预热队列和释放消息是项目接入时需要实现的增量。

## 1. 安装到独立可写目录

把压缩包解到 `star-spire/apps/web/public/commander-stage/v1/`，保留 ZIP 中的顶层 `Commanders/`。安装后页面的 public 相对路径应为 `commander-stage/v1/Commanders/stage.html`，所在目录下应同时有 vendor、materials 和 bake。开发、CI 和打包机使用同一版本的资产包，在 Vite build 前解压并按 manifest.json 校验文件。Vite 会将 public 内容复制到 dist；交付包约 138 MiB。

本工作区的 `star-spire/scripts/sync-assets.py` 将 public/theme 挂到素材来源目录，Windows 优先使用 junction。因此本教程选用独立的 commander-stage 目录。CommanderScreen 的大厅背景仍使用原有 theme 路径。传给 WebViewHost 的 page 属性使用上述 public 相对路径，由宿主内部的 pub() 加上 Vite BASE_URL。先打开对应的 preview.html，确认六人的模型和全身取景都能加载。

## 2. 让首页和选人页共用一个舞台实例

| 当前工作区位置（相对 star-spire/apps/web/src） | 当前行为 | 接入动作 |
|---|---|---|
| App.tsx · App、Routes、SessionProvider | /home、/setup 和 /session/:run/setup 属于不同路由 | 在 SessionProvider 内、Routes 外挂载 CommanderStageProvider，由它持有唯一的 WebViewHost 和 iframe ref |
| screens/home/index.tsx · 菜单 start | “开始冒险”调用 go("/setup") | 首页首屏提交后启动后台预热，按钮仍直接导航 |
| screens/setup/index.tsx · SetupScreen | 默认角色取 OFFICERS[0]，本地 state 负责 selected、dialog、busy | 根据 selected 提升缓存优先级。直接访问任一选人路由也会创建同一套宿主和队列 |
| screens/setup/CommanderScreen.tsx · useLayoutMetrics 和舞台节点 | 根据窗口像素计算舞台区域，ready 后向局部 iframe 发 select | 用定位占位节点替换局部 WebViewHost，把矩形和 officer.Id 交给常驻宿主。保留失败提示、静态立绘和 preview-only 分支 |
| stage3d/WebViewHost.tsx、stage3d/messages.ts | about:blank + chrome.webview shim，监听 ready/loaded/failed | 复用握手和来源检查，扩展指挥官消息类型；原始进化腔沿用其独立协议 |

建议新增 `stage3d/CommanderStageProvider.tsx`，让组件对首页和选人页提供三个动作：启动队列、设置当前角色与显示矩形、结束大厅周期。以下是结构示意，组件名与方法名为待实现接口。

~~~tsx
<SessionProvider run={sessionRun} slot={sessionSlot}>
  <CommanderStageProvider>
    {/* 保留 App 现有的路由、菜单和浮窗结构 */}
  </CommanderStageProvider>
</SessionProvider>
~~~

Provider 在首次访问 /home 或选人路由时创建宿主。即使路由从首页变为选人页，iframe 的父节点、React key 和 page 也应保持稳定。现有 WebViewHost 用 live ref 保存 onReady、onMessage、onFail，注入 effect 的依赖只有 page。保持这个设计，让选人状态更新继续使用原舞台文档。预热命令等收到 ready 再发送。开发环境的 main.tsx 启用了 StrictMode，effect 的清理与第二次初始化须能重复执行。

首页可把宿主放在固定尺寸的隐藏容器，设 visibility:hidden、pointer-events:none，让 WebGL 能按明确尺寸预热。进入选人页后，以 CommanderScreen 原舞台占位的 getBoundingClientRect() 驱动外层舞台的 fixed 定位；在 useLayoutEffect、ResizeObserver 和窗口 resize 时同步。保持 iframe 在非 transform 的祖先下，并让背景、舞台、HUD 和模态窗依次叠放。保留同一个 DOM 节点，只改可见性和位置；把 iframe 移进另一棵 DOM 或改变 portal 的容器也可能重新加载它。

## 3. 在舞台自己的 WebGL 上下文里预热六人

改动目标是安装目录的 stage.js 源版本。该文件的 loadActor 已经负责下载 JSON、解压 skin.gz、解码贴图、建骨骼/材质和加载德哈卡方向图集。start 里的 select 目前会中止前一任务，销毁 actor，然后重新调用 loadActor。这段所有权需要改为由大厅缓存统一管理。

1. 在 start 内维护以角色 id 为键的记录，保存状态、进行中的 Promise 和加载完成的 actor。每个大厅周期一个 AbortController 和递增 generation。同一 id 的后台预热与前台选择复用同一个 Promise。
2. 首屏绘制后由 requestIdleCallback（设 timeout）或 setTimeout 回退启动队列。按项目 screens/setup/data.ts 的顺序先雷诺，再凯瑞甘、阿塔尼斯、蒙斯克、斯托科夫、德哈卡。后两位可在选人页预览，同样入队。建议一次预热一个角色，每个角色之间让出主线程。用户点中的角色移到队首；如后台任务阻塞，可给当前需求一个前台加载名额。
3. 加载在同一 iframe、同一 renderer 中完成。给每个 actor 设待机 pose，使用其 bounds 调 fitCamera，在临时场景挂上 actor.group 和 actor.lightGroup，向小型离屏 RenderTarget 绘制。须覆盖首次实际使用的骨骼、贴图、阴影和德哈卡图集。预热跃迁材质与资源时同样使用该 renderer。完成后恢复原 render target、相机与画面，移出临时场景，只保留缓存条目。共用的 framing.json 和 warpAssets 各取一次。进入 warm 状态再通知宿主。
4. 改造 select：记录最新 request，等待所选 actor 就绪，然后核对 generation 和 request。只移除上一人的 group、lightGroup 和当前跃迁实例，缓存继续持有可复用 actor。把命中的角色挂入正式场景，重置时间，按当前容器重新取景并绘制第一帧，最后发 loaded。缓存未命中时保留上一张有效画面或立绘，避免出现空舞台。
5. 首页隐藏期间允许离屏预热，保持持续动画 RAF 停止。进入选人页后开启 motion、选择当前角色并继续后台队列。返回首页或打开大厅设置时暂停可见动画，复用已完成和进行中的条目。

下面是消息增量建议。先在舞台处理器和 messages.ts 两端实现，再从 Provider 发送。继续复用 select/loaded 的 request 字段，并让它单调递增（当前 CommanderScreen 固定写 1）。

| 消息方向 | 建议新增消息 | 语义 |
|---|---|---|
| React → 舞台 | `{type:'preload', ids:[…]}` | 幂等启动或补齐队列 |
| 舞台 → React | `{type:'warmed', id}` | 此角色已完成离屏预热，可立即切换 |
| 舞台 → React | `{type:'preloadFailed', id, error}` | 单人失败，继续处理其他角色；点选该人时允许重试 |
| React → 舞台 | `{type:'release'}` | 结束本轮大厅缓存，取消在途任务 |
| 舞台 → React | `{type:'released'}` | 清理完成，可卸载宿主 |

区分 ready（消息桥可用）、warmed（资源就绪）和 loaded（当前选择已画出）。只让匹配最新 request 的 loaded/failed 更新选人页。缓存预热失败走 preloadFailed，避免非当前角色的错误触发可见角色的失败立绘。关闭/卸载过程中失效的 Promise 如晚返回，应立即 dispose 返回的对象。

## 4. 把卸载绑定到实际进入旅程

以 App.tsx 的 location.pathname 驱动大厅周期。可复用下面的路由判定。首页进入设置或存档列表时延续已有周期，初次直接访问设置、存档或局内页面时无需创建舞台。

~~~ts
const inSetup = pathname === '/setup' || /^\/session\/[^/]+\/setup\/?$/.test(pathname);
const enterLobby = pathname === '/home' || inSetup;
const enteredGame = /^\/session\/[^/]+(?:\/|$)/.test(pathname) && !inSetup;
~~~

- **新开局**：screens/setup/index.tsx 的 onStart 只打开确认框。StartStep.onConfirm 调 start()，完成 validateLobby，显示 BusyModal，再 await api.createJourney(...)。只有成功后才 navigate 到 /session/{id}/route。在 Provider 观察到该路由时执行 release，生成等待期间继续保留预加载。
- **失败和取消**：校验失败、关闭确认框、createJourney 抛错，都留在选人页。此时不触发 release。fixtures 分支直接导航到星图，沿用同一个路由释放条件即可。
- **读档与回主菜单**：screens/saves/index.tsx 写 ss:pendingSlot 后同样导航到 /session/{id}/route，因此首页预加载后即使走读档也会释放。FrameRouter 收到 closed 后回 /home，此时开启新一轮缓存。/session/:run/setup 仍属于选人页，应继续保留预加载。
- **清理顺序**：先使 generation 失效并取消队列、请求与 RAF，再移除 active actor、跃迁实例和灯组，逐一释放缓存 actor 的骨骼、几何、材质、纹理、ImageBitmap、阴影和 HQ 图集。随后清理共享跃迁资源、离屏 target、ResizeObserver 与监听，最后 dispose renderer 并卸载 iframe。清理要可重复调用；主动释放上下文时屏蔽原有 context-lost 自动恢复逻辑。Provider 收到 released 或清理超时后移除宿主。若用户已返回首页，旧周期的 released 不能卸载新的宿主。

## 5. 验收与故障定位

在 star-spire/apps/web 运行 pnpm run typecheck、pnpm test、pnpm run build。再在真实浏览器走下面的路径。Vitest 的 jsdom 适合检查路由和队列状态，WebGL 首帧与纹理上传要由 Edge/Chromium 实测。

| 路径 | 应记录的结果 |
|---|---|
| 冷启动 /home，停留几秒 | 首屏和菜单先可用；后台依次收到 warmed；隐藏舞台没有连续动画绘制 |
| 首页立即点击“开始冒险”，以及直接打开 /setup | 当前角色优先，剩余队列继续；从首页进入时 iframe.contentWindow、WebGL context 与 generation 保持一致 |
| 六人 warmed 后 A→B→A，连续快速切换十次 | 网络中无重复角色包请求，选人不再解压或解码材质，最终显示最后一次选择。记录 select → 首次有效绘制的 P50/P95；暂以目标设备 P95 ≤ 50 ms 作为验收目标 |
| 打开难度窗、取消开局、模拟 POST /api/journeys 失败 | 缓存数保持，原选中角色仍可播放，错误提示按原流程展示 |
| 创建成功和读档分别进入星图 | 每个大厅周期只释放一次，缓存与在途任务归零，RAF 停止，iframe 卸载。比较 renderer.info.memory、浏览器 GPU 进程与多次往返后的内存趋势 |
| 返回首页再次选人；在加载途中直接进入局内 | 新周期能正常预热，旧请求不会回填新缓存或恢复已经释放的舞台 |

之前的独立原型测到阿塔尼斯预热后切换中位数约 7 ms，可用作方向参考。当前六人全身资产包含德哈卡高精度图集，需为新包重新测 P95 和峰值显存。冷启动就立即点到尚未预热的角色时仍有首次加载时间。若目标设备显存紧张，可保留 CPU 解码缓存，优先让当前角色和高频角色常驻 GPU，并单独统计降级后的切换耗时。
