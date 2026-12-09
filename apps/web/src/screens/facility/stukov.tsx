import { useRef } from "react";
import { AssetImage } from "../../ui/AssetImage";
import { CommanderArt, Divider, Hero, OfferGrid, Plate, Reveal, SectionHeader, Stack, Stat, Tabs, TraitAllocator } from "../../ui/commander";
import type { StukovProps } from "./types";
import "./stukov.css";

/**
 * Facility.cs:377-428 —— 斯托科夫：两枚页签（进化腔 / 感染培养处）。
 *
 * 设计意图：这一屏是一间**生化实验室**。第一眼看到的是台面上三只培养皿（环形计量）与一条培养槽；
 * 视觉重心在「现在有多少、还能再加多少」这组读数上；信息分三层——
 * 培养皿 / 培养槽（现状）→ 培养货架（下一步的决定）→ 感染链加点（另一枚页签里的长期养成）。
 * 交互控件全部来自 ui/commander；环形计量与培养槽是本文件的展示件，颜色在 stukov.css 里取令牌。
 *
 * 种族语言（异虫）：非对称 —— 培养皿与培养槽都是左缘粗边、左下圆角、右上缺口，全页同一手性、不镜像；
 * 感染链的链脊在左侧，节点是偏向一侧的水滴形。
 */

/** Facility.cs:405 —— 三块病毒培养皿；per 是每种兵种的加成，垫在效果行下面当注解 */
const PLATES = [
  { key: "terran", label: "人类宿主", per: "每种兵种：感染部队伤害 +2%" },
  { key: "zerg", label: "异虫宿主", per: "每种兵种：感染部队生命 +2%" },
  { key: "infested", label: "感染体矩阵", per: "每种兵种：训练资源 −3%（上限 33%）" },
] as const;

/** 环上的刻度数。只是刻度：感染体矩阵的加成在 11 种时封顶（33%），其余两块超过 12 种就画满。 */
const RING_TICKS = 12;
const MINERAL = "theme/Blizzard/Factions/icon_minerals.png";

/** Facility.cs:408 */
function plateValue(key: string, count: number): string {
  if (key === "terran") return "感染部队伤害 +" + 2 * count + "%";
  if (key === "zerg") return "感染部队生命 +" + 2 * count + "%";
  return "常规部队训练资源 −" + Math.min(33, 3 * count) + "%";
}

/** 金额：矿图标 + 数字（与货架卡片同一套 ck-price 写法） */
function Cost({ value }: { value: number | string }) {
  return (
    <span className="ck-price">
      <AssetImage path={MINERAL} width={16} height={16} />
      {value}
    </span>
  );
}

/** 一只培养皿：环形计量（亮起的刻度 = 已培养的兵种数）+ 皿名 + 当前效果 */
function PlateRing({ plate, count }: { plate: (typeof PLATES)[number]; count: number }) {
  const lit = Math.min(RING_TICKS, Math.max(0, count));
  return (
    <Plate className="sk-plate">
      <div className="sk-ring-box">
        <svg className="sk-ring" viewBox="0 0 120 120" role="img" aria-label={plate.label + "：已培养 " + count + " 种"}>
          {Array.from({ length: RING_TICKS }, (_, i) => (
            <circle
              key={i}
              className="sk-ring-tick"
              data-on={i < lit ? "true" : undefined}
              cx="60"
              cy="60"
              r="50"
              strokeDasharray="20.2 294"
              strokeDashoffset={-i * 26.18}
              transform="rotate(-90 60 60)"
            />
          ))}
        </svg>
        <span className="sk-ring-count">
          {count}
          <small>种</small>
        </span>
      </div>
      <span className="sk-plate-label">{plate.label}</span>
      <span className="sk-plate-value">{plateValue(plate.key, count)}</span>
      <span className="sk-plate-per">{plate.per}</span>
    </Plate>
  );
}

