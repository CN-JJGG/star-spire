import { useEffect, useState, type CSSProperties } from "react";
import {
  Card,
  Chip,
  Divider,
  Hero,
  Meter,
  Plate,
  Reveal,
  SectionHeader,
  Stat,
  Tabs,
  signed,
} from "../../ui/commander";
import { MonohudProvider, Slider } from "../../ui/monohud";
import { KorhalArt, arr, bool, hexColor, num, obj, rows, str, toneOf } from "./parts";
import type { Obj } from "./parts";

/**
 * 帝国财政 · 帝国账房 —— 行为照 MengskStatecraft.cs:110-406（ShowMengskFiscal）。
 *
 * 第一眼是金库：当前军费与透支底线的双读数，加一条国库水位刻度；右手是帝国稳定度。
 * 往下左宽右窄：左边四块带刻度的拨款仪表（九档，点选即发 mengsk_slider），
 * 右边是账目明细、生效批示与近期记录。帧字段见 Backend/slay_mengsk_statecraft.py:1547-1711。
 */

const STEPS = [1, 2, 3, 4, 5, 6, 7, 8, 9];

/** MengskStatecraft.cs:71-108 —— LedgerLine：左标签（+ 括号备注），右值「±N 军费」。 */
function LedgerRow({ label, delta, note, highlight }: { label: string; delta: number; note?: string; highlight?: boolean }) {
  return (
    <div className="mk-ledger-row" data-highlight={highlight ? "true" : undefined}>
      <span className="mk-ledger-label">
        {label}
        {note ? "（" + note + "）" : null}
      </span>
      <span className="mk-ledger-value" data-tone={toneOf(delta)}>
        {signed(delta, "0") + " 军费"}
      </span>
    </div>
  );
}

/**
 * MengskStatecraft.cs:329-379 —— 九档刻度：5 档中立、<5 偏红、>5 偏黄；
 * 战斗中或该条未启用时整条禁用（IsEnabled = !running && isActive），点击发 mengsk_slider。
 */
function Gauge({ row, running, onPick }: { row: Obj; running: boolean; onPick: (key: string, level: number) => void }) {
  const key = str(row, "key");
  const active = bool(row, "active");
  const level = num(row, "level");
  const delta = num(row, "delta");
  const warn = bool(row, "mutinyWarning");
  const ownedList = str(row, "ownedList");
  const tone = !active ? "mute" : delta > 0 ? "ok" : delta < 0 ? "danger" : "mute";
  // 拖动时先动本地值，帧回来再对齐；每跨一档发一次 mengsk_slider（基线一次点击 = 一次动作）
  const [local, setLocal] = useState(level);
  useEffect(() => setLocal(level), [level]);
  return (
    <Card
      className="mk-gauge"
      stripe={!active ? "var(--ck-fg-mute)" : warn ? "var(--ck-danger)" : "var(--ck-accent)"}
      disabled={!active}
      interactive={active}
    >
      <div className="mk-gauge-head">
        <div style={{ minWidth: 0 }}>
          <div className="ck-card-title" style={{ fontSize: "var(--ss-type-section)" }}>
            {str(row, "title")}
            {active ? <Chip className="mk-level">{local + " / 9 档"}</Chip> : null}
          </div>
          <div className="ck-card-sub">{str(row, "subtitle")}</div>
        </div>
        <div className="mk-gauge-read">
          <span className="mk-gauge-delta" data-tone={tone}>
            {signed(active ? delta : 0, "0")}
          </span>
          <span className="mk-gauge-unit">{active ? "军费 / 关" : "军费（未启用）"}</span>
        </div>
      </div>

      <div className="mk-scale">
        {/* MengskStatecraft.cs:329-379 —— 九档拨款滑杆：1..9，5 档中立；战斗中或未启用时禁用 */}
        <Slider
          className={"mk-slider mk-slider-" + (local < 5 ? "low" : local > 5 ? "high" : "mid")}
          value={local}
          min={1}
          max={9}
          step={1}
          hideScale
          disabled={running || !active}
          thumbLabel={str(row, "title") + " 档位"}
          onValueChange={(next: number) => {
            setLocal(next);
            if (next !== level) onPick(key, next);
          }}
        />
        {/* 九档刻度尺：与滑杆同一坐标（1 档贴左缘、9 档贴右缘），5 档中立、当前档位转金 */}
        <div className="mk-ruler" aria-hidden>
          {STEPS.map((step, i) => (
            <span
              key={step}
              className="mk-ruler-tick"
              data-center={step === 5 ? "true" : undefined}
              data-on={active && step === local ? "true" : undefined}
              style={{ left: (i / (STEPS.length - 1)) * 100 + "%" }}
            >
              {step}
            </span>
          ))}
        </div>
      </div>

      <div className="mk-gauge-foot">
        {warn ? <Chip tone="danger">{key === "security" ? "动乱风险" : "哗变风险"}</Chip> : null}
        <span className="mk-effect" data-warn={warn ? "true" : undefined}>
          {str(row, "effect")}
        </span>
        {ownedList ? <p className="mk-note">{"当前受影响/可能哗变池：" + ownedList}</p> : null}
      </div>
    </Card>
  );
}

