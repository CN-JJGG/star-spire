import { afterEach, expect, it, vi } from "vitest";
import { quitApplication } from "./external";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("asks WebView2 to close its native window", () => {
  const postMessage = vi.fn();
  const close = vi.spyOn(window, "close").mockImplementation(() => {});
  vi.stubGlobal("chrome", { webview: { postMessage } });
  const blocked = vi.fn();
  quitApplication(blocked);
  expect(postMessage).toHaveBeenCalledWith("close-window");
  expect(close).not.toHaveBeenCalled();
  expect(blocked).not.toHaveBeenCalled();
});

it.each([false, true])("requests tab closure and reports only blocked closure (closed=%s)", (closed) => {
  vi.stubGlobal("chrome", undefined);
  const close = vi.spyOn(window, "close").mockImplementation(() => {});
  vi.stubGlobal("closed", closed);
  const blocked = vi.fn();
  quitApplication(blocked);
  expect(close).toHaveBeenCalledOnce();
  expect(blocked).toHaveBeenCalledTimes(closed ? 0 : 1);
});
