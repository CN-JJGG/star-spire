import { highlightDescription } from "../../ui/textHighlights";
/**
 * 战后奖励卡 / 军需补给点 / 阶层馈赠（RewardCards.cs:12-106、supply_cache.py:6-23、session.py:355-361）。
 *
 * 功能一项不少：标题、阶层馈赠的简报正文、每张卡的图标 / 名称 / 稀有度 / 分组 / 说明（单位卡走 EventText 富文本）、
 * 领取文案的全部分支、悬停 Hover / 领取 CommandCard / 新卡组 Reward、禁用态（条件不符 / preview / busy）、
 * 军需补给点的空态文案与「返回航线」、丢弃（带说明提示）、导航按钮、剩余刷新次数与「刷新」。
 * 视觉按美化阶段重做：走指挥官控件层（CommanderScope 注入主题色与种族造型），
 * 旧的九宫格贴图（CommandSkin）、RouteDestination 与 DefaultAction 一并换掉；动作字段与命令原样透传。
 */
import { useEffect, useState } from "react";
import type { Action } from "../../protocol/actions";
import type { ChoiceOption, ChoicesFrame } from "../../protocol/frames";
import { useAudio } from "../../audio/useAudio";
import { Button, Card, Chip, CommanderScope, EmptyState, ItemIcon, Plate, SectionHeader, rankColor } from "../../ui";
import { HoverTip } from "../../ui/commander/kit";
import { EventText, field } from "./parts";
import "./choices.css";

type Sender = (action: Action) => Promise<void>;

/** 卡片与选项列表 —— 只有 reward / choose / collect / 军需补给这几种形状。 */
export type CardChoices = Extract<ChoicesFrame, { command: "reward" } | { command: "choose" | "collect" } | { command: undefined }>;

/** 卡片是不是单位卡：阶层馈赠由帧上的 unit 决定，其余看卡面（session.py:361 硬写 unit=false）。 */
const isUnitCard = (frame: CardChoices, option: ChoiceOption): boolean =>
  frame.command === "choose" ? frame.unit : option.unit === true;

