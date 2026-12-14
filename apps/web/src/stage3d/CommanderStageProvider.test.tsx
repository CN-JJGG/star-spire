// @vitest-environment jsdom
import { act, forwardRef, useEffect, useImperativeHandle } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { getAudioDeck } from "../audio/useAudio";
import { applyDisplay, DEFAULT_DISPLAY } from "../screens/settings/display";
import { CommanderStageProvider, lobbyRoute, useCommanderStage, type CommanderStageApi } from "./CommanderStageProvider";
import type { WebViewHostHandle } from "./WebViewHost";

/**
 * 假宿主：把收到的消息记进 sent，并在挂载时报告 ready；测试通过 captured 触发页面消息。
 * jsdom 里没法伪造「来自 iframe 的 postMessage」，所以不经过 WebViewHost。
 */
const sent: unknown[] = [];
const captured: { onMessage?: (data: unknown) => void; mounts: number } = { mounts: 0 };
const FakeHost = forwardRef<WebViewHostHandle, { onReady?: () => void; onMessage?: (data: unknown) => void }>(function FakeHost({ onReady, onMessage }, ref) {
  useImperativeHandle(ref, () => ({ postMessage: (data: unknown) => void sent.push(data) }), []);
  // 页面握手成功：真宿主是收到 {type:'ready'} 才调 onReady。挂载次数只数真正的挂载，不数重渲染。
  useEffect(() => {
    captured.mounts += 1;
    onReady?.();
  }, []);
  captured.onMessage = onMessage;
  return <div data-testid="stage" />;
});

let host: HTMLDivElement;
let root: Root;
let api: CommanderStageApi | null = null;

function Probe() {
  api = useCommanderStage();
  const navigate = useNavigate();
  return (
    <>
      <button onClick={() => navigate("/session/demo/route")}>进游戏</button>
      <button onClick={() => navigate("/home")}>回首页</button>
      <button onClick={() => navigate("/settings")}>设置</button>
    </>
  );
}

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  sent.length = 0;
  captured.mounts = 0;
  captured.onMessage = undefined;
  api = null;
  host = document.createElement("div");
  document.body.append(host);
  root = createRoot(host);
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
  vi.unstubAllGlobals();
});

function mount(path: string) {
  act(() => {
    root.render(
      <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <CommanderStageProvider host={FakeHost}>
          <Probe />
        </CommanderStageProvider>
      </MemoryRouter>,
    );
  });
}

const types = () => sent.map((m) => (m as { type: string }).type);

it("路由判定：首页与选人页是大厅，局内是游戏，其余不建舞台", () => {
  expect(lobbyRoute("/home")).toBe("lobby");
  expect(lobbyRoute("/setup")).toBe("lobby");
  expect(lobbyRoute("/session/demo/setup")).toBe("lobby");
  expect(lobbyRoute("/session/demo/route")).toBe("game");
  expect(lobbyRoute("/session/demo")).toBe("game");
  expect(lobbyRoute("/settings")).toBe("other");
  expect(lobbyRoute("/saves")).toBe("other");
});

it("首页建宿主并预热；选人页显示时开动画、隐藏时停动画", () => {
  mount("/home");
  expect(host.querySelector('[data-testid="stage"]')).not.toBeNull();
  expect(sent).toEqual([
    { type: "fps", value: 60 },
    { type: "motion", value: false },
    { type: "preload", ids: ["raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka", "abathur"] },
  ]);

  act(() => api!.select("artanis"));
  expect(sent.at(-1)).toEqual({ type: "select", id: "artanis", request: 1 });

  act(() => api!.setRect({ left: 10, top: 20, width: 300, height: 400 }));
  const stageHost = host.querySelector<HTMLElement>(".ss-stage-host");
  expect(stageHost?.getAttribute("data-hidden")).toBeNull();
  expect(stageHost?.style.left).toBe("0px");
  expect(stageHost?.style.width).toBe("310px");
  expect(sent.at(-2)).toEqual({ type: "viewport", leftPadding: 10 });
  expect(sent.at(-1)).toEqual({ type: "motion", value: true });
  act(() => api!.setRect(null));
  expect(host.querySelector(".ss-stage-host")?.getAttribute("data-hidden")).toBe("");
  expect(sent.at(-1)).toEqual({ type: "motion", value: false });
});

it("进入旅程发 release，收到 released 后卸载；回首页开新一轮", () => {
  mount("/home");
  const first = captured.mounts;
  act(() => host.querySelectorAll("button")[0].click()); // 进游戏
  expect(sent.at(-1)).toEqual({ type: "release" });
  act(() => captured.onMessage?.({ type: "released" }));
  expect(host.querySelector('[data-testid="stage"]')).toBeNull();

  act(() => host.querySelectorAll("button")[1].click()); // 回首页
  expect(host.querySelector('[data-testid="stage"]')).not.toBeNull();
  expect(captured.mounts).toBe(first + 1);
  expect(types().filter((t) => t === "preload")).toHaveLength(2);
});

it("大厅 → 设置 → 首页 沿用同一个周期，不重建", () => {
  mount("/home");
  const first = captured.mounts;
  act(() => host.querySelectorAll("button")[2].click()); // 设置
  act(() => host.querySelectorAll("button")[1].click()); // 回首页
  expect(captured.mounts).toBe(first);
});

it("已显示的舞台立即接收帧率和动画设置", () => {
  const audio = getAudioDeck();
  const theme = vi.spyOn(audio, "setTheme").mockImplementation(() => {});
  const levels = vi.spyOn(audio, "setLevels").mockImplementation(() => {});
  try {
    mount("/setup");
    act(() => api!.setRect({ left: 10, top: 20, width: 300, height: 400 }));
    act(() => applyDisplay({ ...DEFAULT_DISPLAY, fps: 30, effects: false }));
    expect(sent.slice(-2)).toEqual([{ type: "fps", value: 30 }, { type: "motion", value: false }]);
    expect(document.documentElement.dataset.anim).toBe("off");
    act(() => applyDisplay(DEFAULT_DISPLAY));
    expect(sent.slice(-2)).toEqual([{ type: "fps", value: 60 }, { type: "motion", value: true }]);
  } finally {
    if (document.documentElement.dataset.anim === "off") act(() => applyDisplay(DEFAULT_DISPLAY));
    theme.mockRestore();
    levels.mockRestore();
  }
});

it("只有最新一次 select 的 failed 才算失败；预热失败不影响界面", () => {
  mount("/setup");
  act(() => api!.select("raynor"));
  act(() => api!.select("kerrigan"));
  act(() => captured.onMessage?.({ type: "failed", request: 1, error: "旧的失败" }));
  expect(api!.failed).toBeNull();
  act(() => captured.onMessage?.({ type: "preloadFailed", id: "dehaka", error: "预热失败" }));
  expect(api!.failed).toBeNull();
  act(() => captured.onMessage?.({ type: "failed", request: 2, error: "当前角色失败" }));
  expect(api!.failed).toBe("当前角色失败");
});
