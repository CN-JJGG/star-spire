import { useLocation, useNavigate } from "react-router-dom";
import { latestMengskPage, latestOf, useFrames } from "../session/store";
import { Hud, journeyTitle } from "../screens/route/Hud";
import { useEffect } from "react";
import { useAudio } from "../audio";
import { openWiki } from "../screens/console/wiki";
import { openConsole } from "../screens/console";

/** 把 route 帧的 race 交给音频层（只认三个合法阵营，其余取值忽略）。 */
function setRaceFromFrame(audio: ReturnType<typeof useAudio>, frame: unknown) {
  const race = (frame as { race?: unknown } | null)?.race;
  if (typeof race === "string" && ["terran", "zerg", "protoss"].includes(race)) audio.setRace(race);
}
import { JourneyDock, stukovPanel } from "./dock";
import { useJourneyMenu } from "./useJourneyMenu";
import type { ScreenName } from "./frameRoutes";
import { motion } from "../ui";

/**
 * 局内全局外框：54px 顶栏 + 51px RaceDock（BridgeWindow.xaml:54-87 / :466-470）。
 *
 * 基线里这两条属于 Route，而 Market / BagPanel / FacilityPanel 是 Route 的**兄弟面板**
 * （RowSpan=2 + Margin 0,54,0,0），所以商店/军备库/设施/帝国财政/进化腔都看得见它们 ——
 * 星图与事件屏自带，其余屏由这里补上（审计 a09/a13/a15/a18/a19 的一致结论：
 * 少了这条，玩家进屏就出不来）。
 */
export function SessionChrome() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const state = useFrames();
  const frame = latestOf(state, "route");
  // a09 严重 1：这三颗钮在回调缺失时是永久禁用的，基线里它们常驻可用（BridgeWindow.xaml:71-73）
  const audio = useAudio();
  // CommandDeck.cs:58-62 —— 按钮音按阵营换 key；不设就永远停在 terran（审计 a23 S3）
  useEffect(() => setRaceFromFrame(audio, frame), [audio, frame]);
  const match = /^\/session\/([^/]+)\/([^/]+)(?:\/([^/]+))?/.exec(pathname);
  const run = match?.[1] ?? "";
  const screen = (match?.[2] ?? "") as ScreenName;
  // 星图、事件屏与通关结算画面自己铺满整屏，不挂这两条
  const showChrome = !!run && !!frame && screen !== "route" && screen !== "story" && screen !== "victory";
  const onConsole = openConsole;
  const onSettings = () => navigate("/settings");
  const openMenu = useJourneyMenu({ journey: frame ?? undefined, onConsole, onSettings, shortcut: showChrome && screen !== "setup" });
  if (!showChrome || !frame) return null;
  return (
    // 「界面动画」总闸（HomeMenu.cs:85 / CommandDeck.cs:163-168 Reveal）：关掉时 motion.reveal 是 undefined，
    // 不是「另一种更短的动画」。key=run —— 路由只换 <Outlet>，本组件不卸载；
    // 只有换了这一局才该重播一次，屏与屏之间基线是不淡的（OverlayPanel.cs:34）。
    <div key={run} style={{ position: "absolute", inset: 0, pointerEvents: "none", zIndex: 3, ...motion.reveal }}>
      <div style={{ pointerEvents: "auto" }}>
        <Hud
          frame={frame}
          title={journeyTitle(frame, run)}
          audioLabel={audio.muted ? "开声" : "静音"}
          onAudio={() => audio.toggle()}
          onInventory={() => navigate(`/session/${run}/inventory`)}
          onMenu={openMenu}
          onConsole={onConsole}
          onSettings={onSettings}
          onWiki={() => openWiki()}
        />
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, pointerEvents: "auto" }}>
        <JourneyDock
          frame={frame}
          screen={screen}
          facilityPanel={screen === "facility" ? (match?.[3] === "bounty" || match?.[3] === "cantina" || match?.[3] === "leviathan" ? match[3] : stukovPanel(match?.[3])) : undefined}
          mengskTab={screen === "mengsk" ? latestMengskPage(state)?.tab : undefined}
          onNavigate={(target: string) => {
            if (target === "map") navigate(`/session/${run}/route`);
            else navigate(`/session/${run}/${target === "fiscal" ? "mengsk" : target}`);
          }}
        />
      </div>
    </div>
  );
}
