import { makeStyles } from "@fluentui/react-components";
import type { ReactNode } from "react";
import { SettingsTab, SettingsTabSelected } from "../../ui";
import {
  ACCENT,
  C,
  FacilityFrame,
  SectionHeader,
  SegButton,
  TwoPaneWorkspace,
  arr,
  bool,
  hexColor,
  num,
  obj,
  rows,
  str,
} from "./parts";
import type { Obj } from "./parts";

/**
 * 帝国财政 —— 逐行照 MengskStatecraft.cs:110-406（ShowMengskFiscal）。
 * 左栏：稳定度仪表 / 每关收支账本 / 生效批示 / 近期记录；右栏：4 条九档预算滑条。
 * 帧字段见 Backend/slay_mengsk_statecraft.py:1547-1711。
 */

/** WPF 的 `{n:+0;-0;0}`：正数带 +，负数自带 -，零为 0。 */
const signed = (n: number) => (n > 0 ? `+${n}` : `${n}`);

const useStyles = makeStyles({
  /** DockPanel Margin 0,{5|3},0,{4|3} */
  ledgerRow: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  /** MengskStatecraft.cs:90-95 —— TextBlock 默认 NoWrap，长标签只在右侧挤压 */
  label: { fontSize: "13.2px", color: C.gainsboro, whiteSpace: "nowrap" },
  labelHi: { fontSize: "14.5px", fontWeight: 700, color: "#FFFFFF" },
  note: { fontSize: "11.8px", color: C.lightSteelBlue, marginLeft: "4px" },
  /** Height 1 · #8CB4D2 @ 35% · Margin 0,6,0,4 */
  divider: { height: "1px", background: "rgba(140,180,210,0.353)", margin: "6px 0 4px" },
  foot: {
    fontSize: "11.8px",
    color: C.lightSteelBlue,
    lineHeight: "17.5px",
    whiteSpace: "pre-wrap",
    marginTop: "4px",
  },
  /** MengskStatecraft.cs:233-241 —— 批示行 #F5DA92 · 12.8 */
  mod: { fontSize: "12.8px", color: "#F5DA92", whiteSpace: "pre-wrap", margin: "2px 0" },
  /** MengskStatecraft.cs:254-260 —— 记录行 LightSteelBlue · 12.2 */
  hist: { fontSize: "12.2px", color: C.lightSteelBlue, whiteSpace: "pre-wrap", margin: "2px 0" },
  /** 稳定度卡头（MengskStatecraft.cs:131-149） */
  stabHead: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "8px" },
  bandBadge: { borderRadius: "3px", border: "1px solid", background: "rgba(20,40,56,0.176)", padding: "3px 10px", fontSize: "13.5px", fontWeight: 700 },
  scoreRow: { display: "flex", alignItems: "flex-end" },
  score: { fontSize: "30px", fontWeight: 700, lineHeight: 1 },
  scoreMax: { fontSize: "15px", color: C.lightSteelBlue, margin: "0 0 4px 4px" },
  /** 五段稳定度条（MengskStatecraft.cs:151-191）：外层 18，内条 10 居中 */
  meter: { position: "relative", height: "18px", margin: "2px 0 8px" },
  zones: { position: "absolute", left: 0, right: 0, top: "4px", height: "10px", display: "grid", gridTemplateColumns: "20fr 20fr 25fr 20fr 15fr", overflow: "hidden" },
  pin: { position: "absolute", top: 0, width: "6px", height: "18px", background: "#FFFFFF", border: "1px solid #000000", borderRadius: "2px", transform: "translateX(-100%)" },
  summary: { fontSize: "12.8px", color: C.aliceBlue, lineHeight: "19px", whiteSpace: "pre-wrap" },
  /** 右栏滑条卡（MengskStatecraft.cs:281-402） */
  cardOff: { opacity: 0.78 },
  cardTop: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "4px" },
  delta: { fontSize: "15px", fontWeight: 700, whiteSpace: "nowrap", marginLeft: "8px" },
  titleRow: { display: "flex", alignItems: "center", flexWrap: "wrap", gap: "0 10px" },
  title: { fontSize: "16.5px", fontWeight: 700, color: "#FFFFFF" },
  warn: { borderRadius: "3px", padding: "2px 7px", fontSize: "11.5px", fontWeight: 700, color: "#FFC3BE", background: "rgba(160,28,28,0.373)", border: "1px solid #FF695F" },
  sub: { fontSize: "12.2px", color: C.lightSteelBlue, marginBottom: "8px" },
  segRow: { display: "flex", marginBottom: "8px" },
  /** MengskStatecraft.cs:284/330/346/397 —— 卡片体按 Baseline 拼的块：表头行、行距、条、效果、池子各带下边/上边距 */
  strip: { padding: "0 12px" },
  /** 右栏顶上的两枚页签（RouteHud.cs:19-22）：UniformGrid 2 · Margin 4,2,4,10 · MaxWidth 520 · 左对齐 */
  tabRow: { display: "grid", gridAutoFlow: "column", gridAutoColumns: "max-content", width: "fit-content", margin: "2px 4px 10px", alignSelf: "flex-start", gap: "3px" },
  /** SettingsTab 是 row 皮肤、一行字（MinHeight 30），不是转发的默认按钮 */
  tab: { minHeight: "30px", height: "auto", padding: "0 14px", justifyContent: "flex-start" },
  effect: { fontSize: "13px", lineHeight: "19px", whiteSpace: "pre-wrap" },
  owned: { fontSize: "11.8px", color: "#A6C6DA", whiteSpace: "pre-wrap", marginTop: "4px" },
});

