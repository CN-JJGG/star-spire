import { useEffect, useMemo, useState } from "react";
import type { ShopFrame, ShopRelatedTech, ShopRow } from "../../protocol/events";
import { send } from "../../session/connect";
import { closePanel, useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Sheet } from "../../ui/Sheet";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, Tabs, qualityOf } from "../../ui/blocks";
import { useTip } from "../route/Tip";
import { t, useLang } from "../../i18n";
import "./shop.css";

/**
 * 商店 —— 移植 slay_command_ui.CardConsole + open_console(manager, shop=True)。
 *
 * 结构（slay_command_ui.py:329-378）：
 *   root(vertical, padding 8, spacing 8) → top 40 / 搜索 40 / body / footer 42。
 *   top  : [商人图标 38（:332-334）] 标题 20（:335）· 军费（右，:336）· 视图按钮 145（:337）。
 *   body : 侧栏 150（<1200 时 128，:439）+ center + 检视栏 230（仅 popup 宽 >=1500 时挂上，:433）。
 *   center: 标题 29（:355,598）+ 卡牌网格 / 列表分组 + 翻页 32（:360-364, :440）。
 *   footer: 空标签 + 「返回航线」170（:376-378）。商店页左边那句提示是空串（:377）。
 *
 * 本轮补齐的控件：
 *   #16 页脚「返回航线」（:376-378）—— 走 closePanel("shop")，与 Esc / 点遮罩同一个出口。
 *   #18 窄屏详情弹窗（:462-478）—— 检视栏没挂上时，点「详情」开 Popup(.76×.72)：
 *       正文 + 相关科技 + 「关闭」34；宽屏仍然走右侧检视栏。
 *   #11 购买按钮的三态（install_slay.py:2677-2684）：bought 且不可买 → PURCHASED（禁用），
 *       bought → 「Buy Again - N」，否则「Buy - N」。读的是帧里的 row.bought（shop.py:166）。
 *   #20 列表视图按列摊开分组（:628-644）：Terran→0 / Zerg→1 / Protoss→2 / 其余按最空的一列；
 *       分组不拆开，整组进一列。
 *   #26/#27 服务卡片补图标：Kivy 的 shop_entry_icon 给
 *       btn-ability-terran-scannersweep.png（刷新）与 btn-building-terran-supplydepot.png（扩展槽位）
 *       （slay_adventure_shop.py:216）。
 *   #29 移除兵种弹窗（open_unit_removal :661-699）：标题「军费：N · 移除费用：M」+ 说明 + 逐行
 *       「移除 · N」+「返回」。
 *   #31 未领战斗奖励的提示（slay_adventure_shop.py:316-333）：帧里没有 rewards_pending，
 *       但 canRefresh = (军费-刷新价 >= 底价) 且 not rewards_pending（app/shop.py:204），
 *       所以「余额够却没资格刷新」就是奖励未领，据此改提示语。
 *   #14 检视栏的 quality_line 前缀：#14 需要后端补字段（app/shop.py:170 只发 description）。
 *   #25 「当前折扣」分组：后端 sections 里没有这一组（app/shop.py:201 只发 tabs），行上也没有
 *       sale 标记；这里按 Kivy :745-748 的规则（行上 sale 为真才进这组）留着入口，
 *       帧补齐后自动出现，见汇报里的「需后端补字段」。
 *
 * 服务（移植 slay_adventure_shop.install()）：REFRESH / EXPAND 两项在 Kivy 里也是普通卡片
 * （它们就是 shop_sections 里的条目），只是本移植的帧里 REFRESH 没有行、只有
 * refreshPrice / canRefresh / refreshToken，所以两项留在右侧服务区，外观按 RelicCard 的 dp 走。
 * 移除 / 丢弃用帧里的 removeOptions / discardOptions（app/shop.py:173-190）。
 *
 * 样式：面板 / 按钮 / 标题 / 输入框全部走 styles/sc2.css 的 .sc2-panel / .sc2-btn /
 * .sc2-heading / .sc2-field（= slay_theme.py:287-362 的 canvas 画法），本文件只写几何。
 */
