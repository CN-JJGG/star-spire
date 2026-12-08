import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { useLocation } from "react-router-dom";
import type { Action } from "../../protocol/actions";
import { useSession } from "../../session/client";
import { useLatest } from "../../session/store";
import { deck } from "../../audio";
import {
  AssetImage,
  Caption,
  CommandSkin,
  DefaultAction,
  GameTooltip,
  ItemAction,
  PanelFrame,
  SettingsTab,
  SettingsTabSelected,
  overlay,
} from "../../ui";
import { ItemIcon, ItemTipContent, UnitDetail, itemArt, rankColor, rankName } from "./parts";
import type { InventoryRow } from "./types";

/** Bag.cs:13 —— 非原始进化时的段落顺序。 */
const ORDER = ["消耗品", "遗物", "单位", "科技", "战斗效果"];
/** Bag.cs:46 —— 原始进化腔多出器官 / 基因两段。 */
const ORDER_PRIMAL = ["消耗品", "遗物", "单位", "器官", "基因", "科技", "战斗效果"];
/** Bag.cs:43 —— 分类页签。 */
const TABS = ["消耗品与遗物", "单位", "科技", "战斗效果"];
const TABS_PRIMAL = ["消耗品与遗物", "单位", "器官", "基因", "科技", "战斗效果"];
const BOTH = "消耗品与遗物";

/**
 * Bag.cs:11-12 —— categorized / arsenalCategory 是 BridgeWindow 的字段，整局保留。
 * 屏幕卸载即丢 useState，所以状态存在模块级变量里（刷新页面等价于重开一局）。
 */
let remembered = { categorized: false, category: BOTH };

const useStyles = makeStyles({
  /** BridgeWindow.xaml:262 —— BagPanel Background #07121B；兄弟面板在 RowSpan=2 内，底部让出 51 RaceDock */
  screen: { background: "#07121b", bottom: "51px", overflow: "hidden" },
  /** BridgeWindow.xaml:263 —— BagSkin Margin 10,8,10,10 */
  panel: {
    position: "relative",
    display: "flex",
    flexDirection: "column",
    height: "calc(100% - 18px)",
    margin: "8px 10px 10px",
  },
  /** BridgeWindow.xaml:264 —— DockPanel Margin 30,22,30,24 */
  dock: { position: "relative", display: "flex", flexDirection: "column", flex: 1, minHeight: 0, margin: "22px 30px 24px" },
  /** BridgeWindow.xaml:266 —— 标题 24 Bold #D4EEFC */
  title: { fontSize: "24px", fontWeight: 700, color: "#d4eefc" },
  /** BridgeWindow.xaml:266 —— 分隔线 Height 3 · Margin 0,6,0,6 · Opacity .7 */
  rule: { width: "100%", margin: "6px 0", opacity: 0.7 },
  /** BridgeWindow.xaml:267 —— ArsenalFilters WrapPanel Margin 0,4,0,8；页签自带 Margin 3（Bag.cs:33） */
  filters: { display: "flex", flexWrap: "wrap", alignItems: "center", margin: "4px 0 8px" },
  /** BridgeWindow.xaml:269 —— ArsenalScroll：纵向滚动、不画滚动条 */
  scroll: {
    flex: 1,
    minHeight: 0,
    overflowY: "auto",
    overflowX: "hidden",
    scrollbarWidth: "none",
    "::-webkit-scrollbar": { display: "none" },
  },
  /** Bag.cs:49 / Market.cs:77 CardText —— Margin 3,2 */
  sectionTitle: { fontSize: "17px", color: "lightblue", margin: "2px 3px" },
  /** Bag.cs:50 —— 「尚未获得」13 LightSlateGray */
  empty: { fontSize: "13px", color: "lightslategray", margin: "2px 3px" },
  /** Bag.cs:51-52 —— 卡片组 Margin 0,3,0,12；单位纵向，其余横向换行 */
  cards: { display: "flex", flexWrap: "wrap", margin: "3px 0 12px" },
  cardsUnit: { display: "flex", flexDirection: "column", margin: "3px 0 12px" },
  /** Bag.cs:102 —— 卡片 Grid Margin 3 · MinHeight 74/50（裸 Grid，不套 UnitCardAction） */
  card: { position: "relative", margin: "3px", minWidth: 0 },
  /** Bag.cs:110 —— 左侧色条 Width 3 · Margin 4,6,0,6 · CornerRadius 1.5 */
  guard: {
    position: "absolute",
    left: "4px",
    top: "6px",
    bottom: "6px",
    width: "3px",
    borderRadius: "1.5px",
    pointerEvents: "none",
  },
  /** Bag.cs:113-115 —— body Margin 10,5,9,5 · 列 Auto / 2*（单位再加 3*） */
  body: {
    position: "relative",
    display: "grid",
    gridTemplateColumns: "auto 2fr",
    alignItems: "center",
    margin: "5px 9px 5px 10px",
    minWidth: 0,
  },
  bodyUnit: { gridTemplateColumns: "auto 2fr 3fr" },
  /** Bag.cs:117 —— 文字列；与图标的 3px 间距由 ItemIcon 的 Margin 3 提供 */
  copy: { display: "flex", flexDirection: "column", minWidth: 0 },
  /** Bag.cs:119 —— 名字 14 */
  name: { fontSize: "14px" },
  /** Bag.cs:123 —— 关联科技 WrapPanel Margin 10,0,0,0 */
  related: { display: "flex", flexWrap: "wrap", alignItems: "center", marginLeft: "10px" },
  /** Bag.cs:135-142 —— 详情 StackPanel Margin 22；窗口是上限 480×330（OverlayPanel.cs:17-19）。
   *  用 grid 而非 flex：flex 子项忽略 margin:auto，浮窗会被顶到屏幕左上角（遮罩也跟着塌）。 */
  details: {
    display: "grid",
    justifyItems: "start",
    alignContent: "start",
    margin: "22px",
    maxWidth: "480px",
    maxHeight: "330px",
    overflowY: "auto",
  },
  /** Bag.cs:138 —— NativeIcon HorizontalAlignment=Center：内容列宽时图标居中，不是贴左 */
  detailIcon: { justifySelf: "center", alignSelf: "center" },

  /** Bag.cs:139-140 —— CardText Margin 3,2 */
  detailText: { margin: "2px 3px" },
  /** Bag.cs:103 / Market.cs:127 —— 战斗效果卡的提示是纯文本 */
  effectTip: { whiteSpace: "pre-wrap" },
  /** Bag.cs:42 —— Separator Width 15 Opacity 0（只是留白） */
  separator: { width: "15px" },
  /** Bag.cs:148-158 —— 原生 ContextMenu 的等价物：就地弹出、不遮暗 |
   *  全屏透明层只负责「点外面关闭」，不拦内容。 */
  menuLayer: { position: "fixed", inset: 0, zIndex: 20 },
  contextMenu: { position: "fixed", zIndex: 21, display: "flex", flexDirection: "column", gap: "2px", padding: "2px" },
  menuItem: { width: "100%" },
});


