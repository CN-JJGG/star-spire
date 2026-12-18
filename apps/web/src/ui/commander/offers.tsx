/**
 * 指挥官页共用的两类货架控件：设施报价卡（六个指挥官都有）与属性点分配器（凯瑞甘 / 斯托科夫共用）。
 * 样式全部来自 styles/commander.css；行为照 Facility.cs:438-535（报价购买 / 加点 / 重置）。
 */
import type { CSSProperties } from "react";
import type { FacilityQuote, TraitRow } from "../../protocol/frames";
import { Button, Card, EmptyState, Grid, Meter, SectionHeader, Stat, Stepper } from "./kit";
import { OfferItem, priceTag, rankRow, type DataRows } from "./offerItem";
import { signed } from "./theme";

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
  const state = shelfState(row);
  const chip = STATE_CHIP[state];
  // 商品选项走 monohud 的 DataList（点线分隔、值右对齐）。
  // 紧凑卡只留军费一行 —— 品质与状态在窄栏里由角标和按钮文案承担，多两行会把购买钮挤到折叠线以下。
  const rows: DataRows = compact
    ? [{ label: "军费", value: priceTag(row.price) }]
    : [
        rankRow(row.quality),
        // 可买时后端的 status 就是「购买」两个字，和按钮重复；这一行改用角标文案
        { label: "状态", value: state === "buy" ? chip.text : row.status, tone: state === "owned" ? "ok" : state === "locked" ? "warn" : "accent" },
        { label: "军费", value: priceTag(row.price) },
      ];
  return (
    <OfferItem
      name={row.name}
      description={row.description}
      icon={row.icon}
      quality={row.quality}
      chip={chip}
      rows={rows}
      price={row.price}
      buyLabel={row.eligible ? "购买" : row.status}
      buyPrimary={row.eligible}
      buyDisabled={running || !row.eligible}
      sound="Upgrade"
      onBuy={() => onBuy(row.token)}
      compact={compact}
      disabled={state === "locked"}
      iconSize={compact ? 38 : 44}
    />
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
  className,
}: {
  rows: OfferRow[];
  min?: number;
  compact?: boolean;
  running?: boolean;
  onBuy: (token: string) => void;
  empty?: string;
  /** 栅格自己的版面类（页面按自己的分栏调整列宽，例如让少量卡片撑满一行） */
  className?: string;
}) {
  if (rows.length === 0) return <EmptyState text={empty} />;
  return (
    <Grid min={min} className={className}>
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
      <SectionHeader title={hero + " · 等级 " + level + " / " + levelCap} sub={traits.every(t => t.points >= t.cap) ? "属性已满" : "可用属性点 " + remaining} />
      <Card tone="raised">
        <div className="ck-card-head" style={{ justifyContent: "space-between", gap: 12 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <Stat label="可分配点数" value={remaining} tone={remaining > 0 ? "gold" : undefined} hint={traits.every(t => t.points >= t.cap) ? "属性已满，可重置分配" : "每点按下方步长提升属性"} />
            <div style={{ marginTop: 8 }}>
              <Meter value={level} max={levelCap} label="等级进度" />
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
                {trait.points + " / " + trait.cap}
              </span>
            </div>
            <span className="ck-card-text" style={{ color: "var(--ck-accent)" }}>
              {signed(trait.delta, "0") + "（每点 " + signed(trait.step, "+0") + "）"}
            </span>
            <div className="ck-card-foot">
              <Stepper
                sound="Upgrade"
                decreaseDisabled={running || !(trait.points > 0)}
                increaseDisabled={running || !trait.add}
                decreaseLabel={trait.name + " 减一点"}
                increaseLabel={trait.name + " 加一点"}
                onDecrease={() => onAllocate(trait.key, -1)}
                onIncrease={() => onAllocate(trait.key, 1)}
              />
            </div>
          </Card>
        ))}
      </Grid>
    </>
  );
}