export function Fiscal({
  snap,
  onSlider,
  onPage,
}: {
  snap: Obj;
  onSlider: (key: string, level: number) => void;
  onPage: (tab: "policy") => void;
}) {
  const running = bool(snap, "running");
  const credits = num(snap, "credits");
  const overdraftLimit = num(snap, "overdraftLimit");
  const creditFloor = num(snap, "creditFloor");
  const stability = num(snap, "stability");
  const band = obj(snap["band"]);
  const bandBrush = hexColor(str(band, "color"), "var(--ck-accent)");
  const bd = obj(snap["breakdown"]);
  const netStab = num(bd, "netStability");
  const netCredits = num(bd, "netCredits");
  const modifiers = rows(snap["modifiers"]);
  const history = arr(snap["history"]).map((h) => String(h));
  const sliders = rows(snap["sliders"]);
  const bandChip: CSSProperties = { borderColor: bandBrush, color: bandBrush };
  // 国库水位：底线 → 授信额度 之间当前站在哪
  const span = Math.max(1, overdraftLimit - creditFloor);
  const water = Math.max(0, Math.min(1, (credits - creditFloor) / span));

  return (
    <>
      <Reveal index={0}>
        <Hero className="mk-vault" minHeight={210}>
          <div className="mk-vault-main">
            <div className="mk-reads">
              <div className="mk-read">
                <span className="mk-read-label">当前军费</span>
                <span className="mk-read-value" data-primary="true" data-tone={credits < 0 ? "danger" : "gold"}>
                  {credits}
                </span>
                <span className="mk-read-hint">{"国库余额 · 距底线还有 " + (credits - creditFloor)}</span>
              </div>
              <div className="mk-read">
                <span className="mk-read-label">透支底线</span>
                <span className="mk-read-value">{creditFloor}</span>
                <span className="mk-read-hint">跌破即破产</span>
              </div>
              <div className="mk-read">
                <span className="mk-read-label">预计战后净收支</span>
                <span className="mk-read-value" data-tone={netCredits > 0 ? "ok" : netCredits < 0 ? "danger" : undefined}>
                  {signed(netCredits, "0")}
                </span>
                <span className="mk-read-hint">每关结算</span>
              </div>
            </div>
            <div className="mk-water">
              <div className="mk-water-track">
                <Meter value={Math.max(0, credits - creditFloor)} max={span} label="国库水位" />
                <span className="mk-water-mark" style={{ left: water * 100 + "%" }} />
              </div>
              <div className="mk-water-scale">
                <span>{"底线 " + creditFloor}</span>
                <span>{"授信额度 " + overdraftLimit}</span>
              </div>
            </div>
          </div>
          <div className="mk-vault-art">
            <KorhalArt />
          </div>
          <div className="mk-vault-side">
            <div className="mk-stab-head">
              <Stat
                label="帝国稳定度"
                value={stability}
                hint={"满分 100 · 预计下关 " + signed(netStab, "0")}
                tone="accent"
              />
              <Chip style={bandChip}>{str(band, "name")}</Chip>
            </div>
            <Meter value={stability} max={100} label="帝国稳定度" />
            <p className="mk-note">{str(band, "summary")}</p>
          </div>
        </Hero>
      </Reveal>

      <div className="mk-cols">
        {/* 拨款仪表用 monohud 的滑杆：主色与刻度在 mengsk.css 的 .mk-mono 里改成蒙斯克的暗红金 */}
        <MonohudProvider theme="ion" detail="minimal" distortion={0} className="mk-mono">
        <section className="mk-gauges">
          <Reveal index={1}>
            <div className="mk-gauges-head">
              {/* BridgeWindow.xaml:232 / RouteHud.cs:19-22 —— 面板顶上的两枚页签；点「帝国政策」发帧，
                  页由回来的 mengsk_policy 决定（MengskStatecraft.cs:413）。 */}
              <SectionHeader
                title="预算与税制"
                sub={running ? "战斗中已锁定" : undefined}
                right={
                  <Tabs
                    items={[
                      { key: "fiscal", label: "帝国财政" },
                      { key: "policy", label: "帝国政策" },
                    ]}
                    value="fiscal"
                    sound={null}
                    ariaLabel="蒙斯克面板页签"
                    onChange={() => onPage("policy")}
                  />
                }
              />
            </div>
          </Reveal>
          {sliders.map((row, i) => (
            <Reveal index={2 + i} key={str(row, "key")}>
              <Gauge row={row} running={running} onPick={onSlider} />
            </Reveal>
          ))}
        </section>
        </MonohudProvider>

        {/* 账簿：收支、批示与记录并成一块，首屏就能看全 */}
        <aside className="mk-side">
          <Reveal index={2}>
            <Plate tone="raised">
              <SectionHeader title="每关收支" />
              <div className="mk-ledger">
                <LedgerRow label="帝国税收收入" delta={num(bd, "taxDelta")} />
                <LedgerRow label="皇家卫队维护与拨款" delta={num(bd, "rgDelta")} />
                <LedgerRow label="帝国冲锋队预算" delta={num(bd, "trDelta")} />
                <LedgerRow label="帝国治安预算" delta={num(bd, "secDelta")} />
                {num(bd, "govPolDelta") !== 0 ? (
                  <LedgerRow label="政体与法案固定补贴" delta={num(bd, "govPolDelta")} />
                ) : null}
                <LedgerRow label="国库透支利息" delta={num(bd, "interest")} note={str(bd, "deficitLabel")} />
                <LedgerRow label="预计战后财政净收支" delta={netCredits} highlight />
              </div>
              <p className="mk-note" style={{ marginTop: 8 }}>
                {"当前国库：" + credits + " 军费 ｜ 允许透支底线：" + creditFloor + " 军费\n（星图阶段可调整预算，进入战斗关卡时锁定当关预算快照）"}
              </p>
              {modifiers.length > 0 ? (
                <>
                  <Divider label={"生效中的政务批示 · " + modifiers.length + " 项"} />
                  <div className="mk-list">
                    {modifiers.map((m, i) => (
                      <span className="mk-list-item" data-tone="gold" key={i}>
                        {"• " + str(m, "label") + (num(m, "battles") > 0 ? "（剩余 " + num(m, "battles") + " 场战斗）" : "")}
                      </span>
                    ))}
                  </div>
                </>
              ) : null}
              {history.length > 0 ? (
                <>
                  <Divider label="近期财政与政务记录" />
                  <div className="mk-list">
                    {history.slice(0, 6).map((line, i) => (
                      <span className="mk-list-item" key={i}>
                        {"• " + line}
                      </span>
                    ))}
                  </div>
                </>
              ) : null}
            </Plate>
          </Reveal>
        </aside>
      </div>
    </>
  );
}
