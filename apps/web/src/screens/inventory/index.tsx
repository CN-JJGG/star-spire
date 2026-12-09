import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { useFrames, useLatest } from "../../session/store";
import { overlay } from "../../ui";
import {
  Button,
  Card,
  Chip,
  CommanderScope,
  CommanderScreen,
  EmptyState,
  Grid,
  ItemIcon,
  Meter,
  Plate,
  Reveal,
  SectionHeader,
  Stat,
  Tabs,
  Tip,
  rankColor,
  rankName,
} from "../../ui/commander";
import { UnitDetail } from "./parts";
import type { InventoryRow, RelatedTech } from "./types";
import "./inventory.css";

/** Bag.cs:13 —— 非原始进化时的段落顺序。 */
const ORDER = ["消耗品", "遗物", "单位", "科技", "战斗效果"];
/** Bag.cs:46 —— 原始进化腔多出器官 / 基因两段。 */
const ORDER_PRIMAL = ["消耗品", "遗物", "单位", "器官", "基因", "科技", "战斗效果"];
/** Bag.cs:43 —— 分类页签。 */
const TABS = ["消耗品与遗物", "单位", "科技", "战斗效果"];
const TABS_PRIMAL = ["消耗品与遗物", "单位", "器官", "基因", "科技", "战斗效果"];
const BOTH = "消耗品与遗物";

const MODE_TABS = [
  { key: "all", label: "全部陈列" },
  { key: "categorized", label: "分类查看" },
];

/** 同排的两段（单位独占一整排：它带关联科技，最宽）。 */
const SIDE_BY_SIDE: Record<string, string> = {
  消耗品: "遗物",
  遗物: "消耗品",
  器官: "基因",
  基因: "器官",
  科技: "战斗效果",
  战斗效果: "科技",
};

/** 每个指挥官一张背景美术，与设施页同一套（screens 之间不互相 import）。 */
const BACKDROP: Record<string, { path: string; opacity: number; position: string }> = {
  raynor: { path: "assets/mainmenustars.png", opacity: 0.55, position: "50% 30%" },
  artanis: { path: "assets/commanders/background_nebula.png", opacity: 0.5, position: "50% 40%" },
  kerrigan: { path: "assets/commanders/background_nebula.png", opacity: 0.55, position: "50% 60%" },
  stukov: { path: "assets/commanders/background_swarm.png", opacity: 0.42, position: "50% 45%" },
  mengsk: { path: "assets/commanders/background_void.png", opacity: 0.5, position: "50% 35%" },
  dehaka: { path: "assets/commanders/background_swarm.png", opacity: 0.35, position: "50% 20%" },
};

/**
 * Bag.cs:11-12 —— categorized / arsenalCategory 是 BridgeWindow 的字段，整局保留。
 * 屏幕卸载即丢 useState，所以状态存在模块级变量里（刷新页面等价于重开一局）。
 */
let remembered = { categorized: false, category: BOTH };

const vars = (values: Record<string, string | number | undefined>): CSSProperties => values as CSSProperties;

const counterText = (row: InventoryRow): string => (row.counter == null ? "" : String(row.counter));
const countText = (row: InventoryRow): string => (row.count == null ? "" : String(row.count));

/**
 * inventory.py:45 —— 遗物的 counter 是 relic_counter 给的「当前/目标」进度（slay_initial_relics.py:128）。
 * 认不出这个形状就照旧当一行文字，不猜。
 */
const progressOf = (counter: string): { current: number; target: number } | null => {
  const hit = /^(\d+)\/(\d+)$/.exec(counter);
  return hit ? { current: Number(hit[1]), target: Number(hit[2]) } : null;
};

