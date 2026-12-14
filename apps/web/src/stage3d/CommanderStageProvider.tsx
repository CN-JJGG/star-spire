import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentType,
  type ReactNode,
  type RefAttributes,
} from "react";
import { useLocation } from "react-router-dom";
import { WebViewHost, type WebViewHostHandle, type WebViewHostProps } from "./WebViewHost";
import type { StageHostMessage, StagePageMessage, StageWarmMessage } from "./messages";
import { useDisplay } from "../screens/settings/display";
import { motion } from "../ui/anim";
import "./stage.css";

/**
 * 常驻的指挥官舞台 —— INTEGRATION-PRELOAD.md §2/§4。
 *
 * 首页与选人页共用同一个 WebViewHost（同一个 iframe、同一个 WebGL 上下文）：
 *  - 路由在首页或选人页时创建宿主；首页把它藏在固定尺寸的容器里分批离屏预热；
 *  - 选人页把占位节点的视口矩形交过来，宿主贴上去显示，并恢复动画；
 *  - 进入旅程（/session/:run/...）时发 release，收到 released 或超时后卸载宿主；
 *    回到首页再开新一轮。
 * 宿主挂在 [data-main] 里（main 是层叠上下文：背景 0 < 舞台 1 < HUD 2），
 * 不在任何 transform 过的祖先下面 —— 那样 iframe 会被合成器画成不透明白底。
 */

/** 预热顺序 = 名册顺序（screens/setup/data.ts 的 ORDER）。 */
const PRELOAD_ORDER = ["raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka", "abathur"];
const STAGE_PAGE = "commander-stage/v1/Commanders/stage.html";
/** 隐藏预热时的固定尺寸：WebGL 要有明确尺寸才能离屏预热。 */
const HIDDEN_BOX = { left: 0, top: 0, width: 640, height: 720 };
const RELEASE_TIMEOUT_MS = 3000;

export interface StageRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export type LobbyRoute = "lobby" | "game" | "other";

/** INTEGRATION-PRELOAD.md §4 —— 大厅周期跟着路由走。 */
export function lobbyRoute(pathname: string): LobbyRoute {
  const inSetup = pathname === "/setup" || /^\/session\/[^/]+\/setup\/?$/.test(pathname);
  if (pathname === "/home" || inSetup) return "lobby";
  return /^\/session\/[^/]+(?:\/|$)/.test(pathname) ? "game" : "other";
}

export interface CommanderStageApi {
  /** 选人页把占位节点的视口矩形交过来；null = 隐藏（首页预热、暂停动画）。 */
  setRect: (rect: StageRect | null) => void;
  /** 选中的指挥官；舞台 ready 之后才发 select。 */
  select: (id: string) => void;
  /** 当前选中角色的加载失败原因（只认最新一次 select）。 */
  failed: string | null;
}

const Ctx = createContext<CommanderStageApi | null>(null);

/** 没挂 Provider（单屏测试、Storybook）时返回 null，调用方自己判空。 */
export function useCommanderStage(): CommanderStageApi | null {
  return useContext(Ctx);
}

type StageHost = ComponentType<WebViewHostProps & RefAttributes<WebViewHostHandle>>;

