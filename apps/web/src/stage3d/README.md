# stage3d —— 3D 舞台宿主

选指挥官页（`screens/setup`）与原始进化腔预览（`screens/primal`）共用的一层宿主。
基线是 WebView2 载本地页面、用 `PostWebMessageAsJson` 双向发消息（`CommanderStage.cs` /
`PrimalPreview.cs`）；浏览器里换成 about:blank iframe + `chrome.webview` shim，**页面文件一个字不动**。

| 文件 | 职责 |
|---|---|
| `messages.ts` | 两个页面的消息形状（照抄基线） |
| `WebViewHost.tsx` | 宿主：chrome.webview shim、document.write 页面原文、ready 握手、3 秒兜底 |
| `shim.ts` | 注入 iframe 的桩：chrome.webview 与预取缓存（`window.fetch` 命中缓存时不访问网络） |
| `prefetch.ts` | 资源预热：父窗口获取一次并通过字节转交 iframe（原始进化腔、阿巴瑟装配、指挥官立绘） |
| `CommanderStageProvider.tsx` | 选人页的常驻舞台：首页离屏预热、选人页复用、进旅程释放 |

用法：

```tsx
const host = useRef<WebViewHostHandle>(null);
<WebViewHost
  ref={host}
  page="theme/Commanders/stage.html"      // public/ 相对路径，宿主内部走 ui/paths.ts 的 pub()
  fallback={<立绘或背景图>}                 // 收不到 ready 时显示
  note="模型暂时无法播放，已显示指挥官立绘。"  // 兜底时才出现的提示
  onReady={() => host.current?.postMessage({ type: "select", id, request: 1 })}
  onMessage={(data) => …}
  onFail={(reason) => …}
/>
```

## 为什么需要这层 shim

`stage.html:7` 读 `window.chrome?.webview`、`scene.js:42/457` 直接调用 `chrome.webview`。
这两个文件来自只读基线（`scripts/sync-assets.py`），所以宿主侧补对象：

1. iframe src = `about:blank`，在它的 `contentWindow` 上挂 `chrome.webview`
   （`postMessage` → `window.postMessage`；`addEventListener` → 收集监听者，由宿主的 message 事件转投）；
2. `fetch(pub(page))` 取页面原文，`document.write` 进同一扇窗口（不换 window，宿主对象还在），
   并**前置**一条 `<base href>` 指向页面所在目录。`stage.html` 连 `<html>/<head>` 都没有，
   只往 `<head>` 里插 base 压不住它自己的 `import './stage.js'`，所以无 head 时 base 放在最前；
3. 只认 `event.origin === location.origin` 且 `event.source === iframe.contentWindow` 的消息
   （基线比对 `e.Source`，`CommanderStage.cs:58`、`PrimalPreview.cs:79`）。

## 握手与兜底

- 收到 `{type:"ready"}` → `onReady`，iframe 从 `opacity:0` 淡入。
- 页面 `fetch` 失败，或 **3 秒**内没有 ready → `onFail`，iframe 整个卸掉，只留 `fallback` + `note`。
  基线 `CommanderStage.cs:90` 等 40 秒，那是 WebView2 冷启动；浏览器里 3 秒足够。
  兜底内容照 `CommanderLobby.cs:116-123`（`Stage.Visibility=Hidden` + 900px 立绘 + 提示）。
- 页面自己报的 `failed`（`stage.js:196`）不换舞台，只把 `error` 文本附到提示行上并回调 `onMessage`。
- `ref.postMessage` 只在 ready 之后发：WebView2 的 `postMessage` 早于页面注册监听也会排队，
  普通 `window.postMessage` 会丢 —— 这是两者唯一不等价的地方，调用方一律挂在 `onReady` 之后。

## 静态路由（打开 3D 页的前提）

1. `/Runtime/Archipelago/...` 由**生产**的 `server/slay_web` 的 `/Runtime` 路由提供；
   开发期 Vite 没有这条路由（会把 404 兜底成 index.html，页面 `JSON.parse` 失败 → 收不到 ready），
   所以 `vite.config.ts` 里有一个 dev-only 的 `serve-runtime-runtime` 插件把 `/Runtime` 指到
   `runtime/Runtime/`。页面文件不需要改。
2. `scene.html:4` 的 importmap 写的是 `/Theme/...`；生产的 `server/slay_web` 同时注册了
   `/theme` 与 `/Theme`，Vite 在 Windows 上大小写不敏感。Linux 部署未验证。

兜底内容只在握手失败后挂出（`WebViewHost` 的 `failed`）；握手期间不再渲染带缺口登记的 fallback。

## 资源预热（`prefetch` prop）

选指挥官页使用常驻宿主（`CommanderStageProvider` 提前在离屏缓存中加载六位指挥官）；原始进化腔
（`primal/scene.html`）、阿巴瑟装配（`abathur/scene.html`）与指挥官立绘（`Commanders/compact.html`）
的宿主在进入页面时才挂载，页面随后才请求 three.js、清单和 GLB。`WebViewHost` 的 `prefetch`
用于补充这一环节：

```tsx
<WebViewHost
  page="commander-stage/v1/primal/scene.html"
  prefetch={() => primalStageAssets(config?.unit ?? null, config?.stage ?? "young")}
/>
```

1. 宿主将页面写入 iframe（桩 `shim.ts` 位于页面首段脚本之前）后，再投递预取资源；
2. 父窗口使用 `fetch` 获取一次（同一 URL 仅请求一次，`prefetch.ts` 按 URL 去重），
   将 `ArrayBuffer` **transfer** 到 iframe 的桩缓存，父窗口副本随之释放，不长期占用内存；
3. 页面中的 `fetch(...)` 与 three.js `FileLoader`（经 `window.fetch`）命中缓存时直接返回，
   **不再重复请求**；未预取的 URL 仍访问网络，预热失败不影响页面加载与兜底。

不单独依赖 HTTP 缓存的原因：`server/slay_web` 对 `.json/.js/.html` 返回 `no-store`，对 `.glb`
不提供 `Cache-Control`/`Last-Modified`（立即过期），浏览器会重新下载完整资源，预热反而造成两次下载。
因此改为将字节直接交给 iframe。

预取清单来源于页面自身的数据加载顺序（对应 `scene.js` / `stage.js`）：

| 页面 | 预热内容 | 入口 |
|---|---|---|
| `primal/scene.html` | 三份清单与当前单位或形态的模型（模型名解析自 `asset-manifest.json`） | `Preview.tsx` |
| `abathur/scene.html` | `roach.glb`（启动时加载）、当前躯体、装配中每个组件的 GLB | `ui/assembly.tsx` |
| `Commanders/compact.html` | `<id>.json`、`.skin.gz`、`.materials.json`、`framing.json`、AO 烘焙 | `CommanderModel.tsx` |

仅在对应组件挂载时预热（按需，不做空闲预热）；`WebViewHost` 记录当前 iframe 文档已投递的
URL，单位或装配变化时仅补投新增项。
