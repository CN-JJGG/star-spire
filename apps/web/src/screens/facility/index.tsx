import { makeStyles } from "@fluentui/react-components";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { ArtanisFacility } from "./artanis";
import { SkinBox } from "../../ui";
import { FacilityHeader, commanderLook, panelGradient } from "./parts";
import { KerriganFacility } from "./kerrigan";
import { MengskFacility } from "./mengsk";
import { RaynorFacility } from "./raynor";
import { StukovFacility } from "./stukov";

/**
 * 设施族入口 —— 照 基线源代码/Desktop/Facility.cs:164-236 ShowFacility。
 * 面板本身是 MainViews 的兄弟：RowSpan=2 + Margin 0,54,0,0（BridgeWindow.xaml:232），
 * 94px 头部条常显，下面按指挥官分流到六个文件。
 *
 * 页签状态（Facility.cs:239 raynorBountyTab / :376 cultureTab）在源码里是 BridgeWindow 的实例字段，
 * 2026-12-07 审计 M13 判它必须跨进出保留，所以提在这里；离开设施页即随之卸载。
 */
export interface FacilityTabs {
  bounty: boolean;
  culture: boolean;
}
const INITIAL_TABS: FacilityTabs = { bounty: false, culture: false };

const useStyles = makeStyles({
  /**
   * BridgeWindow.xaml:232 —— Margin 0,54,0,0 · RowSpan 2 · Background #06101C。
   * 54 让给顶栏；底部 51 让给 shell/SessionChrome 的 RaceDock（设施面板在基线里是它的兄弟，不盖住它）。
   */
  root: {
    position: "absolute",
    inset: 0,
    top: "var(--ss-panel-offset)",
    bottom: "var(--ss-dock-offset)",
    display: "flex",
    flexDirection: "column",
    overflow: "hidden",
    background: "#06101C",
  },
  /** Facility.cs:199 —— 面板底色是强调色 /7 → #050B12 的渐变 */
  tint: { position: "absolute", inset: 0, pointerEvents: "none" },
  /** BridgeWindow.xaml:257 —— Grid Row=1 · Margin 12,4,12,12 */
  body: { position: "relative", display: "flex", flex: 1, minHeight: 0, margin: "4px 12px 12px" },
  /** BridgeWindow.xaml:258 —— CommandSkin State="<prefix>-panel" 打底（按贴图自身尺寸铺） */
  bodySkin: { position: "absolute", inset: 0 },
  /** BridgeWindow.xaml:259 —— ScrollViewer Margin 10，纵向可滚 */
  scroll: { position: "relative", flex: 1, minWidth: 0, margin: "10px", overflowY: "auto", overflowX: "hidden" },
  /** BridgeWindow.xaml:259 —— StackPanel Margin 10,6,10,12 */
  content: { position: "relative", display: "flex", flexDirection: "column", minHeight: "100%", padding: "6px 10px 12px 10px" },
  empty: { margin: "auto", color: "#9FB6C8" },
});

export default function FacilityScreen() {
  const s = useStyles();
  const { send } = useSession();
  const state = useFrames();
  const navigate = useNavigate();
  // 帧是判别联合：读之前先判 commander，分派到各自的成员类型。
  const frame = latestOf(state, "facility");
  const [tabs, setTabs] = useState<FacilityTabs>(INITIAL_TABS);

  // Facility.cs:89 OpenFacility -> Send({action:"facility"})：进这一屏就先要一份快照。
  useEffect(() => {
    send({ action: "facility" });
  }, [send]);

  // Facility.cs:206-210 —— 进德哈卡设施 = 进原始进化腔（PrimalStage 整块接管，不画横幅）。
  // 在渲染期改导航、不用 replace：替换会抹掉设施这条历史，退出进化腔时就没有落点了；
  // 放进 effect 又要落在下面的提前 return 之后，hook 顺序会变（React #310）。
  if (frame?.commander === "dehaka") navigate("../primal");
  // dehaka 已交给进化腔那屏；其余五个成员里只有这四个有自己的页（蒙斯克走下面的 mengsk 分支）。

  if (!frame) {
    return (
      <div data-screen="facility" className={s.root}>
        <span className={s.empty}>指挥官设施正在载入…</span>
      </div>
    );
  }

  const look = commanderLook(frame.commander);
  const running = frame.running;
  // frame 由各页显式传（每页拿到的是自己那个成员），common 只放跨指挥官一样的部分
  const common = { accent: look.accent, prefix: look.prefix, running, send, tabs, onTabs: setTabs };

  return (
    <div data-screen="facility" className={s.root}>
      <span aria-hidden className={s.tint} style={{ background: panelGradient(look.accent) }} />
      <FacilityHeader frame={frame} />
      <div className={s.body}>
        <SkinBox state={look.prefix + "-panel"} stretch style={{ position: "absolute", inset: 0 }} />
        <div className={s.scroll}>
          <div className={s.content}>
            {frame.commander === "stukov" ? (
              <StukovFacility {...common} frame={frame} />
            ) : frame.commander === "kerrigan" ? (
              <KerriganFacility {...common} frame={frame} />
            ) : frame.commander === "artanis" ? (
              <ArtanisFacility {...common} frame={frame} />
            ) : frame.commander === "mengsk" ? (
              <MengskFacility {...common} frame={frame} />
            ) : frame.commander === "raynor" ? (
              <RaynorFacility {...common} frame={frame} />
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