const PAGE = 8; // CardConsole.page_size 的卡牌视图（slay_command_ui.py:326）
/** 列表视图每页条数：resize() 的 overview 分支 page_size=36（slay_command_ui.py:450）。 */
const PAGE_LIST = 36;
/** slay_adventure_shop.ITEMS：商店分类下的两项服务，不占卡牌格。 */
const SERVICE_NAMES = ["shop::refresh", "shop::slots"];
/** render_overview 的列数（Kivy 是 resize() 算出的 2–6，这里固定 3 栏）。 */
const COLUMNS = 3;
/** Kivy 的额外汇总分类名（slay_command_ui.py:748），不进列表视图（:621/:642）。 */
const DISCOUNT_SECTION = { zh: "当前折扣", en: "Current Discounts" };

/** 行键：后端 rows[].name 是显示名，机器键在 itemId（shop.py snapshot）；老 fixture 只有 name。 */
function keyOf(row: ShopRow): string {
  return row.itemId ?? row.name;
}

/** 行上可能带的折扣字段（Kivy 的 entry['sale']）；协议里还没有，给了就用。 */
interface SaleRow extends ShopRow {
  sale?: boolean;
  originalPrice?: number;
}

/** app/shop.py:163-165 的锁定字段（协议类型还没收，按实际帧读）。 */
interface LockRow extends ShopRow {
  canLock?: boolean;
  locked?: boolean;
  lockUsed?: boolean;
}

/** 服务报价：Shop.snapshot 的 removeOptions / discardOptions（app/shop.py:173-190）。 */
interface ServiceQuote {
  token: string;
  name: string;
}
interface ServiceFrame extends ShopFrame {
  removeOptions?: ServiceQuote[];
  discardOptions?: ServiceQuote[];
  removePrice?: number;
}

/** 折扣价：Kivy 的 gear_price 在 sale 时返回 (原价+1)//2，所以原价≈2×现价。 */
function pricing(row: ShopRow): { now: number; before: number | null } {
  const now = row.price ?? 0;
  if ((row as SaleRow).sale !== true) return { now, before: null };
  const declared = (row as SaleRow).originalPrice;
  const before = typeof declared === "number" && declared > now ? declared : now * 2;
  return { now, before: before > now ? before : null };
}

/** RelicCard：desc[:80] + '…' */
function preview(text: string | undefined): string {
  const s = text ?? "";
  return s.length > 80 ? s.slice(0, 80) + "…" : s;
}

interface ShopService {
  key: string;
  title: string;
  hint: string;
  label: string;
  icon: string | null;
  disabled: boolean;
  reason?: string;
  run: () => void;
}

interface Section {
  title: string;
  names: string[];
}