/** MengskStatecraft.cs:71-108 —— LedgerLine：左标签（+ 括号备注），右值「±N 军费」。 */
function LedgerLine({
  label,
  delta,
  highlight = false,
  note,
}: {
  label: string;
  delta: number;
  highlight?: boolean;
  note?: string;
}) {
  const s = useStyles();
  const color = delta > 0 ? "#7EE8A2" : delta < 0 ? "#FF887C" : C.lightSlateGray;
  return (
    <div className={s.ledgerRow} style={{ margin: highlight ? "5px 0 4px" : "3px 0" }}>
      <div style={{ display: "flex", alignItems: "center", minWidth: 0 }}>
        <span className={highlight ? s.labelHi : s.label}>{label}</span>
        {note ? <span className={s.note}>（{note}）</span> : null}
      </div>
      <span
        style={{
          fontSize: highlight ? "15.5px" : "13.5px",
          fontWeight: highlight ? 700 : 600,
          color,
          whiteSpace: "nowrap",
        }}
      >
        {signed(delta)} 军费
      </span>
    </div>
  );
}

/** MengskStatecraft.cs:151-191 —— 5 段稳定度条 + 白色指针（0..19|20..39|40..64|65..84|85..100）。 */
function StabilityMeter({ stability }: { stability: number }) {
  const s = useStyles();
  const zones = ["#B93E3E", "#C4843A", "#487698", "#60A854", "#40C484"];
  /** MengskStatecraft.cs:179-190 —— 两列星宽 max(0.5, s) / max(0.5, 100-s)，指针贴左列右缘 */
  const pinAt = (100 * Math.max(0.5, stability)) / (Math.max(0.5, stability) + Math.max(0.5, 100 - stability));
  return (
    <div className={s.meter}>
      <div className={s.zones}>
        {zones.map((color, i) => (
          <span key={color} style={{ background: color, opacity: 0.72, marginLeft: i === 0 ? 0 : "1px" }} />
        ))}
      </div>
      <span className={s.pin} style={{ left: `${pinAt}%` }} />
    </div>
  );
}

