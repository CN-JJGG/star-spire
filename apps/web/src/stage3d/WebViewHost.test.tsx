// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { clearPrefetchCache } from "./prefetch";
import { STAGE_PREFETCH_KEY } from "./shim";
import { WebViewHost } from "./WebViewHost";

/**
 * 宿主向 iframe 的预取投递：在 jsdom 中实际将页面写入 iframe，验证桩位于页面脚本之前
 * 且字节成功投递。握手与兜底沿用原逻辑（ready 由页面发出，此处不模拟）。
 */
const PAGE = "commander-stage/v1/primal/scene.html";
const HTML = `<!doctype html><html><head><meta charset="utf-8"></head><body><canvas></canvas><script type="module" src="./scene.js"></script></body></html>`;

let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  clearPrefetchCache();
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith(".html")) return new Response(HTML, { status: 200, headers: { "content-type": "text/html" } });
      return new Response(`bytes:${url}`, { status: 200, headers: { "content-type": "model/gltf-binary" } });
    }),
  );
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  clearPrefetchCache();
  vi.unstubAllGlobals();
});

it("将预取字节投递到 iframe；桩位于页面脚本之前", async () => {
  // 同步渲染：effect 执行并发出 fetch，微任务尚未完成，可在此时安装 spy
  act(() => {
    root.render(<WebViewHost page={PAGE} title="原始进化腔 3D 预览" prefetch={["/Runtime/a.glb"]} />);
  });
  const frame = host.querySelector("iframe")!;
  const win = frame.contentWindow!;
  const posted: { message: unknown; transfer?: Transferable[] }[] = [];
  const spy = vi.spyOn(win, "postMessage").mockImplementation((message: unknown, _origin: unknown, transfer?: Transferable[]) => {
    posted.push({ message, transfer });
  });

  // 页面获取与文档写入均在 Promise 中完成，等待其结束
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 50));
  });

  expect(posted).toHaveLength(1);
  const message = posted[0].message as Record<string, { url: string; body: ArrayBuffer; type: string }>;
  expect(message[STAGE_PREFETCH_KEY].url).toBe("/Runtime/a.glb");
  expect(message[STAGE_PREFETCH_KEY].type).toBe("model/gltf-binary");
  expect(posted[0].transfer).toHaveLength(1);
  expect(new TextDecoder().decode(new Uint8Array(posted[0].transfer![0] as ArrayBuffer))).toBe("bytes:/Runtime/a.glb");
  spy.mockRestore();

  // 写入 iframe 的文档中，桩位于首段脚本之前
  const written = win.document.documentElement.innerHTML;
  expect(written).toContain("chrome = { webview");
  expect(written.indexOf("chrome = { webview")).toBeLessThan(written.indexOf("scene.js"));
});

it("未提供 prefetch 时不投递（默认行为不变）", async () => {
  await act(async () => {
    root.render(<WebViewHost page={PAGE} title="原始进化腔 3D 预览" />);
  });
  const frame = host.querySelector("iframe")!;
  const spy = vi.spyOn(frame.contentWindow!, "postMessage").mockImplementation(() => {});
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
  expect(spy).not.toHaveBeenCalled();
  spy.mockRestore();
});
