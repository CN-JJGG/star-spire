import { useMemo, useState } from "react";
import type { ShopFrame, ShopRelatedTech, ShopRow } from "../../protocol/events";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, Tabs, qualityOf } from "../../ui/blocks";
import { useTip } from "../route/Tip";
import { t, useLang } from "../../i18n";
import "./shop.css";

/**
 * 商店 —— 移植 slay_command_ui.CardConsole + open_console(manager, shop=True)。
 * 照抄的数值：页签高 42、卡片行高 205、卡片内边距 10 / 间距 5、头图 38、
 * 标题 15、正文 13、操作行 35、「详情」占 24%、侧栏 170、检视栏 240、
 * 搜索框 40、翻页行 37、页内边距 8 / 间距 8；分类文案「军需品」「当前分类暂无军需品。」
 * 卡片 / 网格 / 分页 / 搜索框 / 战斗锁提示 / 空态 / 分类页签走 ui/blocks（与仓库同一套实现，
 * 对应 Kivy 的 CardConsole 共享类）。
 * 不等价：卡片描边与面板是 canvas 的 Color+Line+Rectangle，这里用 CSS 边框；
 * 窄屏的详情弹窗（Popup .76×.72）未移植，改为右侧检视栏。
 * 文案：走 i18n 词条；Kivy 的购买按钮硬编码英文（"Buy - 120 cr"），此处按 zhCN 的 lang() 写「购买 · 120 军费」。
 * 条目名/描述/分类名是后端帧字段，不进词条表（docs/i18n.md §7）。
 *
 * 分类页签：帧 shop.sections（shop.py snapshot 按 s.shop_sections 发，names 是行上的机器键）；
 * 页签与卡片用同一个键（keyOf：itemId，老 fixture 回退 name）配对，缺失时退回「军需品」单分组。
 *
 * 服务（移植 slay_adventure_shop.install() 挂在「商店」分类下的两项 ITEMS 与 price()）：
 *   REFRESH（shop::refresh）——「刷新商品」，描述「花费250军费刷新商品。」，
 *     价格与可用性只读帧字段：refreshPrice / canRefresh / refreshToken / credits / running。
 *   EXPAND（shop::slots）——「扩展商店槽位」，即花军费买断一个商品栏位，
 *     描述「每类商品增加一个栏位。售价750军费起，每次购买后增加500军费。」，
 *     价格 750+500×已买次数（price()）；帧里没有次数时按首发价 750。
 *   冒险模式下 shop.py 的 snapshot 会发 shop::slots 行，按钮用它给的 token / price / eligible；
 *   REFRESH 走 refreshPrice / canRefresh / refreshToken，不发 rows 行。
 * 折扣：帧 shop.sale 为真（或行上带 sale）时，卡片价格显示划线原价 + 现价
 *   （Kivy RelicCard 的 sale 分支：绿色描边 + 「限时折扣」，价格由 gear_price 折成 (原价+1)//2）。
 * 相关科技：Kivy 在检视栏里建 technology_grid（slay_command_ui.py:506-511，46px 图标 + tooltip，
 * tooltip 正文见同文件 :123-125 的 title+状态+description）。这里读行的 related[]（shop.py:110-113
 * 发的 key/name/description/owned/icon），用 ../route/Tip 的 markup 卡片显示；点一条发
 * event_detail（键就是 event_copy.py:12-16 的 item:<AP 物品名>）。
 *
 * 视图切换（slay_command_ui.py:337 的 view_button、:480-486 的 toggle_view、:587-658 的
 * render / render_overview）：按钮文案照 :591（列表态显示「切换为卡牌」），列表 36 条/页（:450），
 * 列表态隐藏分类页签（:437-438）与检视栏（:432-435），正文按分类分组、标题「全部分类」（:627），
 * 行是 compact 的 RelicRow（图标 38 + 标题 + 预览 + 购买，:281-317；compact 不带「详情」）。
 * 不等价：Kivy 把分组摊进若干列（按种族挑列，:639-644），这里按分类顺序单列排；服务区不随视图隐藏。
 * 卡片信息行：metadata 用帧里的 group（Kivy 的 tr(category)，:256-261），再加两段原样文字 ——
 * 行的 holding 是 Kivy holding_text(entry) 的产出（slay_command_ui.py:219-222：等级：N / 持有 ×N /
 * 已获得 / 未获得），origin 是 origin_text(entry) 的产出（:224-230：「来源：军需品 N · 商店 M」）。
 * 规则不在这里重算：shop.py:20-54 的 holding_text / origin_text 是 Kivy 那份的原样移植
 * （web/tests/test_fields_l2.py 的 ShopHoldingText 用真 shop.py 帧比对真 Kivy 函数）。
 * 房间图标：冒险模式在标题左侧加 38px 的商人图标（slay_command_ui.py:332-334 →
 * slay_room_ui.ROOMS['merchant'][2] 的 btn-tips-mercenary.png）。
 */
