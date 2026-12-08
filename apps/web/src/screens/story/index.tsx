import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState } from "react";
import type { Action } from "../../protocol/actions";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import type {
  BriefingFrame,
  ChoiceOption,
  ChoicesFrame,
  Dict,
  EventDetailFrame,
  Json,
} from "../../protocol/frames";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import { api } from "../../session/http";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { Hud, RaceDock } from "../route/Hud";
import { RouteChart } from "../route/Chart";
import { useAudio } from "../../audio/useAudio";
import {
  AssetImage,
  BlueAction,
  CommandSkin,
  GameTooltip,
  GoldAction,
  NodeButton,
  RouteDestination,
  SettingsTab,
  SettingsTabSelected,
  overlay,
} from "../../ui";
import { showNotice } from "../../ui/notify";
import { openWiki } from "../console/wiki";
import { DefaultAction, EventText, ItemIcon, digitOf, field, itemArt, rankColor, skinPrefix } from "./parts";

/**
 * story 屏：事件场景（Encounter.cs:112-180）、战前简报（Briefing.cs:19-83）、
 * 奖励卡与军需补给点（RewardCards.cs:12-106），外加事件详情浮窗（Encounter.cs:52-81）。
 *
 * 帧的取舍照 BridgeWindow.xaml.cs:66-116 的分发表：briefing / choices 各自占面板，
 * 更新的 route 帧会把它们收起（同 .xaml.cs:69 的 Visibility=Collapsed）。
 */

type Sender = (action: Action) => void;

/* ───────────── 帧字段：一律用 protocol/frames.ts 的判别联合 ───────────── */

/**
 * Briefing.cs:49-82 的一行（因素 / 事件 / 遗物 / 检查点都用同一遍 Field()）。
 * 行的键在后端是 Json —— 这里用 Json 收着，读的时候过 field()。
 */
type BriefRow = Dict;

/** 行的可选键：缺键与「后端给了 null」在界面上都是空串，读法只有这一份。 */
const rowText = (row: BriefRow, key: string): string => field(row[key]);
const rowNumber = (row: BriefRow, key: string): number | null => {
  const value = row[key];
  return typeof value === "number" ? value : null;
};

/** session.py:220-226 emit("briefing", …)：factors / equipment / events / checkpoints 都是函数返回的 list。 */
type BriefingX = BriefingFrame;

/** rewards.py:8-14 / supply_cache.py:6-23 / session.py:730-737 的一张卡。 */
type ChoiceX = ChoiceOption;

/** session.py:320 / 346 / 474 / 700-785 emit("choices", …) —— 七种形状的判别联合。 */
type ChoicesX = ChoicesFrame;

/** Briefing.cs:32 —— 简报的 difficulty 是字符串，比较前统一成字符串。 */

/** 事件场景 / 初始馈赠 / 结算 —— Encounter 只画这两种。 */
type SceneChoices = Extract<ChoicesFrame, { scene: "event" } | { scene: "gift" } | { scene: "outcome" }>;
/** 卡片与选项列表 —— 只有 reward / choose / collect / 军需补给这几种形状。 */
type CardChoices = Extract<ChoicesFrame, { command: "reward" } | { command: "choose" | "collect" } | { command: undefined }>;

/**
 * 卡片帧的 unit 标志与「阶层馈赠」的简报正文。
 * 桥接层在卡片帧上补的 briefingTitle / briefingStory 不在协议里（session.py 没发这两个键），
 * 只有「阶层馈赠」那一支读得到 —— 这里按 command 收窄，读不到就是 undefined。
 */
interface BriefingCopy {
  briefingTitle?: Json;
  briefingStory?: Json;
}
const cardCopy = (frame: CardChoices | undefined): BriefingCopy =>
  frame && frame.command === "choose" ? (frame as BriefingCopy) : {};

/** 卡片是不是单位卡：阶层馈赠由帧上的 unit 决定，其余看卡面（session.py:361 硬写 unit=false）。 */
const isUnitCard = (frame: CardChoices, option: ChoiceOption): boolean =>
  frame.command === "choose" ? frame.unit : option.unit === true;

/* ───────────── 样式：数值全部指到源码行 ───────────── */

