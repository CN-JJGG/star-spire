import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState } from "react";
import type { Action } from "../../protocol/actions";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import type { ChoicesFrame } from "../../protocol/frames";
import { FIXTURE_JOURNEYS, isFixturesEnabled } from "../../fixtures";
import { api } from "../../session/http";
import { useSession } from "../../session/client";
import { latestOf, useFrames } from "../../session/store";
import { useJourneyMenu } from "../../shell/useJourneyMenu";
import { openConsole } from "../console";
import { Hud, RaceDock } from "../route/Hud";
import { RouteChart } from "../route/Chart";
import { useAudio } from "../../audio/useAudio";
import { AssetImage, BattleOverlay, NpcAction, NpcChoice, NpcDialog, overlay } from "../../ui";
import { showNotice } from "../../ui/notify";
import { accentOf } from "../setup/data";
import { openWiki } from "../console/wiki";
import { usePreviewBriefing } from "../../dev/briefingPreview";
import { EventText, digitOf, field, itemArt } from "./parts";
import { Briefing } from "./Briefing";
import { RewardCards } from "./RewardCards";
import { Room } from "./Room";
import { EventDetail } from "./EventDetail";
import { usePreviewChoices } from "./previewFrames";

/**
 * story 屏：事件场景（Encounter.cs:112-180）、战前简报（Briefing.cs:19-83），
 * 外加事件详情浮窗（Encounter.cs:52-81）的挂载。
 *
 * 奖励卡与军需补给点（RewardCards.cs:12-106）、列表式选项房间（BridgeWindow.xaml.cs:132-154）
 * 已经各自搬进 RewardCards.tsx / Room.tsx；事件详情浮窗的正文在 EventDetail.tsx。
 *
 * 帧的取舍照 BridgeWindow.xaml.cs:66-116 的分发表：briefing / choices 各自占面板，
 * 更新的 route 帧会把它们收起（同 .xaml.cs:69 的 Visibility=Collapsed）。
 */

type Sender = (action: Action) => Promise<void>;

/* ───────────── 帧字段：取自 protocol/frames.ts 的判别联合 ───────────── */

/** 事件场景 / 初始馈赠 / 结算 —— Encounter 只画这两种。 */
type SceneChoices = Extract<ChoicesFrame, { scene: "event" } | { scene: "gift" } | { scene: "outcome" }>;

/* ───────────── 样式：数值全部指到源码行 ───────────── */

const useStyles = makeStyles({
  /**
   * BridgeWindow.xaml:52-124 —— Route 这个 DockPanel：54 顶栏（:54-87）+ 内容格 + 51 RaceDock。
   * 事件场景是内容格里那一层（xaml:117-123），不是独立全屏：
   * 顶栏与 RaceDock 在事件期间照常可见可点（:466 的 Visibility 绑 Route.Visibility，而 :123 把 Route 一并点亮）。
   */
  root: { position: "absolute", inset: 0, display: "flex", flexDirection: "column", overflow: "hidden", background: "#06101a" },
  content: { position: "relative", flex: 1, minHeight: 0, overflow: "hidden" },
  routePreview: { position: "absolute", inset: 0, display: "flex", flexDirection: "column" },

  /* Encounter —— BridgeWindow.xaml:117-122 */
  encounter: { position: "absolute", inset: 0, overflow: "hidden", background: "#071322" },
  art: { position: "absolute", inset: 0, width: "100%", height: "100%" },
  veil: { position: "absolute", inset: 0, pointerEvents: "none" },
  sceneColumn: { position: "absolute", overflowY: "auto", overflowX: "hidden", scrollbarWidth: "none" },
  /** Encounter.cs:121 —— AncientSignature Margin 28 · 右下；Name 32 · Title 15 */
  ancient: { position: "absolute", right: "28px", bottom: "28px", textAlign: "right" },
  ancientName: { color: "#FFF4D5", fontSize: "var(--ss-type-display)", fontWeight: 600 },
  ancientTitle: { color: "#ECCEB1", fontSize: "var(--ss-type-emphasis)" },
});

/* ───────────── 事件场景 ───────────── */

const GIFT_ART: Record<string, string> = { tassadar: "theme/Tassadar.jpg", overmind: "theme/Overmind.jpg" };