const PAGE = 8; // CardConsole.page_size 的卡牌视图（slay_command_ui.py:326）
/** 列表视图每页条数：resize() 的 overview 分支 page_size=36（slay_command_ui.py:450）。 */
const PAGE_LIST = 36;
/** slay_adventure_shop.ITEMS：商店分类下的两项服务，不占卡牌格。 */
const SERVICE_NAMES = ["shop::refresh", "shop::slots"];

/** 行键：后端 rows[].name 是显示名，机器键在 itemId（shop.py snapshot）；老 fixture 只有 name。 */
function keyOf(row: ShopRow): string {
  return row.itemId ?? row.name;
}

/** 行上可能带的折扣字段（Kivy 的 entry['sale']）；协议里还没有，给了就用。 */
interface SaleRow extends ShopRow {
  sale?: boolean;
  originalPrice?: number;
}

/** shop.py snapshot 的锁定字段（第 109-115 行）：协议类型还没收，按实际帧读。 */
interface LockRow extends ShopRow {
  canLock?: boolean;
  locked?: boolean;
}

/** 服务报价：Shop.snapshot 的 removeOptions / discardOptions（shop.py 第 116-147 行）。 */
interface ServiceQuote {
  token: string;
  name: string;
}
interface ServiceFrame extends ShopFrame {
  removeOptions?: ServiceQuote[];
  discardOptions?: ServiceQuote[];
  removePrice?: number;
}

