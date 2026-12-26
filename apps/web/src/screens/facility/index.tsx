import PrimalScreen from "../primal";
import { Training } from "../../ui/commander/Training";
import { useEffect, useState } from "react";
import { Navigate, useLocation, useNavigate, useParams } from "react-router-dom";
import { previewCommander, previewFacilityFrame } from "../../dev/commanderPreview";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { Button, CommanderScreen, EmptyState, Stat, Wallet } from "../../ui/commander";
import { AbathurFacility } from "./abathur";
import { ArtanisFacility } from "./artanis";
import { KerriganFacility } from "./kerrigan";
import { LeviathanFacility } from "./leviathan";
import { MengskFacility } from "./mengsk";
import { RaynorFacility } from "./raynor";
import { StukovFacility } from "./stukov";
import { STUKOV_PANELS, stukovPanel } from "../../shell/dock";
import type { FacilityTabState } from "./types";

/**
 * 设施族入口 —— 照 基线源代码/Desktop/Facility.cs:164-236 ShowFacility。
 * 面板本身是 MainViews 的兄弟：让出 54 顶栏与 51 底栏（BridgeWindow.xaml:232 / shell/SessionChrome）。
 * 外壳与横幅在这里画一次，六个指挥官页只画内容（ui/commander 的控件）。
 *
 * 页签状态（Facility.cs:239 raynorBountyTab / :376 cultureTab）在源码里是 BridgeWindow 的实例字段，
 * 2026-12-07 审计 M13 判它必须跨进出保留，所以提在这里；离开设施页即随之卸载。
 */
const INITIAL_TABS: FacilityTabState = { bounty: false };

/**
 * 每个指挥官一张背景美术（assets/commanders/ 下的三张 + 星野），由外壳统一铺，
 * 页里只管自己的主视觉与内容。position 决定把哪一块留在屏内。
 */
const BACKDROP: Record<string, { path: string; opacity: number; position: string }> = {
  raynor: { path: "assets/mainmenustars.png", opacity: 0.55, position: "50% 30%" },
  artanis: { path: "assets/commanders/background_nebula.png", opacity: 0.5, position: "50% 40%" },
  kerrigan: { path: "assets/commanders/background_nebula.png", opacity: 0.55, position: "50% 60%" },
  stukov: { path: "assets/commanders/background_swarm.png", opacity: 0.42, position: "50% 45%" },
  mengsk: { path: "assets/commanders/background_void.png", opacity: 0.5, position: "50% 35%" },
  dehaka: { path: "assets/commanders/background_swarm.png", opacity: 0.35, position: "50% 20%" },
};

