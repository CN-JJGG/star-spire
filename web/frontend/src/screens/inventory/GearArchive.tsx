import { useEffect, useMemo, useState } from "react";
import type { GearArchiveFrame, GearEntry } from "../../protocol/events";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card, CardGrid, Empty } from "../../ui/blocks";
import { assetUrl } from "../story/parts";
import "./gear.css";

/**
 * 装备档案 + 遗物/消耗品详情 —— 移植 slay_room_ui.gear_collection(:238-266) 与 gear_details(:192-236)。
 *
 * 数据全由后端 actions/inventory.py 的 archive() 算好（title/description/icon_path/item_color/
 * relic_counter 都是 Kivy 用的同一批函数），本组件只排版：
 * - 页签 = gear() 账本的四个槽（:242 的两句标题 + gear_details :228 的「消耗品」+ inventory.py:34 的「战斗支援」）；
 * - 遗物的四档筛选照 :262（全部/普通遗物/单位遗物/初始遗物）；
 * - 卡片 = reward_card（:123-150）：46 图标 + 右下角计数徽章（:152-163）+ 品质色标题 + 正文 + 详情；
 * - 详情 = gear_details（:192-236）：76 图标、计数徽章、品质色标题、正文、三个动作（准备/禁用恢复/丢弃）。
 * Esc 分层同 Kivy 的两层 Popup：详情开着时 Esc 只关详情（捕获阶段的闸，见下面的 useEffect），档案仍在。
 * 动作与仓库同一套动作名：准备/禁用/恢复发 use_material，丢弃发 discard_material（令牌由后端发）。
 */

const FILTERS: Record<string, (row: GearEntry) => boolean> = {
  all: () => true,
  general: (row) => !row.unitRelic && !row.initialOnly,
  unit: (row) => row.unitRelic,
  initial: (row) => row.initialOnly,
};

export function GearArchive({ archive, running, detail, focus, onClose }: {
  archive: GearArchiveFrame;
  /** 战斗进行中（帧的 running）：动作按钮一律置灰，与仓库页同一把锁。 */
  running: boolean;
  /** 开屏就展开一条详情（截图/QA 的 ?panel=gear-detail 用）。 */
  detail?: boolean;
  /** HUD 格子点的那一件（显示名）：档案一挂上就展开它的详情（Kivy 的格子在 on_release 里直接开 gear_details）。 */
  focus?: string | null;
  onClose: () => void;
}) {
  // route 帧的槽位只有 gear.title 的显示名（session.py:300），档案条目的 title 也是同一个函数，按标题对上。
  const focused = focus ? archive.entries.find((row) => row.title === focus) ?? null : null;
  const [tab, setTab] = useState(focused?.storage ?? archive.tabs[0]?.id ?? "relics");
  const [filter, setFilter] = useState("all");
  const [selected, setSelected] = useState<string | null>(
    focused?.key ?? (detail ? (archive.entries[0]?.key ?? null) : null),
  );
  const rows = useMemo(
    () => archive.entries.filter((row) => row.storage === tab && (FILTERS[filter] ?? FILTERS.all)(row)),
    [archive, tab, filter],
  );
  const entry = selected ? archive.entries.find((row) => row.key === selected) ?? null : null;
  const pick = (id: string) => { setTab(id); setFilter("all"); setSelected(null); };

  // 档案与详情各占一层捕获闸：Esc 先关详情，再关档案；仓库（外层 Sheet）留给下一层。
  // 捕获阶段先吃事件，Sheet 的冒泡处理器就收不到了 —— 与 Choices.tsx:38-50 的 link-nav 同一写法。
  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (entry) setSelected(null);
      else onClose();
    };
    window.addEventListener("keydown", escape, true);
    return () => window.removeEventListener("keydown", escape, true);
  }, [entry, onClose]);

  return (
    <div className="gear">
      <header className="gear__head">
        <h2>{archive.title}</h2>
        <span className="gear__count">{rows.length}</span>
        <Button onClick={onClose}>{archive.labels.close}</Button>
      </header>
      <nav className="gear__tabs" role="tablist" aria-label={archive.title}>
        {archive.tabs.map(({ id, label }) => {
          const count = archive.entries.filter((row) => row.storage === id).length;
          return (
            <Button
              key={id}
              className="gear__tab"
              variant={id === tab ? "primary" : "default"}
              role="tab"
              aria-selected={id === tab}
              tabIndex={id === tab ? 0 : -1}
              onClick={() => pick(id)}
            >
              {label} <span className="gear__tab-count">{count}</span>
            </Button>
          );
        })}
      </nav>
      {tab === "relics" ? (
        <div className="gear__filters" role="group" aria-label={archive.filters[0]?.label}>
          {archive.filters.map(({ id, label }) => (
            <Button
              key={id}
              className="gear__filter"
              variant={id === filter ? "primary" : "default"}
              aria-pressed={id === filter}
              onClick={() => setFilter(id)}
            >
              {label}
            </Button>
          ))}
        </div>
      ) : <div />}
      <CardGrid className="gear__grid">
        {rows.map((row) => (
          <Card
            key={row.key}
            className="gear__card"
            layout="reward"
            icon={
              <span className="gear__ico">
                <img src={assetUrl(row.icon) ?? ""} alt="" />
                {row.counter ? <i className="gear__badge">{row.counter}</i> : null}
              </span>
            }
            title={<span style={{ color: row.color }}>{row.title}</span>}
            desc={<span className="gear__desc">{row.description}</span>}
            status={row.disabled ? archive.labels.disable : undefined}
            selected={entry?.key === row.key}
            onSelect={() => setSelected(row.key)}
          />
        ))}
        {rows.length === 0 ? <Empty text={archive.empty} /> : null}
      </CardGrid>

      {entry ? (
        <div className="gear__veil">
          <section className="gear__detail sc2-panel" role="dialog" aria-modal="true" aria-label={entry.title}>
            <header className="gear__detail-head">
              <span className="gear__ico gear__ico--lg">
                <img src={assetUrl(entry.icon) ?? ""} alt="" />
                {entry.counter ? <i className="gear__badge">{entry.counter}</i> : null}
              </span>
              <h3 style={{ color: entry.color }}>{entry.title}</h3>
              <Button onClick={onClose}>{archive.labels.close}</Button>
            </header>
            <div className="gear__detail-desc">{entry.description}</div>
            <footer className="gear__detail-actions">
              {/* :214-223 准备（剧终置灰并换文案）／:224-231 禁用与恢复／:232-236 丢弃。 */}
              {entry.action === "use" ? (
                <Button
                  variant="primary"
                  disabled={running || entry.blocked}
                  onClick={() => send({ action: "use_material", token: entry.token })}
                >
                  {entry.blocked ? archive.labels.finale : archive.labels.use}
                </Button>
              ) : null}
              {entry.action === "toggle" ? (
                <Button
                  variant="primary"
                  disabled={running}
                  onClick={() => send({ action: "use_material", token: entry.token })}
                >
                  {entry.disabled ? archive.labels.restore : archive.labels.disable}
                </Button>
              ) : null}
              {entry.canDiscard ? (
                <Button disabled={running} onClick={() => send({ action: "discard_material", token: entry.token })}>
                  {archive.labels.discard}
                </Button>
              ) : null}
              <Button onClick={() => setSelected(null)}>{archive.labels.close}</Button>
            </footer>
          </section>
        </div>
      ) : null}
    </div>
  );
}
