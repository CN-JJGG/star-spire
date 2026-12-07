import { useMemo, useState } from "react";
import type { MouseEvent, ReactNode } from "react";
import type { ShopFrame, ShopRelatedTech, ShopRow } from "../../protocol/events";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Panel } from "../../ui/Panel";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, qualityOf } from "../../ui/blocks";
import { Sheet } from "../../ui/Sheet";
import { useTip } from "../route/Tip";
import { GearArchive } from "./GearArchive";
import { takeGear } from "./focus";
import { t, useLang } from "../../i18n";
import { fill } from "../story/parts";
import "./inventory.css";

/**
 * 仓库 —— 移植 slay_command_ui.CardConsole + open_console(manager, shop=False)。
 * 卡片/网格/分页/搜索框走 ui/blocks（与商店同一套实现，对应 Kivy 的 CardConsole 共享类），
 * 面板/按钮/输入框走 styles/sc2.css 的基元（= slay_theme.panel/button/text_field 的 canvas 画法）。
 *
 * 检视栏（Kivy :365-374 的 inspect 列 + :494-514 的 inspect()）：图标 72、标题 48、
 * 正文滚动区（下限 100）、相关科技（:506-511 的 technology_grid：标题 22/12px +
 * 46px 图标格、间距 5、未拥有用灰度）、动作行（:512-514）。宽度 240、内边距 14、间距 10 全照源码。
 * 卡片选中即检视（:275-279 的 on_touch_up → select_entry）；Kivy render() 在本页有卡时
 * 自动检视第一张（:613），这里同一套兜底。
 *
 * 行动作（Kivy :516-556 的 inventory_actions，判定条件由 app/inventory.py:29-91 算成行上的
 * action / discard / disabled）：
 *   toggle  → 「临时禁用（下关生效）」/「下关恢复启用」（:549-555）
 *   use/arm → 「为下一战准备」（:540-541 的「为下一关准备消耗品」）
 *   discard → 「丢弃」（:542-544）
 *   ""      → 不出按钮（:556 返回 None）
 * 令牌都走 use_material / discard_material（后端 app/inventory.py 的 use()）。
 * 分解（:546-548）仍在卡片上，确认框照 :558-584。
 *
 * 不等价：卡片描边用 CSS 边框替代 canvas；Kivy 窄屏把检视栏撤掉、改成详情 Popup
 * （:462-478），这里窄屏把检视栏落到网格下方（动作按钮另在卡片上，不会失去入口）。
 * 分类侧栏（:346-353）与 heading 行（:355,:598）未移植：帧没有 sections，只有每行的 group。
 * 文案走 i18n；条目名/描述仍是后端帧字段，不进词条表（docs/i18n.md §7）。
 */
const PAGE = 8;

/** 截图/QA 深链：?panel=gear 直接开装备档案，?panel=gear-detail 再展开第一条详情（shot.py --panel …）。 */
const PANEL = new URLSearchParams(location.search).get("panel");

/** app/inventory.py 的行比协议多这些动作字段（ShopRow 只收公共部分）。 */
interface InvRow extends ShopRow {
  /** 行的动作：toggle（禁用/恢复）、arm（为下一战准备）、use、discard、""（不可用）。 */
  action?: string;
  /** 可丢弃（app/inventory.py:47 的 discard；档案行叫 canDiscard）。 */
  discard?: boolean;
  canDiscard?: boolean;
  /** 已在禁用名单（slay_run_options.disabled_items），决定 toggle 的文案。 */
  disabled?: boolean;
  /** 机器键（"unit::Marine" / "relic::x"），Kivy 的 canonical_name。 */
  canonical?: string;
}

/** RelicCard 的正文是 desc[:80] + '…'（slay_command_ui.py:252-255），全文在检视栏。 */
function preview(text: string | undefined): string {
  const s = text ?? "";
  return s.length > 80 ? s.slice(0, 80) + "…" : s;
}

