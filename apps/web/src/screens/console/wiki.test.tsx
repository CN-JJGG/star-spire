import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { overlay } from "../../ui/overlay";
import { WIKI_INDEX } from "../../ui/paths";
import { openWiki } from "./wiki";

/** 有 wiki：响应 ok，且不是本应用首页（不含 id="root"）。 */
const WIKI_HTML = '<!doctype html><html><body><h1>战术资料库</h1></body></html>';
/** 文件不存在：开发服务器把 404 回落成 SPA 首页（200 + 带 id="root" 的 HTML）。 */
const SPA_HTML = '<!doctype html><html><body><div id="root"></div></body></html>';

const WIKI_TITLE = "星际尖塔 · 战术资料库 Wiki";

let host: HTMLDivElement;
let root: Root;

/** wikiExists 只认 res.ok 与 res.text()：按这两种结果造 fetch 的替身。 */
function stubWikiFetch(html: string | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => (html === null ? { ok: false, text: async () => "" } : { ok: true, text: async () => html })),
  );
}

/** openWiki 先跑一遍存在性判断（fetch + text 两次 await），等它落地浮窗才入栈。 */
async function open() {
  await act(async () => {
    openWiki();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

/** 把资料库浮窗正文挂进 jsdom：和 OverlayHost 一样把栈里的 handle 交给正文，关闭才真的出栈。 */
function mountBody() {
  const entry = overlay.getSnapshot().stack.at(-1);
  if (!entry) throw Error("资料库浮窗没有入栈");
  act(() => root.render(<StrictMode>{entry.render({ close: () => overlay.close(entry.id) })}</StrictMode>));
  return entry;
}

const closeButton = () => host.querySelector<HTMLButtonElement>('[aria-label="关闭资料库"]');
const refreshButton = () => [...host.querySelectorAll("button")].find((b) => b.textContent?.includes("刷新"))!;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  while (overlay.size) overlay.closeTop();
  host.remove();
  vi.unstubAllGlobals();
});

it("顶栏最右端是关闭按钮：带 aria-label 与 title，点击后浮窗出栈且没有残留", async () => {
  stubWikiFetch(WIKI_HTML);
  await open();
  const entry = mountBody();

  expect(overlay.getSnapshot().stack).toEqual([entry]);
  expect(entry.title).toBe(WIKI_TITLE);

  const close = closeButton();
  expect(close).not.toBeNull();
  expect(close!.title).toBe("关闭");
  expect(close!.textContent).toBe("✕");
  // 右上角：和「刷新」同在一个 actions 里，且排在它后面（最右端）
  const refresh = refreshButton();
  expect(close!.parentElement).toBe(refresh.parentElement);
  expect(refresh.compareDocumentPosition(close!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  act(() => close!.click());

  expect(overlay.size).toBe(0);
  expect(overlay.getSnapshot().stack).toHaveLength(0);
});

it("刷新仍只重载 iframe：点完 iframe 重新挂载，资料库还开着", async () => {
  stubWikiFetch(WIKI_HTML);
  await open();
  mountBody();

  const frame = host.querySelector("iframe");
  expect(frame?.getAttribute("src")).toBe(WIKI_INDEX);

  act(() => refreshButton().click());

  const next = host.querySelector("iframe");
  expect(next).not.toBe(frame);
  expect(next?.getAttribute("src")).toBe(WIKI_INDEX);
  expect(overlay.size).toBe(1);
  expect(closeButton()).not.toBeNull();
});

it("已开着时再点只保留一扇；关闭后能重新打开", async () => {
  stubWikiFetch(WIKI_HTML);
  await open();
  const first = mountBody();

  await open();
  expect(overlay.getSnapshot().stack).toHaveLength(1);
  expect(overlay.getSnapshot().stack[0].id).toBe(first.id);

  act(() => closeButton()!.click());
  expect(overlay.size).toBe(0);

  await open();
  expect(overlay.getSnapshot().stack).toHaveLength(1);
  expect(overlay.getSnapshot().stack[0].id).not.toBe(first.id);
});

it.each([
  ["404 回落成 SPA 首页", SPA_HTML],
  ["响应失败", null],
])("wiki 文件取不到（%s）时只弹提示，不建资料库浮窗", async (_name, html) => {
  stubWikiFetch(html);
  await open();

  const top = overlay.getSnapshot().stack.at(-1);
  expect(top?.payload).toBe("未找到 Wiki/index.html 文件。");
  expect(overlay.getSnapshot().stack.some((entry) => entry.title === WIKI_TITLE)).toBe(false);
});
