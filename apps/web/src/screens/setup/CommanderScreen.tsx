import { makeStyles } from "@fluentui/react-components";
import lobbyJson from "../../../public/theme/lobby-catalog.json";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { WebViewHost, type WebViewHostHandle } from "../../stage3d/WebViewHost";
import type { StageHostMessage, StagePageMessage } from "../../stage3d/messages";
import {
  AssetImage,
  BlueAction,
  CatalogPan,
  GameTooltip,
  GoldAction,
  InfoSkin,
  ItemAction,
  MiniAction,
  PlayerAction,
  Strip,
  SupplySkin,
  UnitCardAction,
  UnitSkin,
  pub,
} from "../../ui";
import { ACCENT, BIO, isPreviewOnly, randomJourneyName, selectionLabel, type Officer } from "./data";
import { TextBox } from "./TextBox";

/**
 * 选指挥官页 —— 层级照 BridgeWindow.xaml:331-444（OfficerPage），行为照 CommanderLobby.cs。
 *
 * 骨架照 CommanderLobby.cs:124-133 的 LobbySizeChanged：
 *   scale = min(w/1120, h/746)        整屏按 1120×746 设计稿等比缩放
 *   width = w/scale                   窗口换算回设计稿坐标（缩放后画布比 1120 宽，多出来的居中让给两边）
 *   inset = max(34, (width-min(width,1520))*.5 + width*.058)
 *   controls = (inset, 91, 0, 50) 宽 530
 *   stage    = (max(inset+535, width*.455), 54, max(0,(width-1720)*.38), 0)
 * 本文件里所有像素都是设计稿坐标，由 layout 的 transform 一次性缩放。
 */
const DESIGN_W = 1120;
const DESIGN_H = 746;

function layoutMetrics() {
  const w = window.innerWidth;
  const h = window.innerHeight;
  const scale = Math.min(w / DESIGN_W, h / DESIGN_H);
  const width = w / scale;
  const inset = Math.max(34, (width - Math.min(width, 1520)) * 0.5 + width * 0.058);
  return {
    scale,
    inset,
    /** 画布 = 1120×746 设计稿，缩放到窗口里居中（LobbyLayout 的 ClipToBounds 由 overflow 承担）。 */
    left: (w - DESIGN_W * scale) / 2,
    top: (h - DESIGN_H * scale) / 2,
    stage: {
      left: Math.max(inset + 535, width * 0.455),
      right: Math.max(0, (width - 1720) * 0.38),
    },
  };
}