export function Inventory() {
  const lang = useLang(); // 订阅语言：setLang 之后本屏重渲染。
  // 本轮可改范围不含 i18n 词条表，新增文案先用行内双语（与 shop/index.tsx 同一写法）。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const { inventory: frame, route } = useSession();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  // 检视的是第几行（索引取整份 rows，翻页/搜索时不会错位）。
  const [picked, setPicked] = useState<number | null>(null);
  // HUD 格子点的那一件（Kivy 的格子在 on_release 里直接开 gear_details）：面板一挂上就展开档案与详情。
  const [focus] = useState(takeGear);
  const [archiveOpen, setArchiveOpen] = useState(PANEL === "gear" || PANEL === "gear-detail" || focus !== null);
  // 分解确认框：非 null 时挂着 Kivy slay_command_ui.py:558-584 那份确认。
  const [salvaging, setSalvaging] = useState<ShopRow | null>(null);
  const tip = useTip();

  const rows = useMemo<InvRow[]>(() => (frame?.rows ?? []) as InvRow[], [frame]);
  const q = query.trim().toLocaleLowerCase();
  const hits = rows
    .map((row, index) => ({ row, index }))
    .filter(({ row }) => !q || ((row.title ?? "") + " " + (row.description ?? "") + " " + row.name).toLowerCase().includes(q));
  const pages = Math.max(1, Math.ceil(hits.length / PAGE));
  const current = Math.min(page, pages - 1);
  const visible = hits.slice(current * PAGE, (current + 1) * PAGE);

  if (!frame) return <div className="inv inv--waiting">{t("inventory.waiting")}</div>;
  const locked = Boolean(frame.running);
  const summary = (frame as ShopFrame & { summary?: string }).summary;
  // 待领取入口：route 帧的 unclaimed 是后端 supply_stored 的计数（session.py:312），
  // 点了发 stored，后端回「待领取物资」choices 帧（actions/inventory.py:12-19）。
  const unclaimed = route?.unclaimed ?? 0;
  // 装备档案：inventory 帧的 archive（后端 actions/inventory.py 的 archive()；旧帧没有这个键）。
  const archive = frame.archive ?? null;
  const closeArchive = () => setArchiveOpen(false);

  // Kivy :613：本页有卡就把第一张送进检视栏；点卡（:275-279）之后用点中的那张。
  const selectedIndex = picked !== null && rows[picked] ? picked : (visible[0]?.index ?? null);
  const selected = selectedIndex === null ? null : rows[selectedIndex];

  /** 行上的动作按钮（Kivy :516-556）：卡片与检视栏共用，卡片里的按钮要挡掉冒泡（整张卡可点）。 */
  const rowActions = (row: InvRow, stop: boolean): ReactNode => {
    const action = row.action ?? "";
    const token = row.token;
    const gate = (event: MouseEvent<HTMLButtonElement>, run: () => void) => {
      if (stop) event.stopPropagation();
      run();
    };
    const use = () => { if (token) send({ action: "use_material", token }); };
    const discard = () => { if (token) send({ action: "discard_material", token }); };
    const buttons: ReactNode[] = [];
    if (action === "toggle") {
      const label = row.disabled ? L("下关恢复启用", "Restore for next battle") : L("临时禁用（下关生效）", "Disable for next battle");
      buttons.push(
        <Button key="primary" variant="primary" title={label} disabled={locked || !token} onClick={(event) => gate(event, use)}>
          {label}
        </Button>,
      );
    } else if (action === "use" || action === "arm") {
      const label = action === "use" ? t("inventory.use") : L("为下一战准备", "Prepare for next battle");
      buttons.push(
        <Button key="primary" variant="primary" title={label} disabled={locked || !token} onClick={(event) => gate(event, use)}>
          {label}
        </Button>,
      );
    } else if (action === "discard") {
      buttons.push(
        <Button key="primary" title={t("inventory.discard")} disabled={locked || !token} onClick={(event) => gate(event, discard)}>
          {t("inventory.discard")}
        </Button>,
      );
    }
    if (action !== "discard" && (row.discard ?? row.canDiscard)) {
      buttons.push(
        <Button key="discard" title={t("inventory.discard")} disabled={locked || !token} onClick={(event) => gate(event, discard)}>
          {t("inventory.discard")}
        </Button>,
      );
    }
    if (row.salvage) {
      buttons.push(
        <Button key="salvage" title={t("inventory.salvageLabel")} disabled={locked || !token} onClick={(event) => gate(event, () => setSalvaging(row))}>
          {L("分解", "Salvage")}
        </Button>,
      );
    }
    return buttons.length ? <>{buttons}</> : null;
  };

  /** 检视栏的相关科技（Kivy :505-511 的 technology_grid，tooltip 正文见 :123-125）。 */
  const related: ShopRelatedTech[] = selected?.related ?? [];
  const techTip = (tech: ShopRelatedTech) => (
    <>
      <b>{tech.name}</b>
      {"\n"}
      {tech.owned ? L("已拥有", "Owned") : L("未拥有", "Not owned")}
      {tech.description ? `\n${tech.description}` : ""}
    </>
  );

  return (
    <div className="inv">
      <Panel className="inv__top">
        <h1 className="inv__title">{t("inventory.title")}</h1>
        <span className="inv__count">{t("inventory.countPrefix")}{rows.length}{t("inventory.countSuffix")}</span>
        {summary ? <span className="inv__summary">{summary}</span> : null}
        {typeof frame.credits === "number" ? <span className="inv__credits">{t("inventory.credits")}{frame.credits}</span> : null}
        {unclaimed > 0 ? (
          <Button
            className="inv__stored"
            disabled={locked}
            title={locked ? t("inventory.storedLocked") : undefined}
            onClick={() => send({ action: "stored" })}
          >
            {t("inventory.stored")} {unclaimed}
          </Button>
        ) : null}
        {archive ? (
          <Button className="inv__gear" onClick={() => setArchiveOpen(true)}>{archive.title}</Button>
        ) : null}
      </Panel>

      <SearchField
        className="inv__search sc2-field"
        value={query}
        onChange={(next) => { setQuery(next); setPage(0); }}
        placeholder={t("inventory.search")}
      />

      {locked ? <LockBanner text={t("inventory.lock")} /> : null}

      <div className="inv__body">
        <section className="inv__center">
          <CardGrid>
            {visible.map(({ row, index }) => (
              <Card
                key={`${index}-${row.name}`}
                quality={qualityOf(row)}
                icon={<Icon name={row.icon ?? null} size={38} />}
                title={row.title ?? row.name}
                desc={preview(row.description)}
                meta={
                  <>
                    <span className="inv__category">{row.category ?? row.group ?? ""}</span>
                    {row.holding ? <em className="inv__holding">{row.holding}</em> : null}
                    {row.origin ? <span className="inv__origin">{row.origin}</span> : null}
                  </>
                }
                status={row.status}
                selected={selectedIndex === index}
                onSelect={() => setPicked(index)}
                actions={rowActions(row, true)}
              />
            ))}
            {visible.length === 0 ? <Empty text={t("inventory.empty")} /> : null}
          </CardGrid>

          <Pagination page={current} pages={pages} onChange={setPage} labels={{ prev: t("block.prev"), next: t("block.next") }} />
        </section>

        {/* 检视栏：Kivy :365-374 的 inspect 列（240 宽、内边距 14、间距 10、panel 底）。 */}
        <aside className="inv__side">
          <Panel className="inv__inspect">
            <Icon name={selected?.icon ?? null} size={72} />
            <h2 className="inv__inspectTitle">
              {selected ? (selected.title ?? selected.name) : L("选择卡牌查看详情", "Select a card for details")}
            </h2>
            <div className="inv__inspectText">
              {selected
                ? (selected.description || L("该军需品的效果已生效。", "This supply's effect is already active."))
                : L("点选卡牌查看完整说明与相关科技。", "Pick a card to read its full text and related technology.")}
            </div>
            {related.length ? (
              <div className="inv__tech" role="group" aria-label={L("相关科技", "Related Technology")}>
                <span className="inv__techTitle">{L("相关科技", "Related Technology")}</span>
                <div className="inv__techGrid">
                  {related.map((tech, index) => (
                    // Kivy 的 TechButton 只带 tooltip + 详情弹窗（:100-158）；这里给 tooltip。
                    <span
                      key={`${tech.name}-${index}`}
                      className={`inv__techCell${tech.owned ? " is-owned" : ""}`}
                      {...tip.bind(techTip(tech))}
                    >
                      <Icon name={tech.icon ?? null} size={40} />
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
            {selected ? <div className="inv__inspectActions">{rowActions(selected, false)}</div> : null}
          </Panel>
        </aside>
      </div>

      {salvaging ? (
        <Sheet onClose={() => setSalvaging(null)} label={t("inventory.salvageLabel")}>
          <div className="inv__salvage">
            <p className="inv__salvageText">{fill(t("inventory.salvageBody"), salvaging.title ?? salvaging.name)}</p>
            <div className="inv__salvageActions">
              <Button onClick={() => setSalvaging(null)}>{L("取消", "Cancel")}</Button>
              <Button
                variant="primary"
                onClick={() => {
                  send({ action: "salvage", token: salvaging.token ?? "" });
                  setSalvaging(null);
                }}
              >
                {L("确认分解1张", "Confirm salvage")}
              </Button>
            </div>
          </div>
        </Sheet>
      ) : null}

      {archiveOpen && archive ? (
        <Sheet onClose={closeArchive} label={archive.title}>
          <GearArchive
            archive={archive}
            running={locked}
            detail={PANEL === "gear-detail"}
            focus={focus}
            onClose={closeArchive}
          />
        </Sheet>
      ) : null}

      {tip.card}
    </div>
  );
}
