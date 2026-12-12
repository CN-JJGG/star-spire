/**
 * 可购买物品卡片 —— 设施页报价卡（offers.tsx）与商店商品卡（screens/shop）共用的同一张卡。
 *
 * 版面固定：图标 ｜ 名称居中 ｜ 状态标 → 斜纹分隔 → 说明 → monohud 选项表 →（次按钮槽）→ 两段斜纹夹购买钮。
 * 三种状态（可购买 / 不可购买 / 已拥有或已锁定）是同一套控件的不同态，由调用方给的 chip / buy 表达。
 * 质感由作用域根上的 data-race 决定（styles/offer-item.css 的三块）：
 * 泰伦 = 全息投影（扫描线底 + 主题色辉光 + 自上而下的扫描光带 + 轻微闪烁），
 * 星灵 = 能量律动（只有强调色辉光的缓慢呼吸），
 * 异虫 = 搏动韵律（心跳双击 + 一侧血管搏动，幅度不对称）。
 */
import type { CSSProperties, ReactNode } from "react";
import { deck, type ClickCue } from "../../audio";
import { AssetImage } from "../AssetImage";
import { Button as MonoButton, DataList, Frame, Hatch, MonohudProvider, Tag } from "../monohud";
import { highlightDescription } from "../textHighlights";
import { Card, HoverTip, ItemIcon } from "./kit";
import { rankColor, rankName } from "./theme";
import "../../styles/offer-item.css";

/** monohud DataList 的行类型（ui/monohud 没有转发出来，这里照它的 DataRow 写一份） */
export type DataRows = { label: ReactNode; value: ReactNode; tone?: "accent" | "ok" | "info" | "warn" | "danger" }[];

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

/** 军费节点：选项表的值与购买钮里各用一次。 */
export function priceTag(value: number) {
  return (
    <span className="ck-price">
      <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" width={14} height={14} />
      {value}
    </span>
  );
}

/** 选项表的「品质」行（值用品质色）。 */
export function rankRow(quality: number): DataRows[number] {
  return { label: "品质", value: <span className="ck-rank" style={vars({ "--ck-rank": rankColor(quality) })}>{rankName(quality)}</span> };
}

export interface OfferItemProps {
  name: string;
  description: string;
  icon: string | null;
  quality: number;
  /** 状态标：文案 + 语气（可购买 / 不可购买 / 已拥有 / 已锁定） */
  chip: { text: string; tone?: "accent" | "ok" | "warn" };
  /** 选项表；紧凑卡只给军费一行 */
  rows: DataRows;
  price: number;
  /** 购买钮文案（右侧自动接军费） */
  buyLabel: ReactNode;
  /** 购买钮是否主按钮 */
  buyPrimary?: boolean;
  buyDisabled?: boolean;
  onBuy: () => void;
  /** 点购买钮前播的音效；null 不播（商店在自己的 command 里播 Reward） */
  sound?: ClickCue | null;
  /** 次按钮槽（商店的锁定科技），画在选项表与购买钮之间 */
  secondary?: ReactNode;
  /** 紧凑卡：不画说明 */
  compact?: boolean;
  /** 整卡压暗（不可购买） */
  disabled?: boolean;
  /** 卡片选中描边（商店的已锁定） */
  selected?: boolean;
  iconSize?: number;
}

/**
 * 一张可购买物品卡。detail="minimal"：full 档给按钮铺的蚀刻纹在浅色主按钮上把字吃掉，货架卡用不起。
 */
export function OfferItem({
  name,
  description,
  icon,
  quality,
  chip,
  rows,
  price,
  buyLabel,
  buyPrimary,
  buyDisabled,
  onBuy,
  sound,
  secondary,
  compact,
  disabled,
  selected,
  iconSize = 44,
}: OfferItemProps) {
  return (
    <HoverTip
      name={name}
      // 说明已经写在卡面上（紧凑卡没写）时，悬停只补名称 —— 名称被省略号截断才出提示
      detail={compact ? description : undefined}
      quality={quality}
      onlyWhen={(el) => {
        if (compact) return true;
        const title = el.querySelector(".ck-offer-name");
        return title instanceof HTMLElement && title.scrollWidth > title.clientWidth + 1;
      }}
    >
      {/* 悬停提示的触发元素必须是原生节点（HoverTip 要量它的矩形），所以这里垫一层 div */}
      <div className="ck-offer-anchor">
        <MonohudProvider theme="ion" detail="minimal" distortion={0} className="ck-mono">
        {/* 不传 stripe：左侧那道品质色条会把版面带偏，卡片要保持左右对称 */}
        <Card interactive disabled={disabled} selected={selected} className="ck-offer">
          {/* 边框：泰伦用 monohud 自带的 Frame，星灵 / 异虫在 CSS 里自己画（见 styles/offer-item.css） */}
          <Frame className="ck-item-frame" enter={false} aria-hidden />
          {/* 种族质感层：纯装饰，不拦点击；三种族的动画各写各的 */}
          <span className="ck-item-fx" aria-hidden>
            <span className="ck-item-scan" />
            <span className="ck-item-vein" />
          </span>
          {/* 左右对称的一列：图标与状态标各占一头、名称居中；选项表标签在左值在右；购买钮两侧夹斜纹 */}
          <div className="ck-offer-body">
            <div className="ck-offer-head">
              <ItemIcon icon={icon} quality={quality} size={iconSize} />
              <div className="ck-offer-name ck-card-title" title={name}>
                {name}
              </div>
              <Tag className="ck-offer-tag" tone={chip.tone}>
                {chip.text}
              </Tag>
            </div>
            <Hatch className="ck-offer-rule" />
            {compact ? null : <span className="ck-card-text ck-offer-desc">{highlightDescription(description)}</span>}
            <DataList className="ck-offer-data" rows={rows} />
            {/* 次按钮与购买钮合成一块贴底：一排卡的按钮落在同一条基线上，说明长短不影响按钮位置 */}
            <div className="ck-offer-foot">
              {secondary}
              <div className="ck-offer-action">
                <Hatch className="ck-offer-hatch" />
                <MonoButton
                  variant={buyPrimary ? "primary" : "secondary"}
                  className="ck-offer-btn"
                  disabled={buyDisabled}
                  onClick={() => {
                    if (sound) deck.click(sound);
                    onBuy();
                  }}
                >
                  <span className="ck-price-status">{buyLabel}</span>
                  {priceTag(price)}
                </MonoButton>
                <Hatch className="ck-offer-hatch" />
              </div>
            </div>
          </div>
        </Card>
        </MonohudProvider>
      </div>
    </HoverTip>
  );
}