const useStyles = makeStyles({
  /**
   * BridgeWindow.xaml:52-124 —— Route 这个 DockPanel：54 顶栏（:54-87）+ 内容格 + 51 RaceDock。
   * 事件场景是内容格里那一层（xaml:117-123），不是独立全屏：
   * 顶栏与 RaceDock 在事件期间照常可见可点（:466 的 Visibility 绑 Route.Visibility，而 :123 把 Route 一并点亮）。
   */
  root: { position: "absolute", inset: 0, display: "flex", flexDirection: "column", overflow: "hidden", background: "#06101a" },
  content: { position: "relative", flex: 1, minHeight: 0, overflow: "hidden" },

  /* Encounter —— BridgeWindow.xaml:117-122 */
  encounter: { position: "absolute", inset: 0, overflow: "hidden", background: "#071322" },
  /* RoomList —— BridgeWindow.xaml:125-133 */
  roomList: { display: "flex", flexDirection: "column" },
  /** xaml:127 —— RoomTitle 22 SemiBold #75C9EF · Margin 0,0,0,8 */
  roomTitle: { fontSize: "22px", fontWeight: 600, color: "#75c9ef", margin: "0 0 8px" },
  /** xaml:128 —— Options ListBox：Background #0C1C29 · BorderBrush #39607A · Foreground White · MaxHeight 140 */
  roomOptions: { display: "flex", flexDirection: "column", maxHeight: "140px", overflowY: "auto", scrollbarWidth: "none", background: "#0c1c29", border: "1px solid #39607a", color: "#ffffff" },
  /** xaml:129 —— {Binding SelectedItem.Description} · Wrap · Margin 0,10 · MaxHeight 82 · #C4DFF0 */
  roomDescription: { margin: "10px 0", maxHeight: "82px", overflow: "hidden", fontSize: "14px", color: "#c4dff0", whiteSpace: "pre-wrap", wordBreak: "break-word" },
  roomActions: { display: "flex", flexWrap: "wrap", alignItems: "center" },
  art: { position: "absolute", inset: 0, width: "100%", height: "100%" },
  veil: { position: "absolute", inset: 0, pointerEvents: "none" },
  sceneColumn: { position: "absolute", overflowY: "auto", overflowX: "hidden", scrollbarWidth: "none" },
  sceneText: { display: "flex", flexDirection: "column" },
  /** Encounter.cs:138 —— CardText(title,24,Wheat) */
  sceneTitle: { margin: "2px 3px", fontSize: "24px", color: "#F5DEB3", whiteSpace: "pre-wrap" },
  /** Encounter.cs:139-142 —— Grid Margin 0,2,0,6 + 阵营面板皮 + Border Padding 18,13 */
  storyBox: { position: "relative", margin: "0 2px 6px" },
  storyBody: { position: "relative", padding: "13px 18px" },
  /** Encounter.cs:146-149 —— NodeButton 样式的选项卡：MinHeight 60 · Margin 0,6,0,0 */
  option: { width: "100%", marginTop: "6px", minHeight: "60px", padding: 0, textAlign: "left" },
  optionShell: { position: "relative", display: "block", width: "100%" },
  /** Encounter.cs:153-155 —— Grid Margin 14,9,14,9，Auto / * / Auto 三列 */
  optionRow: { position: "relative", display: "grid", gridTemplateColumns: "auto 1fr auto", alignItems: "center", margin: "9px 14px" },
  optionIcon: { marginRight: "12px" },
  optionCopy: { display: "flex", flexDirection: "column", minWidth: 0 },
  optionTitle: { fontSize: "15.5px", color: "#F5DEB3", whiteSpace: "pre-wrap" },
  /** Encounter.cs:160-166 —— 数字快捷键角标：Padding 7,2 · r3 · alpha140 · #52829E · 11.5 SemiBold */
  keyCap: {
    justifySelf: "end",
    marginLeft: "10px",
    padding: "2px 7px",
    borderRadius: "3px",
    background: "rgba(12,26,36,0.549)",
    border: "1px solid #52829E",
    fontSize: "11.5px",
    fontWeight: 600,
    color: "#E0FFFF",
  },
  /** Encounter.cs:121 —— AncientSignature Margin 28 · 右下；Name 32 · Title 15 */
  ancient: { position: "absolute", right: "28px", bottom: "28px", textAlign: "right" },
  ancientName: { color: "#FFF4D5", fontSize: "32px", fontWeight: 600 },
  ancientTitle: { color: "#ECCEB1", fontSize: "15px" },
  sceneAction: { alignSelf: "flex-start", marginTop: "6px" },

  /* Briefing —— BridgeWindow.xaml:135-170 */
  briefingRoot: { position: "absolute", inset: 0, zIndex: 4, display: "flex", alignItems: "center", justifyContent: "center", background: "rgba(2,8,16,0.769)" },
  /**
   * .xaml:136 —— Margin 24,16 · MaxWidth 1320 · MaxHeight 900 · Background #07121D。
   * Grid 在 RowSpan=3 的父级里是**拉伸**的：高度 = 窗高-32，到 900 封顶后居中（只靠内容撑只有 751）。
   */
  briefingSurface: { position: "relative", display: "flex", flexDirection: "column", alignSelf: "center", width: "100%", height: "calc(100% - 32px)", maxWidth: "1320px", maxHeight: "900px", minHeight: 0, margin: "16px 24px", padding: "4px", background: "#07121D" },
  /** .xaml:138-142 —— 行高 50 固定，DockPanel Margin 18,6,18,0 在行**内**缩 6：内容高 44，3px 分隔图贴行底。 */
  briefHead: { display: "flex", flexDirection: "column", height: "50px", padding: "6px 18px 0", boxSizing: "border-box" },
  briefHeadText: { flex: 1, display: "flex", alignItems: "center", minHeight: 0, paddingBottom: "3px" },
  briefHeadTitle: { fontSize: "20px", fontWeight: 600, color: "#DDF1FC" },
  /** .xaml:143 —— 45* / 55* 两列 */
  briefBody: { display: "grid", gridTemplateColumns: "45fr 55fr", flex: 1, minHeight: 0 },
  /** .xaml:144-150 —— 左卡 Margin 10,8,4,10 */
  briefLeft: { position: "relative", margin: "8px 4px 10px 10px", overflow: "hidden" },
  briefDock: { position: "relative", display: "flex", flexDirection: "column", height: "100%", margin: "20px" },
  briefPlace: { color: "#A9CCDE", fontSize: "13.5px" },
  /** Briefing.cs:16-18 —— 边长 = min(可用宽, 可用高) * .86，正方形；cqmin 就是「容器短边」。 */
  briefPlanetWrap: { flex: 1, minHeight: 0, margin: "18px", display: "flex", alignItems: "center", justifyContent: "center", containerType: "size" },
  briefPlanet: { width: "86cqmin", height: "86cqmin", maxWidth: "100%", maxHeight: "100%" },
  briefTitle: { fontSize: "28px", fontWeight: 700, color: "#F1F8FF", whiteSpace: "pre-wrap" },
  briefEnglish: { color: "#89AECB", marginTop: "5px" },
  briefChips: { fontSize: "15.5px", color: "#C4E5F5", marginTop: "8px" },
  /** .xaml:151-169 —— 右栏 Margin 14,10,18,12 */
  briefRight: { display: "flex", flexDirection: "column", margin: "10px 18px 12px 14px", minHeight: 0 },
  briefDifficulty: { color: "#A7C6D7", fontSize: "13.5px" },
  /** Briefing.cs:153-161 —— Padding 12,8 · #88091A28 · Border #395F7A · r3 */
  briefPay: { display: "flex", alignItems: "center", justifyContent: "space-between", margin: "8px 0", padding: "8px 12px", background: "rgba(9,26,40,0.533)", border: "1px solid #395F7A", borderRadius: "3px" },
  briefPayLeft: { display: "flex", alignItems: "center" },
  briefPayValue: { fontSize: "24px", fontWeight: 700, color: "#F4D793" },
  briefPayLabel: { fontSize: "12px", color: "#ACC8DA" },
  briefBreakdown: { fontSize: "12px", color: "#BCD9E9", textAlign: "right", whiteSpace: "pre-line" },
  briefTabs: { display: "flex", margin: "2px 0 8px" },
  /** .xaml:163-168 —— 底栏 Height 46 · 1* / Auto / 2* */
  briefBar: { display: "grid", gridTemplateColumns: "1fr auto 2fr", height: "46px", margin: "12px 0 2px" },

  briefScroll: { flex: 1, minHeight: 0, overflowY: "auto", scrollbarWidth: "none" },
  /** Briefing.cs:49-50 —— 组标题 "标题　数量" · SkyBlue 17 · Margin 0,9,0,5 */
  groupTitle: { color: "#87CEEB", fontSize: "17px", margin: "9px 0 5px" },
  /** Briefing.cs:68-72 —— 卡片外框 Margin 0,0,0,6 + card 皮 + 左侧 3px 色条 */
  groupRow: { position: "relative", marginBottom: "6px" },
  groupBar: { position: "absolute", left: "3px", top: "4px", bottom: "4px", width: "3px", borderRadius: "1.5px" },
  groupBody: { position: "relative", display: "flex", alignItems: "flex-start", padding: "9px 11px 9px 14px" },
  groupIcon: { marginRight: "10px" },
  groupCopy: { minWidth: 0, flex: 1 },
  groupName: { fontSize: "14px", fontWeight: 600, color: "#FFFFFF", whiteSpace: "pre-wrap" },
  groupStatus: { fontSize: "12px", color: "#B0C4DE" },
  groupDetail: { marginTop: "4px", color: "#C4DCEA", whiteSpace: "pre-wrap" },
  briefEmpty: { marginTop: "12px" },

  /* RewardCards —— BridgeWindow.xaml:125-133 */
  room: { position: "absolute", inset: 0, overflow: "hidden", background: "rgba(7,20,32,0.949)" },
  /** xaml:125 Room 是内容格里的 Grid Margin 36,22；原来的 height:100% 再加 margin 会高出 44 被裁掉。 */
  roomInner: { position: "absolute", inset: "22px 36px", display: "flex", flexDirection: "column" },
  draftTitle: { textAlign: "center", fontSize: "24px", fontWeight: 600, color: "#E2F2F8", marginBottom: "12px" },
  draftBriefing: { alignSelf: "center", width: "100%", maxWidth: "900px", margin: "0 16px 12px" },
  draftBriefTitle: { fontSize: "18px", fontWeight: 600, color: "#E2F2F8", whiteSpace: "pre-wrap" },
  draftBriefScroll: { maxHeight: "112px", overflowY: "auto" },
  draftBriefStory: { marginTop: "5px", fontSize: "15px", color: "#C4DFF0", whiteSpace: "pre-wrap" },
  draftFooter: { display: "flex", flexWrap: "wrap", justifyContent: "center", alignItems: "center", marginTop: "12px" },
  /** DraftCards = UniformGrid Rows=1 · MaxWidth 1120 · MaxHeight 650 */
  draftCards: { display: "grid", width: "100%", maxWidth: "1120px", maxHeight: "650px", alignSelf: "center", minHeight: 0, flex: 1 },
  /** RewardCards.cs:30 —— MaxWidth 276 · Margin 6,0 */
  card: { position: "relative", display: "flex", flexDirection: "column", width: "calc(100% - 12px)", maxWidth: "276px", margin: "0 auto", minHeight: 0 },
  cardBar: { position: "absolute", left: "5px", right: "5px", top: "4px", height: "3px", borderRadius: "1.5px" },
  /** RewardCards.cs:36 —— DockPanel Margin 15,20,15,13，take 钮贴底 */
  cardBody: { position: "relative", display: "flex", flexDirection: "column", flex: 1, minHeight: 0, margin: "20px 15px 13px" },
  /** RewardCards.cs:74-75 —— 正文在隐藏滚动条的 ScrollViewer 里，放不下时能滚。 */
  cardLabels: { flex: 1, minHeight: 0, overflowY: "auto", scrollbarWidth: "none" },
  /** RewardCards.cs:54-57 —— 92×92 底框 + 74×74 图标 */
  symbol: { position: "relative", width: "92px", height: "92px", margin: "8px 0 14px" },
  symbolIcon: { position: "absolute", left: "9px", top: "9px", width: "74px", height: "74px" },
  take: { width: "100%", fontSize: "15px", fontWeight: 600, color: "#F0F8FF" },
  footerRow: { display: "flex", alignItems: "center", margin: "0 8px 0 5px" },
  footerIcon: { marginRight: "5px" },
  footerText: { fontSize: "14px", color: "#F0F8FF", marginRight: "3px" },
  footerCount: { fontSize: "16px", color: "#DCDCDC" },
  cardEmpty: { fontSize: "15px", color: "#B0C4DE" },

  /* 事件详情浮窗 —— Encounter.cs:52-81 */
  /** Encounter.cs:54 —— 内容 StackPanel Margin 22（外面还有 OverlayFrame 的 17）。 */
  detail: { display: "flex", flexDirection: "column", height: "100%", gap: "8px", padding: "22px" },
  detailScroll: { flex: 1, minHeight: 0, overflowY: "auto", display: "flex", flexDirection: "column", gap: "6px" },
  detailHeading: { display: "flex", alignItems: "center", gap: "4px" },
  detailRelatedTitle: { fontSize: "16px", color: "#F5DEB3" },
  detailRelatedRow: { display: "flex", alignItems: "center", gap: "4px" },
  detailRelatedLabel: { fontSize: "14px" },
  /** Encounter.cs:78 —— Dock.Bottom 的关闭钮横贯整行。 */
  detailFooter: { display: "flex" },
});

