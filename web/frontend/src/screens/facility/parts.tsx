import type { ReactNode } from "react";
import { Panel } from "../../ui/Panel";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Empty } from "../../ui/blocks";
import { send } from "../../session/connect";
import { t, type Key } from "../../i18n";
import { useTip } from "../route/Tip";
import type { ShopRow } from "../../protocol/events";

/**
 * 设施屏的共用小件：章节框、待补字段占位、报价行、指挥官身份。
 * （三个指挥官分支已改用真字段，Todo 只剩 Mengsk 的 topbarSkills 一处。）
 * 数据来源：slay_commanders.COMMANDERS（zh/race/unit）；facility.py 的 quote_row
 * （name/description/price/eligible/status/token/icon）。
 * 与 Kivy 不等价：章节框底纹与分隔线用 CSS（Kivy 是 canvas Color+Line+Rectangle），见 docs/parity.md。
 * 报价行的图标 tooltip 走 ../route/Tip 的 markup 卡片：Kivy 是指挥官页的 SupplyIcon
 * （slay_commander_ui.py:149-186，ServerToolTip 正文 `[b]名称[/b]\n说明`），设施页的报价行同源。
 *
 * 有两个「卡片」，别再混：
 * - SectionCard（本文件）：章节框 —— 一行标题 + 可滚动正文，正文由调用方自由排版；
 *   没有图标 / 品质 / 操作行，对应 slay_commander_ui.build_page 的 section()。
 * - ui/blocks 的 Card：CardConsole 的商品卡 —— 图标 + 标题 + 描述 + 价格 + 操作行，
 *   由 CardGrid 排布（本目录的悬赏板以 BountyCard 引用它）。
 */

const IDENTITY: Record<string, { name: Key; races: string[]; army: Key; armyLabel: Key }> = {
  // COMMANDERS：name/zh/race/unit；德哈卡的「初始军团」文案取 build_page 的 跳虫 · 刺蛇 · 蟑螂。
  raynor: { name: "setup.commander.raynor", races: ["terran"], army: "facility.army.raynor", armyLabel: "facility.startingUnit" },
  kerrigan: { name: "setup.commander.kerrigan", races: ["zerg"], army: "facility.army.kerrigan", armyLabel: "facility.startingUnit" },
  artanis: { name: "setup.commander.artanis", races: ["protoss"], army: "facility.army.artanis", armyLabel: "facility.startingUnit" },
  stukov: { name: "setup.commander.stukov", races: ["terran", "zerg"], army: "facility.army.stukov", armyLabel: "facility.startingUnit" },
  mengsk: { name: "setup.commander.mengsk", races: ["terran"], army: "facility.army.mengsk", armyLabel: "facility.startingUnit" },
  dehaka: { name: "setup.commander.dehaka", races: ["zerg"], army: "facility.army.dehaka", armyLabel: "facility.startingArmy" },
};

/** 词条里的 {0}{1} 占位符：数字与后端给的名字进模板，语序留给词条自己。 */
export function fill(text: string, ...values: (string | number)[]): string {
  return values.reduce<string>((out, value, index) => out.replace(`{${index}}`, String(value)), text);
}

/**
 * 同一套占位符，但切开交替渲染：数字仍是自己的文本节点，与手写 JSX 的行内结构一致。
 * 换行/栅格化按文本节点分段，整串塞进一个节点会让数字的次像素位置差 1px（中文渲染要逐位不变）。
 */
export function fillNodes(text: string, ...values: (string | number)[]): ReactNode[] {
  const out: ReactNode[] = [];
  let rest = text;
  values.forEach((value, index) => {
    const token = `{${index}}`;
    const at = rest.indexOf(token);
    if (at < 0) return;
    out.push(rest.slice(0, at), value);
    rest = rest.slice(at + token.length);
  });
  out.push(rest);
  return out;
}

/** 认不出的指挥官退回雷诺，与 build_page.select 的兜底一致。 */
export function identity(commander: string) {
  return IDENTITY[commander] ?? IDENTITY.raynor;
}

