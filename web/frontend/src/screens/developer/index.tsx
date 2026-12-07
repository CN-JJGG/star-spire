import { useState } from "react";
import type {
  DeveloperBattleRow,
  DeveloperEventRow,
  DeveloperShopFrame,
  DeveloperShopRow,
} from "../../protocol/events";
import { t, useLang } from "../../i18n";
import { fill } from "../facility/parts";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, Tabs, qualityOf } from "../../ui/blocks";
import type { Quality } from "../../ui/blocks";
import "./developer.css";

/**
 * 开发者房间 —— 三页：开发者商店 / 开发者事件 / 试玩。
 *
 * 商店页逐条对照 slay_command_ui.CardConsole（构造 :325-375、resize :430-452）：
 * 顶部行 40（标题 20 + 右侧计数 + 145 宽按钮）、搜索框 40、三栏（侧栏 150 / 中栏 / 检视栏 240，间距 14）、
 * 中栏「区段标题 30 / 卡片网格 / 翻页行 37」、卡片行高 205（正文按 :256 的 80 字截断，
 * 操作行「详情」占 24%、购买按钮吃剩下的）、检视栏内边距 14 / 间距 10 / 标题 16 / 正文 13 muted。
 * 分类按钮即 Kivy 侧栏的 control(...)（:346-349），但 Kivy 每条写「分类  条目数」；
 * developer_page 帧只发当前页的行与匹配总数（app/shop.py:206-240），拿不到各分类计数，页签只写分类名。
 *
 * 数据来自两处：
 *   - developer_shop 帧（web/backend/slay_web/actions/shop.py:6-17 ← app/shop.py:206 的 developer_page）
 *   - route 帧的 developerEvents / developerBattles（app/session.py:139 / :357）
 *
 * 开发者事件与试玩在 Kivy 客户端没有界面（全仓搜「开发者事件」只有后端 slay_developer_events.py；
 * slay_free_select.py 只提供目录与 --developer-play 子进程），所以这两页只沿用商店页的度量与控件，
 * 不虚构一份 Kivy 布局。
 *
 * 契约（本轮不改后端，按后端实际读的字段发）：
 *   start_developer_event 读 option（actions/battle.py:98）、developer_play 读 mission + windowed（:89）、
 *   developer_shop / developer_buy 读 query / group / page（actions/shop.py:16）；购买后要回同一页，必须带齐后三个。
 *   protocol/actions.ts 的 developer_shop 还没有 group 字段，这里照旧做一次窄类型转换（建议在
 *   protocol/actions.ts:45 给 developer_shop / developer_buy 补上 group?: string）。
 */
const sendDev = send as unknown as (action: Record<string, unknown>) => void;

const ALL = "全部";

/**
 * 分类 = app/shop.py:216-221 的 kind 字符串，后端按它过滤（group 参数），键必须原样发回，
 * 所以 id 永远是中文、只有显示名跟着 lang 走 —— 英文界面里不能再出现这六个中文分类名。
 */
const GROUPS = [
  { id: ALL, zh: "全部", en: "All" },
  { id: "遗物", zh: "遗物", en: "Relics" },
  { id: "消耗品", zh: "消耗品", en: "Consumables" },
  { id: "效果", zh: "效果", en: "Effects" },
  { id: "组合", zh: "组合", en: "Bundles" },
  { id: "单位与建筑", zh: "单位与建筑", en: "Units & structures" },
  { id: "科技", zh: "科技", en: "Technology" },
] as const;

/** 品质：slay_item_quality.py:4-14 的 QUALITIES（帧里的 quality 是 grade 的整数）。 */
const GRADES: Record<number, { tier: Quality; zh: string; en: string }> = {
  0: { tier: "rare", zh: "初始", en: "Initial" },
  1: { tier: "common", zh: "普通", en: "Common" },
  2: { tier: "common", zh: "精良", en: "Uncommon" },
  3: { tier: "rare", zh: "稀有", en: "Rare" },
  4: { tier: "epic", zh: "史诗", en: "Epic" },
  5: { tier: "legendary", zh: "传说", en: "Legendary" },
  6: { tier: "rare", zh: "单位遗物", en: "Unit relic" },
  7: { tier: "epic", zh: "事件遗物", en: "Event relic" },
  8: { tier: "legendary", zh: "指挥官遗物", en: "Commander relic" },
};