/** Bag.cs:97-161 —— 一张军备库卡（单位卡多一列关联科技，遗物/消耗品可点开详情）。 */
function InventoryCard({
  row,
  race,
  onDetails,
  onMenu,
}: {
  row: InventoryRow;
  race: string;
  onDetails: (row: InventoryRow) => void;
  onMenu: (row: InventoryRow, x: number, y: number) => void;
}) {
  const s = useStyles();
  const [hover, setHover] = useState(false);
  const unit = row.category === "单位";
  const effect = row.category === "战斗效果";
  const counter = row.counter == null ? "" : String(row.counter);
  // Bag.cs:118-119 —— 源码里 count 是字符串，只有非空且不等于 "1" 才显示
  const count = row.count == null ? "" : String(row.count);
  const title =
    (effect ? row.group + "\u3000" : "") +
    row.name +
    (counter ? "\u3000" + counter : "") +
    (count !== "" && count !== "1" ? " ×" + count : "") +
    (row.disabled ? "（停用）" : "");
  const details = row.category === "遗物" || row.category === "消耗品"; // Bag.cs:132
  return (
    <GameTooltip
      relationship="description"
      frame={"tooltip-" + race}
      content={
        effect ? (
          <span className={s.effectTip}>{row.group + "\u3000" + row.name + "\n" + row.description}</span>
        ) : (
          <ItemTipContent name={row.name} detail={row.description} quality={row.quality} />
        )
      }
    >
      <div
        className={s.card}
        role={details ? "button" : undefined}
        tabIndex={0}
        aria-label={row.name}
        style={{ width: unit ? undefined : counter ? 258 : 224, minHeight: unit ? 74 : 50 }}
        onMouseEnter={() => {
          setHover(true);
          deck.click("Hover"); // Bag.cs:111
        }}
        onMouseLeave={() => setHover(false)}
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
        {/* Bag.cs:108-112 —— 卡皮悬停换 -card-hover；皮肤只画九宫格切片（CommandSkin.cs:78-87），
            不画整张底图 —— ui 层的 CommandSkin 还设了 backgroundImage，会把原图铺在左上角。 */}
        <CommandSkin state={race + "-card" + (hover ? "-hover" : "")} style={{ backgroundImage: "none" }} />
        <span className={s.guard} style={{ background: row.disabled ? "gray" : rankColor(row.quality) }} />
        <span className={unit ? s.body + " " + s.bodyUnit : s.body}>
          <ItemIcon icon={row.icon} quality={row.quality} size={unit ? 52 : 35} />
          <span className={s.copy}>
            <span className={s.name} style={{ color: row.disabled ? "gray" : "aliceblue" }}>{title}</span>
            {/* Bag.cs:86-90 —— MakeUnitDetailBlock Margin 0,3,0,0 */}
            {unit && (
              <span style={{ display: "block", marginTop: "3px" }}>
                <UnitDetail detail={row.description} size={13} compact lineHeight={13 * 1.52 + "px"} />
              </span>
            )}
          </span>
          {unit && (
            <span className={s.related}>
              {row.related.map((tech) => (
                <GameTooltip
                  key={tech.name}
                  relationship="description"
                  frame={"tooltip-" + race}
                  content={
                    <ItemTipContent
                      name={tech.name + (tech.owned ? "（已获得）" : "（未获得）")}
                      detail={tech.description}
                      quality={tech.quality}
                    />
                  }
                >
                  <ItemIcon icon={tech.icon} quality={tech.quality} size={34} owned={tech.owned} />
                </GameTooltip>
              ))}
            </span>
          )}
        </span>
      </div>
    </GameTooltip>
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
  const s = useStyles();
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      {row.action === "arm" || row.action === "toggle" ? (
        <ItemAction className={s.menuItem} onClick={onUse}>{useLabel}</ItemAction>
      ) : null}
      {row.discard ? (
        confirming ? (
          <ItemAction className={s.menuItem} onClick={onDiscard}>{"确认丢弃 " + row.name}</ItemAction>
        ) : (
          <ItemAction className={s.menuItem} onClick={() => setConfirming(true)}>丢弃一件</ItemAction>
        )
      ) : null}
    </>
  );
}

