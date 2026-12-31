import { FluentProvider, webDarkTheme, makeStyles } from "@fluentui/react-components";
import { Navigate, Outlet, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "./fixtures";
import { api, type JourneySummary } from "./session/http";
import { SessionProvider } from "./session/client";
import { renderScreen } from "./screens/routes";
import { FrameRouter } from "./shell/FrameRouter";
import { SessionChrome } from "./shell/SessionChrome";
import { GapOverlay } from "./shell/GapOverlay";
import { ManualSaveBridge } from "./shell/ManualSave";
import { DetailBridge } from "./shell/DetailBridge";
import { SettlementBridge } from "./shell/SettlementBridge";
import { AcquisitionBridge } from "./shell/AcquisitionBridge";
import { ErrorBoundary } from "./shell/ErrorBoundary";
import { AudioHost } from "./audio";
import { NoticeBridge, showNotice } from "./ui/notify";
import { OverlayHost } from "./ui/overlay";
import { CurtainHost } from "./ui/curtain";
import { CommanderStageProvider } from "./stage3d/CommanderStageProvider";
import { applyDisplay, applyWindowGeometry, readDisplay } from "./screens/settings/display";
import { useEffect, useRef, useState } from "react";
import "./styles/fonts.css";
import "./styles/tokens.css";
import "./styles/base.css";

const launcherTheme = {
  ...webDarkTheme,
  fontFamilyBase: "var(--ss-font)",
  fontFamilyNumeric: "var(--ss-font)",
  fontSizeBase200: "var(--ss-type-compact)",
  fontSizeBase300: "var(--ss-type-detail)",
  fontSizeBase400: "var(--ss-type-emphasis)",
  fontFamilyMonospace: "var(--ss-font-code)",
};

/**
 * 路由壳 —— 只做三件事：会话、浮窗宿主、屏幕挂载点。
 * 屏幕内容由各自的代理填（PORT-CONTRACT §5），这里**不写任何屏幕**。
 *
 * home  → screens/home    (Landing.cs / HomeMenu.cs / MenuPlate.cs)
 * setup → screens/setup   (CommanderLobby.cs …)
 * route → screens/route   (RouteChart.cs / RouteNode.cs / RouteHud.cs)
 * 其余屏幕是 /session/:run/* 下的占位，由后续代理补。
 */
const useStyles = makeStyles({
  app: {
    position: "relative",
    width: "100%",
    height: "100%",
    background: "var(--ss-window-bg)",
    color: "var(--ss-window-fg)",
    fontFamily: "var(--ss-font)",
    fontSize: "var(--ss-font-size)",
  },
  /** main 在浮窗栈非空时禁用（OverlayPanel.cs:35）；zIndex 让它成为层叠上下文（背景 < 常驻舞台 < HUD） */
  main: { position: "absolute", inset: 0, overflow: "hidden", zIndex: 0 },
});

/** 旅程列表：/api/journeys，离线时用 fixtures。 */
function useJourneys(): JourneySummary[] {
  const [items, setItems] = useState<JourneySummary[]>(isFixturesEnabled() ? FIXTURE_JOURNEYS.items : []);
  useEffect(() => {
    if (isFixturesEnabled()) return;
    const ctl = new AbortController();
    api
      .journeys(ctl.signal)
      .then((r) => setItems(r.items))
      .catch(() => setItems([]));
    return () => ctl.abort();
  }, []);
  return items;
}

function HomeRoute() {
  const journeys = useJourneys();
  const navigate = useNavigate();
  return <Outlet context={{ journeys, navigate }} />;
}

function SessionLayout() {
  return (
    <>
      <Outlet />
      {/* 局内全局外框：54 顶栏 + 51 RaceDock（除星图/事件屏外都由它提供） */}
      <SessionChrome />
    </>
  );
}

/** 最近一次进入的旅程；只有"设置"这类浮窗路由才用它续命（见下面的 sessionRun）。 */
let lastSessionRun = "";

export default function App() {
  const s = useStyles();
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    if (isFixturesEnabled()) return;
    const controller = new AbortController();
    void api.config("slay_display", controller.signal)
      .catch(() => ({}))
      .then(async (config) => {
        if (controller.signal.aborted) return;
        const value = readDisplay(config);
        applyDisplay(value);
        await applyWindowGeometry(value);
      })
      .catch((error) => {
        if (!controller.signal.aborted) showNotice(error.message, "画面设置");
      });
    return () => controller.abort();
  }, []);
  const rawRun = location.pathname.startsWith("/session/")
    ? decodeURIComponent(location.pathname.split("/")[2] ?? "")
    : "";
  // 新开的前端窗口或在首页刷新时：后端已有打开的存档则直接进入该存档页面，不留在首页。
  useEffect(() => {
    if (isFixturesEnabled()) return;
    if (location.pathname !== "/" && location.pathname !== "/home") return;
    const controller = new AbortController();
    void api.activeSession(controller.signal)
      .then((active) => {
        if (controller.signal.aborted || !active.run) return;
        navigate(`/session/${encodeURIComponent(active.run)}/route`, { replace: true });
      })
      .catch(() => { /* 查询失败时按普通首页处理 */ });
    return () => controller.abort();
    // 仅在启动挂载时检查一次；应用内主动返回首页时不恢复会话。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  // 设置是浮窗（OptionsDialog.cs:163 的 ToolWindow），打开它**不**断开旅程：
  // 基线里会话是独立进程，翻设置页时游戏照常跑；这里用最后一次 run 续命。
  const inSettings = location.pathname.startsWith("/settings");
  if (!inSettings) lastSessionRun = rawRun;
  const sessionRun = inSettings ? lastSessionRun : rawRun;
  const load = useRef<{ run: string; key: string; slot?: string }>();
  if (load.current?.run !== sessionRun) load.current = undefined;
  const isLoad = !!rawRun && location.state?.loadJourney === true;
  if (isLoad) load.current = { run: rawRun, key: location.key, slot: location.state.slot || undefined };
  // 消费本次导航的槽位，避免刷新或通过历史记录重新回滚存档。
  useEffect(() => {
    if (isLoad) navigate(location.pathname + location.search, { replace: true });
  }, [isLoad, location.pathname, location.search, navigate]);
  const saveRoute = location.pathname === "/saves" || (!!rawRun && location.pathname.endsWith("/saves"));
  const saveFrom = location.state?.saveFrom;
  const background = saveRoute
    ? typeof saveFrom === "string" ? saveFrom : rawRun ? `/session/${encodeURIComponent(rawRun)}/route` : "/home"
    : undefined;
  return (
    <FluentProvider theme={launcherTheme} style={{ height: "100%", lineHeight: 1.321 }}>
      <SessionProvider run={sessionRun} slot={load.current?.slot} loadKey={load.current?.key} onOpenError={(message) => {
        navigate("/home", { replace: true });
        showNotice(message, "无法读取旅程");
      }}>
        <div className={s.app}>
          <div className={s.main} data-main>
            {/* 常驻指挥官舞台（首页预热、选人页复用、进入旅程释放） */}
            <CommanderStageProvider>
            {/* 渲染异常由边界接住，回退分支改为抛错 */}
            <ErrorBoundary where="路由" route={location.pathname}>
            <Routes location={background}>
              <Route path="/" element={<HomeRoute />}>
                <Route index element={<Navigate to="home" replace />} />
                <Route path="home" element={renderScreen("home")} />
                <Route path="*" element={<Outlet />} />
              </Route>
              <Route path="/setup" element={renderScreen("setup")} />
              <Route path="/settings" element={renderScreen("settings")} />
              <Route path="/session/:run" element={<SessionLayout />}>
                <Route index element={<Navigate to="route" replace />} />
                <Route path="setup" element={renderScreen("setup")} />
                <Route path="route" element={renderScreen("route")} />
                <Route path="story" element={renderScreen("story")} />
                <Route path="victory" element={renderScreen("victory")} />
                <Route path="shop" element={renderScreen("shop")} />
                <Route path="inventory" element={renderScreen("inventory")} />
                <Route path="facility/:panel?" element={renderScreen("facility")} />
                <Route path="mengsk" element={renderScreen("mengsk")} />
                <Route path="primal" element={renderScreen("primal")} />
                <Route path="console" element={renderScreen("console")} />
              </Route>
              <Route path="*" element={<Navigate to="/home" replace />} />
            </Routes>
            {saveRoute && (
              <Routes>
                <Route path="/saves" element={renderScreen("saves")} />
                <Route path="/session/:run/saves" element={renderScreen("saves")} />
              </Routes>
            )}
            </ErrorBoundary>
            </CommanderStageProvider>
          </div>
          {/* 帧 → 屏：只有 /session/* 路径会被帧驱动（FrameRouter 内部判定） */}
          <FrameRouter />
          {/* 音频层：第一次 mousedown 才 resume（浏览器自动播放策略） */}
          <AudioHost />
          {/* 迁移缺口：有缺口就画出来，截图里没有它才算迁完 */}
          <GapOverlay />
          <OverlayHost />
          <CurtainHost />
          <NoticeBridge />
          {/* 事件详情：event_detail 帧一到就开，与当前屏幕无关（BridgeWindow.xaml.cs:97） */}
          <DetailBridge />
          {/* 手动存档浮窗：save_prompt 帧到了就弹（SaveBrowser.cs:29-42） */}
          <ManualSaveBridge />
          {/* 单关结算：settlement 帧到了就盖一层结算页，任意关卡胜利都走这里 */}
          <SettlementBridge />
          {/* 获取物品提示：acquired 帧排进独立队列，一帧一窗（不进浮窗栈，战斗中只排队） */}
          <AcquisitionBridge />
        </div>
      </SessionProvider>
    </FluentProvider>
  );
}