/* ───────────── 星球贴图（Briefing.cs:28-30 + Theme/mission-planets.json） ───────────── */

const DEFAULT_PLANET = "planet_trev.png";
let planetTable: Promise<Record<string, unknown>> | null = null;

/** 静态素材表，不是会话 API（主题目录由 scripts/sync-assets.py 同步）。 */
function loadPlanetTable(): Promise<Record<string, unknown>> {
  planetTable ??= fetch("theme/mission-planets.json")
    .then((r) => (r.ok ? (r.json() as Promise<Record<string, unknown>>) : {}))
    .catch(() => ({}));
  return planetTable;
}

/** Briefing.cs:28-30 —— 去掉 " (Terran|Zerg|Protoss)" 后缀，查表，再 ChangeExtension(".jpg")。 */
function planetSurface(world: string, table: Record<string, unknown>): string {
  const key = world.replace(/ \(Terran|Zerg|Protoss\)$/, "");
  const file = field(table[key]) || DEFAULT_PLANET;
  return `theme/Planets/${file.replace(/\.[^.]+$/, "")}.jpg`;
}

/* ───────────── 事件场景 ───────────── */

const GIFT_ART: Record<string, string> = { tassadar: "theme/Tassadar.jpg", overmind: "theme/Overmind.jpg" };

