/**
 * 指挥官页共用的两类货架控件：设施报价卡（六个指挥官都有）与属性点分配器（凯瑞甘 / 斯托科夫共用）。
 * 样式全部来自 styles/commander.css；行为照 Facility.cs:438-535（报价购买 / 加点 / 重置）。
 */
import type { CSSProperties } from "react";
import type { FacilityQuote, TraitRow } from "../../protocol/frames";
import { AssetImage } from "../AssetImage";
import { Chip } from "./decor";
import { Button, Card, EmptyState, Grid, ItemIcon, Meter, SectionHeader, Stat, Tip } from "./kit";
import { rankColor, rankName, signed } from "./theme";

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

export type OfferRow = FacilityQuote;

/** 后端在 status 里写「已获得 / 已解锁 / 已拥有」就是已拥有；其余不可买的都是条件未满足。 */
const OWNED = /已获得|已解锁|已拥有/;
type ShelfState = "buy" | "locked" | "owned";

const STATE_CHIP: Record<ShelfState, { tone: "accent" | "ok" | undefined; text: string }> = {
  buy: { tone: "accent", text: "可购买" },
  locked: { tone: undefined, text: "不可购买" },
  owned: { tone: "ok", text: "已拥有" },
};

/** 这一行货架的状态（三个状态页签共用同一份判定，别各屏各判）。 */
export function shelfState(row: OfferRow): ShelfState {
  return OWNED.test(row.status) ? "owned" : row.eligible ? "buy" : "locked";
}

/**
 * Facility.cs:444-478 —— 一张货架卡片：图标 + 名称 + 品质 + 状态角标 +（非紧凑时）说明 + 底部购买钮。
 * 六个指挥官页共用这一张；不可买的整卡压暗，已拥有的角标转绿。
 */
export function OfferCard({
  row,
  compact,
  running,
  onBuy,
}: {
  row: OfferRow;
  compact?: boolean;
  running?: boolean;
  /** 买下这一行（Facility.cs:455 的 facility_buy） */
  onBuy: (token: string) => void;
}) {
  const color = rankColor(row.quality);
  const state = shelfState(row);
  const chip = STATE_CHIP[state];
  return (
    <Tip name={row.name} detail={row.description} quality={row.quality}>
      <div>
        <Card stripe={color} interactive disabled={state === "locked"} className="ck-offer">
          <div className="ck-offer-info">
            <div className="ck-card-head">
              <ItemIcon icon={row.icon} quality={row.quality} size={compact ? 38 : 44} />
              <div className="ck-offer-name">
                <div className="ck-card-title">{row.name}</div>
                <div className="ck-rank" style={vars({ "--ck-rank": color })}>
                  {rankName(row.quality)}
                </div>
              </div>
              <span style={{ marginLeft: "auto", flexShrink: 0 }}>
                <Chip tone={chip.tone}>{chip.text}</Chip>
              </span>
            </div>
            {compact ? null : <span className="ck-card-text">{row.description}</span>}
          </div>
          <div className="ck-card-foot">
            <Button
              variant={row.eligible ? "primary" : "default"}
              block
              sound="Upgrade"
              disabled={running || !row.eligible}
              onClick={() => onBuy(row.token)}
            >
              <span className="ck-price-status">{row.status}</span>
              <span className="ck-price">
                <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={14} height={14} />
                {row.price}
              </span>
            </Button>
          </div>
        </Card>
      </div>
    </Tip>
  );
}

/** Facility.cs:438-480 —— 一组货架卡（空的时候给一句人话）。 */
export function OfferGrid({
  rows,
  min = 240,
  compact,
  running,
  onBuy,
  empty = "此轮没有可提供的项目。",
}: {
  rows: OfferRow[];
  min?: number;
  compact?: boolean;
  running?: boolean;
  onBuy: (token: string) => void;
  empty?: string;
}) {
  if (rows.length === 0) return <EmptyState text={empty} />;
  return (
    <Grid min={min}>
      {rows.map((row) => (
        <OfferCard key={row.token} row={row} compact={compact} running={running} onBuy={onBuy} />
      ))}
    </Grid>
  );
}

/**
 * Facility.cs:482-535 —— 加点面板：等级条 + 可分配点数 + 重置 + 每项属性的加减。
 * 凯瑞甘与斯托科夫共用同一份（两边只是 hero 名字不同）。
 */
export function TraitAllocator({
  hero,
  level,
  levelCap,
  remaining,
  traits,
  running,
  onAllocate,
}: {
  hero: string;
  level: number;
  levelCap: number;
  remaining: number;
  traits: TraitRow[];
  running?: boolean;
  /** key 传 "reset" 是重置（Facility.cs:492），否则是某项属性的 ±1（:524） */
  onAllocate: (key: string, step: number) => void;
}) {
  return (
    <>
      <SectionHeader title={hero + " · 等级 " + level + " / " + levelCap} sub={"可用属性点 " + remaining} />
      <Card tone="raised">
        <div className="ck-card-head" style={{ justifyContent: "space-between", gap: 12 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <Stat label="可分配点数" value={remaining} tone={remaining > 0 ? "gold" : undefined} hint="每点按下方步长提升属性" />
            <div style={{ marginTop: 8 }}>
              <Meter value={level} max={100} label="等级进度" />
            </div>
          </div>
          <Button disabled={running} onClick={() => onAllocate("reset", 0)}>
            重置加点
          </Button>
        </div>
      </Card>
      <Grid min={220}>
        {traits.map((trait) => (
          <Card key={trait.key} stripe={trait.points > 0 ? undefined : "rgba(140,180,210,.25)"} interactive>
            <div className="ck-card-head" style={{ justifyContent: "space-between" }}>
              <span className="ck-card-title">{trait.name}</span>
              <span className="ck-rank" style={vars({ "--ck-rank": trait.points > 0 ? "var(--ck-gold)" : "var(--ck-fg-mute)" })}>
                {trait.points + " 点"}
              </span>
            </div>
            <span className="ck-card-text" style={{ color: "var(--ck-accent)" }}>
              {signed(trait.delta, "0") + "（每点 " + signed(trait.step, "+0") + "）"}
            </span>
            <div className="ck-card-foot">
              <Button size="sm" sound="Upgrade" disabled={running || !(trait.points > 0)} onClick={() => onAllocate(trait.key, -1)}>
                －
              </Button>
              <Button
                size="sm"
                variant="primary"
                sound="Upgrade"
                disabled={running || !trait.add}
                onClick={() => onAllocate(trait.key, 1)}
              >
                ＋
              </Button>
            </div>
          </Card>
        ))}
      </Grid>
    </>
  );
}
