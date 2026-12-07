import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState } from "react";
import type { GenericFrame, MengskFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { AssetImage, SkinBox } from "../../ui";
import { deck } from "../../audio";
import { BUST as BUSTS } from "../facility/parts";
import { Fiscal } from "./Fiscal";
import { Policy, type PolicyFilter } from "./Policy";
import { ACCENT, num } from "./parts";
import type { Obj } from "./parts";

/**
 * 蒙斯克屏 —— 帝国财政 / 帝国政策，即 FacilityPanel 的两个页（BridgeWindow.xaml:231-261）。
 *
 * 页签由帧决定：mengsk_fiscal / mengsk_policy 各自调 SetupMengskHeader(msg, NavMengskX, …)，
 * 帧到哪页就画哪页（BridgeWindow.xaml.cs:103-104、MengskStatecraft.cs:115 / :413）；没有帧时面板
 * 是 Collapsed（xaml:231），所以这里也不挂载即发动作、不画空态文案。
 * 54 顶栏与 51 RaceDock 由路由壳（shell/SessionChrome）提供，本屏只让出顶栏的 54px。
 */
const useStyles = makeStyles({
  /** 面板底色 = SetupMengskHeader 的 LinearGradientBrush(#220F10 → #080F18, 90)（MengskStatecraft.cs:53-56） */
  root: {
    position: "absolute",
    inset: 0,
    top: "var(--ss-panel-offset)",
    display: "flex",
    flexDirection: "column",
    background: "linear-gradient(to bottom, #220F10 0%, #080F18 100%)",
    color: "var(--ss-window-fg)",
  },
  /** Reveal 是 0→1 的透明度动画（CommandDeck.cs:163-168，220ms），首次出现才播 */
  box: { position: "relative", flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  /** 横幅行：Grid Row 94 · Margin 12,8,12,4（BridgeWindow.xaml:232-234）→ 横幅实高 82 */
  banner: { position: "relative", height: "82px", margin: "8px 12px 4px", overflow: "hidden", flexShrink: 0 },
  /** DockPanel Margin 12,8,16,8（BridgeWindow.xaml:236）→ 内行 66；76 的头像被 ClipToBounds 上下各切 5 */
  bannerDock: { position: "relative", display: "flex", alignItems: "center", height: "100%", margin: "8px 16px 8px 12px" },
  /** 立绘 76×76 · CornerRadius 4 · #688BA4 1.5px · #0A1622 · ClipToBounds（BridgeWindow.xaml:237-239） */
  portrait: {
    position: "relative",
    width: "76px",
    height: "76px",
    marginRight: "14px",
    borderRadius: "4px",
    border: "1.5px solid #688BA4",
    background: "#0A1622",
    overflow: "hidden",
    flexShrink: 0,
  },
  bannerText: { display: "flex", flexDirection: "column", justifyContent: "center", minWidth: 0, flex: 1 },
  /** FacilityOwner 14 SemiBold / FacilityName 25 Bold（BridgeWindow.xaml:250-251） */
  owner: { fontSize: "14px", fontWeight: 600 },
  name: { fontSize: "25px", fontWeight: "bold", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" },
  /** 钱包：Padding 14,7 · CornerRadius 4 · #B00A1925 · #768D9E 1px（BridgeWindow.xaml:240） */
  wallet: {
    marginLeft: "auto",
    display: "flex",
    alignItems: "center",
    padding: "7px 14px",
    borderRadius: "4px",
    background: "#0A1925B0",
    border: "1px solid #768D9E",
  },
  /** 「可用军费」11.5 #A7C4D6 / 数值 17 Bold（BridgeWindow.xaml:244-245） */
  walletLabel: { fontSize: "11.5px", color: "#A7C4D6" },
  walletValue: { fontSize: "17px", fontWeight: "bold", whiteSpace: "nowrap" },
  /** 内容区：Grid Margin 12,4,12,12（xaml:257）+ ScrollViewer Margin 10（:259）+ StackPanel Margin 10,6,10,12 */
  body: { position: "relative", flex: 1, minHeight: 0, margin: "4px 12px 12px", display: "flex" },
  /** width:100% 叠在 margin 上会把滚动区撑出容器：横向滚出 10px、竖向裁掉一截内容 */
  scroll: { position: "relative", flex: 1, minHeight: 0, minWidth: 0, overflowY: "auto", overflowX: "hidden", margin: "10px" },
  content: { position: "relative", margin: "6px 10px 12px" },
});

/**
 * 帧对象 → 宽容读取器（字段见 Backend/slay_mengsk_statecraft.py:1670-1711）。
 * 帧本身已经是 MengskFrame（展开拷一份，键集不变）；这一层只把键交给 Fiscal / Policy 按名取字段。
 */
const asObj = (frame: MengskFrame | null): Obj | null => (frame ? ({ ...frame } as Obj) : null);

/** Market.cs:134-146 ShopBust —— 蒙斯克那张 .31,.12,.70,.58（表在 facility/parts.tsx 的 BUST）。
 *  等宽高图框 76×76 + UniformToFill：显示尺寸由较窄的一边定，溢出交给 overflow:hidden 裁，居中取景。 */
const BUST = BUSTS.mengsk;
const bustWidth = 76 / (BUST[2] - BUST[0]);
const bustHeight = 76 / (BUST[3] - BUST[1]);
const bustSlide = (offset: number, size: number) => (-offset * size + Math.max(0, (size - 76) / 2)) / size;

const HEADER = {
  fiscal: { owner: "泰伦帝国 · 克哈中央财政与治安署", name: "帝国财政" },
  policy: { owner: "泰伦帝国 · 奥古斯特格勒政体与立法局", name: "帝国政策" },
} as const;

type Tab = keyof typeof HEADER;

/** CommandDeck.cs:165 —— 受 SystemParameters.ClientAreaAnimation 门控的出现动画 */
const revealOn = () => typeof matchMedia !== "function" || !matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function MengskScreen() {
  const s = useStyles();
  const { send } = useSession();
  const state = useFrames();

  // 页 = 最近到达的那帧 mengsk_*（BridgeWindow.xaml.cs:103-104）；seq 是到达序，别的帧到了不换页、也不收面板。
  /** xaml:231 —— 面板在帧到之前是 Collapsed；进这一屏前收过的旧帧不算（基线 route 帧会把它关掉） */
  const atMount = useRef(state.count);
  const fresh = (frame: GenericFrame | null) => (frame && frame.seq > atMount.current ? frame : null);
  // 事件名是两个字面量而不是拼出来的字符串 —— 这样 latestOf 才拿得到 MengskFrame（否则只有 GenericFrame）
  const policyFrame = fresh(latestOf(state, "mengsk_policy"));
  const fiscalFrame = fresh(latestOf(state, "mengsk_fiscal"));
  const tab: Tab | null =
    !fiscalFrame && !policyFrame
      ? null
      : policyFrame && (!fiscalFrame || policyFrame.seq > fiscalFrame.seq)
        ? "policy"
        : "fiscal";
  const snap = tab ? asObj(latestOf(state, tab === "policy" ? "mengsk_policy" : "mengsk_fiscal")) : null;
  const [filter, setFilter] = useState<PolicyFilter>("全部");
  const scroll = useRef<HTMLDivElement>(null);
  const shown = useRef(false);

  /** MengskStatecraft.cs:43 —— 换页时 FacilityScroll.ScrollToTop() */
  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = 0;
  }, [tab]);

  /** BridgeWindow.xaml.cs:79 —— 战斗锁跟着 route 帧走（面板内的禁用态本身读的是 mengsk 快照） */
  // session.py:394 —— route 帧的 running 每帧都发；没有 route 帧 = 还没连上星图
  const running = latestOf(state, "route")?.running === true;
  useEffect(() => {
    deck.setBattle(running);
  }, [running]);

  const credits = snap ? num(snap, "credits") : 0;
  const floor = snap ? num(snap, "creditFloor") : 0;
  const head = HEADER[tab ?? "fiscal"];

  return (
    <div className={s.root} data-screen="mengsk">
      {/* xaml:231 —— Visibility 绑第一个 mengsk 帧；没帧就整块不画（基线是 Collapsed） */}
      {tab && (
        <div
          className={s.box}
          style={!shown.current && revealOn() ? { opacity: 0, transition: "opacity 220ms linear" } : undefined}
          ref={(el) => {
            if (!el || shown.current || !revealOn()) return;
            shown.current = true;
            requestAnimationFrame(() => requestAnimationFrame(() => (el.style.opacity = "1")));
          }}
        >
          <div className={s.banner}>
            <SkinBox state="dominion-panel" stretch style={{ position: "absolute", inset: 0 }} />
            <div className={s.bannerDock}>
              <div className={s.portrait}>
                <AssetImage
                  path="assets/commanders/mengsk.png"
                  width={bustWidth}
                  height={bustHeight}
                  fit="cover"
                  alt="蒙斯克"
                  style={{ position: "absolute", left: bustSlide(BUST[0], bustWidth), top: bustSlide(BUST[1], bustHeight) }}
                />
              </div>
              <div className={s.bannerText}>
                <span className={s.owner} style={{ color: ACCENT }}>
                  {head.owner}
                </span>
                <span className={s.name} style={{ color: ACCENT }}>
                  {head.name}
                </span>
              </div>
              <div className={s.wallet}>
                <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={20} height={20} style={{ marginRight: "8px" }} />
                <div>
                  <div className={s.walletLabel}>可用军费</div>
                  {/* MengskStatecraft.cs:58-63 */}
                  <div className={s.walletValue} style={{ color: credits < 0 ? "#FF8A7E" : "#F6D78F" }}>
                    {`${credits} 军费（底线 ${floor}）`}
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className={s.body}>
            <SkinBox state="dominion-panel" stretch style={{ position: "absolute", inset: 0 }} />
            <div className={s.scroll} ref={scroll}>
              <div className={s.content}>
                {tab === "policy" ? (
                  snap ? (
                    <Policy snap={snap} filter={filter} onFilter={setFilter} />
                  ) : null
                ) : snap ? (
                  <Fiscal
                    snap={snap}
                    onSlider={(key, level) => send({ action: "mengsk_slider", key, level })}
                    /* 面板顶上的「帝国政策」页签（RouteHud.cs:19-22）：发帧，页由回来的 mengsk_policy 决定 */
                    onPage={() => send({ action: "mengsk_policy" })}
                  />
                ) : null}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