/** Bag.cs:125-130 —— 单位卡右侧那排关联科技：名字 + 已获得 / 未获得（owned = 拥有数 > 0）。 */
function RelatedTechs({ techs }: { techs: RelatedTech[] }) {
  const owned = techs.filter((tech) => tech.owned).length;
  return (
    <div className="iv-related">
      <span className="iv-related-head">
        关联科技
        <b>{owned + " / " + techs.length + " 已获得"}</b>
      </span>
      <div className="iv-related-list">
        {techs.map((tech) => (
          <Tip
            key={tech.name}
            name={tech.name + (tech.owned ? "（已获得）" : "（未获得）")}
            detail={tech.description}
            quality={tech.quality}
          >
            <span className="iv-tech" data-owned={tech.owned ? "true" : "false"}>
              <ItemIcon icon={tech.icon} quality={tech.quality} size={40} />
              <span className="iv-tech-text">
                <span className="ck-card-title">{tech.name}</span>
                <span className="ck-rank" style={vars({ "--ck-rank": tech.owned ? "var(--ck-ok)" : "var(--ck-fg-mute)" })}>
                  {tech.owned ? "已获得" : "未获得"}
                </span>
              </span>
            </span>
          </Tip>
        ))}
      </div>
    </div>
  );
}

/** Bag.cs:97-161 —— 一条军备库货架：遗物 / 消耗品可点开详情，单位多一排关联科技。 */
function RowCard({
  row,
  onDetails,
  onMenu,
}: {
  row: InventoryRow;
  onDetails: (row: InventoryRow) => void;
  onMenu: (row: InventoryRow, x: number, y: number) => void;
}) {
  const unit = row.category === "单位";
  const effect = row.category === "战斗效果";
  const details = row.category === "遗物" || row.category === "消耗品"; // Bag.cs:132
  const counter = counterText(row);
  const count = countText(row);
  const progress = progressOf(counter);
  const title = (effect ? row.group + "\u3000" : "") + row.name + (row.disabled ? "（停用）" : "");
  return (
    <Tip name={effect ? row.group + "\u3000" + row.name : row.name} detail={row.description} quality={row.quality}>
      <div
        className={unit ? "iv-row iv-row-unit" : "iv-row iv-row-flat"}
        role={details ? "button" : undefined}
        tabIndex={0}
        aria-label={row.name}
        onClick={details ? () => onDetails(row) : undefined}
        onContextMenu={(event: MouseEvent<HTMLDivElement>) => {
          event.preventDefault();
          onMenu(row, event.clientX, event.clientY);
        }}
        onKeyDown={(event: KeyboardEvent<HTMLDivElement>) => {
          if (event.key === "Enter" && details) {
            event.preventDefault();
            onDetails(row); // Bag.cs:145
          }
          // Bag.cs:148 ContextMenu 的键盘入口（Shift+F10 / 菜单键）
          if (event.key === "ContextMenu" || (event.shiftKey && event.key === "F10")) {
            event.preventDefault();
            const rect = event.currentTarget.getBoundingClientRect();
            onMenu(row, rect.left + 12, rect.top + 12);
          }
        }}
      >
        {/* Card 自带悬停的 Hover 音效（Bag.cs:111）；停用的整条压暗 */}
        <Card
          className="iv-card"
          stripe={row.disabled ? undefined : rankColor(row.quality)}
          interactive={details}
          disabled={row.disabled}
        >
          <div className="iv-body">
            <div className="iv-main">
              <div className="iv-head">
                <ItemIcon icon={row.icon} quality={row.quality} size={unit ? 64 : 56} />
                <div className="iv-head-text">
                  <span className="ck-card-title iv-name">{title}</span>
                  <span className="iv-meta">
                    <span className="ck-rank" style={vars({ "--ck-rank": rankColor(row.quality) })}>
                      {rankName(row.quality)}
                    </span>
                    {!effect && row.group ? <span>{row.group}</span> : null}
                    {count !== "" && count !== "1" ? <Chip tone="accent">{"×" + count}</Chip> : null}
                    {counter && !progress ? <Chip>{counter}</Chip> : null}
                  </span>
                </div>
              </div>
              {progress ? (
                <div className="iv-progress">
                  <span className="iv-progress-label">{"进度 " + counter}</span>
                  <Meter value={progress.current} max={progress.target} label={row.name + " 进度"} />
                </div>
              ) : null}
              {unit ? (
                <span className="ck-card-text">
                  <UnitDetail detail={row.description} size={13} compact lineHeight={13 * 1.52 + "px"} />
                </span>
              ) : null}
            </div>
            {unit ? (
              row.related.length > 0 ? <RelatedTechs techs={row.related} /> : null
            ) : (
              <span className="ck-card-text iv-desc">{row.description}</span>
            )}
          </div>
          {details ? (
            <div className="ck-card-foot">
              <span className="iv-hint">点击查看详情</span>
            </div>
          ) : null}
        </Card>
      </div>
    </Tip>
  );
}

