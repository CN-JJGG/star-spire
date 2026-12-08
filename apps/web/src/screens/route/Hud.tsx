import { makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, type ReactNode } from "react";
import { AssetImage, DefaultAction, GameTooltip, NodeButton, RouteDestination, overlay } from "../../ui";
import { dockRace } from "./layout";
import { useSession } from "../../session/client";
import type { RouteFrame } from "../../protocol/frames";

/**
 * RouteHud.cs —— 54px 顶栏 + 51px RaceDock。
 *
 * 顶栏在 XAML 里是 Route 这个 DockPanel 的第一个子元素（BridgeWindow.xaml:54-87，Height 54），
 * 而市场 / 军备库 / 设施这些面板是它的兄弟、RowSpan=2 + Margin 0,54,0,0 让出这 54px
 * （BridgeWindow.xaml:316 起）。所以这里只导出两块，不再自带页面外壳：
 *   <Hud/>       —— 54 顶栏，任何「有旅程在跑」的屏幕都能复用；
 *   <RaceDock/>  —— 底部六个导航钮（RouteHud.cs:14-22 + BridgeWindow.xaml:466-470）。
 */

/** RouteChart.cs:168-178 RenderRoute 的 SectorName 文案 */
export function sectorLine(frame: RouteFrame): string {
  const sector = frame.sector ?? "";
  let text = sector.length > 0 ? "冒险航线 · " + sector : "当前航线";
  if (frame.viewAct === frame.activeAct) text = "第 " + frame.floor + " 层 · " + (sector.length > 0 ? sector : "当前航线");
  if (frame.outdated) text += " · " + (frame.dataIssue || "请检查地图和模组版本");
  return text;
}

/** Facility.cs:13-21 —— FacilityTitle（空串表示这一屏不存在） */
export function facilityTitle(commander: string): string {
  switch (commander) {
    case "dehaka":
      return "原始进化腔";
    case "stukov":
      return "斯托科夫进化腔";
    case "raynor":
      return "佣兵事务所";
    case "kerrigan":
      return "凯瑞甘进化腔";
    case "artanis":
      return "光影议会";
    case "mengsk":
      return "帝国指挥所";
    default:
      return "";
  }
}

