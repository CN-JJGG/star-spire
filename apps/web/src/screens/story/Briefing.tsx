/**
 * 选关界面（战前简报）。
 *
 * 功能照 Briefing.cs:19-83 与 BridgeWindow.xaml:135-170，一项不少：难度、胜利军费与拆解、
 * 三个页签（诅咒与祝福 / 事件与遗物效果 / 三档检查点）、返回航线、跳过战斗、开始任务；
 * 每份新简报回到第一页并重新放开按钮（Briefing.cs:37-40）。
 * 视觉按美化阶段重做：走指挥官控件层，主题色与种族造型由 CommanderScope 注入。
 */
import { useEffect, useRef, useState } from "react";
import type { Action } from "../../protocol/actions";
import type { BriefingFrame, Dict } from "../../protocol/frames";
import { useDisplay } from "../settings/display";
import { AssetImage, Button, Card, Chip, CommanderScope, Plate, SectionHeader, Tabs, type DataRows, type TabItem } from "../../ui";
import { itemArt } from "../../ui/assets";
import { DataList, Frame, MonohudProvider, Tag } from "../../ui/monohud";
import missionPlanets from "../../data/mission-planets.json";
import { field } from "./scene";
import { OrbitPlanet } from "../../ui/OrbitPlanet";
import "./briefing.css";

type Sender = (action: Action) => Promise<void>;
/** Briefing.cs:49-82 的一行（因素 / 事件 / 遗物 / 检查点都用同一遍 Field()）。 */
type BriefRow = Dict;
type GroupKind = "factor" | "event" | "gear" | "checkpoint";

const TABS = ["任务情报", "本关战斗效果", "检查点奖励"] as const;
type TabKey = (typeof TABS)[number];
const TAB_ITEMS: TabItem[] = TABS.map((key) => ({ key, label: key }));
const CHECKPOINT_LABELS = ["主要目标", "次要目标", "挑战目标"];
const DIFFICULTIES: Record<string, string> = { starter: "入门", easy: "简单", medium: "中等", hard: "困难", very_hard: "极难" };
/**
 * 场景差分（session.py:225 的四种 kind + 预览）：整张卡的描边、类型标签与难度标签各按场景换语气。
 * 首领 = 危险、高危 = 警告、试玩 = 已完成、普通 = 主题色；预览（够不着的关卡）用虚线描边。
 */
const KIND_TONE: Record<string, "danger" | "gold" | "ok" | "accent"> = { 首领战斗: "danger", 高危战斗: "gold", "已通关 · 试玩": "ok", 普通战斗: "accent" };
const KIND_KEY: Record<string, "boss" | "risk" | "replay" | "normal"> = { 首领战斗: "boss", 高危战斗: "risk", "已通关 · 试玩": "replay", 普通战斗: "normal" };

/** 行的可选键：缺键与「后端给了 null」在界面上都是空串。 */
const rowText = (row: BriefRow, key: string): string => field(row[key]);
const rowNumber = (row: BriefRow, key: string): number | null => (typeof row[key] === "number" ? row[key] : null);

/* ───────────── 星球贴图（Briefing.cs:28-30 + Theme/mission-planets.json） ───────────── */

/** world → 星球图：与星图节点同一张表、同一批图（assets/planets/*.png，星图节点用的就是它们）。 */
const PLANETS = missionPlanets as Record<string, string>;

/**
 * Briefing.cs:28-30 —— 去掉 " (Terran|Zerg|Protoss)" 后缀查表。
 * 表的键是英文任务名，而帧里的 world 是中文名，所以再拿 english 字段（含去掉 The 前缀）试一次。
 */
function planetArt(world: string, english: string): string {
  const key = (value: string) => value.replace(/ \(Terran|Zerg|Protoss\)$/, "").trim();
  for (const candidate of [key(world), key(english), key(english).replace(/^The /, "")]) {
    const file = PLANETS[candidate];
    if (file) return "assets/planets/" + file;
  }
  return "assets/planets/planet_trev.png";
}

/* ───────────── 行与分组 ───────────── */

function BriefRow({ row, kind }: { row: BriefRow; kind: GroupKind }) {
  let name = rowText(row, "name");
  let detail = rowText(row, "description");
  let status = rowText(row, "status");
  let tone: "ok" | "danger" | undefined;
  if (kind === "checkpoint") {
    name = rowText(row, "objective");
    detail = "检查点奖励　" + rowText(row, "reward");
    status = row.checked === true ? "已完成" : "未完成";
    tone = row.checked === true ? "ok" : undefined;
  } else if (kind === "factor") {
    const blessing = row.blessing === true;
    const severity = rowNumber(row, "severity");
    if (!blessing && severity !== null && severity > 0) status += "　·　严重度 " + severity;
    tone = blessing ? "ok" : "danger";
  } else if (kind === "event" && !name) {
    // 事件行没有 name 键，事件名在 event 键里；基线读 name 读不到，标题就空着
    name = rowText(row, "event");
  }
  const icon = rowText(row, "icon");
  return (
    <Card className="bf-row" data-kind={kind} data-tone={tone}>
      <span className="bf-row-bar" aria-hidden />
      {icon ? (
        <span className="bf-row-icon">
          <AssetImage path={itemArt(icon)} fit="contain" />
        </span>
      ) : null}
      <div className="bf-row-copy">
        <div className="bf-row-head">
          <span className="bf-row-name">{name}</span>
          {status ? <span className="bf-row-status">{status}</span> : null}
        </div>
        {detail ? <div className="bf-row-detail">{detail}</div> : null}
      </div>
    </Card>
  );
}