/** Bag.cs:21-56 —— 军备库 / 图鉴屏。 */
export default function InventoryScreen() {
  const s = useStyles();
  const session = useSession();
  const location = useLocation();
  const frame = useLatest("inventory");
  const route = useLatest("route");
  const [categorized, setCategorized] = useState(remembered.categorized); // Bag.cs:11
  const [category, setCategory] = useState(remembered.category);          // Bag.cs:12 arsenalCategory
  const [menu, setMenu] = useState<{ row: InventoryRow; x: number; y: number } | null>(null);
  const scroll = useRef<HTMLDivElement>(null);

  // Bag.cs:20 / :17 —— 每次进屏都重新请求一帧，缓存帧只用于首屏占位。
  useEffect(() => {
    session.send({ action: "inventory" } as Action);
  }, [session]);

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

  // Bag.cs:26 / 107 —— dockRace：protoss → protoss，zerg → swarm，其余 terran。
  const race = route?.race === "protoss" ? "protoss" : route?.race === "zerg" ? "swarm" : "terran";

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

  if (!frame) {
    // data-screen 挂最外层：帧没到也不让探针把这一屏当成未实现（配合屏内不提前 return）。
    return (
      <div data-screen="inventory">
        <PanelFrame className={s.screen}>
          <Caption>尚未收到军备库数据。</Caption>
        </PanelFrame>
      </div>
    );
  }

  const order = primal ? ORDER_PRIMAL : ORDER;
  const tabs = primal ? TABS_PRIMAL : TABS;

  // Bag.cs:46-54 —— 段落；分类查看时只留当前页签那一段（消耗品 / 遗物 合并成一页）。
  const sections = order
    .filter((kind) => !categorized || category === (kind === "消耗品" || kind === "遗物" ? BOTH : kind))
    .map((kind) => ({ kind, rows: frame.rows.filter((row) => row.category === kind) }));

  // Bag.cs:133-146 —— 遗物 / 消耗品的详情浮窗（窗口按内容收缩，上限 480×330）。
  const openDetails = (row: InventoryRow) => {
    overlay.push({
      title: row.name,
      width: 480, // OverlayPanel.cs:17-18 的上限；高度交给内容（不写 height）
      render: (handle) => (
        <div className={s.details}>
          {/* Bag.cs:137 —— NativeIcon 原尺寸居中，无品质边框 */}
          {row.icon && (
            <span className={s.detailIcon}>
              <AssetImage path={itemArt(row.icon)} alt={row.name} fit="contain" style={{ maxWidth: "100%" }} />
            </span>
          )}
          <span className={s.detailText} style={{ fontSize: "15px", color: rankColor(row.quality) }}>
            {row.category + "\u3000·\u3000" + rankName(row.quality) + "\u3000" + String(row.counter ?? "")}
          </span>
          <span className={s.detailText} style={{ fontSize: "15px", color: "aliceblue", whiteSpace: "pre-wrap" }}>
            {row.description}
          </span>
          {/* OptionsDialog.cs:14-15 ActionButton：Height 34 · Padding 12,3 · Margin 3（StackPanel 里横向拉满）
              / BridgeWindow.xaml:11-15 隐式 Button 样式 */}
          <DefaultAction style={{ height: "34px", padding: "3px 12px", margin: "3px" }} onClick={handle.close}>关闭</DefaultAction>
        </div>
      ),
    });
  };

  const tabButton = (name: string, active: boolean, choose_: () => void, key: string) => {
    // Bag.cs:33 + OptionsDialog.cs:15 —— Height 34 · Margin 3（SettingsTab 只加 MinHeight 30）
    // Margin 3（OptionsDialog.cs:15）+ 高度 34：行高 40，不是 34（页签自己吃掉的上下各 3px）
    // minWidth 0：Fluent Button 默认 min-width:96px，会盖过 WPF「宽度=内容+14,0 内边距」
    const style = { height: "34px", margin: "3px", minWidth: 0 };
    return active ? (
      <SettingsTabSelected key={key} style={style} onClick={choose_}>{name}</SettingsTabSelected>
    ) : (
      <SettingsTab key={key} style={style} onClick={choose_}>{name}</SettingsTab>
    );
  };

  const useLabel =
    menu?.row.action === "arm" ? "设为首位支援" : menu?.row.disabled ? "恢复启用" : "下关停用"; // Bag.cs:151

  return (
    <div data-screen="inventory">
      <PanelFrame className={s.screen}>
        <div className={s.panel}>
          <CommandSkin state={race + "-panel"} style={{ backgroundImage: "none" }} />
          <div className={s.dock}>
            <div>
              <span className={s.title}>军备库</span>
              <AssetImage
                className={s.rule}
                path="theme/Blizzard/ui_battlenet_glue_campaign_panelborder.png"
                height={3}
                fit="fill"
              />
              <div className={s.filters}>
                {tabButton("全部陈列", !categorized, () => choose(false, category), "all")}
                {tabButton("分类查看", categorized, () => choose(true, category), "categorized")}
                {categorized && (
                  <>
                    <span className={s.separator} />
                    {tabs.map((tab) => tabButton(tab, category === tab, () => choose(true, tab), tab))}
                  </>
                )}
              </div>
            </div>

            <div ref={scroll} className={s.scroll}>
              {sections.map(({ kind, rows }) => (
                <div key={kind}>
                  <div className={s.sectionTitle}>{kind + "\u3000" + rows.length}</div>
                  {rows.length === 0 ? (
                    <span className={s.empty}>尚未获得</span>
                  ) : (
                    <div className={kind === "单位" ? s.cardsUnit : s.cards}>
                      {rows.map((row) => (
                        <InventoryCard
                          key={row.token || kind + "/" + row.name}
                          row={row}
                          race={race}
                          onDetails={openDetails}
                          onMenu={openMenu}
                        />
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </PanelFrame>

      {/* Bag.cs:148-158 —— 就地上下文菜单：无标题、无「返回」、不遮暗整屏 */}
      {menu && (
        <div className={s.menuLayer} onPointerDown={() => setMenu(null)}>
          <div
            className={s.contextMenu}
            style={{ left: menu.x, top: menu.y }}
            role="menu"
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
        </div>
      )}
    </div>
  );
}