/** 折扣价：Kivy gear_price 在 sale 时返回 (原价+1)//2，所以原价≈2×现价。 */
function pricing(row: ShopRow, onSale: boolean): { now: number; before: number | null } {
  const now = row.price ?? 0;
  if (!onSale && (row as SaleRow).sale !== true) return { now, before: null };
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
  disabled: boolean;
  reason?: string;
  run: () => void;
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
  const [view, setView] = useState<"cards" | "list">("cards");
  const tip = useTip();

  const sections = useMemo(
    () => (frame?.sections?.length ? frame.sections : [{ title: "", names: (frame?.rows ?? []).map(keyOf) }]),
    [frame],
  );
  const byName = useMemo(
    () => new Map<string, ShopRow>((frame?.rows ?? []).map((r) => [keyOf(r), r] as [string, ShopRow])),
    [frame],
  );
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
  // 列表视图的分组：按分类把本页的条目分开（render_overview :640-654）。
  const pageNames = new Set(visible);
  const groups = sections
    .map((section) => ({ title: section.title, rows: section.names.filter((n) => pageNames.has(n)) }))
    .filter((group) => group.rows.length > 0);
  // slay_command_ui.py:331 把 slay_expedition.enabled 导入成 adventure_mode，:332/:335 用它决定
  // 商店图标与标题（「商店」/「军需补给」）。enabled 是 game_mode == MODE，MODE='expedition'
  // （slay_expedition.py:11/:268-269），不是 game_mode 的 "adventure"（标准模式）；帧里的
  // adventureMode 就是同一个布尔（session.py 的 route emit 用 adventure=expedition.enabled(ctx)）。
  const adventure = session.route?.adventureMode === true;

  // 服务：帧里出现 shop::slots 时按它的报价，否则按 price(EXPAND) 的首发价（750 + 500×已买次数）。
  const slotRow = (frame.rows ?? []).find((r) => keyOf(r) === "shop::slots");
  const extra = frame as ShopFrame & { slots?: number; slotsPrice?: number };
  const slotPrice = slotRow?.price ?? extra.slotsPrice ?? 750 + 500 * (extra.slots ?? 0);
  const services: ShopService[] = [
    {
      key: "refresh",
      // slay_adventure_shop.py:208 titles[REFRESH]=('Refresh shop','刷新')
      title: t("shop.service.refresh"),
      hint: t("shop.service.refreshHint"),
      label: t("shop.service.refreshLabel") + frame.refreshPrice + t("shop.creditsSuffix"),
      disabled: locked || !frame.canRefresh,
      reason: frame.canRefresh ? undefined : t("shop.service.refreshReason"),
      run: () => send({ action: "reroll_shop", token: frame.refreshToken }),
    },
    {
      key: "slots",
      title: t("shop.service.slots"),
      hint: t("shop.service.slotsHint"),
      label: t("shop.service.slotsLabel") + slotPrice + t("shop.creditsSuffix"),
      disabled: locked || !slotRow?.token || slotRow.eligible === false || frame.credits < slotPrice,
      reason: slotRow?.token ? undefined : t("shop.service.slotsReason"),
      run: () => { if (slotRow?.token) send({ action: "buy", token: slotRow.token }); },
    },
  ];

  const selectedPrice = selected ? pricing(selected, frame.sale === true) : null;
  const related = selected?.related ?? [];
  /** slay_command_ui.py:123-125：名称加粗 + 已拥有状态 + 说明（顺序同 Kivy 的 title/status/description）。 */
  const techTip = (tech: ShopRelatedTech) => (
    <>
      <b>{tech.name}</b>
      {tech.owned ? t("shell.owned") : ""}
      {tech.description ? `\n${tech.description}` : ""}
    </>
  );

  // 移除 / 丢弃服务：token 是 snapshot 里一次性报价，Shop.service(token) 用后即废（shop.py:200-218）。
  const serviceFrame = frame as ServiceFrame;
  const sellOptions = [
    ...(serviceFrame.removeOptions ?? []).map((quote) => ({ ...quote, hint: t("shop.sell.removeHint"), label: t("shop.sell.removeLabel") })),
    ...(serviceFrame.discardOptions ?? []).map((quote) => ({ ...quote, hint: t("shop.sell.discardHint"), label: t("shop.sell.discardLabel") })),
  ];

  return (
    <div className="shop">
      <div className="shop__top panel">
        {/* slay_command_ui.py:332-334：冒险模式在标题左侧放 38px 商人房间图标。 */}
        {adventure ? <Icon name="btn-tips-mercenary.png" size={38} /> : null}
        <h1 className="shop__title">{adventure ? t("shop.titleShop") : t("shop.titleSupplies")}</h1>
        <span className="shop__credits">{t("shop.credits")}{frame.credits}</span>
        {/* view_button：Kivy 宽 145（:337），切换后 page 归零（toggle_view :480-486）。 */}
        <Button className="shop__view" onClick={() => { setView(list ? "cards" : "list"); setPage(0); }}>
          {list ? L("切换为卡牌", "Show Cards") : L("切换为列表", "Show List")}
        </Button>
      </div>

      <SearchField
        value={query}
        onChange={(next) => { setQuery(next); setPage(0); }}
        placeholder={t("shop.search")}
      />

      {locked ? <LockBanner text={t("shop.lockBanner")} /> : null}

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
            {list ? L("全部分类", "All Categories") : (activeTab?.title || t("shop.defaultSection"))}
          </h2>
          {list ? (
            /* render_overview：按分类分组、compact 行（slay_command_ui.py:619-658）。 */
            <div className="shop__list slay-scroll">
              {groups.map((group) => (
                <section className="shop__group" key={group.title}>
                  <h3 className="shop__groupTitle">{group.title || t("shop.defaultSection")}</h3>
                  {group.rows.map((n) => {
                    const row = byName.get(n);
                    if (!row) return null;
                    const price = pricing(row, frame.sale === true);
                    return (
                      <div className="shop__row" key={n}>
                        <Icon name={row.icon ?? null} size={38} />
                        <div className="shop__rowText">
                          <b className="shop__rowTitle">{row.title ?? row.name}</b>
                          <span className="shop__rowDesc">{preview(row.description)}</span>
                          <span className="shop__rowMeta">
                            {row.group ?? row.category ?? ""}
                            {row.holding ? <em className="shop__holding">{row.holding}</em> : null}
                            {row.origin ? <span className="shop__origin">{row.origin}</span> : null}
                            {price.before !== null ? <em className="shop__sale">{t("shop.sale")}</em> : null}
                          </span>
                        </div>
                        <Button
                          className="shop__rowBuy"
                          title={row.eligible === false ? (row.status ?? undefined) : undefined}
                          disabled={locked || row.eligible === false || frame.credits < price.now}
                          onClick={() => { if (row.token) send({ action: "buy", token: row.token }); }}
                        >
                          {t("shop.buyPrefix")}
                          {price.before !== null ? <s className="shop__strike">{price.before}</s> : null}
                          {price.before !== null ? " " : null}
                          {price.now}{t("shop.creditsSuffix")}
                        </Button>
                      </div>
                    );
                  })}
                </section>
              ))}
              {visible.length === 0 ? <Empty text={t("shop.empty")} /> : null}
            </div>
          ) : (
          <CardGrid>
            {visible.map((n) => {
              const row = byName.get(n);
              if (!row) return null;
              const price = pricing(row, frame.sale === true);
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
                      {price.before !== null ? <em className="shop__sale">{t("shop.sale")}</em> : null}
                    </>
                  }
                  actions={
                    <>
                      <Button variant="link" className="shop__detail" onClick={() => setPicked(n)}>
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
                        onClick={() => {
                          if (row.token) send({ action: "buy", token: row.token });
                        }}
                      >
                        {t("shop.buyPrefix")}
                        {price.before !== null ? <s className="shop__strike">{price.before}</s> : null}
                        {price.before !== null ? " " : null}
                        {price.now}{t("shop.creditsSuffix")}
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
          {/* 列表视图撤掉检视栏（slay_command_ui.py:432-435）；服务区保留，否则刷新/扩展没有入口。 */}
          {list ? null : (
          <div className="shop__inspect panel">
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
              <div className="shop__tech" role="group" aria-label={t("shop.details")}>
                {related.map((tech) => (
                  // 点一条发 event_detail：键是 item:<AP 物品名>（event_copy.py:12-16）。
                  <button
                    key={tech.key}
                    type="button"
                    className="shop__tech-icon"
                    onClick={() => send({ action: "event_detail", key: tech.key })}
                    {...tip.bind(techTip(tech))}
                  >
                    <Icon name={tech.icon ?? null} size={30} />
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          )}

          <section className="shop__services panel">
            <h2 className="shop__servicesTitle">{t("shop.service.title")}</h2>
            {services.map((s) => (
              <div className="shop__service" key={s.key}>
                <div className="shop__serviceText">
                  <b className="shop__serviceName">{s.title}</b>
                  <span className="shop__serviceHint">{s.hint}</span>
                </div>
                <Button className="shop__serviceBuy" disabled={s.disabled} title={s.reason} onClick={s.run}>
                  {s.label}
                </Button>
              </div>
            ))}
            {sellOptions.length > 0 ? (
              <div className="shop__sell">
                <h3 className="shop__serviceName">{t("shop.sell.title")}</h3>
                <span className="shop__serviceHint">
                  {typeof serviceFrame.removePrice === "number" ? t("shop.sell.removeCostPrefix") + serviceFrame.removePrice + t("shop.sell.removeCostSuffix") : ""}
                  {t("shop.sell.note")}
                </span>
                {sellOptions.map((option) => (
                  <div className="shop__service" key={option.token}>
                    <div className="shop__serviceText">
                      <b className="shop__serviceName">{option.name}</b>
                      <span className="shop__serviceHint">{option.hint}</span>
                    </div>
                    <Button
                      className="shop__serviceBuy"
                      disabled={locked}
                      onClick={() => send({ action: "shop_service", token: option.token })}
                    >
                      {option.label}
                    </Button>
                  </div>
                ))}
              </div>
            ) : null}
          </section>
        </aside>
      </div>
      {tip.card}
    </div>
  );
}
