import { highlightDescription } from "../../ui/textHighlights";
import { useEffect, useRef, useState, type CSSProperties, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { useConnected, useLatest } from "../../session/store";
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

function progressOf(row: InventoryRow): NonNullable<InventoryRow["progress"]> {
  if (row.progress?.length) return row.progress;
  const hit = /^\s*(\d+)\s*\/\s*([1-9]\d*)\s*$/.exec(counterText(row));
  return hit ? [{ label: "进度", current: Number(hit[1]), target: Number(hit[2]) }] : [];
}

function RelicMeter({ name, entry }: { name: string; entry: NonNullable<InventoryRow["progress"]>[number] }) {
  const { label, current, target } = entry;
  const text = target === null ? String(current) : current + " / " + target;
  return (
    <div className="iv-progress">
      <span className="iv-progress-label">{label} {text}</span>
      <Meter
        value={target === null ? Number(current > 0) : Math.min(current, target)}
        max={target ?? 1}
        label={name + " · " + label + " " + text}
      />
    </div>
  );
}

/** 单位行右侧的关联科技，详细说明和获得状态由图标提示显示。 */
function RelatedTechs({ techs }: { techs: RelatedTech[] }) {
  return (
    <div className="iv-related" role="group" aria-label="关联科技">
      {techs.map((tech) => {
        const stack = tech.owned && (tech.count ?? 0) > 1 ? "×" + tech.count : "";
        const label = tech.name + (stack ? " " + stack : tech.owned ? "（已获得）" : "（未获得）");
        return (
          <Tip key={tech.name} name={label} detail={tech.description} quality={tech.quality}>
            <span className="iv-tech" role="img" aria-label={label} tabIndex={0} data-owned={tech.owned ? "true" : "false"}>
              <ItemIcon icon={tech.icon} quality={tech.quality} size={34} />
              {stack && <span className="iv-stack">{stack}</span>}
            </span>
          </Tip>
        );
      })}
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
  const technology = row.category === "科技";
  const effect = row.category === "战斗效果";
  const details = row.category === "遗物" || row.category === "消耗品"; // Bag.cs:132
  const counter = counterText(row);
  const count = countText(row);
  const progress = progressOf(row);
  const title = (effect ? row.group + "\u3000" : "") + row.name + (row.disabled ? "（停用）" : "");
  const stack = technology && Number(count) > 1 ? "×" + count : "";
  const tipName = effect ? row.group + "\u3000" + row.name : row.name + (stack ? " " + stack : "");
  const head = (
    <div className="iv-head" tabIndex={unit ? 0 : undefined} aria-label={unit ? row.name : undefined}>
      <ItemIcon icon={row.icon} quality={row.quality} size={technology ? 34 : unit ? 52 : 56} />
      <div className="iv-head-text">
        {technology ? (
          <div className="iv-tech-title">
            <span className="ck-card-title iv-name">{row.name}</span>
            {stack && <Chip tone="accent">{stack}</Chip>}
          </div>
        ) : (
          <div className="iv-head-line">
            <span className="ck-card-title iv-name">{title}</span>
            <span className="iv-meta">
              <span className="ck-rank" style={vars({ "--ck-rank": rankColor(row.quality) })}>
                {rankName(row.quality)}
              </span>
              {!effect && row.group ? <span>{row.group}</span> : null}
              {count !== "" && count !== "1" ? <Chip tone="accent">{"×" + count}</Chip> : null}
              {counter && progress.length === 0 ? <Chip>{counter}</Chip> : null}
            </span>
          </div>
        )}
        {unit ? <UnitDetail detail={row.description} size={13} compact lineHeight={1.42} /> : null}
      </div>
    </div>
  );
  const card = (
    <div
      className={"iv-row " + (unit ? "iv-row-unit" : technology ? "iv-row-tech" : "iv-row-flat")}
      role={details ? "button" : undefined}
      tabIndex={unit ? undefined : 0}
      aria-label={stack ? tipName : row.name}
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
        className={technology ? "iv-card iv-tech-card" : "iv-card"}
        style={technology ? vars({ "--iv-tech-border": rankColor(row.quality) }) : undefined}
        stripe={row.disabled || technology ? undefined : rankColor(row.quality)}
        interactive={details}
        disabled={row.disabled}
      >
        <div className="iv-body">
          <div className="iv-main">
            {unit ? <Tip name={tipName} detail={row.description} quality={row.quality}>{head}</Tip> : head}
            {progress.length > 0 && <RelicMeter name={row.name} entry={progress[0]} />}
          </div>
          {unit ? (
            row.related.length > 0 ? <RelatedTechs techs={row.related} /> : null
          ) : !technology ? (
            <span className="ck-card-text iv-desc">{highlightDescription(row.description)}</span>
          ) : null}
        </div>
        {details ? (
          <div className="ck-card-foot">
            <span className="iv-hint">点击查看详情</span>
          </div>
        ) : null}
      </Card>
    </div>
  );
  return unit ? card : <Tip name={row.disabled ? tipName + "（停用）" : tipName} detail={row.description} quality={row.quality}>{card}</Tip>;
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
        <Grid min={kind === "科技" ? 224 : 420} className={kind === "单位" ? "iv-unit-list" : undefined}>{children}</Grid>
      )}
    </section>
  );
}

/** Bag.cs:21-56 —— 军备库 / 图鉴屏。 */
export default function InventoryScreen() {
  const session = useSession();
  const connected = useConnected();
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
    const progress = progressOf(row);
    overlay.push({
      title: row.name,
      width: 480, // OverlayPanel.cs:17-18 的上限；高度交给内容（不写 height）
      render: (handle) => (
        <CommanderScope id={commander}>
          <div className="iv-details">
            {row.icon ? <ItemIcon icon={row.icon} quality={row.quality} size={96} /> : null}
            <span className="ck-rank" style={vars({ "--ck-rank": rankColor(row.quality) })}>
              {row.category + "\u3000·\u3000" + rankName(row.quality) + (counter && !progress.length ? "\u3000" + counter : "")}
            </span>
            {progress.length > 0 && (
              <div className="iv-details-progress">
                {progress.map((entry) => <RelicMeter key={entry.label} name={row.name} entry={entry} />)}
              </div>
            )}
            <span className="ck-card-text iv-details-text">{highlightDescription(row.description)}</span>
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