/** 感染培养处页签：实验室主舞台 + 培养货架 */
function CultureView({ frame, running, onBuy }: { frame: StukovProps["frame"]; running: boolean; onBuy: (token: string) => void }) {
  // facility.py:126 —— bonuses 是 slay_stukov.bonuses() 的 {enabled, terran, zerg, infested} 计数；
  // 旧样本帧里它是字符串数组，取不到数就按 0 算（总比 NaN% 好）
  const bonuses = frame.bonuses as { terran: number; zerg: number; infested: number };
  const count = (key: keyof typeof bonuses): number => {
    const n = Number(bonuses?.[key]);
    return Number.isFinite(n) ? n : 0;
  };
  const capacity = Math.max(1, frame.capacity);
  const remaining = Math.max(0, capacity - frame.used);
  const owned = frame.cultures.filter((row) => row.status.includes("已培养")).length;
  const ready = frame.cultures.filter((row) => row.eligible).length;
  const shelfSub =
    frame.cultures.length === 0
      ? "暂无"
      : "可培养 " + ready + " · 已培养 " + owned + " · 受限 " + (frame.cultures.length - owned - ready);

  return (
    <>
      <Reveal index={0}>
        <Hero className="sk-lab" minHeight="52vh">
          <SectionHeader title="病毒培养皿" sub="全军宿主菌群协同" />
          <div className="sk-plates">
            {PLATES.map((plate) => (
              <PlateRing key={plate.key} plate={plate} count={count(plate.key)} />
            ))}
          </div>
          <div className="sk-lab-side">
            <CommanderArt id="stukov" height="100%" />
          </div>
          <Plate className="sk-tank">
            <div className="sk-tank-head">
              <div className="sk-tank-stats">
                <Stat label="感染点数" value={frame.used + " / " + capacity} tone="accent" />
                <Stat label="剩余" value={remaining + " 点"} tone={remaining > 0 ? "gold" : undefined} />
              </div>
              <Stat label="当前费用" value={<Cost value={frame.fee} />} />
            </div>
            <div
              className="sk-tank-cells"
              role="progressbar"
              aria-label="感染点数"
              aria-valuenow={frame.used}
              aria-valuemin={0}
              aria-valuemax={capacity}
            >
              {Array.from({ length: capacity }, (_, i) => (
                <span key={i} className="sk-tank-cell" data-on={i < frame.used ? "true" : undefined} />
              ))}
            </div>
            <span className="sk-tank-foot">{"培养永久解锁 · 已培养 " + owned + " 项"}</span>
          </Plate>
        </Hero>
      </Reveal>
      <Reveal index={1}>
        <Stack>
          <SectionHeader title="培养货架" sub={shelfSub} />
          <OfferGrid rows={frame.cultures} min={480} compact running={running} onBuy={onBuy} />
        </Stack>
      </Reveal>
    </>
  );
}

export function StukovFacility({ frame, running, send, tabs, onTabs }: StukovProps) {
  /** Facility.cs:376 cultureTab —— 状态在设施屏上（BridgeWindow 的实例字段），进出设施不重置 */
  const cultureTab = tabs.culture;
  const scroll = useRef<HTMLDivElement>(null);
  const select = (next: boolean) => {
    onTabs({ ...tabs, culture: next });
    // Facility.cs:383 —— 换页签后回到顶部
    scroll.current?.scrollTo({ top: 0 });
  };
  const buy = (token: string) => send({ action: "facility_buy", token });
  const readyOffers = frame.offers.filter((row) => row.eligible).length;

  return (
    <div className="sk-stage">
      <div className="sk-head">
        <Tabs
          ariaLabel="斯托科夫设施"
          value={cultureTab ? "culture" : "chamber"}
          onChange={(key) => select(key === "culture")}
          items={[
            { key: "chamber", label: "斯托科夫进化腔" },
            { key: "culture", label: "感染培养处" },
          ]}
        />
      </div>
      <div className="sk-scroll" ref={scroll}>
        {/* key 让两枚页签各自重新挂载：分块进场在切换时重播 */}
        {cultureTab ? (
          <div key="culture" role="tabpanel" className="ck-stack">
            <CultureView frame={frame} running={running} onBuy={buy} />
          </div>
        ) : (
          <div key="chamber" role="tabpanel" className="ck-stack">
            <Reveal index={0}>
              <div className="sk-chamber">
                <div className="sk-chamber-art">
                  <CommanderArt id="stukov" height="100%" />
                </div>
                <div className="sk-chain">
                  <Divider label="感染链 · 属性加点" />
                  <TraitAllocator
                    hero="斯托科夫"
                    level={frame.level}
                    levelCap={frame.levelCap}
                    remaining={frame.remaining}
                    traits={frame.traits}
                    running={running}
                    onAllocate={(key, step) => send({ action: "allocate", key, step })}
                  />
                </div>
              </div>
            </Reveal>
            <Reveal index={1}>
              <Stack>
                <SectionHeader
                  title="进化序列与感染佣兵"
                  sub={"每场胜利刷新四件 · 可购买 " + readyOffers + " / " + frame.offers.length}
                />
                <OfferGrid rows={frame.offers} min={300} running={running} onBuy={buy} />
              </Stack>
            </Reveal>
          </div>
        )}
      </div>
    </div>
  );
}