function Encounter({
  frame,
  race,
  send,
  noticeSeq,
  onEscape,
}: {
  frame: SceneChoices;
  race: string;
  send: Sender;
  noticeSeq: number;
  /** Encounter.cs:183 —— Esc 走 EffectsClick（只切可见性），不发任何 action。 */
  onEscape: () => void;
}) {
  const s = useStyles();
  const audio = useAudio();
  const [busy, setBusy] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  const columnRef = useRef<HTMLDivElement>(null);
  useEffect(() => setBusy(false), [frame.seq, noticeSeq]);
  const hoverIn = (id: string | null) => {
    setHover(id);
    if (id) audio.click("Hover"); // xaml.cs:39 —— 全局 MouseEnter 对任何可用 Button 播 Hover
  };
  /** Encounter.cs:178 —— 每份新 encounter 都回顶（组件常驻，不重挂载）。 */
  useEffect(() => {
    if (columnRef.current) columnRef.current.scrollTop = 0;
  }, [frame.seq]);

  const scene = frame.scene;
  const gift = scene === "gift";
  const outcome = scene === "outcome";
  // session.py:737/779 —— 只有事件场景与结算带 preview，初始馈赠不带
  const preview = scene !== "gift" && frame.preview;
  const skin = skinPrefix(race);
  const ancient = field(frame.ancient);
  const options = frame.options ?? [];

  const choose = (id: string) => {
    if (busy) return;
    setBusy(true);
    send({ action: "choose", mission: frame.mission, option: id });
  };
  const refresh = () => send({ action: "refresh" });

  /** Encounter.cs:181-188 —— Esc 切可见性、数字键按按钮位置选卡；浮窗优先（OverlayPanel.cs:65-70）。 */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (busy || overlay.size > 0) return;
      if (event.key === "Escape") {
        event.preventDefault();
        onEscape();
        return;
      }
      const index = digitOf(event.key);
      // Encounter.cs:184-186 —— 第 n 键 = SceneText 里第 n 个带 Tag 的按钮；该项不可用就什么也不发生。
      const target = index < 0 ? undefined : options[index];
      if (!target || target.available === false) return;
      event.preventDefault();
      choose(target.id);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [busy, options, send, onEscape]);

  const art = gift ? (GIFT_ART[ancient] ?? "theme/Ouros.jpg") : field(frame.art) ? itemArt(field(frame.art)) : "";
  const column: React.CSSProperties = gift
    ? { left: "32px", bottom: "18px", width: "clamp(210px, 60%, 810px)" }
    : { right: "32px", top: "50%", transform: "translateY(-50%)", width: "clamp(210px, 54%, 740px)" };

  return (
    <div className={s.encounter} data-story="encounter" style={{ top: 0 }}>
      {art ? <AssetImage path={art} fit={gift ? "cover" : "contain"} className={s.art} /> : null}
      <div
        className={s.veil}
        style={{
          background: gift
            ? "linear-gradient(to right, rgba(6,17,28,0.667), transparent)"
            : "linear-gradient(to left, rgba(6,17,28,0.667), transparent)",
        }}
      />
      <div ref={columnRef} className={s.sceneColumn} style={{ ...column, maxHeight: "max(100px, calc(100% - 50px))" }}>
        <div className={s.sceneText}>
          {!gift ? <div className={s.sceneTitle}>{field(frame.title)}</div> : null}
          <div className={s.storyBox}>
            <CommandSkin state={skin + "-panel"} />
            <div className={s.storyBody}>
              <EventText markup={field(frame.story)} size={16} onRef={(key) => send({ action: "event_detail", key })} />
            </div>
          </div>
          {options.map((option, index) => {
            const cardSkin = hover === option.id ? skin + "-card-hover" : skin + "-card";
            return (
              <NodeButton
                key={option.id}
                className={s.option}
                disabled={busy || option.available === false}
                onClick={() => choose(option.id)}
                onMouseEnter={() => hoverIn(option.id)}
                onMouseLeave={() => setHover(null)}
              >
                <span className={s.optionShell}>
                  <CommandSkin state={cardSkin} />
                  <span className={s.optionRow}>
                    {option.icon ? (
                      <AssetImage path={itemArt(option.icon)} fit="contain" width={44} height={44} className={s.optionIcon} />
                    ) : null}
                    <span className={s.optionCopy}>
                      <span className={s.optionTitle}>{field(option.title)}</span>
                      <EventText
                        markup={field(option.description)}
                        size={14}
                        onRef={(key) => send({ action: "event_detail", key })}
                      />
                    </span>
                    <span className={s.keyCap}>{index + 1}</span>
                  </span>
                </span>
              </NodeButton>
            );
          })}
          {preview ? (
            <DefaultAction className={s.sceneAction} onClick={refresh}>
              返回航线
            </DefaultAction>
          ) : null}
          {outcome ? (
            <DefaultAction className={s.sceneAction} onClick={refresh}>
              继续航行
            </DefaultAction>
          ) : null}
        </div>
      </div>
      {gift ? (
        <div className={s.ancient}>
          <div className={s.ancientName}>{ancient === "tassadar" ? "塔萨达" : ancient === "overmind" ? "主宰" : "奥鲁斯"}</div>
          <div className={s.ancientTitle}>{ancient === "tassadar" ? "圣堂武士执行官" : ancient === "overmind" ? "虫群意志" : "最后的萨尔那加"}</div>
        </div>
      ) : null}
    </div>
  );
}

/* ───────────── 战前简报 ───────────── */

const TABS = ["任务情报", "本关战斗效果", "检查点奖励"] as const;
const CHECKPOINT_LABELS = ["主要目标", "次要目标", "挑战目标"];
const DIFFICULTIES: Record<string, string> = { starter: "入门", easy: "简单", medium: "中等", hard: "困难", very_hard: "极难" };

