import { expect, it, vi } from "vitest";
import { STAGE_PREFETCH_KEY, STAGE_SHIM, STAGE_SHIM_JS } from "./shim";

/**
 * 桩是经 document.write 注入 iframe 的字符串，无法在 jsdom 的 iframe 中直接执行，
 * 因此将注入的源码在模拟 window 上求值，以验证页面中实际运行的代码。
 */
type PageEvent = { source: unknown; data: unknown };

function install(parentWin: object, base = "http://localhost:3000/commander-stage/v1/abathur/scene.html") {
  const listeners: ((event: PageEvent) => void)[] = [];
  const network = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) => new Response("from-network", { status: 200 }));
  const win = {
    document: { baseURI: base },
    location: { href: base },
    Response,
    fetch: network,
    addEventListener: (type: string, fn: (event: PageEvent) => void) => {
      if (type === "message") listeners.push(fn);
    },
    postMessage: vi.fn(),
  };
  new Function("window", "parent", STAGE_SHIM_JS)(win, parentWin);
  const deliver = (data: unknown, source: object = parentWin) => {
    for (const listener of listeners) listener({ source, data });
  };
  return { win, network, deliver };
}

it("桩是完整的 <script> 元素，位于页面自身脚本之前", () => {
  expect(STAGE_SHIM.startsWith("<script>")).toBe(true);
  expect(STAGE_SHIM.endsWith("</script>")).toBe(true);
  expect(STAGE_SHIM).toContain(STAGE_SHIM_JS);
  // 嵌入 HTML 时不得提前闭合脚本
  expect(STAGE_SHIM_JS).not.toContain("</script");
});

it("chrome.webview 桩按 WebView2 的双向语义工作", () => {
  const parentWin = { postMessage: vi.fn() };
  const { win, deliver } = install(parentWin);
  const webview = (win as unknown as { chrome: { webview: { addEventListener: (t: string, fn: (e: { data: unknown }) => void) => void; postMessage: (d: unknown) => void } } }).chrome.webview;

  const seen: unknown[] = [];
  webview.addEventListener("message", (event) => seen.push(event.data));
  webview.postMessage({ type: "ready" });

  expect(parentWin.postMessage).toHaveBeenCalledWith({ type: "ready" }, "*");
  deliver({ type: "select", id: "raynor", request: 1 });
  expect(seen).toEqual([{ type: "select", id: "raynor", request: 1 }]);
});

it("页面自身的 fetch 在预取投递后命中缓存，不再访问网络", async () => {
  const { win, network, deliver } = install({ postMessage: vi.fn() });
  const url = "http://localhost:3000/commander-stage/v1/abathur/roach.glb";
  const body = new TextEncoder().encode("glb-bytes").buffer;

  deliver({ [STAGE_PREFETCH_KEY]: { url, body, type: "model/gltf-binary" } });
  const response = await win.fetch("./roach.glb");

  expect(network).not.toHaveBeenCalled();
  expect(response.status).toBe(200);
  expect(response.headers.get("Content-Type")).toBe("model/gltf-binary");
  expect(response.headers.get("Content-Length")).toBe("9");
  expect(new TextDecoder().decode(await response.arrayBuffer())).toBe("glb-bytes");
});

it("未预取的 URL 仍访问网络；兼容 Request 与 URL 对象", async () => {
  const { win, network, deliver } = install({ postMessage: vi.fn() });
  const url = "http://localhost:3000/commander-stage/v1/abathur/roach.glb";
  const body = new TextEncoder().encode("glb-bytes").buffer;
  deliver({ [STAGE_PREFETCH_KEY]: { url, body, type: "model/gltf-binary" } });

  // three.js 的 FileLoader 传入 Request（URL 已由 resolveURL 拼成绝对地址），场景中也有传入 URL 对象的情况
  const cached = await win.fetch(new Request(url, { credentials: "same-origin" }));
  expect(new TextDecoder().decode(await cached.arrayBuffer())).toBe("glb-bytes");
  const viaUrl = await win.fetch(new URL("./roach.glb", win.document.baseURI));
  expect(new TextDecoder().decode(await viaUrl.arrayBuffer())).toBe("glb-bytes");
  expect(network).not.toHaveBeenCalled();

  const miss = await win.fetch("./mutalisk.glb");
  expect(network).toHaveBeenCalledTimes(1);
  expect(await miss.text()).toBe("from-network");
});

it("预取消息不会传给页面处理器；其他窗口发来的消息直接丢弃", () => {
  const parentWin = { postMessage: vi.fn() };
  const { win, deliver } = install(parentWin);
  const seen: unknown[] = [];
  (win as unknown as { chrome: { webview: { addEventListener: (t: string, fn: (e: { data: unknown }) => void) => void } } }).chrome.webview.addEventListener(
    "message",
    (event) => seen.push(event.data),
  );

  deliver({ [STAGE_PREFETCH_KEY]: { url: "http://localhost:3000/a.glb", body: new ArrayBuffer(1), type: "" } });
  deliver({ type: "scene", value: { unit: "AP_PrimalRoach" } }, { postMessage: vi.fn() });

  expect(seen).toEqual([]);
  deliver({ type: "scene", value: { unit: "AP_PrimalRoach" } });
  expect(seen).toEqual([{ type: "scene", value: { unit: "AP_PrimalRoach" } }]);
});
