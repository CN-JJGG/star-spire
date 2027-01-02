import { StrictMode, act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ErrorBoundary } from "../shell/ErrorBoundary";
import { StartStep } from "../screens/setup/StartStep";
import { HudNotice, HudProvider } from "./hud";
import { FEEDBACK_LABEL, FEEDBACK_URL, FeedbackLink } from "./FeedbackLink";
import { showNotice } from "./notify";
import { overlay } from "./overlay";

/** 用户逐字给出的反馈表地址：这里另写一份字面量，FeedbackLink 的常量被改动时这条先响。 */
const SHEET_URL = "https://docs.qq.com/sheet/DR2VyT0dmdWZGY3FI?tab=BB08J2";
const SHEET_LABEL = "尖塔反馈表";

let host: HTMLDivElement;
let root: Root;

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
  vi.restoreAllMocks();
});

/** 报错界面下方那颗链接：地址、文本、新窗口属性三者一起认。 */
function feedbackLink(scope: ParentNode = host) {
  return scope.querySelector<HTMLAnchorElement>(`a[href="${SHEET_URL}"]`);
}

function expectFeedbackLink(scope: ParentNode = host) {
  const link = feedbackLink(scope);
  expect(link).not.toBeNull();
  expect(link!.textContent).toBe(SHEET_LABEL);
  expect(link!.getAttribute("target")).toBe("_blank");
  expect(link!.getAttribute("rel")).toBe("noopener noreferrer");
  return link!;
}

it("FeedbackLink 的文本与地址就是用户给的那一条", () => {
  expect(FEEDBACK_URL).toBe(SHEET_URL);
  expect(FEEDBACK_LABEL).toBe(SHEET_LABEL);

  act(() => root.render(<FeedbackLink />));

  const link = expectFeedbackLink();
  expect(link.getAttribute("href")).toBe(SHEET_URL);
});

it("showNotice 的报错浮窗底部有「尖塔反馈表」，排在确定按钮下方", () => {
  showNotice("生成失败：后端没有响应", "生成失败");
  const entry = overlay.getSnapshot().stack.at(-1);
  if (!entry) throw Error("报错浮窗没有入栈");

  act(() =>
    root.render(
      <StrictMode>
        <HudProvider>{entry.render({ close: () => overlay.close(entry.id) })}</HudProvider>
      </StrictMode>,
    ),
  );

  const link = expectFeedbackLink();
  const ok = [...host.querySelectorAll("button")].find((button) => button.textContent?.includes("确定"));
  expect(ok).toBeDefined();
  // 链接排在按钮之后：按钮还点得到，不会被链接盖住
  expect(ok!.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it("ErrorBoundary 的整页报错同样给出反馈表链接", () => {
  // 直接摆出边界的报错态：真让组件在渲染期抛异常的话，React 会把同一份堆栈再抛给 window，
  // jsdom 会把它整份打到 stderr（不影响断言，但每次跑测试都刷屏）。报错页的渲染就是这一段。
  const boundary = new ErrorBoundary({ where: "反馈表测试", children: null });
  boundary.state = { error: new Error("渲染炸了") };

  act(() => root.render(<>{boundary.render()}</>));

  expect(host.querySelector('[role="alert"]')).not.toBeNull();
  expect(host.textContent).toContain("渲染出错（反馈表测试）");
  expect(host.textContent).toContain("渲染炸了");
  expectFeedbackLink();
});

it("内联报错也挂同一颗链接：开始游戏浮窗的存档名错误下面", () => {
  act(() =>
    root.render(
      <HudProvider>
        <StartStep
          name=""
          seed=""
          summary="雷诺 · 冒险模式 · 困难"
          error="存档名称已存在，请换一个。"
          busy={false}
          onName={() => undefined}
          onSeed={() => undefined}
          onConfirm={() => undefined}
          onCancel={() => undefined}
        />
      </HudProvider>,
    ),
  );

  expect(host.querySelector(".ss-setup__start-error")?.textContent).toBe("存档名称已存在，请换一个。");
  const link = expectFeedbackLink();
  const message = host.querySelector(".ss-setup__start-error")!;
  expect(message.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it("没标 feedback 的 HudNotice 不挂链接（设置页的倒计时确认窗保持原样）", () => {
  act(() =>
    root.render(
      <HudProvider>
        <HudNotice message="15 秒后恢复原设置" actions={<button type="button">保留</button>} />
      </HudProvider>,
    ),
  );

  expect(feedbackLink()).toBeNull();
});