export function Fiscal({ snap, onSlider, onPage }: { snap: Obj; onSlider: (key: string, level: number) => void; onPage: (tab: "policy") => void }) {
  const s = useStyles();
  const running = bool(snap, "running");
  const credits = num(snap, "credits");
  const overdraftLimit = num(snap, "overdraftLimit");
  const creditFloor = num(snap, "creditFloor");
  const stability = num(snap, "stability");
  const band = obj(snap["band"]);
  const bandBrush = hexColor(str(band, "color"), "#98CAE4");
  const bd = obj(snap["breakdown"]);
  const netStab = num(bd, "netStability");
  const modifiers = rows(snap["modifiers"]);
  const history = arr(snap["history"]).map((h) => String(h));
  const sliders = rows(snap["sliders"]);

  /* ── 左栏 ── */
  const left: ReactNode[] = [];
  left.push(<SectionHeader key="stability" title="帝国稳定度" accent={ACCENT} subtitle={`预计下关 ${signed(netStab)}`} />);
  left.push(
    <FacilityFrame key="stability-card" stripe={bandBrush}>
      <div className={s.stabHead}>
        <div className={s.scoreRow}>
          <span className={s.score} style={{ color: bandBrush }}>
            {stability}
          </span>
          <span className={s.scoreMax}> / 100</span>
        </div>
        <span className={s.bandBadge} style={{ borderColor: bandBrush, color: bandBrush }}>
          {str(band, "name")}
        </span>
      </div>
      <StabilityMeter stability={stability} />
      <div className={s.summary}>{str(band, "summary")}</div>
    </FacilityFrame>,
  );

  left.push(<SectionHeader key="ledger" title="每关收支" accent={ACCENT} subtitle={`授信额度 ${overdraftLimit}`} />);
  left.push(
    <FacilityFrame key="ledger-card" stripe={ACCENT}>
      <LedgerLine label="帝国税收收入" delta={num(bd, "taxDelta")} />
      <LedgerLine label="皇家卫队维护与拨款" delta={num(bd, "rgDelta")} />
      <LedgerLine label="帝国冲锋队预算" delta={num(bd, "trDelta")} />
      <LedgerLine label="帝国治安预算" delta={num(bd, "secDelta")} />
      {num(bd, "govPolDelta") !== 0 ? (
        <LedgerLine label="政体与法案固定补贴" delta={num(bd, "govPolDelta")} />
      ) : null}
      <LedgerLine label="国库透支利息" delta={num(bd, "interest")} note={str(bd, "deficitLabel")} />
      <div className={s.divider} />
      <LedgerLine label="预计战后财政净收支" delta={num(bd, "netCredits")} highlight />
      <div className={s.foot}>
        {`当前国库：${credits} 军费 ｜ 允许透支底线：${creditFloor} 军费\n（星图阶段可调整预算，进入战斗关卡时锁定当关预算快照）`}
      </div>
    </FacilityFrame>,
  );

  if (modifiers.length > 0) {
    left.push(<SectionHeader key="mods" title="生效中的政务批示" accent={ACCENT} subtitle={`${modifiers.length} 项`} />);
    left.push(
      <FacilityFrame key="mods-card" stripe={C.gold}>
        {modifiers.map((m, i) => (
          <div className={s.mod} key={i}>
            {`• ${str(m, "label")}${num(m, "battles") > 0 ? `（剩余 ${num(m, "battles")} 场战斗）` : ""}`}
          </div>
        ))}
      </FacilityFrame>,
    );
  }

  if (history.length > 0) {
    left.push(<SectionHeader key="hist" title="近期财政与政务记录" accent={ACCENT} />);
    left.push(
      <FacilityFrame key="hist-card">
        {history.slice(0, 6).map((line, i) => (
          <div className={s.hist} key={i}>
            {`• ${line}`}
          </div>
        ))}
      </FacilityFrame>,
    );
  }

  /* ── 右栏：4 条九档滑条 ── */
  const right: ReactNode[] = [
    /* BridgeWindow.xaml:232 / RouteHud.cs:19-22 —— 蒙斯克面板顶部并排的两枚页签（财政 / 政策），
       点「帝国政策」由帧换成政策页（MengskStatecraft.cs:413）。WPF 的按钮按内容宽排，不铺满 520。 */
    <div className={s.tabRow} key="mengsk-tabs">
      <SettingsTabSelected className={s.tab}>
        帝国财政
      </SettingsTabSelected>
      <SettingsTab className={s.tab} onClick={() => onPage("policy")}>
        帝国政策
      </SettingsTab>
    </div>,
    <SectionHeader key="sliders" title="预算与税制" accent={ACCENT} subtitle={running ? "战斗中已锁定" : undefined} />,
  ];
  for (const sl of sliders) {
    const key = str(sl, "key");
    const active = bool(sl, "active");
    const level = num(sl, "level");
    const delta = num(sl, "delta");
    const warn = bool(sl, "mutinyWarning");
    const ownedList = str(sl, "ownedList");
    const deltaColor = !active ? C.slateGray : delta > 0 ? "#7EE8A2" : delta < 0 ? "#FF8E80" : C.gainsboro;
    right.push(
      <FacilityFrame key={key} stripe={!active ? C.slateGray : warn ? "#EB564E" : ACCENT}>
        <div className={active ? undefined : s.cardOff} style={{ margin: "-10px -12px", padding: "10px 0" }}>
          <div className={s.cardTop}>
            <div className={s.titleRow}>
              <span className={s.title}>{str(sl, "title")}</span>
              {warn ? <span className={s.warn}>{key === "security" ? "动乱风险" : "哗变风险"}</span> : null}
            </div>
            <span className={s.delta} style={{ color: deltaColor }}>
              {active ? `${signed(delta)} 军费/关` : "0 军费（未启用）"}
            </span>
          </div>
          <div className={s.sub}>{str(sl, "subtitle")}</div>
          <div className={s.segRow}>
            {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((step) => (
              <SegButton
                key={step}
                level={step}
                selected={active && level === step}
                center={step === 5}
                disabled={running || !active}
                first={step === 1}
                onClick={() => onSlider(key, step)}
              />
            ))}
          </div>
          <div className={s.effect} style={{ color: warn ? "#FFCEBC" : C.aliceBlue }}>
            {str(sl, "effect")}
          </div>
          {ownedList ? <div className={s.owned}>{`当前受影响/可能哗变池：${ownedList}`}</div> : null}
        </div>
      </FacilityFrame>,
    );
  }

  return <TwoPaneWorkspace left={<>{left}</>} right={<>{right}</>} leftStars={3.8} rightStars={6.2} />;
}
