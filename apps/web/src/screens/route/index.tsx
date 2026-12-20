import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Caption } from "../../ui";
import { useSession } from "../../session/client";
import { useJourneyMenu } from "../../shell/useJourneyMenu";
import { useLatest } from "../../session/store";
import { api } from "../../session/http";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import type { Action } from "../../protocol/actions";
import type { RouteFrame } from "../../protocol/frames";
import { usePreviewRouteFrame } from "../../dev/commanderPreview";
import { RouteChart } from "./Chart";
import { Hud, RaceDock } from "./Hud";
import { openWiki } from "../console/wiki";
import { openConsole } from "../console";
import { useAudio } from "../../audio/useAudio";

/**
 * 星图屏 —— RouteChart.cs / RouteNode.cs / RouteHud.cs 三份源码的合成：
 *   Hud（54 顶栏） + RouteChart（节点与连线） + RaceDock（底部六钮），层级照 BridgeWindow.xaml:52-124。
 *
 * 54 顶栏是**全局常显**的（xaml:54；市场 / 背包 / 设施是 MainViews 的兄弟，RowSpan=2 + Margin 0,54,0,0），
 * 所以 <Hud/> 从 ./Hud 单独导出，任何「有旅程在跑」的屏幕都能复用。
 * RaceDock 导航由本屏切换，商店由目标屏请求数据，其他设施仍按各自入口发送动作。
 */
export default function RouteScreen() {
  const { run = "" } = useParams();
  const navigate = useNavigate();
  const send = useSession().send;
  /** BridgeWindow.xaml:73 —— 静音钮：CommandDeck.cs:119-124 的 Toggle。 */
  const audio = useAudio();
  usePreviewRouteFrame();   // 出图用：?route=1 时推一份星图样本帧（后端没有对局时也能看星图）
  const route = useLatest("route");
  const frame = route as RouteFrame | null;
  const [title, setTitle] = useState("当前旅程");
  const giftOpened = useRef(false);
  const onConsole = openConsole;
  const onSettings = () => navigate("/settings");
  const openMenu = useJourneyMenu({
    journey: frame ? { running: frame.running, onSaves: () => navigate(`/session/${encodeURIComponent(run)}/saves`, { state: { saveFrom: `/session/${encodeURIComponent(run)}/route` } }) } : undefined,
    onConsole,
    onSettings,
    onReturnHome: () => navigate("/home"),
    shortcut: !!frame,
  });

  /**
   * ChartTitle 要的是存档名：BridgeWindow.xaml.cs:83 的 RenderRoute(msg, save.Name, running)。
   * route 帧里没有这个字段（session.py:394-407），只能按 run id 到旅程列表反查。
   */
  useEffect(() => {
    if (isFixturesEnabled()) {
      const hit = FIXTURE_JOURNEYS.items.find((item) => item.id === run);
      if (hit) setTitle(hit.name);
      return;
    }
    const controller = new AbortController();
    api
      .journeys(controller.signal)
      .then((result) => {
        const hit = result.items.find((item) => item.id === run);
        if (hit) setTitle(hit.name);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [run]);

  /** BridgeWindow.xaml.cs:85-90 —— 开局自动打开「初始馈赠」 */
  useEffect(() => {
    if (!frame || frame.running || giftOpened.current) return;
    const gift = frame.missions.find((mission) => mission.kind === "gift");
    if (!gift) return;
    giftOpened.current = true;
    send({ action: "select", mission: gift.id });
  }, [frame, send]);

  if (!frame) {
    return (
      <div data-screen="route" style={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", background: "#06101a" }}>
        {/* BridgeWindow.xaml.cs:58 —— 连接中的状态文案 */}
        <Caption>正在连接本局群岛服务器…</Caption>
      </div>
    );
  }

  return (
    <div data-screen="route" style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", background: "#06101a" }}>
      <Hud
        frame={frame}
        title={title}
        /** BridgeWindow.xaml.cs:92 —— running 时顶栏右侧的状态字；已通关的旅程常驻「一周目已通关」 */
        status={frame.running ? "关卡启动中或进行中" : frame.cleared ? "一周目已通关" : ""}
        onMenu={openMenu}
        onConsole={onConsole}
        onSettings={onSettings}
        onWiki={() => openWiki()}
        audioLabel={audio.muted ? "开声" : "静音"}
        onAudio={() => audio.toggle()}
        onInventory={() => {
          /* RouteHud.cs:128 → Bag.cs:15-18 —— RequestBag("战斗支援")：要库存，并带分类意图（分类查看 · 消耗品与遗物） */
          send({ action: "inventory" });
          navigate(`/session/${run}/inventory`, { state: { inventoryGroup: "战斗支援" } });
        }}
      />
      <RouteChart
        frame={frame}
        onSelect={(mission, preview) => {
          /**
           * RouteChart.cs:188 —— preview 节点发 preview、其余发 select；session.py:635 正是按 action=="preview" 判定。
           * protocol/actions.ts 还没有 Preview 成员（已报给 lead），先在这里补一次。
           */
          send(preview ? ({ action: "preview", mission } as unknown as Action) : { action: "select", mission });
        }}
      />
      {/* 底栏只负责导航至商店，商店自行请求快照；其余入口按原行为发送动作。 */}
      <RaceDock frame={frame} onNavigate={(screen) => navigate(`/session/${run}/${screen}`)} />
    </div>
  );
}
