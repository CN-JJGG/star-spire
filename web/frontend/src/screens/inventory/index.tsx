import { useMemo, useState } from "react";
import type { ShopFrame, ShopRow } from "../../protocol/events";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { Card, CardGrid, Empty, LockBanner, Pagination, SearchField, qualityOf } from "../../ui/blocks";
import { Sheet } from "../../ui/Sheet";
import { GearArchive } from "./GearArchive";
import { takeGear } from "./focus";
import { t, useLang } from "../../i18n";
import "./inventory.css";

/**
 * 仓库 —— 移植 slay_command_ui.CardConsole + open_console(manager, shop=False)。
 * 卡片/网格/分页/搜索框改用 ui/blocks（与商店同一套实现，对应 Kivy 的 CardConsole 共享类）。
 * 动作：消耗品 → use_material，丢弃 → discard_material，两者都带后端 token。
 * 不等价：卡片描边用 CSS 边框替代 canvas。
 * 文案走 i18n；条目名/描述仍是后端帧字段，不进词条表（docs/i18n.md §7）。
 * TODO(protocol): summary 未进 ShopFrame 类型；row.status 需区分「立即使用 / 为下一关准备」。
 * 分解：Kivy slay_command_ui.py:546-548 的条件由后端算成行的 salvage（actions/inventory.py），
 * 确认框照 :558-584 的两段文案；成败与结果文案都由 slay_dehaka_genetics.salvage 判定，走 notice。
 */
const PAGE = 8;

/** 截图/QA 深链：?panel=gear 直接开装备档案，?panel=gear-detail 再展开第一条详情（shot.py --panel …）。 */
const PANEL = new URLSearchParams(location.search).get("panel");

function preview(text: string | undefined): string {
  const s = text ?? "";
  return s.length > 80 ? s.slice(0, 80) + "…" : s;
}

export function Inventory() {
  useLang(); // 订阅语言：setLang 之后本屏重渲染。
  const { inventory: frame, route } = useSession();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  // HUD 格子点的那一件（Kivy 的格子在 on_release 里直接开 gear_details）：面板一挂上就展开档案与详情。
  const [focus] = useState(takeGear);
  const [archiveOpen, setArchiveOpen] = useState(PANEL === "gear" || PANEL === "gear-detail" || focus !== null);
  // 分解确认框：非 null 时挂着 Kivy slay_command_ui.py:558-584 那份确认。
  const [salvaging, setSalvaging] = useState<ShopRow | null>(null);

  const rows = useMemo(() => frame?.rows ?? [], [frame]);
  const q = query.trim().toLocaleLowerCase();
  const names = rows.filter(
    (r) => !q || ((r.title ?? "") + " " + (r.description ?? "") + " " + r.name).toLowerCase().includes(q),
  );
  const pages = Math.max(1, Math.ceil(names.length / PAGE));
  const current = Math.min(page, pages - 1);
  const visible = names.slice(current * PAGE, (current + 1) * PAGE);
  const locked = Boolean(frame?.running);

  if (!frame) return <div className="inv inv--waiting">{t("inventory.waiting")}</div>;
  const summary = (frame as ShopFrame & { summary?: string }).summary;
  // 待领取入口：route 帧的 unclaimed 是后端 supply_stored 的计数（session.py:312），
  // 点了发 stored，后端回「待领取物资」choices 帧（actions/inventory.py:12-19）。
  const unclaimed = route?.unclaimed ?? 0;
  // 装备档案：inventory 帧的 archive（后端 actions/inventory.py 的 archive()；旧帧没有这个键）。
  const archive = frame.archive ?? null;
  const closeArchive = () => setArchiveOpen(false);

  return (
    <div className="inv">
      <div className="inv__top panel">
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
      </div>

      <SearchField value={query} onChange={(next) => { setQuery(next); setPage(0); }} placeholder={t("inventory.search")} />

      {locked ? <LockBanner text={t("inventory.lock")} /> : null}

      <CardGrid>
        {visible.map((row) => (
          <Card
            key={row.name}
            quality={qualityOf(row)}
            icon={<Icon name={row.icon ?? null} size={38} />}
            title={row.title ?? row.name}
            desc={preview(row.description)}
            meta={
              <>
                <span className="inv__category">{row.category ?? ""}</span>
                {row.holding ? <em className="inv__holding">{row.holding}</em> : null}
                {row.origin ? <span className="inv__origin">{row.origin}</span> : null}
              </>
            }
            status={row.status}
            actions={
              <>
                <Button
                  variant="primary"
                  disabled={locked || row.eligible === false || !row.token}
                  onClick={() => { if (row.token) send({ action: "use_material", token: row.token }); }}
                >
                  {t("inventory.use")}
                </Button>
                <Button
                  disabled={locked || !row.token}
                  onClick={() => { if (row.token) send({ action: "discard_material", token: row.token }); }}
                >
                  {t("inventory.discard")}
                </Button>
                {row.salvage ? (
                  <Button disabled={locked || !row.token} onClick={() => setSalvaging(row)}>分解</Button>
                ) : null}
              </>
            }
          />
        ))}
        {visible.length === 0 ? <Empty text={t("inventory.empty")} /> : null}
      </CardGrid>

      <Pagination page={current} pages={pages} onChange={setPage} labels={{ prev: t("block.prev"), next: t("block.next") }} />

      {salvaging ? (
        <Sheet onClose={() => setSalvaging(null)} label="分解普通异虫">
          <div style={{ margin: "auto", width: "min(510px, 90vw)", display: "flex", flexDirection: "column", gap: 12, padding: 18, background: "var(--surface)", border: "1px solid var(--edge)" }}>
            <p style={{ margin: 0 }}>{`分解1张${salvaging.title ?? salvaging.name}，获得1件器官，20%概率额外获得1条基因。保留科技升级。`}</p>
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <Button onClick={() => setSalvaging(null)}>取消</Button>
              <Button
                variant="primary"
                onClick={() => {
                  send({ action: "salvage", token: salvaging.token ?? "" });
                  setSalvaging(null);
                }}
              >
                确认分解1张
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
    </div>
  );
}
