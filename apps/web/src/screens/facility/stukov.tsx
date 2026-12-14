import { useEffect, useRef, useState } from "react";
import type { Action } from "../../protocol/actions";
import { AssetImage } from "../../ui/AssetImage";
import { CommanderArt, Hero, OfferGrid, Plate, Reveal, SectionHeader, Stack, Stat } from "../../ui/commander";
import type { StukovProps } from "./types";
import { StukovProfile, TraitBoard } from "./StukovProfile";
import { StukovLab } from "./StukovLab";
import "./stukov.css";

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
    <Plate className="sk-plate" data-plate={plate.key}>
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

/** 感染培养处：左栏「三培养皿 + 感染点数培养槽」，右栏立绘，下方培养货架。 */
function CultureView({ frame, running, onBuy }: { frame: StukovProps["frame"]; running: boolean; onBuy: (token: string) => void }) {
  // facility.py:126 —— bonuses 是 slay_stukov.bonuses() 的 {enabled, terran, zerg, infested} 计数；
  // 旧样本帧里它是字符串数组，取不到数就按 0 算（总比 NaN% 好）
  const bonuses = frame.bonuses as { terran: number; zerg: number; infested: number };
  const count = (key: keyof typeof bonuses): number => {
    const n = Number(bonuses?.[key]);
    return Number.isFinite(n) ? n : 0;
  };
  const capacity = frame.capacity;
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
        <Hero className="sk-culture" minHeight="50vh">
          <div className="sk-culture-main">
            <SectionHeader title="感染菌群" sub="病毒培养皿" />
            <div className="sk-plates">
              {PLATES.map((plate) => (
                <PlateRing key={plate.key} plate={plate} count={count(plate.key)} />
              ))}
            </div>
            <Plate className="sk-tank" tone="raised">
              <div className="sk-tank-head">
                <div className="sk-tank-stats">
                  <Stat label="感染点数" value={frame.used + " / " + capacity} tone="accent" hint={"培养永久解锁 · 已培养 " + owned + " 项"} />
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
                aria-valuemax={Math.max(1, capacity)}
              >
                {Array.from({ length: capacity }, (_, i) => (
                  <span key={i} className="sk-tank-cell" data-on={i < frame.used ? "true" : undefined} />
                ))}
              </div>
            </Plate>
          </div>
          <div className="sk-culture-side">
            <CommanderArt id="stukov" height="100%" bust />
          </div>
        </Hero>
      </Reveal>
      <Reveal index={1}>
        <Stack>
          <SectionHeader title="培养货架" sub={shelfSub} />
          <OfferGrid rows={frame.cultures} min={480} compact className="sk-grid-fill" running={running} onBuy={onBuy} />
        </Stack>
      </Reveal>
    </>
  );
}

export function StukovFacility({ frame, running, send, panel }: Pick<StukovProps, "frame" | "running"> & {
  panel?: "culture" | "lab";
  send: (action: Action) => Promise<void>;
}) {
  const actionFrame = useRef<{ seq: number }>();
  const [pending, setPending] = useState(false);
  const readyOffers = frame.offers.filter((row) => row.eligible).length;
  const busy = running || pending;

  const clearPending = () => {
    actionFrame.current = undefined;
    setPending(false);
  };
  useEffect(() => {
    if (actionFrame.current && frame.seq > actionFrame.current.seq) clearPending();
  }, [frame.seq]);
  useEffect(() => {
    if (!pending) return;
    const recovery = window.setTimeout(clearPending, 5000);
    return () => window.clearTimeout(recovery);
  }, [pending]);

  const buy = (token: string) => {
    if (running || actionFrame.current !== undefined) return;
    const request = { seq: frame.seq };
    actionFrame.current = request;
    setPending(true);
    void send({ action: "facility_buy", token }).catch(() => {
      if (actionFrame.current === request) clearPending();
    });
  };

  return (
    <div className="sk-stage">
      <div className="sk-scroll">
        {panel === "lab" && frame.lab ? (
          <StukovLab frame={frame.lab} running={running} pending={pending} onAction={buy} />
        ) : panel === "culture" ? (
          <CultureView frame={frame} running={busy} onBuy={buy} />
        ) : (
          <div className="ck-stack">
            <Reveal index={0}>
              <div className="sk-chamber">
                <StukovProfile
                  level={frame.level}
                  levelCap={frame.levelCap}
                  remaining={frame.remaining}
                  used={frame.used}
                  capacity={frame.capacity}
                  running={busy}
                  onReset={() => send({ action: "allocate", key: "reset", step: 0 })}
                />
                <TraitBoard
                  hero="斯托科夫"
                  level={frame.level}
                  levelCap={frame.levelCap}
                  remaining={frame.remaining}
                  traits={frame.traits}
                  running={busy}
                  onAllocate={(key, step) => send({ action: "allocate", key, step })}
                />
              </div>
            </Reveal>
            {frame.capacityOffer && (
              <Reveal index={1}>
                <Stack>
                  <SectionHeader title="特殊科技" />
                  <OfferGrid rows={[frame.capacityOffer]} min={380} className="sk-grid-fill" running={busy} onBuy={buy} />
                </Stack>
              </Reveal>
            )}
            <Reveal index={2}>
              <Stack>
                <SectionHeader
                  title="进化序列与感染佣兵"
                  sub={"可购买 " + readyOffers + " / " + frame.offers.length}
                />
                <OfferGrid rows={frame.offers} min={380} className="sk-grid-fill" running={busy} onBuy={buy} />
              </Stack>
            </Reveal>
          </div>
        )}
      </div>
    </div>
  );
}