/** app/inventory.py:6-10 的 item_visuals 发的是整数 grade；老 fixture 发的是小写档位名。 */
function gradeOf(row: DeveloperShopRow): { tier: Quality; zh: string; en: string } | undefined {
  const raw = (row as { quality?: unknown }).quality;
  return typeof raw === "number" ? GRADES[raw] : undefined;
}

/** 分类显示名；后端将来加新分类时原样显示，不吞掉。 */
function groupLabel(id: string, L: (zh: string, en: string) => string): string {
  const group = GROUPS.find((item) => item.id === id);
  return group ? L(group.zh, group.en) : id;
}

/** RelicCard 的正文预览：desc[:80] + '…'（slay_command_ui.py:256-257）。 */
function preview(text?: string): string {
  const value = text ?? "";
  return value.length > 80 ? value.slice(0, 80) + "…" : value;
}

type Tab = "shop" | "events" | "battles";

export function Developer() {
  const lang = useLang(); // 订阅语言：setLang 之后本屏重渲染。
  // 分类与品质的显示名仍是内联双语（C 类数据表），其余文案走 i18n 词条。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const { developerShop, route } = useSession();
  const frame = developerShop as DeveloperShopFrame | null;
  // 商店是本屏入口（设置页的「开发者商店」按钮发 developer_shop 帧才挂起这个面板），所以默认落在商店页。
  const [tab, setTab] = useState<Tab>("shop");
  const [draft, setDraft] = useState("");
  const [filter, setFilter] = useState({ query: "", group: ALL });
  const [picked, setPicked] = useState<string | null>(null);

  const events = (route?.developerEvents ?? []) as DeveloperEventRow[];
  const battles = (route?.developerBattles ?? []) as DeveloperBattleRow[];
  const rows = frame?.rows ?? [];
  const running = Boolean(route?.running);
  const page = frame?.page ?? 0;
  // Kivy 每次 render 都把检视栏对到本页第一条（slay_command_ui.py:612）；取不到选中项时同样退回第一条。
  const shown = rows.find((row) => row.token === picked) ?? rows[0] ?? null;
  const grade = shown ? gradeOf(shown) : undefined;

  const openShop = (query: string, group: string, next: number) => {
    setFilter({ query, group });
    setPicked(null);
    sendDev({ action: "developer_shop", request: "screen", query, group, page: next });
  };
  const buy = (token: string) => sendDev({
    action: "developer_buy", request: "buy", token,
    query: filter.query, group: filter.group, page,
  });
  const cost = (row: DeveloperShopRow) => {
    const price = row.price ?? 0;
    if (row.eligible === false) return t("developer.unavailable");
    return price > 0 ? fill(t("developer.credits"), price) : t("developer.free");
  };

  return (
    <div className="dev">
      {/* 顶部行：slay_command_ui.py:333-339 —— 高 40、间距 10、标题 20、右侧 credit 标签、按钮宽 145 */}
      <div className="dev__top">
        <h1 className="dev__title">{t("developer.title")}</h1>
        {/* 右上角是 Kivy 商店控制台的 credit 标签（client_gui.py:2676 的 "Credits: {balance}"） */}
        <span className="dev__status">
          {route ? fill(t("developer.creditsLabel"), route.credits) : ""}
        </span>
        <Button className="dev__refresh" onClick={() => openShop(filter.query, filter.group, page)}>
          {t("developer.refresh")}
        </Button>
      </div>
      {running ? (
        <LockBanner text={t("developer.locked")} />
      ) : null}
      <Tabs
        horizontal
        className="dev__tabs"
        label={t("developer.pages")}
        items={[
          { id: "shop", label: t("developer.shop") },
          { id: "events", label: t("developer.events"), meta: String(events.length) },
          { id: "battles", label: t("developer.battles"), meta: String(battles.length) },
        ]}
        active={tab}
        onChange={(id) => setTab(id as Tab)}
      />

      {tab === "shop" ? (
        <div className="dev__page">
          {/* 搜索框：slay_command_ui.py:340-345 的 TextInput（高 40）。Kivy 边打边过滤，
              这里必须问后端（developer_page 的 query），所以多一个提交按钮，回车等价。 */}
          <form
            className="dev__search"
            onSubmit={(event) => { event.preventDefault(); openShop(draft, filter.group, 0); }}
          >
            <SearchField
              className="dev__field"
              value={draft}
              onChange={setDraft}
              placeholder={t("developer.searchPlaceholder")}
              ariaLabel={t("developer.shopSearchLabel")}
            />
            <Button type="submit">{t("developer.search")}</Button>
          </form>

          <div className="dev__console">
            <Tabs
              vertical
              className="dev__sidebar"
              label={t("block.label")}
              items={GROUPS.map((group) => ({ id: group.id, label: L(group.zh, group.en) }))}
              active={filter.group}
              onChange={(id) => openShop(filter.query, id, 0)}
            />
            <section className="dev__center">
              <h2 className="sc2-heading dev__heading">
                {groupLabel(filter.group, L)}<span className="dev__count">{frame?.total ?? 0}</span>
              </h2>
              <CardGrid className="dev__grid">
                {rows.map((row) => (
                  <Card
                    key={row.token || row.name}
                    quality={gradeOf(row)?.tier ?? qualityOf(row)}
                    icon={<Icon name={row.icon ?? null} size={38} alt="" />}
                    title={row.name}
                    desc={preview(row.description)}
                    meta={groupLabel(row.category, L)}
                    actions={
                      <>
                        <Button
                          className="dev__detail"
                          aria-label={fill(t("developer.detailsLabel"), row.name)}
                          onClick={() => setPicked(row.token)}
                        >
                          {t("developer.details")}
                        </Button>
                        <Button
                          variant="primary"
                          disabled={running || row.eligible === false || !row.token}
                          aria-label={fill(t("developer.buyLabel"), row.name)}
                          onClick={() => buy(row.token)}
                        >
                          {cost(row)}
                        </Button>
                      </>
                    }
                  />
                ))}
                {rows.length === 0 ? (
                  <Empty text={t("developer.emptyShop")} />
                ) : null}
              </CardGrid>
              <Pagination
                page={page}
                pages={frame?.pages ?? 1}
                onChange={(next) => openShop(filter.query, filter.group, next)}
                labels={{ prev: L("上一页", "Previous"), next: L("下一页", "Next") }}
              />
            </section>
            {/* 检视栏：slay_command_ui.py:364-372 —— 图标 72、标题 16/高 48、正文 13 muted、内边距 14、间距 10 */}
            <aside className="dev__inspect sc2-panel" aria-live="polite">
              {shown ? (
                <>
                  <Icon name={shown.icon ?? null} size={72} alt="" />
                  <p className="dev__inspectTitle">{shown.name}</p>
                  {grade ? <p className="dev__inspectGrade">{L(grade.zh, grade.en)}</p> : null}
                  <p className="dev__inspectText">
                    {shown.description || t("developer.noDescription")}
                  </p>
                </>
              ) : (
                <p className="dev__inspectHint">{t("developer.selectItem")}</p>
              )}
            </aside>
          </div>
        </div>
      ) : null}

      {tab === "events" ? (
        <div className="dev__page">
          <h2 className="sc2-heading dev__heading">
            {t("developer.events")}<span className="dev__count">{events.length}</span>
          </h2>
          <div className="dev__list slay-scroll">
            {events.map((event) => (
              <Card
                key={event.id}
                layout="stack"
                title={event.title}
                meta={event.id}
                actions={
                  <Button
                    variant="primary"
                    disabled={running}
                    aria-label={fill(t("developer.startEventLabel"), event.title)}
                    onClick={() => send({ action: "start_developer_event", option: event.id })}
                  >
                    {t("developer.startEvent")}
                  </Button>
                }
              />
            ))}
            {events.length === 0 ? (
              <Empty text={t("developer.emptyEvents")} />
            ) : null}
          </div>
        </div>
      ) : null}

      {tab === "battles" ? (
        <div className="dev__page">
          <h2 className="sc2-heading dev__heading">
            {t("developer.battles")}<span className="dev__count">{battles.length}</span>
          </h2>
          <div className="dev__list slay-scroll">
            {battles.map((battle) => (
              <Card
                key={battle.id}
                layout="stack"
                title={battle.title}
                meta={battle.race}
                actions={
                  <Button
                    disabled={running}
                    aria-label={fill(t("developer.windowedPlayLabel"), battle.title)}
                    onClick={() => send({ action: "developer_play", mission: battle.id, windowed: true })}
                  >
                    {t("developer.windowedPlay")}
                  </Button>
                }
              />
            ))}
            {battles.length === 0 ? (
              <Empty text={t("developer.emptyBattles")} />
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