/** build_page 的种族文案表：terran/zerg/protoss。 */
const RACE: Record<string, Key> = { terran: "setup.race.terran", zerg: "setup.race.zerg", protoss: "setup.race.protoss" };
export function raceName(race: string): string {
  return race in RACE ? t(RACE[race]) : race;
}

// 没有测试框架，开发期跑一次断言（构建产物里被摇掉）。
if (import.meta.env.DEV) {
  const probe = fillNodes("甲{0}乙{1}丙", 1, "丁");
  console.assert(fill("甲{0}乙", 2) === "甲2乙", "[facility] fill 没替换占位符");
  console.assert(
    probe.length === 5 && probe[0] === "甲" && probe[1] === 1 && probe[2] === "乙" && probe[3] === "丁" && probe[4] === "丙",
    "[facility] fillNodes 没把词条按占位符切开",
  );
}

const text = (value: unknown) => (typeof value === "string" ? value : undefined);
const money = (value: unknown) => (typeof value === "number" ? value : undefined);

/** 帧里的 rows/permissions/offers 是 unknown[]，按 facility.quote_row 的字段逐个收窄；缺字段当空。 */
export function quoteRows(list: unknown): ShopRow[] {
  const rows: ShopRow[] = [];
  if (!Array.isArray(list)) return rows;
  for (const entry of list) {
    if (!entry || typeof entry !== "object") continue;
    const row = entry as Record<string, unknown>;
    if (typeof row.name !== "string") continue;
    rows.push({
      name: row.name,
      title: text(row.title),
      description: text(row.description),
      icon: text(row.icon) ?? null,
      price: money(row.price),
      token: text(row.token),
      eligible: row.eligible === true,
      status: text(row.status),
    });
  }
  return rows;
}

export function SectionCard({ title, note, actions, children }: {
  title: string; note?: string; actions?: ReactNode; children: ReactNode;
}) {
  return (
    <Panel className="facility__card">
      <div className="facility__head">
        <h2 className="sc2-heading">{title}</h2>
        {note ? <em className="facility__head-note">{note}</em> : null}
        {actions}
      </div>
      <div className="facility__body slay-scroll">{children}</div>
    </Panel>
  );
}

/** 帧里没有的字段一律走这里，不编数据；各分支共用一行紧凑占位。 */
export function Todo({ children }: { children: ReactNode }) {
  return <p className="facility__todo">TODO(protocol) · {children}</p>;
}

export function QuoteList({ list, locked, empty }: { list: unknown[]; locked: boolean; empty?: string }) {
  const rows = quoteRows(list);
  if (!rows.length) return <Empty text={empty ?? t("facility.none")} />;
  return (
    <ul className="facility__quotes">
      {rows.map((row) => <Quote key={row.token ?? row.name} row={row} locked={locked} />)}
    </ul>
  );
}

function Quote({ row, locked }: { row: ShopRow; locked: boolean }) {
  const canBuy = !locked && row.eligible === true && Boolean(row.token);
  const tip = useTip();
  // slay_commander_ui.py:170-172：标题加粗 + 说明，标题取 shop_entry_display_name。
  const content = (
    <>
      <b>{row.title || row.name}</b>
      {row.description ? `\n${row.description}` : ""}
    </>
  );
  return (
    <li className="facility__quote">
      <span className="facility__quote-icon" {...tip.bind(content)}>
        <Icon name={row.icon ?? null} size={42} frame />
        {tip.card}
      </span>
      <span className="facility__quote-text">
        <b>{row.title || row.name}</b>
        {row.description ? <em>{row.description}</em> : null}
      </span>
      <span className="facility__price">{row.price == null ? "" : `${row.price}${t("shop.creditsSuffix")}`}</span>
      <span className="facility__status">{row.status ?? ""}</span>
      <Button
        disabled={!canBuy}
        onClick={() => { if (row.token) send({ action: "facility_buy", token: row.token }); }}
      >{t("facility.buy")}</Button>
    </li>
  );
}