function Encounter({
  frame,
  send,
  noticeSeq,
  onEscape,
  theme,
}: {
  frame: SceneChoices;
  send: Sender;
  noticeSeq: number;
  /** 普通事件的 Esc 切换航线；初始馈赠把 Esc 留给旅程菜单。 */
  onEscape?: () => void;
  /** 本局指挥官的主题色（与星图 / 底栏同一套） */
  theme: { accent: string; ink?: string };
}) {
  const s = useStyles();
  const audio = useAudio();
  const [busy, setBusy] = useState(false);
  const columnRef = useRef<HTMLDivElement>(null);
  useEffect(() => setBusy(false), [frame.seq, noticeSeq]);
  /** Encounter.cs:178 —— 每份新 encounter 都回顶（组件常驻，不重挂载）。 */
  useEffect(() => {
    if (columnRef.current) columnRef.current.scrollTop = 0;
  }, [frame.seq]);

  const scene = frame.scene;
  const gift = scene === "gift";
  const outcome = scene === "outcome";
  // session.py:737/779 —— 只有事件场景与结算带 preview，初始馈赠不带
  const preview = scene !== "gift" && frame.preview;
  const ancient = field(frame.ancient);
  const options = frame.options ?? [];

  const choose = (id: string) => {
    if (busy) return;
    setBusy(true);
    void send({ action: "choose", mission: frame.mission, option: id }).catch(() => setBusy(false));
  };
  const refresh = () => send({ action: "refresh" });

  /** Encounter.cs:181-188 —— Esc 切可见性、数字键按按钮位置选卡；浮窗优先（OverlayPanel.cs:65-70）。 */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (busy || overlay.size > 0 || event.defaultPrevented) return;
      if (event.key === "Escape") {
        if (!onEscape || event.repeat) return;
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
    <div className={s.encounter} data-story="encounter" style={{
        top: 0,
        ["--color-primary" as string]: theme.accent,
        // 底部动作钮是 HUD 按钮，主题色走它自己的令牌
        ["--ss-home-accent" as string]: theme.accent,
        ...(theme.ink ? { ["--ss-home-ink" as string]: theme.ink } : null),
      }}>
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
        {/* 标题 / 正文 / 选项 / 底部动作都在同一个对话框里（ui/npcDialog.tsx） */}
        <NpcDialog data-gift={gift ? "" : undefined} title={gift ? undefined : field(frame.title)}>
          <EventText markup={field(frame.story)} size={16} onRef={(key) => send({ action: "event_detail", key })} />
          {options.map((option, index) => (
            <NpcChoice
              key={option.id}
              icon={option.icon ? <AssetImage path={itemArt(option.icon)} fit="contain" width={44} height={44} /> : undefined}
              title={field(option.title)}
              description={<EventText markup={field(option.description)} size={14} onRef={(key) => send({ action: "event_detail", key })} />}
              hotkey={index + 1}
              disabled={busy || option.available === false}
              onClick={() => choose(option.id)}
              /* xaml.cs:39 —— 全局 MouseEnter 对任何可用 Button 播 Hover */
              onMouseEnter={() => audio.click("Hover")}
            />
          ))}
          {preview ? <NpcAction onClick={refresh}>返回航线</NpcAction> : null}
          {outcome ? <NpcAction onClick={refresh}>继续航行</NpcAction> : null}
        </NpcDialog>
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

/* ───────────── 屏幕 ───────────── */

export default function StoryScreen() {
  const s = useStyles();
  const send = useSession().send;
  usePreviewBriefing();
  usePreviewChoices();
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
  const commander = route?.commander ?? "raynor";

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
  const choice = visible && choicesSeq >= briefingSeq ? choices : undefined;
  const scene = choice?.scene !== undefined ? choice : undefined;
  const cards = choice?.layout === "cards" ? choice : undefined;
  const room = choice && choice.scene === undefined && choice.layout !== "cards" ? choice : undefined;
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
    (visible && !choice && !shownBriefing && route && lastScene && lastScene.scene !== "outcome" && !running && route.missions.some((m) => m.id === lastScene.mission)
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
      render: (handle) => <EventDetail frame={detail} commander={commander} send={send} close={handle.close} />,
    });
  }, [screen, currentScene, room, cards, shownBriefing, detail, send, commander]);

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

  const onSettings = () => navigate("/settings");
  const openMenu = useJourneyMenu({
    journey: { running, onSaves: () => navigate(`/session/${encodeURIComponent(run)}/saves`, { state: { saveFrom: `/session/${encodeURIComponent(run)}/story` } }) },
    onConsole: openConsole,
    onSettings,
    onReturnHome: () => navigate("/home"),
    shortcut: !currentScene || currentScene.scene === "gift" || mapShown,
  });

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
          onMenu={openMenu}
          onConsole={openConsole}
          onSettings={onSettings}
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
          <div className={s.routePreview} aria-hidden={!mapShown} style={{ visibility: mapShown ? "visible" : "hidden" }}>
            <RouteChart
              frame={route}
              onSelect={(mission: number, preview: boolean) => {
                if (running) return;
                send(preview ? ({ action: "preview", mission } as unknown as Action) : { action: "select", mission });
              }}
            />
          </div>
        ) : null}
        {currentScene && !mapShown ? (
          <Encounter
            frame={currentScene}
            send={send}
            noticeSeq={noticeSeq}
            theme={accentOf(route?.commander ?? "")}
            onEscape={currentScene.scene === "gift" ? undefined : effects?.onClick}
          />
        ) : null}
        {room ? <Room frame={room} commander={commander} send={send} /> : null}
        {cards ? <RewardCards frame={cards} commander={commander} send={send} /> : null}
        {/* route.running —— 关卡启动中或进行中：盖住内容区，顶栏与底栏照常可点 */}
        <BattleOverlay running={running} />
      </div>
      {/* xaml:466 —— RaceDock 绑 Route.Visibility：cards / 列表期间与 Route 一起收起；换屏由这里管，商店自行请求快照。 */}
      {route && chrome ? <RaceDock frame={route} onNavigate={(screen) => navigate(`/session/${run}/${screen}`)} /> : null}
      {/* xaml:135 —— BriefingPanel 是 RowSpan=3 + Panel.ZIndex=4：盖住 54 顶栏、内容格与 51 底栏，所以挂在 content 之外 */}
      {shownBriefing ? <Briefing frame={shownBriefing} commander={route?.commander ?? "raynor"} send={send} /> : null}
    </div>
  );
}