export default function FacilityScreen() {
  const { send } = useSession();
  const state = useFrames();
  const navigate = useNavigate();
  const { search, state: navigation } = useLocation();
  const { run, panel } = useParams();
  const section = stukovPanel(panel);
  const rayPanel = panel === "bounty" || panel === "cantina";
  const leviathan = panel === "leviathan";
  const route = latestOf(state, "route");
  // 帧是判别联合：按 commander 分派到各自的成员类型（facility/types.ts）。
  // ?commander=xxx 时用样本帧顶掉会话帧（预览用，见 dev/commanderPreview.ts）。
  const frame = previewFacilityFrame(previewCommander()) ?? latestOf(state, "facility");
  const credits = state.wallet?.credits ?? frame?.credits;
  const [training,setTraining]=useState(false);
  useEffect(() => {
    setTraining(!panel && frame?.commander === "kerrigan" && !!navigation?.trainingId);
  }, [run, panel, frame?.commander, navigation?.trainingId]);
  useEffect(()=>{
    if(!training)return;
    const escape=(e:KeyboardEvent)=>{if(e.key==="Escape"&&!e.defaultPrevented){
      e.stopPropagation();e.preventDefault();setTraining(false);
    }};
    window.addEventListener("keydown",escape,true);
    return ()=>window.removeEventListener("keydown",escape,true);
  },[training]);
  const [tabs, setTabs] = useState<FacilityTabState>(INITIAL_TABS);

  // Facility.cs:89 OpenFacility -> Send({action:"facility"})：进这一屏就先要一份快照。
  useEffect(() => {
    if (state.connected) send({ action: "facility" });
  }, [panel, state.connected, send]);

  if (panel && !(leviathan && (!route || (previewCommander() ?? route.commander) === "kerrigan")) && !(rayPanel && (!route || route.commander === "raynor")) && (!section || (route && route.commander !== "stukov") || (section === "lab" && route?.stukovLab === false))) {
    return <Navigate to={`/session/${encodeURIComponent(run ?? "")}/facility`} replace />;
  }

  if (!frame || (leviathan && frame.commander !== "kerrigan") || (section && (frame.commander !== "stukov" || (section === "lab" && !frame.lab)))) {
    return (
      <CommanderScreen id={section ? "stukov" : route?.commander ?? "raynor"} dataScreen="facility" banner={null}>
        <EmptyState text="指挥官设施正在载入…" />
      </CommanderScreen>
    );
  }

  if (frame.commander === "abathur") {
    return <AbathurFacility key={run} frame={frame} onExit={() => navigate("../route")} />;
  }
  if (frame.commander === "dehaka") {
    // A stale facility frame must never open another commander's editor.
    if (!previewCommander() && route?.commander && route.commander !== "dehaka") {
      return <EmptyState text="指挥官设施正在载入…" />;
    }
    return <PrimalScreen key={run} />;
  }

  if (leviathan && frame.commander === "kerrigan") {
    const queens = frame.training?.extras?.filter(item => item.category === "queen" && !item.owned);
    return <LeviathanFacility key={run} data={frame.leviathan} running={!!(frame.running || route?.running)} send={send}
      pointQueens={queens?.map(queen => ({
        id: queen.id.replace(/^kh_queen::/, ""), price: queen.price,
        open: () => navigate({ pathname: "../facility", search }, { state: { trainingId: queen.id } }),
      }))}
      onOpenEvolution={queenId => navigate({ pathname: "../facility", search }, { state: { queenId } })} />;
  }

  const running = frame.running;
  // 帧由各页显式传（每页拿到的是自己那个成员），common 只放跨指挥官一样的部分
  const common = { running, send, tabs, onTabs: setTabs };
  const art = BACKDROP[frame.commander];
  const hero=!section&&(frame.commander==="stukov"||frame.commander==="kerrigan")?frame:null;
  const open=training&&hero?.training;
  const shopHint = hero?.training?.extras?.length ? "每层刷新 4 项技能。虫母与异虫消耗品另有 4 个共享栏位。" : "每层刷新四个英雄技能";

  return (
    <CommanderScreen
      id={frame.commander}
      title={open ? "点数商店" : section ? STUKOV_PANELS[section].title : panel === "bounty" ? "悬赏栏" : panel === "cantina" ? "游骑兵酒吧" : undefined}
      dataScreen="facility"
      backdrop={art?.path}
      backdropOpacity={art?.opacity}
      backdropPosition={art?.position}
      right={<div className="ht-nav">
        {hero && <Button variant="primary" disabled={!hero.training} title={open?"返回进化腔":hero.training?shopHint:"解锁英雄后开放"} onClick={()=>setTraining(!training)}>
          {open?"返回进化腔":"点数商店 · "+hero.remaining}
        </Button>}
        {open && hero
          ? <Stat label="可用属性点" value={hero.remaining + " 点"} tone="gold" />
          : <Wallet label="可用军费" value={credits ?? frame.credits} />}
      </div>}
    >
      {open&&hero?<Training key={open.cycle} shop={open} initialPick={navigation?.trainingId}
        balance={hero.remaining} busy={!!(running || route?.running)}
        buy={token=>send({action:"facility_buy",token})}/>:frame.commander === "stukov" ? (
        <StukovFacility key={section ?? "chamber"} frame={frame} running={running} send={send} panel={section} />
      ) : frame.commander === "kerrigan" ? (
        <KerriganFacility {...common} frame={frame} targetQueen={navigation?.queenId} />
      ) : frame.commander === "artanis" ? (
        <ArtanisFacility {...common} frame={frame} />
      ) : frame.commander === "mengsk" ? (
        <MengskFacility {...common} frame={frame} />
      ) : frame.commander === "raynor" ? (
        <RaynorFacility key={panel} {...common} frame={frame} panel={panel} />
      ) : null}
    </CommanderScreen>
  );
}