function useLayoutMetrics() {
  const [m, setM] = useState(layoutMetrics);
  useEffect(() => {
    const fit = () => setM(layoutMetrics());
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);
  return m;
}

const useStyles = makeStyles({
  /** BridgeWindow.xaml:331 —— Background #040C18 */
  /** 基线行高 = 字体 1.321 倍（body 上的全局规则被 FluentProvider 的 20px 覆盖，这里就地兜住） */
  root: {
    position: "absolute",
    inset: 0,
    overflow: "hidden",
    background: "#040c18",
    /** BridgeWindow.xaml:331 TextOptions.TextFormattingMode=Ideal / TextRenderingMode=ClearType；TextBlock.TextAlignment 默认 Left */
    lineHeight: 1.321,
    textAlign: "left",
    margin: 0,
    padding: 0,
    /** 全局的 antialiased 在深底上把笔画削细一圈，字看起来比原版（逐像素 ClearType）发虚 */
    WebkitFontSmoothing: "auto",
  },
  sky: { position: "absolute", inset: 0 },
  /** BridgeWindow.xaml:381 LobbyLayout（ClipToBounds），缩放后在窗口里居中 */
  /** will-change：缩放后的位图按窗口尺寸光栅，否则浏览器按 1120×746 出图再放大，整屏糊成马赛克 */
  layout: { position: "absolute", width: `1120px`, height: `746px`, transformOrigin: "0 0", willChange: "transform" },
  /** BridgeWindow.xaml:383 art:CommanderStage，IsHitTestVisible=False */
  stage: { border: "none", pointerEvents: "none" },
  /** CommanderLobby.cs:119 OfficerImage(item.Id, 900) —— 900px 立绘顶到窗口上下边就等比收 */
  stageArt: { position: "absolute", left: "50%", top: "50%", transform: "translate(-50%, -50%)" },
  /** 兜底时的舞台提示（与 primal 的腔体提示同一套样式） */
  stageNote: { position: "absolute", left: "12px", bottom: "10px", padding: "2px 6px", fontSize: "12px", color: "#a8c8da", background: "rgba(7,17,27,0.55)" },
  /** 整块画布按 scale 一次倍频之后，只光栅 1120×746 —— 小字要按 scale 先放大再缩，字高才不会被拉长 */
  hd: { willChange: "transform", transform: "scale(var(--ss-hd))" },
  /** 立绘兜底：1120×746 画布上的构造层，深度压在整个 LobbyLayout 底下（xaml:380-383），原版里它只会被 header 盖住 */
  stageFirst: { zIndex: -1 },
  /** BridgeWindow.xaml:384 —— Height 53 · Background #EA071726 · 下边框 #355C7C */
  header: {
    position: "absolute",
    left: 0,
    right: 0,
    top: 0,
    height: "53px",
    background: "rgba(7,23,38,0.918)",
    borderBottom: "1px solid #355c7c",
  },
  /** BridgeWindow.xaml:385 LobbyHeader Margin="32,4" —— 四列 Auto / Auto / * / Auto */
  headerGrid: {
    position: "absolute",
    inset: "4px 32px",
    display: "grid",
    gridTemplateColumns: "auto auto 1fr auto",
    alignItems: "center",
  },
  /** XAML 里每个 StackPanel 先垂直居中，再逐个子元素给 Margin；CSS 把这些外边距折进行的内边距。 */
  row: { display: "flex", alignItems: "center" },
  label: { fontSize: "13.5px", fontWeight: 600, color: "#d4e8f5", whiteSpace: "nowrap", marginRight: "6px" },
  /** BridgeWindow.xaml:390「随机命名」74×28 MiniAction Margin 6,0,0,0 Padding 4,1 */
  random: { flex: "0 0 auto", width: "74px", height: "28px", minWidth: "0", margin: "0 0 0 6px", padding: "1px 4px", fontSize: "12.5px" },
  /** BridgeWindow.xaml:396-399 PlayerAction：NodeButton 的模板不绑 Padding（BridgeWindow.xaml:49），高度就是 44+2 边框 */
  profile: { padding: 0 },
  /** BridgeWindow.xaml:397 ProfileName：Margin 8,0 · MaxWidth 120 · 14 SemiBold #E4F2FC */
  profileName: {
    maxWidth: "120px",
    margin: "0 8px",
    fontSize: "14px",
    fontWeight: 600,
    color: "#e4f2fc",
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
  },
  /** BridgeWindow.xaml:398 Grid 44×44：Image 35×35 UniformToFill + homeportraitframe 44×44 覆盖 */
  portrait: { position: "relative", width: "44px", height: "44px" },
  portraitArt: { position: "absolute", left: "4.5px", top: "4.5px", width: "35px", height: "35px" },
  portraitFrame: { position: "absolute", left: 0, top: 0, width: "44px", height: "44px" },
  /** BridgeWindow.xaml:401 LobbyControls Width 530，Margin（inset,91,0,50）由 LobbySizeChanged 给 */
  controls: { position: "absolute", width: "530px", display: "flex", flexDirection: "column" },
  /** 行高 68 / 105 / 59 / 31 / * / 42（BridgeWindow.xaml:401 的 RowDefinitions） */
  titleRow: { flex: "0 0 68px", display: "flex", flexDirection: "column", minHeight: 0 },
  titleLine: { display: "flex", alignItems: "center" },
  /** BridgeWindow.xaml:402 标题 25 Bold #EAF7FF；LobbyHint 13.5 #B5CEE0 Margin 0,4 */
  title: { fontSize: "25px", fontWeight: 700, color: "#eaf7ff" },
  back: { flex: "0 0 auto", width: "56px", height: "25px", minWidth: "0", margin: "0 0 0 14px", padding: "1px 4px", fontSize: "12.5px" },
  hint: { fontSize: "13.5px", color: "#b5cee0", marginTop: "4px" },
  /** BridgeWindow.xaml:403 Officers：横向 StackPanel，VerticalAlignment Top */
  officers: { flex: "0 0 105px", display: "flex", alignItems: "flex-start", minHeight: 0 },
  /** BridgeWindow.xaml:408 OfficerName 32 Bold #F0FAFF */
  officerName: { flex: "0 0 59px", display: "flex", alignItems: "center", fontSize: "32px", fontWeight: 700, color: "#f0faff" },
  /** BridgeWindow.xaml:409 页签行 31 高，VerticalAlignment Bottom —— 负边距让页签咬进信息框 8px */
  tabs: { position: "relative", zIndex: 1, flex: "0 0 31px", display: "flex", alignItems: "flex-end", minHeight: 0 },
  /** BridgeWindow.xaml:410 OfficerInfo 外框 Margin 0,2,0,12 */
  infoWrap: { position: "relative", flex: "1 1 0px", minHeight: 0, margin: "2px 0 12px" },
  infoFrame: { position: "absolute", inset: 0, border: "1px solid #3d678a", borderRadius: "2px", background: "linear-gradient(#e6061220, #dd040c17)" },
  /** BridgeWindow.xaml:419 内层 Border Margin 1 · #1888BFE6 */
  infoInner: { position: "absolute", inset: "1px", border: "1px solid rgba(136,191,230,0.094)", borderRadius: "1px" },
  /** BridgeWindow.xaml:420 OfficerInfoGlow 高 56 / :421 OfficerInfoAccent 高 2 */
  glow: { position: "absolute", left: "1px", right: "1px", top: "1px", height: "56px", pointerEvents: "none" },
  accent: { position: "absolute", left: "1px", right: "1px", top: "1px", height: "2px", pointerEvents: "none" },
  /** BridgeWindow.xaml:422 OfficerInfo Margin 1 —— 两列 144 / * */
  infoColumns: { position: "absolute", inset: "1px", display: "grid", gridTemplateColumns: "144px minmax(0, 1fr)" },
  /** BridgeWindow.xaml:423 RacePanel：右边框 #385C7B，网格底 #36050E18 */
  racePanel: { display: "flex", flexDirection: "column", minHeight: 0, borderRight: "1px solid #385c7b", background: "rgba(5,14,24,0.212)" },
  raceBody: { flex: "1 1 0px", display: "flex", alignItems: "center", justifyContent: "center", minHeight: 0 },
  /** BridgeWindow.xaml:425 78×78 径向渐变圆 + 70×70 阵营图标（stukov 再叠 52×52 的 zerg） */
  raceHalo: {
    position: "relative",
    width: "78px",
    height: "78px",
    borderRadius: "50%",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "radial-gradient(circle, rgba(4,13,24,0.4) 0%, rgba(4,13,24,0.133) 72%, rgba(4,13,24,0) 100%)",
  },
  raceIconRow: { display: "flex", alignItems: "center", justifyContent: "center" },
  raceIcon: { position: "absolute", width: "70px", height: "70px" },
  raceIconSecondary: { position: "absolute", width: "52px", height: "52px" },
  faction: { marginTop: "4px", fontSize: "15.5px", fontWeight: 600, color: "#eaf5fd", textAlign: "center" },
  /** BridgeWindow.xaml:426-437 RelicButton：Margin 6,2,6,6 Padding 8,5,8,7 HorizontalContentAlignment Stretch */
  /** XAML 的 Padding 由模板里的 Shell 边框承担（BridgeWindow.xaml:354-356），壳上再写一次就会进两遍 */
  relic: {
    width: "auto",
    margin: "2px 6px 6px",
    padding: 0,
    justifyContent: "stretch",
    "& > span": { padding: "5px 8px 7px" },
  },
  relicLabel: { display: "flex", alignItems: "center", marginBottom: "2px" },
  relicText: { marginLeft: "6px", fontSize: "11.5px", color: "#aec6d8" },
  /** BridgeWindow.xaml:433-435 RelicName 14 SemiBold #FFE096（Viewbox DownOnly：放不下就缩，不换行） */
  relicName: { fontSize: "14px", fontWeight: 600, color: "#ffe096", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  /** BridgeWindow.xaml:440 DockPanel Margin 16,14 */
  bio: { display: "flex", flexDirection: "column", minWidth: 0, minHeight: 0, margin: "14px 16px" },
  bioScroll: { flex: "1 1 0px", minHeight: 0, overflowY: "auto", overflowX: "hidden" },
  bioTitle: { fontSize: "19.5px", fontWeight: 700, color: "#f0f8ff" },
  bioText: { marginTop: "4px", fontSize: "14.5px", lineHeight: "22px", color: "#d2e3ef" },
  bioRule: { height: "1px", background: "rgba(111,166,204,0.204)", margin: "9px 0 6px" },
  mechanicsTitle: { fontSize: "15px", fontWeight: 600, color: "#9bd5ef" },
  /** 原文是 “•  说明”，行首空白要留住 */
  mechanics: { marginTop: "3px", fontSize: "14.5px", lineHeight: "22px", color: "#e2ecf3", whiteSpace: "pre-wrap" },
  catalog: { position: "absolute", inset: 0, overflowY: "auto", overflowX: "hidden" },
  catalogRows: { margin: "12px 13px" },
  /** CommanderLobby.cs:181-187 分组头 */
  groupHead: { display: "flex", alignItems: "center", margin: "6px 2px 6px 1px" },
  groupPip: { width: "3px", height: "13px", borderRadius: "1px", marginRight: "7px" },
  groupTitle: { fontSize: "13.5px", fontWeight: 600, color: "#bae6f8" },
  groupRule: { flex: 1, height: "1px", margin: "1px 0 0 10px" },
  tiles: { margin: "0 0 2px", gap: 0 },
  /** CommanderLobby.cs:208 物品格 Padding 6,4 —— 同样落在模板的 Shell 上 */
  itemTile: { "& > span": { padding: "4px 6px" } },

  /** CommanderLobby.cs:221-266 BuildMechanicBanner */
  banner: { display: "flex", margin: "1px 2px 8px 1px", border: "1px solid", borderRadius: "2px", background: "rgba(9,24,39,0.58)", overflow: "hidden" },
  bannerRail: { width: "3px" },
  bannerBody: { flex: 1, padding: "7px 10px" },
  bannerTop: { display: "flex", alignItems: "center" },
  bannerBadge: { padding: "1px 6px", marginRight: "8px", borderRadius: "2px", fontSize: "11px", fontWeight: 600, color: "#e2f6ff" },
  bannerHead: { fontSize: "13px", fontWeight: 600, color: "#ecf8ff" },
  bannerSub: { marginTop: "4px", fontSize: "12px", color: "#a6cce4" },

  /** BridgeWindow.xaml:443 UniformGrid Rows=1 Height 42 —— 三枚钮等分；外壳自带的 3px 右 Margin 折成 1px 格间距 */
  actions: { flex: "0 0 42px", display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))" },
  action: { width: "auto", height: "100%", margin: "0 3px 0 0" },
});

const rgba = (a: [number, number, number], alpha: number) =>
  `rgba(${a[0]},${a[1]},${a[2]},${(alpha / 255).toFixed(3)})`;

export function CommanderScreen({
  officer,
  officers,
  tab,
  player,
  avatar,
  name,
  seed,
  modeLabel,
  difficultyLabel,
  hint,
  canStart,
  busy,
  onSelect,
  onTab,
  onBack,
  onProfile,
  onName,
  onSeed,
  onMode,
  onDifficulty,
  onStart,
  children,
}: {
  officer: Officer | undefined;
  officers: Officer[];
  tab: "info" | "units" | "supplies";
  player: string;
  /** CommanderLobby.cs:300-301 —— desktop_profile.json 的 avatar，缺省 raynor。 */
  avatar: string;
  name: string;
  seed: string;
  modeLabel: string;
  difficultyLabel: string;
  hint: string;
  canStart: boolean;
  busy: boolean;
  onSelect: (o: Officer) => void;
  onTab: (t: "info" | "units" | "supplies") => void;
  onBack: () => void;
  onProfile: () => void;
  onName: (v: string) => void;
  onSeed: (v: string) => void;
  onMode: () => void;
  onDifficulty: () => void;
  onStart: () => void;
  /** 页内浮窗（CommanderLobby.cs:280-291 的 LobbyOverlay 是 OfficerPage 的子元素，不是 OverlayPanel）。 */
  children?: ReactNode;
}) {
  const s = useStyles();
  const { scale, left, top, inset, stage } = useLayoutMetrics();
  const accent = ACCENT[officer?.Id ?? ""] ?? ([92, 184, 255] as [number, number, number]);

  // CommanderStage.cs:64-89 —— 页面 ready 之后才 Select；舞台失败时照 CommanderLobby.cs:118-121
  // 换成静态立绘并把提示写进 LobbyHint（提示是 900px 立绘族才有，仅供预览的两位不换）。
  const [stageReady, setStageReady] = useState(false);
  const [stageFailed, setStageFailed] = useState(false);
  const hostRef = useRef<WebViewHostHandle>(null); // CommanderStage.cs:138-147 的 Post 通道
  const preview = officer ? isPreviewOnly(officer.Id) : false;

  useEffect(() => {
    if (!stageReady || !officer?.Id) return;
    // CommanderStage.cs:152-157 SendSelection —— 只发 {type:'select',id,request}（stage.js:199-200）
    hostRef.current?.postMessage({ type: "select", id: officer.Id, request: 1 } satisfies StageHostMessage);
  }, [stageReady, officer?.Id]);

  return (
    <div className={s.root} data-screen="setup">
      {/* BridgeWindow.xaml:380 OfficerSky */}
      <AssetImage path="theme/Blizzard/coop-lobby-camera.jpg" fit="cover" className={s.sky} style={{ width: "100%", height: "100%" }} />
      <div className={s.layout} style={{ left, top, transform: `scale(${scale})`, ["--ss-hd" as string]: 1 / scale }}>
        {/* BridgeWindow.xaml:383 art:CommanderStage */}
        <WebViewHost
          ref={hostRef}
          className={`${s.stage} ${s.stageFirst}`}
          // CommanderLobby.cs:131 LobbySizeChanged 的 stage 位置；父容器是整块画布，底边不再扣（否则高度算成 0）
          style={{ left: stage.left, right: stage.right, top: 54, bottom: 0 }}
          title="指挥官舞台"
          page="theme/Commanders/stage.html"
          fallback={
            stageFailed && officer && !preview ? (
              <AssetImage path={`assets/commanders/${officer.Id}_icon.png`} alt={officer.Name} className={`${s.stageArt} ${s.stageFirst} ${s.hd}`} style={{ width: 900, height: 900, filter: "blur(1.5px) brightness(0.62) saturate(0.9)" }} />
            ) : null
          }
          note={<span className={s.stageNote}>模型暂时无法播放，已显示指挥官立绘。</span>}
          onReady={() => setStageReady(true)}
          onMessage={(data) => {
            const message = data as StagePageMessage;
            if (message?.type === "failed") setStageFailed(true); // CommanderStage.cs:74-79 RenderFailed
          }}
          // 只有「页面根本没起来」才算失败；页面自己报的 failed（渲染出错）原版仍留着舞台，立绘已被它取走
          onFail={() => setStageFailed(true)}
        />

        <div className={s.header}>
          <div className={s.headerGrid}>
            <div className={s.row}>
              <span className={s.label}>存档名称</span>
              <TextBox value={name} width={164} height={30} placeholder="留空自动命名" onChange={onName} ariaLabel="存档名称" />
              <MiniAction className={s.random} onClick={() => onName(randomJourneyName())}>
                随机命名
              </MiniAction>
            </div>
            <div className={s.row} style={{ marginLeft: "26px" }}>
              <span className={s.label}>地图种子</span>
              <TextBox value={seed} width={142} height={30} placeholder="留空则随机" onChange={onSeed} ariaLabel="地图种子" />
            </div>
            <div />
            {/* BridgeWindow.xaml:396-399 ProfileButton */}
            <GameTooltip content="编辑玩家名称和头像">
              <PlayerAction className={s.profile} onClick={onProfile} aria-label="编辑玩家资料">
                <span className={s.row}>
                  <span className={s.profileName}>{player}</span>
                  <span className={s.portrait}>
                    <AssetImage path={`assets/commanders/${avatar}_icon.png`} fit="cover" className={s.portraitArt} style={{ width: "35px", height: "35px" }} />
                    <AssetImage path="theme/Blizzard/sc2_ui_glues_pageassets_homeportraitframe.png" fit="fill" className={s.portraitFrame} style={{ width: "44px", height: "44px" }} />
                  </span>
                </span>
              </PlayerAction>
            </GameTooltip>
          </div>
        </div>

        <div className={s.controls} style={{ left: inset, top: 91, bottom: 50 }}>
          <div className={s.titleRow}>
            <div className={s.titleLine}>
              <span className={s.title}>选择指挥官</span>
              <MiniAction className={s.back} onClick={onBack}>
                返回
              </MiniAction>
            </div>
            <div className={s.hint}>{stageFailed && !preview ? "模型暂时无法播放，已显示指挥官立绘。" : hint}</div>
          </div>

          {/* BridgeWindow.xaml:403-407 —— ListBox Orientation=Horizontal + OfficerTile */}
          <div className={s.officers}>
            {officers.map((o) => (
              <GameTooltip key={o.Id} content={selectionLabel(o)}>
                <LobbyTile
                  icon={`assets/commanders/${o.Id}_icon.png`}
                  label={selectionLabel(o)}
                  preview={isPreviewOnly(o.Id)}
                  selected={o.Id === officer?.Id}
                  onClick={() => onSelect(o)}
                />
              </GameTooltip>
            ))}
          </div>

          <div className={s.officerName}>{officer?.Name ?? ""}</div>

          {/* BridgeWindow.xaml:409 —— InfoSkin 74 / UnitSkin 80 / SupplySkin 98，Margin 0,0,-8,0 首尾相接 */}
          <div className={s.tabs}>
            <InfoSkin selected={tab === "info"} style={{ minWidth: 0, marginRight: "-8px" }} onClick={() => onTab("info")}>
              信息
            </InfoSkin>
            <UnitSkin selected={tab === "units"} style={{ minWidth: 0, marginRight: "-8px" }} onClick={() => onTab("units")}>
              单位池
            </UnitSkin>
            <SupplySkin selected={tab === "supplies"} style={{ minWidth: 0, marginRight: "-8px" }} onClick={() => onTab("supplies")}>
              初始军备
            </SupplySkin>
          </div>

          <div className={s.infoWrap}>
            <div className={s.infoFrame} />
            <div className={s.infoInner} />
            <div className={s.glow} style={{ background: `linear-gradient(90deg, ${rgba(accent, 34)}, ${rgba(accent, 0)})` }} />
            <div className={s.accent} style={{ background: `linear-gradient(90deg, ${rgba(accent, 225)}, ${rgba(accent, 28)})` }} />

            {tab === "info" ? (
              <div className={s.infoColumns}>
                <div className={s.racePanel}>
                  <div className={s.raceBody}>
                    <div>
                      <div className={s.raceHalo}>
                        <div className={s.raceIconRow}>
                          <AssetImage
                            path={`assets/commanders/race_${raceIcon(officer?.Id)}.png`}
                            className={s.raceIcon}
                            style={{ width: "70px", height: "70px" }}
                          />
                          {officer?.Id === "stukov" && (
                            <AssetImage path="assets/commanders/race_zerg.png" className={s.raceIconSecondary} style={{ width: "52px", height: "52px" }} />
                          )}
                        </div>
                      </div>
                      <div className={s.faction}>{officer?.Race ?? ""}</div>
                    </div>
                  </div>
                  {/* BridgeWindow.xaml:426-437 RelicButton */}
                  <ItemAction className={s.relic} onClick={() => onTab("supplies")}>
                    <div className={s.relicLabel}>
                      {/* BridgeWindow.xaml:430 24×24 —— 贴图缺失时占位是 <span>，不给 inline-block 就会被行盒撑成 29 */}
                      <AssetImage
                        path={`assets/${(officer?.RelicIcon ?? "").replace(/\\\\/g, "/")}`}
                        style={{ display: "inline-block", width: "24px", height: "24px" }}
                      />
                      <span className={s.relicText}>初始遗物</span>
                    </div>
                    <div className={s.relicName}>{officer?.Relic ?? ""}</div>
                  </ItemAction>
                </div>
                <div className={s.bio}>
                  <div className={s.bioScroll}>
                    <div className={s.bioTitle}>{BIO[officer?.Id ?? ""]?.[0] ?? ""}</div>
                    <div className={s.bioText}>{BIO[officer?.Id ?? ""]?.[1] ?? ""}</div>
                    <div className={s.bioRule} />
                    <div className={s.mechanicsTitle}>机制介绍</div>
                    <div className={s.mechanics}>{BIO[officer?.Id ?? ""]?.[2] ?? ""}</div>
                  </div>
                </div>
              </div>
            ) : (
              <CatalogPan className={s.catalog}>
                <div className={s.catalogRows}>
                  <Catalog officer={officer} tab={tab} accent={accent} />
                </div>
              </CatalogPan>
            )}
          </div>

          {/* BridgeWindow.xaml:443 —— 开始游戏 / 模式 / 难度，Height 42 三等分 */}
          <div className={s.actions}>
            <GoldAction className={s.action} style={{ fontSize: "15px", fontWeight: 700 }} disabled={!canStart || busy} onClick={onStart}>
              {preview ? "暂未开放" : "开始游戏"}
            </GoldAction>
            <BlueAction className={s.action} style={{ fontSize: "14px", fontWeight: 600 }} disabled={busy} onClick={onMode}>
              {modeLabel}
            </BlueAction>
            <BlueAction className={s.action} style={{ fontSize: "14px", fontWeight: 600 }} disabled={busy} onClick={onDifficulty}>
              {difficultyLabel}
            </BlueAction>
          </div>
        </div>

        {children}
      </div>
    </div>
  );
}

/** BridgeWindow.xaml:351 OfficerTile —— 53×67 外框 · 41×52 立绘（圆角 2.5/3）· 未解锁叠 PreviewLock。 */
const useTile = makeStyles({
  tile: {
    position: "relative",
    flex: "0 0 auto",
    width: "53px",
    height: "67px",
    padding: "0",
    margin: "0 4px 0 0",
    border: "none",
    background: "transparent",
    cursor: "pointer",
  },
  portrait: { position: "absolute", left: "6px", top: "7.5px", width: "41px", height: "52px", overflow: "hidden", borderRadius: "2.5px 3px" },
  frame: { position: "absolute", left: 0, top: 0, width: "53px", height: "67px", pointerEvents: "none" },
  /** BridgeWindow.xaml:406 PreviewLock：Background #E60C1722 · 圆角 2 · Padding 3 */
  lock: { position: "absolute", right: 0, bottom: 0, display: "flex", padding: "3px", borderRadius: "2px", background: "rgba(12,23,34,0.9)" },
});

/**
 * BridgeWindow.xaml:351 —— 指挥官头像格。
 * 贴图三态照 WPF：选中换 selecttile_basic_selected，悬停那张叠在 .ss-officer-hover 上（styles/base.css）。
 * XAML 里锁标是 Segoe MDL2 的 &#xE72E;，浏览器没有那套字体，这里画同一个锁形。
 */
function LobbyTile({ icon, label, selected, preview, onClick }: {
  icon: string;
  label: string;
  selected?: boolean;
  preview?: boolean;
  onClick: () => void;
}) {
  const s = useTile();
  return (
    <button
      type="button"
      className={`ss-skin ${s.tile}`}
      title={label}
      aria-label={label}
      aria-pressed={selected}
      onClick={onClick}
    >
      <span className={s.portrait} style={{ opacity: preview ? 0.72 : 1 }}>
        <AssetImage path={icon} alt={label} fit="cover" style={{ width: "100%", height: "100%" }} />
      </span>
      <img
        aria-hidden
        alt=""
        className={`${s.frame} ss-officer-normal`}
        src={pub(`theme/Blizzard/ui_battlenet_glue_coop_selecttile_basic_${selected ? "selected" : "normal"}.png`)}
      />
      <img aria-hidden alt="" className={`${s.frame} ss-officer-hover`} src={pub("theme/Blizzard/ui_battlenet_glue_coop_selecttile_basic_hover.png")} />
      {preview && (
        <span className={s.lock}>
          <svg width="9" height="11" viewBox="0 0 9 11" aria-hidden="true">
            <path d="M2.2 4.6V3.1a2.3 2.3 0 0 1 4.6 0v1.5" fill="none" stroke="#f1deac" strokeWidth="1.1" />
            <rect x="0.9" y="4.4" width="7.2" height="6" rx="1" fill="#f1deac" />
          </svg>
        </span>
      )}
    </button>
  );
}

/** CommanderLobby.cs:79 —— 单族名（stukov 是双族，双图标见调用处）。 */
function raceIcon(id?: string) {
  if (!id) return "terran";
  return ["raynor", "mengsk", "stukov"].includes(id) ? "terran" : ["kerrigan", "dehaka"].includes(id) ? "zerg" : "protoss";
}

/** CommanderLobby.cs:162-220 DrawTab —— 单位池 / 初始军备两页。 */
function Catalog({
  officer,
  tab,
  accent,
}: {
  officer: Officer | undefined;
  tab: "units" | "supplies";
  accent: [number, number, number];
}) {
  const s = useStyles();
  const dossier = officer ? LOBBY[officer.Id] : undefined;
  if (!officer || !dossier) return <div style={{ fontSize: "13.5px" }}>本指挥官没有专属军需品。</div>;

  const rows =
    tab === "units"
      ? dossier.Units
      : [
          ...dossier.StartingUnits.map((x) => ({ ...x, Group: "初始兵种" })),
          ...dossier.Defenses.map((x) => ({ ...x, Group: "初始建筑" })),
          { Name: officer.Relic, Group: "指挥官遗物", Icon: officer.RelicIcon, Detail: officer.Description },
        ];
  if (rows.length === 0) return <div style={{ fontSize: "13.5px" }}>本指挥官没有专属军需品。</div>;

  const groups = new Map<string, typeof rows>();
  for (const row of rows) groups.set(row.Group, [...(groups.get(row.Group) ?? []), row]);

  return (
    <>
      {tab === "units" && dossier.Mechanic && <MechanicBanner id={officer.Id} mechanic={dossier.Mechanic} accent={accent} />}
      {[...groups].map(([groupId, entries]) => (
        <div key={groupId}>
          <div className={s.groupHead}>
            <span className={s.groupPip} style={{ background: rgba(accent, 255) }} />
            <span className={s.groupTitle}>{groupId}</span>
            <span className={s.groupRule} style={{ background: rgba(accent, 46) }} />
          </div>
          <Strip className={s.tiles}>
            {entries.map((entry) =>
              tab === "units" ? (
                <UnitCardAction key={entry.Name} aria-label={entry.Name} style={{ width: "48px", height: "48px", margin: "2px" }}>
                  <GameTooltip content={tip(entry.Name, entry.Detail)}>
                    <AssetImage path={`assets/${(entry.Icon ?? "").replace(/\\\\/g, "/")}`} alt={entry.Name} fit="cover" style={{ display: "inline-block", width: "41px", height: "41px", margin: "1px" }} />
                  </GameTooltip>
                </UnitCardAction>
              ) : (
                <ItemAction key={entry.Name} aria-label={entry.Name} style={{ width: "138px", height: "46px", margin: "2px" }} className={s.itemTile}>
                  <span style={{ display: "flex", alignItems: "center", margin: "0 2px" }}>
                    <AssetImage path={`assets/${(entry.Icon ?? "").replace(/\\\\/g, "/")}`} alt={entry.Name} style={{ display: "inline-block", width: "32px", height: "32px" }} />
                    <span style={{ width: "82px", marginLeft: "7px", fontSize: "12.5px", fontWeight: 600, color: "#e6f5ff", whiteSpace: "normal" }}>
                      {entry.Name}
                    </span>
                  </span>
                </ItemAction>
              ),
            )}
          </Strip>
        </div>
      ))}
    </>
  );
}

/** CommanderLobby.cs:104 SimpleUnitTip 的等价物：名字 + 说明。 */
const tip = (name: string, detail: string) => (
  <div>
    <div style={{ fontWeight: 600 }}>{name}</div>
    <div style={{ whiteSpace: "pre-line" }}>{detail}</div>
  </div>
);

/** CommanderLobby.cs:221-266 —— 获取方式横幅。 */
function MechanicBanner({ id, mechanic, accent }: { id: string; mechanic: string; accent: [number, number, number] }) {
  const s = useStyles();
  const match = /每(?:累计|完成)\s*(\d+)\s*(场战斗胜利|个楼层)/.exec(mechanic);
  const headline =
    id === "dehaka"
      ? "商店购买 · 随商店刷新"
      : match
        ? match[2] === "个楼层"
          ? `楼层招募 · 每完成 ${match[1]} 层`
          : `战后招募 · 每胜 ${match[1]} 场`
        : mechanic.split("。")[0];
  const subline =
    id === "dehaka"
      ? "使用军费购买商店中出现的原始单位。"
      : match
        ? "从最多 3 个未拥有的单位中选择 1 个。单位池集齐后，改选已拥有单位的关联科技。"
        : mechanic.split("。").slice(1).join("。");
  return (
    <div className={s.banner} style={{ borderColor: rgba(accent, 72) }}>
      <span className={s.bannerRail} style={{ background: rgba(accent, 255) }} />
      <div className={s.bannerBody}>
        <div className={s.bannerTop}>
          <span className={s.bannerBadge} style={{ background: rgba(accent, 38), border: `1px solid ${rgba(accent, 120)}` }}>
            获取方式
          </span>
          <span className={s.bannerHead}>{headline}</span>
        </div>
        {subline && <div className={s.bannerSub}>{subline}</div>}
      </div>
    </div>
  );
}

/** Theme/lobby-catalog.json —— CommanderLobby.cs:13 的 Dossier。 */
interface CatalogEntry {
  Name: string;
  Group: string;
  Icon: string;
  Detail: string;
}
interface Dossier {
  Units: CatalogEntry[];
  StartingUnit: CatalogEntry;
  StartingUnits: CatalogEntry[];
  Defenses: CatalogEntry[];
  Mechanic: string;
}
const LOBBY = lobbyJson as unknown as Record<string, Dossier>;