export function Shop() {
  const lang = useLang(); // 订阅语言：setLang 之后本屏重渲染。
  // 本轮可改范围不含 i18n 词条表，新增文案先用行内双语（与 App.tsx 的 L() 同一写法）。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const session = useSession();
  const frame = session.shop;
  const [tab, setTab] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [detail, setDetail] = useState<string | null>(null);
  const [removal, setRemoval] = useState(false);
  const [view, setView] = useState<"cards" | "list">("cards");
  const tip = useTip();
  // 检视栏只在 popup 宽 >= dp(1500) 时挂进正文（slay_command_ui.py:433）；窄屏走详情弹窗（:462-478）。
  const [wide, setWide] = useState(() => window.matchMedia("(min-width: 1500px)").matches);
  useEffect(() => {
    const media = window.matchMedia("(min-width: 1500px)");
    const sync = () => setWide(media.matches);
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);
  // 详情 / 移除弹窗各占一层：Esc 先关它们，外层商店 Sheet 留给下一层。
  // 捕获阶段先吃事件，Sheet 的冒泡处理器就收不到了 —— 与 GearArchive.tsx:53-65 同一写法。
  useEffect(() => {
    if (!detail && !removal) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (removal) setRemoval(false); else setDetail(null);
    };
    window.addEventListener("keydown", escape, true);
    return () => window.removeEventListener("keydown", escape, true);
  }, [detail, removal]);

  const byName = useMemo(
    () => new Map<string, ShopRow>((frame?.rows ?? []).map((r) => [keyOf(r), r] as [string, ShopRow])),
    [frame],
  );
  /** Kivy :745-748：行上 sale 为真的条目单独再开一个「当前折扣」分类（不移动原分类）。 */
  const discounted = useMemo(
    () => (frame?.rows ?? []).filter((r) => (r as SaleRow).sale === true).map(keyOf),
    [frame],
  );
  const discountTitle = L(DISCOUNT_SECTION.zh, DISCOUNT_SECTION.en);
  const sections = useMemo<Section[]>(() => {
    const base: Section[] = frame?.sections?.length
      ? frame.sections.map((s) => ({ title: s.title, names: [...s.names] }))
      : [{ title: "", names: (frame?.rows ?? []).map(keyOf) }];
    // 去重后追加（Kivy 的 list(dict.fromkeys(discounted))）。
    return discounted.length ? [...base, { title: discountTitle, names: [...new Set(discounted)] }] : base;
  }, [frame, discounted, discountTitle]);
  /** 列表视图的全部分类顺序去重（render_overview 的 all_names，slay_command_ui.py:621）。 */
  const listNames = useMemo(() => {
    const seen = new Set<string>();
    const out: string[] = [];
    for (const section of sections) for (const name of section.names) {
      if (SERVICE_NAMES.includes(name) || seen.has(name)) continue;
      seen.add(name);
      out.push(name);
    }
    return out;
  }, [sections]);

  if (!frame) {
    return <div className="shop shop--waiting">{t("shop.waiting")}</div>;
  }

  const activeTab = sections.find((s) => s.title === tab) ?? sections[0];
  const q = query.trim().toLocaleLowerCase();
  /** 命中：显示名 / 描述 / 机器键（slay_command_ui.py:394-396 的 name+description+canonical_name）。 */
  const matches = (n: string) => {
    if (SERVICE_NAMES.includes(n) || !byName.has(n)) return false;
    const row = byName.get(n);
    return !q || ((row?.title ?? "") + " " + (row?.description ?? "") + " " + n).toLowerCase().includes(q);
  };
  const list = view === "list";
  const names = (activeTab?.names ?? []).filter(matches);
  const listed = listNames.filter(matches);
  // 卡牌 8 条 / 列表 36 条；同一个 page 状态服务两个视图，切换或搜索时归零。
  const pageSize = list ? PAGE_LIST : PAGE;
  const total = list ? listed.length : names.length;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const current = Math.min(page, pages - 1);
  const visible = (list ? listed : names).slice(current * pageSize, (current + 1) * pageSize);
  const selected = (picked ? byName.get(picked) : undefined) ?? (visible.length ? byName.get(visible[0]) : undefined);
  const locked = frame.running;
  // 列表视图的分组：按分类把本页的条目分开（render_overview :640-654），折扣组不进列表（:642）。
  const pageNames = new Set(visible);
  const groups = sections
    .filter((section) => section.title !== discountTitle)
    .map((section) => ({ title: section.title, rows: section.names.filter((n) => pageNames.has(n)) }))
    .filter((group) => group.rows.length > 0);
  // 分组整组进列（:643-644）：Terran→0 / Zerg→1 / Protoss→2 / 其余进当前最空的一列。
  const buckets: { title: string; rows: string[] }[][] = [[], [], []];
  const columnLoad = [0, 0, 0];
  for (const group of groups) {
    const order = group.title.startsWith("Terran") ? 0
      : group.title.startsWith("Zerg") ? 1
      : group.title.startsWith("Protoss") ? 2
      : columnLoad.indexOf(Math.min(...columnLoad));
    const index = Math.max(0, Math.min(order, COLUMNS - 1));
    buckets[index].push(group);
    columnLoad[index] += group.rows.length;
  }
  // slay_command_ui.py:331 把 slay_expedition.enabled 导入成 adventure_mode，:332/:335 用它决定
  // 商店图标与标题（「商店」/「军需补给」）。
  const adventure = session.route?.adventureMode === true;

  // 服务：帧里出现 shop::slots 时按它的报价，否则按 price(EXPAND) 的首发价（750 + 500×已买次数）。
  const slotRow = (frame.rows ?? []).find((r) => keyOf(r) === "shop::slots");
  const slotPrice = slotRow?.price ?? frame.slotsPrice ?? 750 + 500 * (frame.slots ?? 0);
  const services: ShopService[] = [
    {
      key: "refresh",
      // slay_adventure_shop.py:208 titles[REFRESH]=('Refresh shop','刷新')，图标见 :216。
      title: t("shop.service.refresh"),
      hint: t("shop.service.refreshHint"),
      label: t("shop.service.refreshLabel") + frame.refreshPrice + t("shop.creditsSuffix"),
      icon: "btn-ability-terran-scannersweep.png",
      disabled: locked || !frame.canRefresh,
      reason: frame.canRefresh ? undefined : t("shop.service.refreshReason"),
      run: () => send({ action: "reroll_shop", token: frame.refreshToken }),
    },
    {
      key: "slots",
      title: t("shop.service.slots"),
      hint: t("shop.service.slotsHint"),
      label: t("shop.service.slotsLabel") + slotPrice + t("shop.creditsSuffix"),
      icon: slotRow?.icon ?? "btn-building-terran-supplydepot.png",
      disabled: locked || !slotRow?.token || slotRow.eligible === false || frame.credits < slotPrice,
      reason: slotRow?.token ? undefined : t("shop.service.slotsReason"),
      run: () => { if (slotRow?.token) send({ action: "buy", token: slotRow.token }); },
    },
  ];

  // 帧里没有 rewards_pending 字段；app/shop.py:204 的 canRefresh = (军费-刷新价 >= 底价) 且
  // not rewards_pending，所以「余额够却没资格刷新」只能是本场奖励还没领（slay_adventure_shop.py:316-333）。
  const rewardsPending = !locked
    && !frame.canRefresh
    && typeof frame.creditFloor === "number"
    && frame.credits - frame.refreshPrice >= frame.creditFloor;
  const lockText = locked
    ? t("shop.lockBanner")
    : rewardsPending
      ? L("请先领取完本场战斗奖励。", "Claim this battle's rewards first.")
      : "";

  const selectedPrice = selected ? pricing(selected) : null;
  const related = selected?.related ?? [];
  /** slay_command_ui.py:123-125：名称加粗 + 已拥有状态 + 说明（顺序同 Kivy 的 title/status/description）。 */
  const techTip = (tech: ShopRelatedTech) => (
    <>
      <b>{tech.name}</b>
      {tech.owned ? t("shell.owned") : ""}
      {tech.description ? `\n${tech.description}` : ""}
    </>
  );
  /** 购买按钮的三态（install_slay.py:2677-2684）。 */
  const purchaseLabel = (row: ShopRow, price: { now: number; before: number | null }) =>
    (row.bought ?? 0) > 0 && row.eligible === false
      ? L("已购买", "PURCHASED")
      : (
        <>
          {(row.bought ?? 0) > 0 ? L("再次购买 · ", "Buy Again - ") : t("shop.buyPrefix")}
          {price.before !== null ? <s className="shop__strike">{price.before}</s> : null}
          {price.before !== null ? " " : null}
          {price.now}{t("shop.creditsSuffix")}
        </>
      );

  // 移除 / 丢弃服务：token 是 snapshot 里一次性报价，Shop.service(token) 用后即废（app/shop.py:256-260）。
  const serviceFrame = frame as ServiceFrame;
  const removeOptions = serviceFrame.removeOptions ?? [];
  const discardOptions = serviceFrame.discardOptions ?? [];
  const removeCost = serviceFrame.removePrice;
  const detailRow = detail ? byName.get(detail) : undefined;
  const detailRelated = detailRow?.related ?? [];
  /** 窄屏：选中之后把详情弹出来（:462-466）；宽屏只换检视栏。 */
  const openDetail = (name: string) => { setPicked(name); if (!wide) setDetail(name); };
  const buy = (row: ShopRow) => { if (row.token) send({ action: "buy", token: row.token }); };

  return (
    <div className="shop">
      <div className="shop__top sc2-panel">
        {/* slay_command_ui.py:332-334：冒险模式在标题左侧放 38px 商人房间图标。 */}
        {adventure ? <Icon name="btn-tips-mercenary.png" size={38} /> : null}
        <h1 className="shop__title">{adventure ? t("shop.titleShop") : t("shop.titleSupplies")}</h1>
        {/* install_slay.py:2676 的军费标签后面还跟一句库存提示。 */}
        <span className="shop__credits">
          {t("shop.credits")}{frame.credits}
          {adventure ? <span className="shop__creditsNote">{L("商店库存每次胜利后刷新。", "Shop stock refreshes after every victory.")}</span> : null}
        </span>
        {/* view_button：Kivy 宽 145（:337），切换后 page 归零（toggle_view :480-486）。 */}
        <Button className="shop__view" onClick={() => { setView(list ? "cards" : "list"); setPage(0); }}>
          {list ? t("ui.showCards") : t("ui.showList")}
        </Button>
      </div>

      <SearchField
        className="shop__search sc2-field"
        value={query}
        onChange={(next) => { setQuery(next); setPage(0); }}
        placeholder={t("shop.search")}
      />

      {lockText ? <LockBanner text={lockText} /> : null}

      <div className={`shop__body${list ? " shop__body--list" : ""}`}>
        {/* 列表视图没有分类页签（slay_command_ui.py:437-438 撤掉侧栏）。 */}
        {list ? null : (
          <Tabs
            label={t("shop.tabsLabel")}
            panelId="shop-panel"
            items={sections.map((s) => ({ id: s.title, label: s.title || t("shop.defaultSection"), meta: String(s.names.length) }))}
            active={activeTab?.title ?? ""}
            onChange={(id) => { setTab(id); setPage(0); }}
          />
        )}

        <section className="shop__center" id="shop-panel" role="tabpanel">
          <h2 className="shop__heading">
            {list ? t("ui.allCategories") : (activeTab?.title || t("shop.defaultSection"))}
          </h2>
          {list ? (
            /* render_overview：分组按列摊开、compact 行（slay_command_ui.py:619-658）。 */
            <div className="shop__columns shop__list slay-scroll">
              {visible.length === 0 ? <Empty text={t("shop.empty")} /> : buckets.map((column, index) => (
                <div className="shop__column" key={index}>
                  {column.map((group) => (
                    <section className="shop__group sc2-panel" key={group.title || index}>
                      <h3 className="shop__groupTitle">{group.title || t("shop.defaultSection")}</h3>
                      {group.rows.map((n) => {
                        const row = byName.get(n);
                        if (!row) return null;
                        const price = pricing(row);
                        return (
                          <div className={`shop__row sc2-panel${(row as SaleRow).sale ? " shop__row--sale" : ""}`} key={n}>
                            <Icon name={row.icon ?? null} size={38} />
                            <div className="shop__rowText">
                              <b className="shop__rowTitle">{row.title ?? row.name}</b>
                              <span className="shop__rowDesc">{preview(row.description)}</span>
                              <span className="shop__rowMeta">
                                {row.group ?? row.category ?? ""}
                                {row.holding ? <em className="shop__holding">{row.holding}</em> : null}
                                {row.origin ? <span className="shop__origin">{row.origin}</span> : null}
                                {(row as SaleRow).sale ? <em className="shop__sale">{t("shop.sale")}</em> : null}
                              </span>
                            </div>
                            <Button
                              className="shop__rowBuy"
                              title={row.eligible === false ? (row.status ?? undefined) : undefined}
                              disabled={locked || row.eligible === false || frame.credits < price.now}
                              onClick={() => buy(row)}
                            >
                              {purchaseLabel(row, price)}
                            </Button>
                          </div>
                        );
                      })}
                    </section>
                  ))}
                </div>
              ))}
            </div>
          ) : (
            <CardGrid>
              {visible.map((n) => {
                const row = byName.get(n);
                if (!row) return null;
                const price = pricing(row);
                const lock = row as LockRow;
                return (
                  <Card
                    key={n}
                    quality={qualityOf(row)}
                    icon={<Icon name={row.icon ?? null} size={38} />}
                    title={row.title ?? row.name}
                    desc={preview(row.description)}
                    meta={
                      <>
                        <span className="shop__category">{row.group ?? row.category ?? ""}</span>
                        {row.holding ? <em className="shop__holding">{row.holding}</em> : null}
                        {row.origin ? <span className="shop__origin">{row.origin}</span> : null}
                        {(row as SaleRow).sale ? <em className="shop__sale">{t("shop.sale")}</em> : null}
                      </>
                    }
                    actions={
                      <>
                        {/* 详情：宽屏换检视栏，窄屏开弹窗（:462-478）。 */}
                        <Button variant="link" className="shop__detail" onClick={() => openDetail(n)}>
                          {t("shop.details")}
                        </Button>
                        {lock.canLock ? (
                          <Button
                            className="shop__lock"
                            disabled={locked}
                            title={lock.locked ? t("shop.lockOn") : t("shop.lockOff")}
                            onClick={() => { if (row.token) send({ action: "lock_tech", token: row.token }); }}
                          >
                            {lock.locked ? t("shop.unlock") : t("shop.lock")}
                          </Button>
                        ) : null}
                        <Button
                          className="shop__buy"
                          title={row.eligible === false ? (row.status ?? undefined) : undefined}
                          disabled={locked || row.eligible === false || frame.credits < price.now}
                          onClick={() => buy(row)}
                        >
                          {purchaseLabel(row, price)}
                        </Button>
                      </>
                    }
                  />
                );
              })}
              {visible.length === 0 ? <Empty text={t("shop.empty")} /> : null}
            </CardGrid>
          )}
          <Pagination page={current} pages={pages} onChange={setPage} labels={{ prev: t("block.prev"), next: t("block.next") }} />
        </section>

        <aside className="shop__side">
          {/* 检视栏（slay_command_ui.py:365-375）：只在宽屏出现，CSS 控制 display。 */}
          <div className="shop__inspect sc2-panel">
            <Icon name={selected?.icon ?? null} size={72} />
            <h2 className="shop__inspectTitle">{selected ? (selected.title ?? selected.name) : t("shop.inspect.emptyTitle")}</h2>
            <p className="shop__inspectText">
              {selected
                ? (selected.description || t("shop.inspect.applied"))
                : t("shop.inspect.emptyText")}
            </p>
            {selected && selectedPrice ? (
              <p className="shop__inspectFoot">
                {t("shop.inspect.price")}
                {selectedPrice.before !== null ? <s className="shop__strike">{selectedPrice.before}</s> : null}
                {selectedPrice.before !== null ? " " : null}
                {selectedPrice.now}{t("shop.creditsSuffix")}
                {selected.eligible === false && selected.status ? " · " + selected.status : ""}
              </p>
            ) : null}
            {related.length ? (
              <>
                <h3 className="shop__techTitle">{L("相关科技", "Related Technology")}</h3>
                <div className="shop__tech" role="group" aria-label={L("相关科技", "Related Technology")}>
                  {related.map((tech) => (
                    // 点一条发 event_detail：键是 item:<AP 物品名>（event_copy.py:12-16）。
                    <button
                      key={tech.key}
                      type="button"
                      className="shop__tech-icon"
                      onClick={() => send({ action: "event_detail", key: tech.key })}
                      {...tip.bind(techTip(tech))}
                    >
                      <Icon name={tech.icon ?? null} size={40} />
                    </button>
                  ))}
                </div>
              </>
            ) : null}
          </div>

          {/* 服务区：REFRESH / EXPAND 在 Kivy 里是普通卡片（RelicCard 的形状），这里沿用同一套 dp。 */}
          <section className="shop__services sc2-panel">
            <h2 className="shop__servicesTitle">{t("shop.service.title")}</h2>
            {services.map((s) => (
              <div className="shop__service sc2-panel" key={s.key}>
                <div className="shop__serviceHead">
                  <Icon name={s.icon} size={38} />
                  <b className="shop__serviceName">{s.title}</b>
                </div>
                <span className="shop__serviceHint">{s.hint}</span>
                <Button className="shop__serviceBuy" disabled={s.disabled} title={s.reason} onClick={s.run}>
                  {s.label}
                </Button>
              </div>
            ))}
            {removeOptions.length > 0 || discardOptions.length > 0 ? (
              <div className="shop__sell">
                <h3 className="shop__sellTitle">{t("shop.sell.title")}</h3>
                {/* Kivy 的移除入口是商店里的一件商品，点开 open_unit_removal 弹窗（:398-399）。 */}
                {removeOptions.length > 0 ? (
                  <Button className="shop__serviceBuy" disabled={locked} onClick={() => setRemoval(true)}>
                    {t("shop.sell.removeLabel")}
                  </Button>
                ) : null}
                {discardOptions.map((option) => (
                  <div className="shop__service sc2-panel" key={option.token}>
                    <div className="shop__serviceHead">
                      <b className="shop__serviceName">{option.name}</b>
                    </div>
                    <span className="shop__serviceHint">{t("shop.sell.discardHint")}</span>
                    <Button
                      className="shop__serviceBuy"
                      disabled={locked}
                      onClick={() => send({ action: "shop_service", token: option.token })}
                    >
                      {t("shop.sell.discardLabel")}
                    </Button>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
        </aside>
      </div>

      {/* 页脚：Kivy 的 :376-378，商店那句提示是空串，左边留空。 */}
      <footer className="shop__footer">
        <span className="shop__footerText" />
        <Button className="shop__back" onClick={() => closePanel("shop")}>
          {L("返回航线", "Back to Route")}
        </Button>
      </footer>

      {/* 窄屏详情弹窗（slay_command_ui.py:462-478）：正文 + 相关科技 + 关闭 34。 */}
      {detailRow ? (
        <Sheet onClose={() => setDetail(null)} label={detailRow.title ?? detailRow.name}>
          <div className="shop__detail sc2-panel">
            <Icon name={detailRow.icon ?? null} size={72} />
            <h2 className="shop__detailTitle">{detailRow.title ?? detailRow.name}</h2>
            <div className="shop__detailBody slay-scroll">
              <p className="shop__inspectText">{detailRow.description || t("shop.inspect.applied")}</p>
              {detailRelated.length ? (
                <div className="shop__tech" role="group" aria-label={L("相关科技", "Related Technology")}>
                  {detailRelated.map((tech) => (
                    <button
                      key={tech.key}
                      type="button"
                      className="shop__tech-icon"
                      onClick={() => send({ action: "event_detail", key: tech.key })}
                      {...tip.bind(techTip(tech))}
                    >
                      <Icon name={tech.icon ?? null} size={40} />
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
            <Button className="shop__detailClose" onClick={() => setDetail(null)}>{L("关闭", "Close")}</Button>
          </div>
        </Sheet>
      ) : null}

      {/* 移除兵种弹窗（open_unit_removal，slay_command_ui.py:661-699）。 */}
      {removal && removeOptions.length > 0 ? (
        <Sheet onClose={() => setRemoval(false)} label={L("移除背包兵种", "Remove unit type")}>
          <div className="shop__removal sc2-panel">
            <h2 className="shop__removalHead">
              {t("shop.credits")}{frame.credits}
              {typeof removeCost === "number" ? t("shop.sell.removeCostPrefix") + removeCost : ""}
            </h2>
            <p className="shop__removalNote">{L("移除一种背包兵种，保留已购买的相关科技。", "Remove one owned unit type. Purchased technologies are retained.")}</p>
            <div className="shop__removalList slay-scroll">
              {removeOptions.map((option) => (
                <div className="shop__removalRow sc2-panel" key={option.token}>
                  <span className="shop__removalName">{option.name}</span>
                  <Button
                    className="shop__removeBtn"
                    disabled={locked || (typeof removeCost === "number" && frame.credits < removeCost)}
                    onClick={() => {
                      send({ action: "shop_service", token: option.token });
                      // 报价一次性：发完就关，帧回来后这一行已经不在了（app/shop.py:256-260）。
                      setRemoval(false);
                    }}
                  >
                    {(L("移除 · ", "Remove · ")) + (typeof removeCost === "number" ? removeCost : "")}
                  </Button>
                </div>
              ))}
            </div>
            <Button className="shop__removalBack" onClick={() => setRemoval(false)}>{L("返回", "Back")}</Button>
          </div>
        </Sheet>
      ) : null}

      {tip.card}
    </div>
  );
}