/** Bag.cs:148-158 —— 右键菜单：使用 / 丢弃（丢弃先展开子项，再确认一次）。 */
function RowMenu({
  row,
  useLabel,
  onUse,
  onDiscard,
}: {
  row: InventoryRow;
  useLabel: string;
  onUse: () => void;
  onDiscard: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      {row.action === "arm" || row.action === "toggle" ? (
        <span role="menuitem">
          <Button block size="sm" onClick={onUse}>
            {useLabel}
          </Button>
        </span>
      ) : null}
      {row.discard ? (
        <span role="menuitem">
          {confirming ? (
            <Button block size="sm" variant="danger" onClick={onDiscard}>
              {"确认丢弃 " + row.name}
            </Button>
          ) : (
            <Button block size="sm" variant="ghost" onClick={() => setConfirming(true)}>
              丢弃一件
            </Button>
          )}
        </span>
      ) : null}
    </>
  );
}

/** 一段货架：栏目标题带件数；空的那一段给一句人话，不留一块空白。 */
function Shelf({ kind, rows, children }: { kind: string; rows: InventoryRow[]; children: ReactNode }) {
  return (
    <section className="iv-section">
      <SectionHeader title={kind} sub={rows.length + " 件"} />
      {rows.length === 0 ? (
        <Card tone="ghost" className="iv-empty">
          <EmptyState title="尚未获得" text="这一段还没有条目。" />
        </Card>
      ) : (
        <Grid min={kind === "单位" ? 900 : 420}>{children}</Grid>
      )}
    </section>
  );
}