function BriefGroup({ title, rows, tone, kind, skin }: { title: string; rows: BriefRow[]; tone: string; kind: "factor" | "event" | "gear" | "checkpoint"; skin: string }) {
  const s = useStyles();
  return (
    <div>
      {/* Briefing.cs:50 —— 标题 + 全角空格 + 数量 */}
      <div className={s.groupTitle}>{title + "　" + rows.length}</div>
      {rows.map((row, index) => {
        let name = rowText(row, "name");
        let detail = rowText(row, "description");
        let status = rowText(row, "status");
        let bar = tone;
        if (kind === "checkpoint") {
          name = rowText(row, "objective");
          detail = "检查点奖励　" + rowText(row, "reward");
          status = row.checked === true ? "已完成" : "未完成";
        }
        if (kind === "factor") {
          const blessing = row.blessing === true;
          bar = blessing ? "#80D7B5" : "#EE967F";
          const severity = rowNumber(row, "severity");
          if (!blessing && severity !== null && severity > 0) status += "　·　严重度 " + severity;
        }
        return (
          <div key={index} className={s.groupRow}>
            <CommandSkin state={skin + "-card"} />
            <span className={s.groupBar} style={{ background: bar }} />
            <div className={s.groupBody}>
              {rowText(row, "icon") ? <AssetImage path={itemArt(rowText(row, "icon"))} fit="contain" width={34} height={34} className={s.groupIcon} /> : null}
              <div className={s.groupCopy}>
                <div className={s.groupName}>{name}</div>
                {status ? <div className={s.groupStatus}>{status}</div> : null}
                {detail ? <div className={s.groupDetail}>{detail}</div> : null}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function Briefing({ frame, race, send }: { frame: BriefingX; race: string; send: Sender }) {
  const s = useStyles();
  const [tab, setTab] = useState<(typeof TABS)[number]>("任务情报");
  const [planet, setPlanet] = useState(DEFAULT_PLANET);
  const [windowed, setWindowed] = useState(false);
  const [busy, setBusy] = useState(false);
  const skin = skinPrefix(race);

  /** Briefing.cs:37-40 —— 每份新简报都把页签重置到「任务情报」并重新放开按钮。 */
  useEffect(() => {
    setTab("任务情报");
    setBusy(false);
  }, [frame.seq]);

  useEffect(() => {
    let alive = true;
    void loadPlanetTable().then((table) => {
      if (alive) setPlanet(planetSurface(field(frame.world), table));
    });
    return () => {
      alive = false;
    };
  }, [frame.world]);

  /** BridgeWindow.xaml.cs:126 —— launch 的 windowed 来自 DisplayOptions.GameWindowed（DisplayOptions.cs:31）。 */
  useEffect(() => {
    let alive = true;
    api
      .config("slay_display")
      .then((config) => {
        const value = config.game_windowed;
        if (alive) setWindowed(value === true || value === "true" || value === "True");
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  // session.py:226 —— credits 是 model 里必有的 dict（{base, severity, factor, adjustment}）
  const credits = frame.credits;
  const adjustment = typeof credits.adjustment === "number" ? credits.adjustment : Number(field(credits.adjustment) || "0");
  const breakdown =
    "基础军费　" +
    field(credits.base) +
    "\n因子严重度　" +
    field(credits.severity) +
    " × 25 = " +
    field(credits.factor) +
    (adjustment !== 0 ? "\n其他调整　" + field(credits.adjustment) : "");
  /** Briefing.cs:32 —— 只换半角空格与连字符；未收录的难度按归一化串显示（:33）。 */
  const difficulty = field(frame.difficulty).trim().toLowerCase().replace(/[ -]/g, "_");
  // Briefing.cs:49-82 —— 四段都是 battle_rows() / mission_model() 给的 list，行是 Json 对象
  const factors = frame.factors as BriefRow[];
  const events = frame.events as BriefRow[];
  const equipment = frame.equipment as BriefRow[];
  const checkpoints = frame.checkpoints as BriefRow[][];

  const start = () => {
    if (busy) return;
    setBusy(true);
    send({ action: "launch", mission: frame.mission, windowed });
  };
  const skip = () => {
    if (busy) return;
    setBusy(true);
    const floorToken = typeof frame.floorToken === "number" ? frame.floorToken : undefined;
    // 协议缺口：actions.ts 把 SkipBattle.floorToken 声明成 string，实现要 int
    // （session.py:649 → skip_battle 里 type(floor_token) is not int 直接拒绝）。按实现发 number。
    const action = { action: "skip_battle", mission: frame.mission, ...(floorToken === undefined ? {} : { floorToken }) } as unknown as Action;
    send(action);
  };

  return (
    <div className={s.briefingRoot} data-story="briefing">
      <div className={s.briefingSurface}>
        <CommandSkin state={skin + "-panel"} />
        <div className={s.briefHead}>
          <div className={s.briefHeadText}>
            <div className={s.briefHeadTitle}>战前简报</div>
          </div>
          <AssetImage path="theme/Blizzard/ui_battlenet_glue_campaign_panelborder.png" fit="fill" height={3} style={{ width: "100%", opacity: 0.75 }} />
        </div>
        <div className={s.briefBody}>
          <div className={s.briefLeft}>
            <AssetImage
              path="theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png"
              fit="cover"
              style={{ position: "absolute", inset: 0, width: "100%", height: "100%", opacity: 0.55 }}
            />
            <CommandSkin state={skin + "-card"} style={{ opacity: 0.65 }} />
            <div className={s.briefDock}>
              <div className={s.briefPlace}>{(field(frame.sector) || "任务航线") + " / 第 " + field(frame.floor) + " 层"}</div>
              <div className={s.briefPlanetWrap}>
                {/* OrbitPlanet（three.js 球体）的静态等价物：星球贴图，不转；3D 见交付说明 */}
                <AssetImage path={planet} fit="cover" className={s.briefPlanet} />
              </div>
              <div>
                <div className={s.briefTitle}>{field(frame.title)}</div>
                <div className={s.briefEnglish}>{field(frame.english)}</div>
                <div className={s.briefChips}>{field(frame.race) + "　·　" + field(frame.kind)}</div>
              </div>
            </div>
          </div>
          <div className={s.briefRight}>
            <div className={s.briefDifficulty}>{"关卡难度　" + (DIFFICULTIES[difficulty] ?? field(frame.difficulty))}</div>
            <div className={s.briefPay}>
              <div className={s.briefPayLeft}>
                <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" fit="contain" width={22} height={22} style={{ marginRight: 8 }} />
                <div>
                  <div className={s.briefPayValue}>{field(frame.reward)}</div>
                  <div className={s.briefPayLabel}>胜利军费</div>
                </div>
              </div>
              <div className={s.briefBreakdown}>{breakdown}</div>
            </div>
            <div className={s.briefTabs}>
              {TABS.map((label) =>
                label === tab ? (
                  <SettingsTabSelected key={label} style={{ flex: 1, height: 34, margin: 3 }} onClick={() => setTab(label)}>
                    {label}
                  </SettingsTabSelected>
                ) : (
                  <SettingsTab key={label} style={{ flex: 1, height: 34, margin: 3 }} onClick={() => setTab(label)}>
                    {label}
                  </SettingsTab>
                ),
              )}
            </div>
            <div className={s.briefScroll}>
              {tab === "任务情报" ? <BriefGroup title="诅咒与祝福" rows={factors} tone="#80D7B5" kind="factor" skin={skin} /> : null}
              {tab === "本关战斗效果" ? (
                <>
                  {events.length > 0 ? <BriefGroup title="事件效果" rows={events} tone="#7DBBD2" kind="event" skin={skin} /> : null}
                  {equipment.length > 0 ? <BriefGroup title="遗物效果" rows={equipment} tone="#DFC481" kind="gear" skin={skin} /> : null}
                  {events.length + equipment.length === 0 ? (
                    <div className={s.briefEmpty}>本关没有生效的事件或遗物效果。</div>
                  ) : null}
                </>
              ) : null}
              {tab === "检查点奖励"
                ? checkpoints.map((rows, index) => (
                    <BriefGroup
                      key={index}
                      title={CHECKPOINT_LABELS[index] ?? ""}
                      rows={rows}
                      tone="#719ABC"
                      kind="checkpoint"
                      skin={skin}
                    />
                  ))
                : null}
            </div>
            <div className={s.briefBar}>
              <BlueAction style={{ marginRight: 8, width: "100%", height: "100%" }} onClick={() => send({ action: "refresh" })}>
                返回航线
              </BlueAction>
              {frame.canSkip ? (
                <BlueAction style={{ marginRight: 8, minWidth: 108, height: "100%" }} onClick={skip} disabled={busy}>
                  跳过战斗
                </BlueAction>
              ) : (
                <span />
              )}
              <GoldAction style={{ width: "100%", height: "100%" }} onClick={start} disabled={busy || frame.preview === true}>
                开始任务
              </GoldAction>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ───────────── 奖励卡 / 军需补给点 ───────────── */

const DRAFT_FRAMES = ["normal_war3", "highlighted_defaultterran", "highlighted_defaultprotoss", "highlighted_arcadecabinetpurple", "highlighted_purifier"];

/** RewardCards.cs:39-43 —— 按标题决定 ActionButton 文案。 */
function takeCaption(title: string, unitCard: boolean): string {
  if (title === "军需补给点") return "领取补给";
  if (unitCard) return "选择单位";
  switch (title) {
    case "基因抽取":
      return "选择基因";
    case "器官抽取":
      return "选择器官";
    case "政体改组":
      return "确立政体";
    case "政策法案颁布":
      return "颁布法案";
    case "帝国政务简报":
      return "批示执行";
    default:
      return "选择科技";
  }
}

function RewardCards({ frame, race, send }: { frame: CardChoices; race: string; send: Sender }) {
  const s = useStyles();
  const audio = useAudio();
  const [busy, setBusy] = useState(false);
  const [hover, setHover] = useState<string | null>(null);
  /** xaml.cs:140-141 —— 每份新卡组重新放开 DraftPanel，并播 ClickCue.Reward。 */
  useEffect(() => {
    setBusy(false);
    audio.click("Reward");
  }, [frame.seq]);

  const skin = skinPrefix(race);
  const title = field(frame.title);
  const options = frame.options;
  // session.py:700/707 —— 军需补给点帧带 preview；其余（reward / choose / collect）没有这个键
  const preview = frame.command === undefined && frame.preview;
  const copy = cardCopy(frame);
  const briefingStory = field(copy.briefingStory);
  // xaml.cs:134/158 —— choiceCommand 原样透传；只有奖励帧与阶层馈赠带 command
  const command = frame.command ?? "choose";
  // 只有带刷新令牌的形状才有：（奖励帧可能是 null，阶层馈赠 / 军需补给点帧恒有，collect 没有）
  const refresh = "refresh" in frame ? frame.refresh : null;

  /** xaml.cs:134/158 —— choiceCommand 原样透传（reward / collect / choose），缺省才回落 choose。 */
  const submit = (id: string) => {
    if (busy) return;
    setBusy(true);
    audio.click("CommandCard"); // xaml.cs:35 —— DraftCards 里的按钮命中 CommandCard
    send({ action: command, mission: frame.mission, option: id } as unknown as Action);
  };

  return (
    <div className={s.room} data-story="cards">
      {/* BridgeWindow.xaml:126 —— Room 的底皮固定 terran-panel，只有卡片跟阵营走 */}
      <CommandSkin state="terran-panel" />
      <div className={s.roomInner}>
        <div className={s.draftTitle}>{title}</div>
        {briefingStory.trim() ? (
          <div className={s.draftBriefing}>
            <div className={s.draftBriefTitle}>{field(copy.briefingTitle)}</div>
            <div className={s.draftBriefScroll}>
              <EventText markup={briefingStory} size={15} style={{ color: "#C4DFF0" }} />
            </div>
          </div>
        ) : null}
        {options.length > 0 ? (
          <div className={s.draftCards} style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
            {options.map((option) => {
              const quality = Math.min(5, Math.max(1, Math.trunc(option.quality ?? 1)));
              const unitCard = isUnitCard(frame, option);
              // session.py:772 —— available 只有事件场景带；卡片帧不含它，disabled 恒 false
              const disabled = "available" in option && option.available === false;
              const cardSkin = hover === option.id ? skin + "-card-hover" : skin + "-card";
              const caption = takeCaption(title, unitCard);
              return (
                <div key={option.id} className={s.card} onMouseEnter={() => { setHover(option.id); audio.click("Hover"); }} onMouseLeave={() => setHover(null)}>
                  <CommandSkin state={cardSkin} />
                  <span className={s.cardBar} style={{ background: rankColor(quality) }} />
                  <div className={s.cardBody}>
                    <div className={s.cardLabels}>
                      <div className={s.symbol}>
                        <AssetImage
                          path={`theme/Blizzard/ui_console_commandbutton_${DRAFT_FRAMES[unitCard ? 0 : quality - 1]}.png`}
                          fit="contain"
                          style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}
                        />
                        <div className={s.symbolIcon}>
                          <AssetImage path={itemArt(field(option.icon))} fit="contain" style={{ width: "100%", height: "100%" }} />
                        </div>
                      </div>
                      <DraftLabel text={field(option.title)} size={17} color="#FFFFFF" />
                      {!unitCard ? (
                        <DraftLabel text={field(option.rarity)} size={16} color={field(option.color) ? "#" + field(option.color) : "#F0F8FF"} />
                      ) : null}
                      {field(option.group).trim() ? <DraftLabel text={field(option.group)} size={14} color="#B0C4DE" /> : null}
                      {unitCard ? (
                        <EventText
                          markup={field(option.description)}
                          size={14}
                          /* RewardCards.cs:72 MakeUnitDetailBlock(…,14,…) 的行高同为 14*1.48（WPF LineHeight 是 px，不是倍数） */
                          style={{ lineHeight: "20.72px", textAlign: "left", margin: "6px 2px 8px" }}
                        />
                      ) : (
                        <DraftLabel text={field(option.description)} size={15} color="#90EE90" centered={false} />
                      )}
                    </div>
                    <RouteDestination
                      skin="nav-terran-idle"
                      hoverSkin="nav-terran-lit"
                      className={s.take}
                      disabled={busy || disabled || preview}
                      onClick={() => submit(option.id)}
                    >
                      {disabled ? "条件不符" : caption}
                    </RouteDestination>
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}
        <div className={s.draftFooter}>
          {title === "军需补给点" ? (
            <>
              {options.length === 0 ? <span className={s.cardEmpty}>当前没有可领取的藏品。</span> : null}
              <DefaultAction disabled={busy} onClick={() => send({ action: "refresh" })}>
                返回航线
              </DefaultAction>
            </>
          ) : null}
          {(frame.drops ?? []).map((drop) => (
            <GameTooltip key={drop.id} content={<span>{field(drop.description)}</span>}>
              <div className={s.footerRow}>
                <AssetImage path={itemArt(drop.icon ?? "")} fit="contain" width={30} height={30} className={s.footerIcon} />
                <span className={s.footerText}>{field(drop.kind) + " · " + field(drop.title)}</span>
                <DefaultAction disabled={busy} onClick={() => submit(drop.id)}>
                  丢弃
                </DefaultAction>
              </div>
            </GameTooltip>
          ))}
          {(frame.navigation ?? []).map((entry) => (
            <DefaultAction key={entry.id} disabled={busy} onClick={() => submit(entry.id)}>
              {field(entry.title)}
            </DefaultAction>
          ))}
          {refresh ? (
            <>
              <span className={s.footerCount}>{"剩余刷新次数　" + refresh.count}</span>
              <DefaultAction disabled={busy || refresh.count <= 0} onClick={() => submit(refresh.id)}>
                刷新
              </DefaultAction>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function DraftLabel({ text, size, color, centered = true }: { text: string; size: number; color: string; centered?: boolean }) {
  if (!text) return null;
  return (
    <div
      style={{
        margin: "6px 2px 8px",
        fontSize: size,
        fontWeight: size >= 17 ? 600 : 400,
        /** RewardCards.cs:60 —— WPF 的 LineHeight 是行框高度（单位 px），CSS 要带单位；无单位是「× 字号」，会高 48%。 */
        lineHeight: `${size * 1.48}px`,
        color,
        textAlign: centered ? "center" : "left",
        whiteSpace: "pre-wrap",
      }}
    >
      {text}
    </div>
  );
}

/* ───────────── 事件详情浮窗 ───────────── */

function EventDetail({ frame, send, close }: { frame: EventDetailFrame; send: Sender; close: () => void }) {
  const s = useStyles();
  const related = frame.related ?? [];
  return (
    <div className={s.detail}>
      <div className={s.detailScroll}>
        <div className={s.detailHeading}>
          {typeof frame.quality === "number" ? <ItemIcon icon={frame.icon ?? ""} quality={frame.quality} size={44} /> : null}
          <EventText markup={field(frame.description)} size={16} />
        </div>
        {related.length > 0 ? <div className={s.detailRelatedTitle}>关联科技</div> : null}
        {related.map((entry) => (
          <DefaultAction
            key={entry.key}
            onClick={() => send({ action: "event_detail", key: entry.key })}
            style={{ width: "100%", justifyContent: "flex-start", minHeight: 40, padding: "3px 12px" }}
          >
            <span className={s.detailRelatedRow}>
              <ItemIcon icon={entry.icon ?? ""} quality={entry.quality ?? 1} size={28} owned={entry.owned !== false} />
              <span className={s.detailRelatedLabel} style={{ color: entry.owned ? "#F0F8FF" : "#B0C4DE" }}>
                {field(entry.title)}
              </span>
            </span>
          </DefaultAction>
        ))}
      </div>
      <div className={s.detailFooter}>
        <DefaultAction onClick={close} style={{ width: "100%" }}>
          关闭
        </DefaultAction>
      </div>
    </div>
  );
}

/* ───────────── 非卡片版 options（Room） ───────────── */

/**
 * BridgeWindow.xaml.cs:132-154 ShowRoom 的 RoomList 分支（xaml:125-133）：
 * 标题 + 选项列表 + 选中项描述 + 「确认选择」「返回航线」，只铺在航线内容格里（Route 照常可见）。
 */
function Room({ frame, send }: { frame: ChoicesX; send: Sender }) {
  const s = useStyles();
  const audio = useAudio();
  const [busy, setBusy] = useState(false);
  /** xaml.cs:152-153 —— 每帧 ShowRoom 都按 SelectedItem 复位 ConfirmChoice。 */
  useEffect(() => setBusy(false), [frame.seq]);
  const options = frame.options ?? [];
  /** xaml.cs:133-134 —— 默认 choose；reward 帧发 reward（只读 option，session.py:477-483）。 */
  const command = frame.command ?? "choose";
  const [selected, setSelected] = useState(0);
  useEffect(() => setSelected(0), [frame.seq]); // xaml.cs:144 Options.SelectedIndex=0

  /** xaml.cs:157-158 —— 先锁 ConfirmChoice 再按 choiceCommand 原样发（session.py:470-476 的 collect 也走这条）。 */
  const choose = (option: ChoiceX) => {
    if (busy) return;
    setBusy(true);
    audio.click("Push"); // xaml.cs:36 —— Room 里的按钮命中 Push
    send({ action: command, mission: frame.mission, option: option.id } as unknown as Action);
  };
  const current = options[selected];

  return (
    <div className={s.room} data-story="room">
      <CommandSkin state="terran-panel" />
      <div className={s.roomInner}>
        <div className={s.roomList}>
          <div className={s.roomTitle}>{field(frame.title)}</div>
          <div className={s.roomOptions} role="listbox">
            {options.map((option, index) =>
              index === selected ? (
                <SettingsTabSelected key={option.id} style={{ minHeight: 22, flexShrink: 0 }} onClick={() => setSelected(index)}>
                  {field(option.title)}
                </SettingsTabSelected>
              ) : (
                <SettingsTab key={option.id} style={{ minHeight: 22, flexShrink: 0 }} onClick={() => setSelected(index)}>
                  {field(option.title)}
                </SettingsTab>
              ),
            )}
          </div>
          <div className={s.roomDescription}>{field(current?.description)}</div>
          <div className={s.roomActions}>
            {/* xaml.cs:149 —— ConfirmChoice.IsEnabled = Options.SelectedItem != null */}
            <DefaultAction disabled={busy || !current} onClick={() => current && choose(current)}>
              确认选择
            </DefaultAction>
            {/* xaml.cs:146 —— ReturnFromRoom 在 choiceCommand == 'reward' 时隐藏；Reload 发 refresh */}
            {command !== "reward" ? (
              <DefaultAction disabled={busy} onClick={() => send({ action: "refresh" })}>
                返回航线
              </DefaultAction>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ───────────── 屏幕 ───────────── */

export default function StoryScreen() {
  const s = useStyles();
  const send = useSession().send;
  const state = useFrames();
  const navigate = useNavigate();
  const { run = "" } = useParams();
  const screen = useLocation().pathname.split("/")[3] ?? "";
  const briefing = latestOf(state, "briefing");
  const choices = latestOf(state, "choices");
  const launch = latestOf(state, "launch");
  const route = latestOf(state, "route");
  const detail = latestOf(state, "event_detail");
  const noticeSeq = state.notice?.seq ?? -1;
  const race = route?.race ?? "terran";

  /** BridgeWindow.xaml.cs:83 RenderRoute(msg, save.Name, …) —— 顶栏 ChartTitle 是存档名，route 帧里没有，按 run id 反查。 */
  const [journey, setJourney] = useState<{ title: string }>({ title: "当前旅程" });
  useEffect(() => {
    if (isFixturesEnabled()) {
      const hit = FIXTURE_JOURNEYS.items.find((item) => item.id === run);
      if (hit) setJourney({ title: hit.name });
      return;
    }
    const controller = new AbortController();
    api
      .journeys(controller.signal)
      .then((result) => {
        const hit = result.items.find((item) => item.id === run);
        if (hit) setJourney({ title: hit.name });
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [run]);

  const briefingSeq = briefing?.seq ?? -1;
  const choicesSeq = choices?.seq ?? -1;
  const storySeq = Math.max(briefingSeq, choicesSeq);
  const visible = storySeq >= 0 && storySeq > (route?.seq ?? -1);

  // 判别键决定形状：带 scene 的走 Encounter，layout=cards 的走卡组，其余走 Room（xaml.cs:143/:152）
  const scene = visible && choices && choicesSeq >= briefingSeq && choices.scene !== undefined ? (choices as SceneChoices) : undefined;
  const room: Exclude<CardChoices, { layout: "cards" }> | undefined =
    visible && !scene && choices && choicesSeq >= briefingSeq ? (choices as Exclude<CardChoices, { layout: "cards" }>) : undefined;
  const cards: Extract<CardChoices, { layout?: "cards" }> | undefined =
    visible && !scene && choices && choicesSeq >= briefingSeq ? (choices as Extract<CardChoices, { layout?: "cards" }>) : undefined;
  /**
   * xaml.cs:69 —— 简报由 route 帧收起。
   * 但只跟 route 比不够：`latest` 会永久保留旧的 briefing 帧，只要后到的 choices 是事件场景，
   * 这份"上一场的简报"就会盖在事件上面（实测：点关卡进事件屏，看到的还是上一次的简报）。
   * 所以要求简报比**最新的 route 与 choices 都新**。
   */
  const shownBriefing =
    visible && briefing && briefingSeq > Math.max(route?.seq ?? -1, choicesSeq) ? briefing : undefined;

  /**
   * xaml.cs:80-84 —— route 帧到达时收起事件、渲染星图，然后把 lastScene 原样重开。
   * 条件：按钮此刻可见、场景不是 outcome、mission 仍在星图上、且没有战斗在跑。
   * 这里没有可「收起」的探查动画，结果是 route 帧过后事件仍在屏上。
   */
  const resumeScene = useRef<SceneChoices | undefined>(undefined);
  const lastScene = resumeScene.current;
  if (scene) resumeScene.current = scene; // Encounter.cs:113 —— lastScene = 当前场景
  // session.py:394 —— route 帧的 running 每帧都发（含 battle_committed）
  const running = route?.running === true;
  const currentScene =
    scene ??
    (visible && route && lastScene && lastScene.scene !== "outcome" && !running && route.missions.some((m) => m.id === lastScene.mission)
      ? lastScene
      : undefined);

  /** xaml.cs:79 / :115 —— deck.SetBattle(running) / SetBattle(accepted)：关卡启动或进行中时全场静音（CommandDeck.cs:105-125）。 */
  const audio = useAudio();
  const battle = scene ? running : launch?.accepted === true && launch.seq > storySeq;
  useEffect(() => audio.setBattle(battle), [audio, battle]);
  /** xaml.cs:121 —— 会话结束 deck.SetBattle(false)；离开本屏时把锁放掉。 */
  useEffect(() => () => audio.setBattle(false), [audio]);

  /**
   * xaml.cs:115 —— 启动被拒：错误音 + 「当前无法启动该关卡。」（简报留在原地）。
   * 只有「点了开始任务」的那一帧才算，免得每次进 story 屏都把旧帧重放一遍。
   */
  const [asked, setAsked] = useState(false);
  useEffect(() => {
    if (!launch || !asked || launch.seq <= storySeq) return;
    setAsked(false);
    if (launch.accepted) return;
    audio.click("Error");
    showNotice("当前无法启动该关卡。", "航线");
  }, [launch, asked]);

  /**
   * Encounter.cs:52-81 —— 每份 event_detail 帧在会话主循环里开一扇浮窗（xaml.cs:97），
   * 与当前停在哪一屏无关：story 屏卸掉时，会话外框接着处理同一份去重记录。
   */
  const handledDetail = useRef(-1);
  useEffect(() => {
    if (screen !== "story" || currentScene || room || cards || shownBriefing) return;
    if (!detail || detail.seq <= handledDetail.current) return;
    handledDetail.current = detail.seq;
    overlay.push({
      title: field(detail.title),
      width: 540,
      height: 450,
      payload: "event-detail:" + detail.seq,
      render: (handle) => <EventDetail frame={detail} send={send} close={handle.close} />,
    });
  }, [screen, currentScene, room, cards, shownBriefing, detail, send]);

  /**
   * RouteHud.cs:28-34 EffectsClick —— 双向切换：可见时读「查看航线」，点一下只把 Encounter 设 Collapsed
   * 并把文案换成「返回事件」；再点一下恢复显示。按钮本身常驻（xaml:68），不发任何 action。
   * Encounter.cs:136 —— 每份新事件都把 Encounter 与文案复位成「查看航线」。
   */
  const [mapShown, setMapShown] = useState(false);
  useEffect(() => setMapShown(false), [scene?.seq, resumeScene.current?.seq]);
  const effects = currentScene
    ? {
        label: mapShown ? "返回事件" : "查看航线",
        onClick: () => {
          setMapShown(!mapShown);
          audio.click("Navigation"); // xaml.cs:36 —— EffectsAction 走 Navigation
        },
      }
    : undefined;

  if (!currentScene && !room && !cards && !shownBriefing) return <div className={s.root} data-screen="story" />;
  /**
   * xaml.cs:143 / :152 —— cards 与非 scene 的 choices 都把 Room 点亮、**整条 Route 收起**：
   * 54 顶栏在 Route 里（xaml:52-87），RaceDock 的 Visibility 直接绑 Route（xaml:466）。
   * 简报是 RowSpan=3 + ZIndex=4（xaml:135），盖住顶栏、内容格与底栏。
   */
  const chrome = !room && !cards;
  return (
    <div className={s.root} data-screen="story">
      {route && chrome ? (
        <Hud
          frame={route}
          title={journey.title}
          status={running ? "关卡启动中或进行中" : ""}
          effects={effects}
          onConsole={() => navigate(`/session/${run}/console`)}
          onSaves={() => navigate(`/session/${run}/saves`)}
          onReturnHome={() => navigate("/home")}
          onSettings={() => navigate("/settings")}
          onWiki={() => openWiki()}
          audioLabel={audio.muted ? "开声" : "静音"}
          onAudio={() => audio.toggle()}
          onInventory={() => {
            send({ action: "inventory" });
            navigate(`/session/${run}/inventory`);
          }}
        />
      ) : null}
      <div className={s.content}>
        {/*
          xaml:90-123 —— 星图是内容格本身（:96 ChartScroll/Chart），Encounter（:117）是它的兄弟层；
          Encounter.cs:134-135 只点亮 Encounter 与 Route，所以「查看航线」掀开看到的就是星图。
        */}
        {route && currentScene ? (
          <RouteChart
            frame={route}
            /* RouteChart.cs:167 —— Chart.IsEnabled = !running */
            onSelect={(mission: number, preview: boolean) => {
              if (running) return;
              send(preview ? ({ action: "preview", mission } as unknown as Action) : { action: "select", mission });
            }}
          />
        ) : null}
        {currentScene && !mapShown ? (
          <Encounter
            frame={currentScene}
            race={race}
            send={send}
            noticeSeq={noticeSeq}
            onEscape={effects ? effects.onClick : () => undefined}
          />
        ) : null}
        {room ? <Room frame={room} send={send} /> : null}
        {cards ? <RewardCards frame={cards} race={race} send={send} /> : null}
      </div>
      {/* xaml:466 —— RaceDock 绑 Route.Visibility：cards / 列表期间与 Route 一起收起；换屏由这里管（RaceDock 已各自发过动作） */}
      {route && chrome ? <RaceDock frame={route} onNavigate={(screen) => navigate(`/session/${run}/${screen}`)} /> : null}
      {/* xaml:135 —— BriefingPanel 是 RowSpan=3 + Panel.ZIndex=4：盖住 54 顶栏、内容格与 51 底栏，所以挂在 content 之外 */}
      {shownBriefing ? <Briefing frame={shownBriefing} race={race} send={send} /> : null}
    </div>
  );
}