/** RewardCards.cs:39-43 —— 按标题决定 ActionButton 文案。 */
export function takeCaption(title: string, unitCard: boolean): string {
  if (title === "军需补给点") return "领取补给";
  if (title.startsWith("朋友的支援")) return "领取支援";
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

/** 一张奖励卡：品质色条 + 图标 + 名称 / 稀有度 / 分组 + 说明 + 贴底的领取钮。 */
export function RewardCard({
  option,
  unitCard,
  caption,
  busy,
  preview,
  compact = false,
  onTake,
}: {
  option: ChoiceOption;
  unitCard: boolean;
  caption: string;
  busy: boolean;
  preview: boolean | undefined;
  compact?: boolean;
  onTake?: () => void;
}) {
  const unavailable = option.disabled === true || option.available === false;
  const locked = busy || unavailable || preview === true;
  const quality = Math.min(5, Math.max(1, Math.trunc(option.quality ?? 1)));
  const rarity = field(option.rarity);
  const color = field(option.color);
  const group = field(option.group);
  const description = field(option.description);
  return (
    <Card className="rw-card" stripe={rankColor(quality)} interactive={!!onTake} disabled={unavailable} hoverSound="Hover">
      <div className="rw-card-heading">
        <div className="rw-card-art">
          <ItemIcon icon={field(option.icon) || null} quality={quality} size={compact ? 48 : 76} />
        </div>
        <div className="rw-card-name ck-card-title">{field(option.title)}</div>
        {!unitCard && rarity ? (
          <div className="rw-card-rarity" style={color ? { color: "#" + color } : undefined}>
            {rarity}
          </div>
        ) : null}
      </div>
      {group.trim() ? <Chip className="rw-card-group">{group}</Chip> : null}
      <div className="rw-card-text">
        {unitCard ? <EventText markup={description} size={14} /> : highlightDescription(description)}
      </div>
      {/* 禁用态不用主按钮：种族皮肤把主按钮的字设成底色，禁用后压在暗底上读不出来 */}
      {onTake && <Button
        className="rw-take"
        variant={locked ? "default" : "primary"}
        block
        sound="CommandCard"
        disabled={locked}
        onClick={onTake}
      >
        {unavailable ? "条件不符" : caption}
      </Button>}
    </Card>
  );
}

export function RewardCards({ frame, commander, send }: { frame: CardChoices; commander: string; send: Sender }) {
  const audio = useAudio();
  const [busy, setBusy] = useState(false);
  /** xaml.cs:140-141 —— 每份新卡组重新放开 DraftPanel，并播 ClickCue.Reward。 */
  useEffect(() => {
    setBusy(false);
    audio.click("Reward");
  }, [frame.seq]);

  const title = field(frame.title);
  const government = frame.command === "reward" && ["帝国政务简报", "政策法案颁布", "政体改组"].includes(title);
  const options = frame.options;
  const claimAll = frame.command === "reward" && frame.claimAll && options.length > 0;
  // session.py:700/707 —— 军需补给点帧带 preview；其余（reward / choose / collect）没有这个键
  const preview = frame.command === undefined && frame.preview;
  const briefingTitle = field(frame.briefingTitle);
  const briefingStory = field(frame.briefingStory);
  // xaml.cs:134/158 —— choiceCommand 原样透传；只有奖励帧与阶层馈赠带 command
  const command = frame.command ?? "choose";
  // 只有带刷新令牌的形状才有：（奖励帧可能是 null，阶层馈赠 / 军需补给点帧恒有，collect 没有）
  const refresh = "refresh" in frame ? frame.refresh : null;

  /** xaml.cs:134/158 —— choiceCommand 原样透传（reward / collect / choose），缺省才回落 choose。 */
  const submit = (id: string) => {
    if (busy) return;
    setBusy(true);
    void send({ action: command, mission: frame.mission, option: id } as unknown as Action).catch(() => setBusy(false));
  };

  return (
    <CommanderScope id={commander} className="rw-root">
      {/* data-story 挂在内层：CommanderScope 只转发 className / style，不透传别的属性 */}
      <div className="rw-shell" data-story="cards" data-government={government || undefined} data-supplies={claimAll ? options.length : undefined}>
        <div className="rw-head">
          <SectionHeader title={title} sub={!government && options.length > 0 ? String(options.length) : undefined} />
        </div>
        {briefingTitle.trim() || briefingStory.trim() ? (
          <Plate className="rw-brief">
            {briefingTitle.trim() && <div className="rw-brief-title">{briefingTitle}</div>}
            {briefingStory.trim() && (
              <div className="rw-brief-scroll">
                <EventText markup={briefingStory} size={15} style={{ color: "var(--ck-fg-dim)" }} />
              </div>
            )}
          </Plate>
        ) : null}
        {options.length > 0 ? (
          <div className="rw-cards" style={government ? undefined : { gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}>
            {options.map((option) => (
              <RewardCard
                key={option.id}
                option={option}
                unitCard={isUnitCard(frame, option)}
                caption={takeCaption(title, isUnitCard(frame, option))}
                busy={busy}
                preview={preview}
                compact={government}
                onTake={claimAll ? undefined : () => submit(option.id)}
              />
            ))}
          </div>
        ) : null}
        {title === "军需补给点" && options.length === 0 ? <EmptyState text="当前没有可领取的藏品。" /> : null}
        <div className="rw-foot">
          {/* 军需补给点与战后奖励都保留返回：胜利已经落盘，没领的奖励留在顶栏的 rewardsPending 里。 */}
          {title === "军需补给点" || command === "reward" ? (
            <Button sound={null} disabled={busy} onClick={() => send({ action: "refresh" })}>
              返回航线
            </Button>
          ) : null}
          {claimAll && (
            <Button sound="CommandCard" variant="primary" disabled={busy} onClick={() => submit(options[0]!.id)}>
              {options.length > 1 ? "全部领取" : "领取补给"}
            </Button>
          )}
          {(frame.drops ?? []).map((drop) => (
            <HoverTip key={drop.id} name={field(drop.kind) + " · " + field(drop.title)} detail={field(drop.description)} quality={drop.quality}>
              <div className="rw-drop">
                <ItemIcon icon={drop.icon} quality={drop.quality} size={32} />
                <span className="rw-drop-text">{field(drop.kind) + " · " + field(drop.title)}</span>
                <Button size="sm" variant="danger" sound="CommandCard" disabled={busy} onClick={() => submit(drop.id)}>
                  丢弃
                </Button>
              </div>
            </HoverTip>
          ))}
          {(frame.navigation ?? []).map((entry) => (
            <Button key={entry.id} sound="CommandCard" disabled={busy} onClick={() => submit(entry.id)}>
              {field(entry.title)}
            </Button>
          ))}
          {refresh ? (
            <>
              <span className="rw-count">{"剩余刷新次数　" + refresh.count}</span>
              <Button sound="CommandCard" disabled={busy || refresh.count <= 0} onClick={() => submit(refresh.id)}>
                刷新
              </Button>
            </>
          ) : null}
        </div>
      </div>
    </CommanderScope>
  );
}