export function CommanderStageProvider({ children, host: Host = WebViewHost }: { children?: ReactNode; /** 仅测试用：换成一个假的宿主组件 */ host?: StageHost }) {
  const route = lobbyRoute(useLocation().pathname);
  const [cycle, setCycle] = useState(() => (route === "lobby" ? 1 : 0));
  const [mounted, setMounted] = useState(() => route === "lobby");
  const [rect, setRect] = useState<StageRect | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const { effects, fps } = useDisplay();
  const lastFrameLimit = useRef(fps);
  const lastEffects = useRef(effects);

  const hostRef = useRef<WebViewHostHandle>(null);
  const mountedRef = useRef(mounted);
  const ready = useRef(false);
  const releasing = useRef(false);
  const releaseTimer = useRef<number | null>(null);
  const request = useRef(0);
  const selected = useRef<string | null>(null);
  const visible = useRef(false);
  const leftPadding = useRef(0);

  const post = useCallback((message: StageHostMessage) => {
    hostRef.current?.postMessage(message);
  }, []);

  const unmount = useCallback(() => {
    if (releaseTimer.current != null) {
      window.clearTimeout(releaseTimer.current);
      releaseTimer.current = null;
    }
    mountedRef.current = false;
    releasing.current = false;
    ready.current = false;
    selected.current = null;
    visible.current = false;
    leftPadding.current = 0;
    setMounted(false);
    setRect(null);
    setFailed(null);
  }, []);

  const release = useCallback(() => {
    if (releasing.current) return; // 一个周期只释放一次
    releasing.current = true;
    post({ type: "release" });
    releaseTimer.current = window.setTimeout(unmount, RELEASE_TIMEOUT_MS);
  }, [post, unmount]);

  // 路由变化：进入大厅就（重新）建宿主，进入旅程就释放；设置 / 存档沿用已有周期。
  const lastRoute = useRef(route);
  useEffect(() => {
    if (route === lastRoute.current) return;
    lastRoute.current = route;
    if (route === "lobby") {
      if (!mountedRef.current || releasing.current) {
        // 还没建过，或者上一轮已经释放（途中回到大厅）：开新周期，旧 iframe 直接丢弃。
        if (releaseTimer.current != null) {
          window.clearTimeout(releaseTimer.current);
          releaseTimer.current = null;
        }
        releasing.current = false;
        mountedRef.current = true;
        ready.current = false;
        setMounted(true);
        setCycle((c) => c + 1);
      }
    } else if (route === "game" && mountedRef.current) {
      release();
    }
  }, [route, release]);

  const onReady = useCallback(() => {
    if (releasing.current) return;
    ready.current = true;
    post({ type: "fps", value: fps });
    post({ type: "motion", value: visible.current && effects && motion.enabled });
    if (leftPadding.current > 0) post({ type: "viewport", leftPadding: leftPadding.current });
    if (selected.current) post({ type: "select", id: selected.current, request: ++request.current });
    post({ type: "preload", ids: PRELOAD_ORDER });
  }, [post, effects, fps]);

  useEffect(() => {
    if (lastFrameLimit.current === fps) return;
    lastFrameLimit.current = fps;
    if (ready.current && !releasing.current) post({ type: "fps", value: fps });
  }, [fps, post]);

  useEffect(() => {
    const media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    const update = () => {
      if (ready.current && !releasing.current) {
        post({ type: "motion", value: visible.current && effects && motion.enabled });
      }
    };
    if (lastEffects.current !== effects) {
      lastEffects.current = effects;
      update();
    }
    media?.addEventListener("change", update);
    return () => media?.removeEventListener("change", update);
  }, [effects, post]);

  const onMessage = useCallback(
    (data: unknown) => {
      const message = data as StagePageMessage | StageWarmMessage;
      if (!message || typeof message !== "object") return;
      if (message.type === "loaded") {
        if (message.request === request.current) setFailed(null);
      } else if (message.type === "failed") {
        if (message.request == null || message.request === request.current) setFailed(message.error);
      } else if (message.type === "released") {
        if (releasing.current) unmount(); // 旧周期的 released 不会卸载新宿主：那时 releasing 已是 false
      }
      // warmed / preloadFailed 只影响缓存，不动界面
    },
    [unmount],
  );

  const select = useCallback(
    (id: string) => {
      selected.current = id;
      setFailed(null);
      if (ready.current) post({ type: "select", id, request: ++request.current });
    },
    [post],
  );

  const setStageRect = useCallback(
    (next: StageRect | null) => {
      setRect(next);
      const padding = Math.max(0, next?.left ?? 0);
      if (padding !== leftPadding.current) {
        leftPadding.current = padding;
        if (ready.current) post({ type: "viewport", leftPadding: padding });
      }
      const show = next != null;
      if (show !== visible.current) {
        visible.current = show;
        post({ type: "motion", value: show && motion.enabled }); // 隐藏时停掉可见动画，预热照常
      }
    },
    [post],
  );

  const api = useMemo<CommanderStageApi>(() => ({ setRect: setStageRect, select, failed }), [setStageRect, select, failed]);
  // HUD 在舞台上方。画布向左扩展，原占位矩形继续作为取景基准。
  const box = rect ? { ...rect, left: rect.left - leftPadding.current, width: rect.width + leftPadding.current } : HIDDEN_BOX;

  return (
    <Ctx.Provider value={api}>
      {mounted && (
        <div className="ss-stage-host" data-hidden={rect ? undefined : ""} style={box}>
          <Host
            key={cycle}
            ref={hostRef}
            page={STAGE_PAGE}
            title="指挥官舞台"
            inert
            style={{ inset: 0 }}
            onReady={onReady}
            onMessage={onMessage}
            onFail={(reason) => setFailed(reason)}
          />
        </div>
      )}
      {children}
    </Ctx.Provider>
  );
}