/** Bag.cs:21-56 —— 军备库 / 图鉴屏。 */
export default function InventoryScreen() {
  const session = useSession();
  const { connected } = useFrames();
  const location = useLocation();
  const frame = useLatest("inventory");
  const route = useLatest("route");
  const [categorized, setCategorized] = useState(remembered.categorized); // Bag.cs:11
  const [category, setCategory] = useState(remembered.category); // Bag.cs:12 arsenalCategory
  const [menu, setMenu] = useState<{ row: InventoryRow; x: number; y: number } | null>(null);
  const scroll = useRef<HTMLDivElement>(null);

  // Bag.cs:20 / :17 —— 每次进屏都重新请求一帧，缓存帧只用于首屏占位。
  useEffect(() => {
    if (connected) session.send({ action: "inventory" } as Action);
  }, [connected, session]);

  // Bag.cs:15-18 —— 支援格进入 RequestBag("战斗支援") 的落点是「分类查看 · 消耗品与遗物」。
  // 路由用 navigate(..., { state: { inventoryGroup: "战斗支援" } }) 把这个意图带过来。
  useEffect(() => {
    const group = (location.state as { inventoryGroup?: string } | null)?.inventoryGroup;
    if (group === "战斗支援") {
      setCategorized(true);
      setCategory(BOTH);
      remembered = { categorized: true, category: BOTH };
    }
  }, [location.key, location.state]);

  const primal = frame?.primal ?? false;

  // Bag.cs:25 —— 没有原始进化腔时，器官 / 基因页签退回科技。
  useEffect(() => {
    if (!primal && (category === "器官" || category === "基因")) {
      setCategory("科技");
      remembered.category = "科技";
    }
  }, [primal, category]);

  // 指挥官主题色与种族造型由 CommanderScreen 按 route.commander 注入（与设施页同一套）。
  const commander = route?.commander ?? "raynor";
  const art = BACKDROP[commander];

  // Bag.cs:33 —— 两种页签切换后都回到顶部（ArsenalScroll.ScrollToTop）。
  const choose = (nextCategorized: boolean, nextCategory: string) => {
    setCategorized(nextCategorized);
    setCategory(nextCategory);
    remembered = { categorized: nextCategorized, category: nextCategory };
    if (scroll.current) scroll.current.scrollTop = 0;
  };

  // Bag.cs:148-158 —— 菜单只在非只读时出现；token 由后端给，前端不造。
  const openMenu = (row: InventoryRow, x: number, y: number) => {
    if (!frame || frame.running || !row.token) return; // Bag.cs:147 inventoryReadOnly（session.py:593 每帧都补 running）
    const canUse = row.action === "arm" || row.action === "toggle";
    if (!canUse && !row.discard) return;
    setMenu({
      row,
      x: Math.max(0, Math.min(x, window.innerWidth - 210)),
      y: Math.max(0, Math.min(y, window.innerHeight - 120)),
    });
  };

  // 点外面 / Esc 关闭，等价 ContextMenu 的默认行为；不是模态浮窗。
  useEffect(() => {
    if (!menu) return;
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") setMenu(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [menu]);

  // Bag.cs:133-146 —— 遗物 / 消耗品的详情浮窗（窗口按内容收缩，上限 480×330）。
  const openDetails = (row: InventoryRow) => {
    const counter = counterText(row);
    overlay.push({
      title: row.name,
      width: 480, // OverlayPanel.cs:17-18 的上限；高度交给内容（不写 height）
      render: (handle) => (
        <CommanderScope id={commander}>
          <div className="iv-details">
            {row.icon ? <ItemIcon icon={row.icon} quality={row.quality} size={96} /> : null}
            <span className="ck-rank" style={vars({ "--ck-rank": rankColor(row.quality) })}>
              {row.category + "\u3000·\u3000" + rankName(row.quality) + (counter ? "\u3000" + counter : "")}
            </span>
            <span className="ck-card-text iv-details-text">{row.description}</span>
            <Button onClick={handle.close}>关闭</Button>
          </div>
        </CommanderScope>
      ),
    });
  };

  if (!frame) {
    return (
      <CommanderScreen id={commander} dataScreen="inventory" backdrop={art?.path} backdropOpacity={art?.opacity} backdropPosition={art?.position}>
        <EmptyState title="尚未收到军备库数据。" />
      </CommanderScreen>
    );
  }

  const order = primal ? ORDER_PRIMAL : ORDER;
  const tabs = primal ? TABS_PRIMAL : TABS;

  // Bag.cs:46-54 —— 段落；分类查看时只留当前页签那一段（消耗品 / 遗物 合并成一页）。
  const sections = order
    .filter((kind) => !categorized || category === (kind === "消耗品" || kind === "遗物" ? BOTH : kind))
    .map((kind) => ({ kind, rows: frame.rows.filter((row) => row.category === kind) }));

  // 同排的两段合成一行；单位、落单的那段独占一行。
  const blocks: ReactNode[] = [];
  const placed = new Set<string>();
  for (const section of sections) {
    if (placed.has(section.kind)) continue;
    placed.add(section.kind);
    const mate = sections.find((other) => other.kind === SIDE_BY_SIDE[section.kind] && !placed.has(other.kind));
    const shelf = (kind: string, rows: InventoryRow[]) => (
      <Shelf key={kind} kind={kind} rows={rows}>
        {rows.map((row) => (
          <RowCard key={row.token || kind + "/" + row.name} row={row} onDetails={openDetails} onMenu={openMenu} />
        ))}
      </Shelf>
    );
    if (mate) {
      placed.add(mate.kind);
      blocks.push(
        <div className="iv-pair" key={section.kind}>
          {shelf(section.kind, section.rows)}
          {shelf(mate.kind, mate.rows)}
        </div>,
      );
    } else {
      blocks.push(shelf(section.kind, section.rows));
    }
  }

  // 总览只放各段标题里看不到的数：关联科技的获得情况、有多少条带右键操作、停用了几条。
  const techs = frame.rows.flatMap((row) => row.related);
  const techOwned = techs.filter((tech) => tech.owned).length;
  const actionable = frame.rows.filter((row) => row.action === "arm" || row.action === "toggle" || row.discard).length;
  const disabled = frame.rows.filter((row) => row.disabled).length;

  const useLabel =
    menu?.row.action === "arm" ? "设为首位支援" : menu?.row.disabled ? "恢复启用" : "下关停用"; // Bag.cs:151

  return (
    <CommanderScreen
      id={commander}
      dataScreen="inventory"
      backdrop={art?.path}
      backdropOpacity={art?.opacity}
      backdropPosition={art?.position}
      title="军备库"
      sub={frame.summary}
      bodyRef={scroll}
      right={
        <>
          <Chip tone="accent">{frame.rows.length + " 件陈列"}</Chip>
          {frame.running ? <Chip tone="danger">战斗进行中 · 只读</Chip> : null}
        </>
      }
    >
      <Reveal index={0}>
        <Plate tone="raised" className="iv-overview">
          <div className="iv-stats">
            <Stat label="陈列条目" value={frame.rows.length} tone="accent" />
            <Stat label="关联科技" value={techOwned + " / " + techs.length} hint="已获得 / 总数" />
            <Stat label="可用操作" value={actionable} hint="右键菜单" />
            <Stat label="已停用" value={disabled} tone={disabled > 0 ? "danger" : undefined} />
          </div>
          <div className="iv-tabs">
            <Tabs
              ariaLabel="陈列方式"
              items={MODE_TABS}
              value={categorized ? "categorized" : "all"}
              onChange={(key) => choose(key === "categorized", category)}
            />
            {categorized ? (
              <Tabs
                ariaLabel="分类"
                items={tabs.map((tab) => ({ key: tab, label: tab }))}
                value={category}
                onChange={(tab) => choose(true, tab)}
              />
            ) : null}
          </div>
          <span className="iv-tips">
            {frame.running ? "战斗进行中：军备库只读，不能使用或丢弃。" : "右键或 Shift+F10 打开操作菜单；点击遗物或消耗品查看详情。"}
          </span>
        </Plate>
      </Reveal>
      <Reveal index={1}>
        <div className="iv-sections">{blocks}</div>
      </Reveal>

      {/* Bag.cs:148-158 —— 就地上下文菜单：无标题、无「返回」、不遮暗整屏 */}
      {menu ? (
        <div className="iv-menu-layer" onPointerDown={() => setMenu(null)}>
          <CommanderScope
            id={commander}
            className="iv-menu"
            style={{ left: menu.x, top: menu.y }}
          >
            <div
              role="menu"
              style={{ display: "flex", flexDirection: "column", gap: "4px" }}
              onPointerDown={(event) => event.stopPropagation()}
              onContextMenu={(event) => event.preventDefault()}
            >
              <RowMenu
                row={menu.row}
                useLabel={useLabel}
                onUse={() => {
                  session.send({ action: "use_material", token: menu.row.token } as Action);
                  setMenu(null);
                }}
                onDiscard={() => {
                  session.send({ action: "discard_material", token: menu.row.token } as Action);
                  setMenu(null);
                }}
              />
            </div>
          </CommanderScope>
        </div>
      ) : null}
    </CommanderScreen>
  );
}