function BriefGroup({ title, rows, kind }: { title: string; rows: BriefRow[]; kind: GroupKind }) {
  return (
    <div className="bf-group">
      <SectionHeader title={title} sub={String(rows.length)} />
      {rows.map((row, index) => (
        <BriefRow key={index} row={row} kind={kind} />
      ))}
    </div>
  );
}

/* ───────────── 简报 ───────────── */

export function Briefing({ frame, commander, send }: { frame: BriefingFrame; commander: string; send: Sender }) {
  const [tab, setTab] = useState<TabKey>("任务情报");
  const { gameDisplayMode, effects, fps } = useDisplay();
  const [busy, setBusy] = useState(false);
  const pending = useRef<object | null>(null);

  /** Briefing.cs:37-40 —— 每份新简报都把页签重置到「任务情报」并重新放开按钮。 */
  useEffect(() => {
    setTab("任务情报");
    setBusy(false);
    return () => { pending.current = null; };
  }, [frame]);

  const planet = planetArt(field(frame.world), field(frame.english));
  // session.py:226 —— credits 是 model 里必有的 dict（{base, severity, factor, adjustment}）
  const credits = frame.credits;
  const sampleRewards = frame.sampleRewards ?? [];
  const adjustment = typeof credits.adjustment === "number" ? credits.adjustment : Number(field(credits.adjustment) || "0");
  const payRows: DataRows = [
    { label: "基础军费", value: field(credits.base) },
    { label: "因子严重度", value: field(credits.severity) + " × 25 = " + field(credits.factor) },
    ...(adjustment !== 0 ? [{ label: "其他调整", value: field(credits.adjustment) }] : []),
    ...(sampleRewards.length ? [{ label: "胜利样本", value: sampleRewards.join("　") }] : []),
    ...(frame.protossResearchProgress != null || frame.protossResearchReward
      ? [{ label: "星灵嫁接研究", value: "本关胜利后获得一次研究三选一" }]
      : []),
  ];
  /** Briefing.cs:32 —— 只换半角空格与连字符；未收录的难度按归一化串显示（:33）。 */
  const difficulty = field(frame.difficulty).trim().toLowerCase().replace(/[ -]/g, "_");
  const difficultyLabel = DIFFICULTIES[difficulty] ?? field(frame.difficulty);
  const kindText = field(frame.kind);
  const preview = frame.preview === true;
  // 这一版帧里的 difficulty 是中文（"困难"），基线那张英文表查不到；按显示出来的文字判语气，两种都覆盖
  const difficultyTone = /极难|困难/.test(difficultyLabel) ? "danger" : /中等/.test(difficultyLabel) ? "gold" : undefined;
  // Briefing.cs:49-82 —— 四段都是 battle_rows() / mission_model() 给的 list，行是 Json 对象
  const factors = frame.factors as BriefRow[];
  const events = frame.events as BriefRow[];
  const equipment = frame.equipment as BriefRow[];
  const checkpoints = frame.checkpoints as BriefRow[][];

  const submit = (action: Action) => {
    if (pending.current) return;
    const request = {};
    pending.current = request;
    setBusy(true);
    void send(action).catch(() => {
      if (pending.current !== request) return;
      pending.current = null;
      setBusy(false);
    });
  };
  const start = () => submit({ action: "launch", mission: frame.mission, displayMode: gameDisplayMode });
  const skip = () => {
    const floorToken = typeof frame.floorToken === "number" ? frame.floorToken : undefined;
    // 协议缺口：actions.ts 把 SkipBattle.floorToken 声明成 string，实现要 int
    // （session.py:649 → skip_battle 里 type(floor_token) is not int 直接拒绝）。按实现发 number。
    const action = { action: "skip_battle", mission: frame.mission, ...(floorToken === undefined ? {} : { floorToken }) } as unknown as Action;
    submit(action);
  };
  /**
   * 战斗失败 / 意外退出后（session.py 的 failed_mission）写掉本关：直接结算，不必重开本关。
   * reward=true 按完美胜利结算，false 只推进路线。两个按钮都在关卡界面（这份简报）上。
   */
  const retreat = (reward: boolean) => {
    const floorToken = typeof frame.floorToken === "number" ? frame.floorToken : undefined;
    submit({ action: "skip_failed_battle", mission: frame.mission, reward, ...(floorToken === undefined ? {} : { floorToken }) });
  };

  return (
    <CommanderScope id={commander} className="bf-root">
      <div className="bf-backdrop" aria-hidden>
        <AssetImage path={planet} fit="cover" className="bf-backdrop-img" />
        <span className="bf-backdrop-veil" />
      </div>
      <MonohudProvider theme="ion" detail="minimal" distortion={0} className="ck-mono bf-mono">
        <div className="bf-shell" data-story="briefing" data-kind={KIND_KEY[kindText] ?? "normal"} data-preview={preview ? "true" : undefined}>
          <section className="bf-id">
            <div className="bf-id-top">
              <Tag tone="accent">{(field(frame.sector) || "任务航线") + " · 第 " + field(frame.floor) + " 层"}</Tag>
              <Chip tone={difficultyTone}>{"难度　" + difficultyLabel}</Chip>
              {preview ? <Chip tone="accent">预览 · 不可开始</Chip> : null}
            </div>
            <div className="bf-planet">
              <div className="bf-disc">
                <AssetImage path={planet} fit="cover" />
                <OrbitPlanet path={planet.replace(/^assets\/planets\//, "theme/Planets/").replace(/\.png$/i, ".jpg")} animate={effects} fps={fps} />
              </div>
              {/* 种族质感层：与可购买卡片同一套（泰伦扫描光带 / 星灵呼吸 / 异虫搏动） */}
              <span className="ck-item-fx" aria-hidden>
                <span className="ck-item-scan" />
                <span className="ck-item-vein" />
              </span>
              <Frame className="bf-planet-frame" enter={false} aria-hidden />
            </div>
            <div className="bf-id-text">
              <h1 className="bf-title">{field(frame.title)}</h1>
              <div className="bf-english">{field(frame.english)}</div>
              <div className="bf-chips">
                <Chip>{field(frame.race)}</Chip>
                <Chip tone={KIND_TONE[kindText]}>{kindText}</Chip>
                {frame.enemyRaces?.length ? <Chip>敌军 {frame.enemyRaces.join(" · ")}</Chip> : null}
              </div>
            </div>
          </section>

          <section className="bf-main">
            <SectionHeader title="战前简报" />
            <Plate className="bf-pay">
              <div className="bf-pay-main">
                <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" fit="contain" width={28} height={28} />
                <div>
                  <div className="bf-pay-value">{field(frame.reward)}</div>
                  <div className="bf-pay-label">胜利军费</div>
                </div>
              </div>
              <DataList className="bf-pay-data" rows={payRows} />
            </Plate>
            <Tabs items={TAB_ITEMS} value={tab} onChange={(key) => setTab(key as TabKey)} ariaLabel="战前简报" />
            <div className="bf-scroll">
              {tab === "任务情报" ? <BriefGroup title="诅咒与祝福" rows={factors} kind="factor" /> : null}
              {tab === "本关战斗效果" ? (
                <>
                  {events.length > 0 ? <BriefGroup title="事件效果" rows={events} kind="event" /> : null}
                  {equipment.length > 0 ? <BriefGroup title="遗物效果" rows={equipment} kind="gear" /> : null}
                  {events.length + equipment.length === 0 ? (
                    <div className="bf-empty">本关没有生效的事件或遗物效果。</div>
                  ) : null}
                </>
              ) : null}
              {tab === "检查点奖励"
                ? checkpoints.map((rows, index) => (
                    <BriefGroup key={index} title={CHECKPOINT_LABELS[index] ?? ""} rows={rows} kind="checkpoint" />
                  ))
                : null}
            </div>
            {frame.failed ? (
              /* 战斗失败 / 意外退出：不用重开本关，直接写掉这一关。 */
              <div className="bf-retreat">
                <Button
                  onClick={() => retreat(true)}
                  disabled={busy}
                  title="按完美胜利结算本关：交齐全部检查点与已接悬赏，发放对应奖励。"
                >
                  临阵退缩:跳过本关并获得全部奖励
                </Button>
                <Button
                  onClick={() => retreat(false)}
                  disabled={busy}
                  title="跳过本关继续航行：不发放本关的胜利军费、检查点与悬赏奖励。"
                >
                  溜了溜了:跳过本关,但不获得奖励
                </Button>
              </div>
            ) : null}
            <footer className="bf-bar" data-skip={frame.canSkip ? "true" : undefined}>
              {frame.canSkip ? (
                <Button onClick={skip} disabled={busy} title="完美完成本关全部检查点、支线、挑战和已接悬赏。发放对应奖励，保留开发者跳关标记。">
                  跳过战斗
                </Button>
              ) : null}
              <Button variant="primary" size="lg" onClick={start} disabled={busy || preview}>
                开始任务
              </Button>
            </footer>
          </section>
          {/* 关闭 = 返回航线（refresh）：用按钮控件做，钉在整张卡的右上角 */}
          <Button className="bf-close" ariaLabel="返回航线" title="返回航线" onClick={() => send({ action: "refresh" })}>
            ✕
          </Button>
        </div>
      </MonohudProvider>
    </CommanderScope>
  );
}