const useStyles = makeStyles({
  /** xaml:54 —— Border Height 54 · Background #081622 · BorderBrush #2E5470 底边 1 · Padding 12,0 */
  bar: {
    position: "relative",
    display: "flex",
    alignItems: "center",
    height: "54px",
    flexShrink: 0,
    boxSizing: "border-box",
    background: "#081622",
    borderBottom: "1px solid #2e5470",
    padding: "0 12px",
    zIndex: 2,
  },
  left: { display: "flex", alignItems: "center" },
  right: { display: "flex", alignItems: "center" },
  /** xaml:60-63 —— 标题块 MaxWidth 250 · Margin 0,0,12,0 */
  titles: { maxWidth: "250px", margin: "0 12px 0 0", overflow: "hidden" },
  /** xaml:61 ChartTitle：SemiBold · #ECF6FC · 14.5 */
  title: { fontSize: "14.5px", fontWeight: 600, color: "#ecf6fc", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  /** xaml:62 SectorName：#98CAE4 · 12 */
  sector: { fontSize: "12px", color: "#98cae4", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  /** xaml:77 —— 中段 StackPanel Margin 6,0，占满剩余宽度 */
  center: { display: "flex", alignItems: "center", flex: 1, minWidth: "0", margin: "0 6px" },
  /** xaml:78 —— 军费胶囊 Padding 11,4 · CornerRadius 3 · #A80A1C2A · 边框 #678BA3 1px */
  credits: {
    display: "flex",
    alignItems: "center",
    padding: "4px 11px",
    borderRadius: "3px",
    background: "rgba(10,28,42,0.659)",
    border: "1px solid #678ba3",
  },
  /** xaml:80 —— icon_minerals 16×16 Margin 0,0,6,0 */
  mineral: { width: "16px", height: "16px", marginRight: "6px", border: "none", background: "transparent" },
  /** xaml:81 CreditsValue：Bold 14；RouteHud.cs:69 负数用 #FF8E82，否则 #F6D892 */
  creditsValue: { fontSize: "14px", fontWeight: 700 },
  /** xaml:84 Status：#8CCCF0 · Margin 14,0,0,0 */
  status: { marginLeft: "14px", color: "#8cccf0", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" },
  /** xaml:70 —— GearHud Margin 0,0,10,0 */
  gear: { margin: "0 10px 0 0" },
  /** RouteHud.cs:117 —— 支援计数文字 Margin 4,4,6,4 · LightSteelBlue */
  supportLabel: { margin: "4px 6px 4px 4px", color: "lightsteelblue", alignSelf: "center", whiteSpace: "nowrap" },
  /** RouteHud.cs:90/103 —— 外圈 Border 1px（内容 34）+ 内层 NodeButton 34×34 Margin 1 */
  supportCell: { display: "flex", boxSizing: "border-box", width: "36px", height: "36px", padding: "1px", borderRadius: "3px", border: "1px solid", overflow: "hidden" },
  /** RouteHud.cs:130 —— 序号角标 #BE040C14（A=190）· 圆角 2,0,0,0 · Padding 3,0,2,0 · 10px */
  counter: {
    position: "absolute",
    right: "0",
    bottom: "0",
    padding: "0 2px 0 3px",
    borderRadius: "0 0 0 2px",
    background: "rgba(4,12,20,0.745)",
    color: "lightcyan",
    fontSize: "10px",
    lineHeight: "13px",
    pointerEvents: "none",
  },
  empty: { width: "34px", height: "34px", display: "flex", alignItems: "center", justifyContent: "center", color: "slategray" },
  /** OptionsDialog.cs:184 —— 内容 StackPanel Margin 15，每个 ActionButton 自己带 Margin 3 */
  menuCol: { display: "flex", flexDirection: "column", padding: "15px", height: "100%", boxSizing: "border-box" },
  /** RouteHud.cs:20-22 —— 导航键前景色 */
  dock: { height: "51px", flexShrink: 0, background: "#0b141b", borderTop: "1px solid #426279", display: "flex", justifyContent: "center" },
  /** xaml:467 —— RaceDockInner Margin 18,4 */
  dockInner: { display: "flex", width: "100%", margin: "4px 18px" },
  /** xaml:468 —— Border 1px #577387 + 竖向渐变（#3F5565 → #101E2A 16% → #08121B 87% → #304351） */
  dockFrame: {
    display: "flex",
    width: "100%",
    borderRadius: "4px",
    border: "1px solid #577387",
    background: "linear-gradient(180deg, #3f5565 0%, #101e2a 16%, #08121b 87%, #304351 100%)",
  },
  /** xaml:469 —— UniformGrid Rows=1 Margin 5,3 */
  dockButtons: { display: "flex", flex: 1, margin: "3px 5px" },
});

export interface HudProps {
  frame: RouteFrame;
  /**
   * ChartTitle 文案。WPF 的 RenderRoute(msg, save.Name, running) 用的是**存档名**，
   * 而 route 帧里没有这个字段（见交付说明的协议缺口），由屏幕传入。
   */
  title: string;
  /** BridgeWindow.xaml.cs:92 —— running 时 Status 显示「关卡启动中或进行中」 */
  status?: string;
  /** RouteHud.cs:27-34 —— 「查看航线 / 返回事件」：只有事件场景在场时才有（剧情屏负责切） */
  effects?: { label: string; onClick: () => void };
  onConsole?: () => void;
  onSaves?: () => void;
  /** OptionsDialog.cs:192 —— 「保存并返回主菜单」：跨屏时由路由壳决定去哪；不给就发 close（会话退出即回主菜单） */
  onReturnHome?: () => void;
  onSettings?: () => void;
  onWiki?: () => void;
  onAudio?: () => void;
  audioLabel?: string;
  onInventory?: () => void;
}

/** RouteHud.cs:52-85 RenderLoadout + BridgeWindow.xaml:53-87 —— 54px 顶栏 */
export function Hud({
  frame,
  title,
  status,
  effects,
  onConsole,
  onSaves,
  onReturnHome,
  onSettings,
  onWiki,
  onAudio,
  audioLabel,
  onInventory,
}: HudProps) {
  const s = useStyles();
  const send = useSession().send;
  const race = dockRace(frame.race);
  /** OptionsDialog.cs:14-17 —— ActionButton：默认 Button 皮肤 · Height 34 · Padding 12,3 · Margin 3 */
  const menuButton = { height: "34px", padding: "3px 12px", margin: "3px" };
  const negative = frame.credits < 0;
  const floor = frame.creditFloor;
  const tip = floor < 0 ? `当前军费：${frame.credits}｜透支底线：${floor} 军费` : null;

  const credits = (
    <div className={s.credits}>
      <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" className={s.mineral} width={16} height={16} alt="军费" />
      <span className={s.creditsValue} style={{ color: negative ? "#ff8e82" : "#f6d892" }}>
        {frame.credits}
      </span>
    </div>
  );

  /**
   * HomeMenu.cs:39-41 / OverlayPanel.cs:62-63 —— **没有浮窗时 Esc 打开菜单**。
   * overlay 的监听挂在捕获阶段并 stopPropagation，所以浮窗开着时这里的冒泡监听不会触发，
   * 不需要自己判栈深。事件屏（story）有自己的 Esc 语义（切航线/返回事件），跳过。
   */
  const latestOpenMenu = useRef<() => void>(() => undefined);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || event.defaultPrevented || event.repeat) return;
      const screen = document.querySelector("[data-screen]")?.getAttribute("data-screen");
      if (screen === "story") return;
      event.preventDefault();
      latestOpenMenu.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  /** OptionsDialog.cs:183-193 OpenRouteMenu —— 菜单浮窗 330×370 */
  const openMenu = () =>
    overlay.push({
      title: "菜单",
      width: 330,
      height: 370,
      render: (handle) => (
        <div className={s.menuCol}>
          <DefaultAction style={menuButton} onClick={handle.close}>继续旅程</DefaultAction>
          {onSettings && (
            <DefaultAction
              style={menuButton}
              onClick={() => {
                handle.close();
                onSettings();
              }}
            >
              设置
            </DefaultAction>
          )}
          <DefaultAction
            style={menuButton}
            disabled={frame.running}
            onClick={() => {
              handle.close();
              send({ action: "save_prompt" });
            }}
          >
            手动存档
          </DefaultAction>
          {onSaves && (
            <DefaultAction
              style={menuButton}
              disabled={frame.running}
              onClick={() => {
                handle.close();
                onSaves();
              }}
            >
              读取分存档
            </DefaultAction>
          )}
          {onConsole && (
            <DefaultAction
              style={menuButton}
              onClick={() => {
                handle.close();
                onConsole();
              }}
            >
              运行日志
            </DefaultAction>
          )}
          <DefaultAction
            style={menuButton}
            onClick={() => {
              handle.close();
              if (onReturnHome) onReturnHome();
              else send({ action: "close" });
            }}
          >
            保存并返回主菜单
          </DefaultAction>
        </div>
      ),
    });

  latestOpenMenu.current = openMenu;

  return (
    <div className={s.bar}>
      <div className={s.left}>
        {/* xaml:58-59 —— 默认 Button（CommandSkin）：菜单 Padding 12,5 Margin 0,0,4,0；日志 Margin 0,0,12,0 */}
        <DefaultAction style={{ padding: "5px 12px", margin: "0 4px 0 0" }} onClick={openMenu}>
          菜单
        </DefaultAction>
        <DefaultAction style={{ padding: "5px 12px", margin: "0 12px 0 0" }} onClick={onConsole}>
          日志
        </DefaultAction>
        <div className={s.titles}>
          <div className={s.title} title={title}>
            {title}
          </div>
          <div className={s.sector} title={sectorLine(frame)}>
            {sectorLine(frame)}
          </div>
        </div>
      </div>

      <div className={s.center}>
        {tip ? (
          <GameTooltip frame={`tooltip-${race}`} content={<>{tip}</>} relationship="description">
            {credits}
          </GameTooltip>
        ) : (
          credits
        )}
        {status && <span className={s.status}>{status}</span>}
      </div>

      <div className={s.right}>
        {/* xaml:68-73 —— 右侧工具条全是默认 Button；边距逐钮照 Setter */}
        {effects && (
          <DefaultAction style={{ height: "34px", padding: "2px 12px", margin: "0 8px 0 0" }} onClick={effects.onClick}>
            {effects.label}
          </DefaultAction>
        )}
        {frame.unclaimed > 0 && (
          /* RouteHud.cs:83 StoredGear —— 待领取 N，只在有存货时出现；点开走 stored */
          <DefaultAction style={{ padding: "4px 10px", margin: "0 8px 0 0" }} onClick={() => send({ action: "stored" })}>
            待领取 {frame.unclaimed}
          </DefaultAction>
        )}
        {/* RouteHud.cs:81 GearHud —— gearEnabled 关掉时整条支援栏隐藏 */}
        {frame.gearEnabled && <SupportStrip frame={frame} onInventory={onInventory} labelClass={s.supportLabel} cellClass={s.supportCell} counterClass={s.counter} emptyClass={s.empty} className={s.gear} />}
        <DefaultAction style={{ padding: "5px 11px", margin: "0 4px 0 0" }} onClick={onAudio} disabled={!onAudio}>
          {audioLabel ?? "静音"}
        </DefaultAction>
        <DefaultAction style={{ padding: "5px 11px", margin: "0 4px 0 0" }} onClick={onWiki} disabled={!onWiki}>
          资料
        </DefaultAction>
        <DefaultAction style={{ padding: "5px 11px", margin: 0 }} onClick={onSettings} disabled={!onSettings}>
          设置
        </DefaultAction>
      </div>
    </div>
  );
}

/**
 * xaml:70 的 GearHud 是 ShelfScroll 里的横向 StackPanel（无 gap、子项按自身 Margin 排）；
 * src/ui 的 Strip 是 ListBox 模板（横向 4px gap），这里换成真 StackPanel 的排法。
 * 只有本屏的横向一条走它，纵向 / 换行的一律仍用 Strip，2px 的规则不动。
 */
const useSnapStack = makeStyles({
  row: { display: "flex", flexWrap: "nowrap", alignItems: "center", gap: 0 },
  /** y → 1px 边与 Margin 1 见 xaml:49 的 Border 在模板里；Margin 恰好把 34 的按钮放进 36 的格子里 */
  cell: { position: "relative", width: "34px", height: "34px", margin: "0 1px", padding: 0, flexShrink: 0 },
});

function SnapStack({ children, className }: { children?: ReactNode; className?: string }) {
  const s = useSnapStack();
  return <div className={className ? s.row + " " + className : s.row}>{children}</div>;
}

/** RouteHud.cs:109-132 DrawSupport —— 「支援 n/6」+ 六个 34×34 小格 */
function SupportStrip({
  frame,
  onInventory,
  labelClass,
  cellClass,
  counterClass,
  emptyClass,
  className,
}: {
  frame: RouteFrame;
  onInventory?: () => void;
  labelClass: string;
  cellClass: string;
  counterClass: string;
  emptyClass: string;
  className: string;
}) {
  const entries = frame.support ?? [];
  return (
    <SnapStack className={className}>
      <span className={labelClass}>{`支援 ${entries.length}/6`}</span>
      {Array.from({ length: 6 }, (_, index) => {
        const entry = entries[index];
        /* RouteHud.cs:90/103 —— Button 34×34 Margin 1，外面那层 Border 1px（内容 34，不吞格子） */
        if (!entry) {
          return (
            <div key={index} className={cellClass} style={{ borderColor: "var(--ss-route-line)" }}>
              <div className={emptyClass}>＋</div>
            </div>
          );
        }
        return (
          <div key={index} className={cellClass} style={{ borderColor: "#70e0ff", background: "#071422" }}>
            {/* RouteHud.cs:90/96 —— Grid 里一张 Uniform 图；RouteNode 的模板不带内边距，图才会是 32 */}
            <NodeButton onClick={() => onInventory?.()} aria-label={entry.name} title={entry.name + "\n" + entry.detail}>
              <AssetImage path={entry.icon ? "assets/" + String(entry.icon) : ""} alt={entry.name} fit="contain" style={{ width: "100%", height: "100%", display: "block", border: "none", background: "transparent" }} />
              {/* RouteHud.cs:99 —— 角标 Border 是 Grid 的兄弟层（Right/Bottom），按文字定宽，不铺满 */}
              <span className={counterClass} style={{ width: "auto", height: "auto" }}>{index + 1}</span>
            </NodeButton>
          </div>
        );
      })}
    </SnapStack>
  );
}

/* ───────────── RaceDock（RouteHud.cs:14-22 DockSelection + xaml:466-470） ───────────── */

export type DockScreen = "route" | "shop" | "inventory" | "facility" | "mengsk";

export interface RaceDockProps {
  frame: RouteFrame;
  /** 当前停在哪一屏（WPF 的 selectedDock）：默认星图 */
  active?: "map" | "shop" | "inventory" | "facility" | "fiscal" | "policy";
  /** 换屏由屏幕给：这一层不认识路由（避免 screens/routes.tsx 的循环依赖） */
  onNavigate?: (screen: DockScreen) => void;
}

export function RaceDock({ frame, active = "map", onNavigate }: RaceDockProps) {
  const s = useStyles();
  const send = useSession().send;
  const race = dockRace(frame.race);
  const mengsk = frame.commander === "mengsk";
  const facility = facilityTitle(frame.commander);
  const pending = frame.mengskPending; // session.py:396 —— 无蒙斯克时后端自己给 0

  /** 点导航钮先发动作（RouteHud.cs:19-22 的行为：星图=refresh、商店=shop、军备库=inventory…），再换屏 */
  const go = (screen: DockScreen, send_: () => void) => {
    send_();
    onNavigate?.(screen);
  };

  /** RouteHud.cs:20-22 —— 选中 lit，其余 idle；悬停一律 lit */
  const skin = (key: string) => `nav-${race}-${active === key ? "lit" : "idle"}`;
  const hover = `nav-${race}-lit`;
  const tint = (key: string) => ({ color: active === key ? "#ffffff" : "lightsteelblue" });

  return (
    <div className={s.dock}>
      <div className={s.dockInner} style={{ maxWidth: mengsk ? 1080 : 832 }}>
        <div className={s.dockFrame}>
          <div className={s.dockButtons}>
            <RouteDestination skin={skin("map")} hoverSkin={hover} style={{ ...tint("map"), flex: 1 }} onClick={() => go("route", () => send({ action: "refresh" }))}>
              星图
            </RouteDestination>
            <RouteDestination skin={skin("shop")} hoverSkin={hover} style={{ ...tint("shop"), flex: 1 }} onClick={() => go("shop", () => send({ action: "shop" }))}>
              商店
            </RouteDestination>
            <RouteDestination skin={skin("inventory")} hoverSkin={hover} style={{ ...tint("inventory"), flex: 1 }} onClick={() => go("inventory", () => send({ action: "inventory" }))}>
              军备库
            </RouteDestination>
            {facility && (
              <RouteDestination skin={skin("facility")} hoverSkin={hover} style={{ ...tint("facility"), flex: 1 }} onClick={() => go("facility", () => send({ action: "facility" }))}>
                {facility}
              </RouteDestination>
            )}
            {/* 只要这一局是蒙斯克，或者当前就站在帝国指挥所里，两条主线都要有入口；
                否则进了帝国政策就没有回到帝国财政的路（RouteHud.cs:63 的六钮里有这两个）。 */}
            {(mengsk || active === "fiscal" || active === "policy") && (
              <RouteDestination skin={skin("fiscal")} hoverSkin={hover} style={{ ...tint("fiscal"), flex: 1 }} onClick={() => go("mengsk", () => send({ action: "mengsk_fiscal" }))}>
                帝国财政
              </RouteDestination>
            )}
            {(mengsk || active === "fiscal" || active === "policy") && (
              /* RouteHud.cs:63 —— 有待领取时「帝国政策 (n)」 */
              <RouteDestination skin={skin("policy")} hoverSkin={hover} style={{ ...tint("policy"), flex: 1 }} onClick={() => go("mengsk", () => send({ action: "mengsk_policy" }))}>
                {pending > 0 ? `帝国政策 (${pending})` : "帝国政策"}
              </RouteDestination>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
