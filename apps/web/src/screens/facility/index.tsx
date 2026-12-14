import { useEffect, useState } from "react";
import { Navigate, useNavigate, useParams } from "react-router-dom";
import { previewCommander, previewFacilityFrame } from "../../dev/commanderPreview";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { Button, Card, CommanderScreen, EmptyState, SectionHeader, Wallet } from "../../ui/commander";
import { AbathurFacility } from "./abathur";
import { ArtanisFacility } from "./artanis";
import { KerriganFacility } from "./kerrigan";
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
  const { run, panel } = useParams();
  const section = stukovPanel(panel);
  const route = latestOf(state, "route");
  // 帧是判别联合：按 commander 分派到各自的成员类型（facility/types.ts）。
  // ?commander=xxx 时用样本帧顶掉会话帧（预览用，见 dev/commanderPreview.ts）。
  const frame = previewFacilityFrame(previewCommander()) ?? latestOf(state, "facility");
  const credits = state.wallet?.credits ?? frame?.credits;
  const [tabs, setTabs] = useState<FacilityTabState>(INITIAL_TABS);

  // Facility.cs:89 OpenFacility -> Send({action:"facility"})：进这一屏就先要一份快照。
  useEffect(() => {
    if (state.connected) send({ action: "facility" });
  }, [section, state.connected, send]);

  if (panel && (!section || (route && route.commander !== "stukov") || (section === "lab" && route?.stukovLab === false))) {
    return <Navigate to={`/session/${encodeURIComponent(run ?? "")}/facility`} replace />;
  }

  if (!frame || (section && (frame.commander !== "stukov" || (section === "lab" && !frame.lab)))) {
    return (
      <CommanderScreen id={section ? "stukov" : route?.commander ?? "raynor"} dataScreen="facility" banner={null}>
        <EmptyState text="指挥官设施正在载入…" />
      </CommanderScreen>
    );
  }

  // Facility.cs:206-210 —— 德哈卡的设施就是原始进化腔（PrimalStage 整块接管）。
  // 但**不做渲染期自动跳转**：帧是流式到达的，只要有一瞬「最新的帧是 dehaka」就会被踢到 /primal，
  // 回放或快速切帧时表现为"点佣兵事务所却进了进化腔"。改成给一颗显式入口，玩家点了才走。
  if (frame.commander === "abathur") {
    return <AbathurFacility key={run} frame={frame} onExit={() => navigate("../route")} />;
  }
  if (frame.commander === "dehaka") {
    return (
      <CommanderScreen
        id="dehaka"
        dataScreen="facility"
        backdrop={BACKDROP.dehaka.path}
        backdropOpacity={BACKDROP.dehaka.opacity}
        backdropPosition={BACKDROP.dehaka.position}
        right={<Wallet label="可用军费" value={credits ?? frame.credits} />}
      >
        <SectionHeader title="原始进化腔" sub="德哈卡的设施在进化腔里" />
        <Card tone="raised">
          <span className="ck-card-text">基因与器官配置在原始进化腔里进行。</span>
          <div className="ck-card-foot">
            <Button variant="primary" size="lg" onClick={() => navigate("../primal")}>
              进入原始进化腔
            </Button>
          </div>
        </Card>
      </CommanderScreen>
    );
  }

  const running = frame.running;
  // 帧由各页显式传（每页拿到的是自己那个成员），common 只放跨指挥官一样的部分
  const common = { running, send, tabs, onTabs: setTabs };
  const art = BACKDROP[frame.commander];

  return (
    <CommanderScreen
      id={frame.commander}
      title={section ? STUKOV_PANELS[section].title : undefined}
      dataScreen="facility"
      backdrop={art?.path}
      backdropOpacity={art?.opacity}
      backdropPosition={art?.position}
      right={<Wallet label="可用军费" value={credits ?? frame.credits} />}
    >
      {frame.commander === "stukov" ? (
        <StukovFacility key={section ?? "chamber"} frame={frame} running={running} send={send} panel={section} />
      ) : frame.commander === "kerrigan" ? (
        <KerriganFacility {...common} frame={frame} />
      ) : frame.commander === "artanis" ? (
        <ArtanisFacility {...common} frame={frame} />
      ) : frame.commander === "mengsk" ? (
        <MengskFacility {...common} frame={frame} />
      ) : frame.commander === "raynor" ? (
        <RaynorFacility {...common} frame={frame} />
      ) : null}
    </CommanderScreen>
  );
}
