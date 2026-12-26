import type { RouteFrame } from "../protocol/frames";
import { useSession } from "../session/client";
import { latestOf, useFrames } from "../session/store";
import { accentOf } from "../screens/setup/data";
import { DockBar, DockButton } from "../ui/dock";
import { AssetImage } from "../ui/AssetImage";
import { skinOf } from "../ui/dock/skins";
import type { ScreenName } from "./frameRoutes";

/**
 * RaceDock（xaml:466-470，51px）—— 底部六个导航钮，**凡是 Route 可见的屏都在**。
 *
 * xaml:466 的 Visibility 绑定 `Route.Visibility`，而 Market / BagPanel / FacilityPanel 是
 * Route 的兄弟面板（RowSpan=2 + Margin 0,54,0,0），Route 一直在下面 —— 所以在基线里，
 * 商店 / 军备库 / 设施 / 帝国财政都看得见这条导航，「星图」钮就是回星图的入口
 * （RouteHud.cs:19-22：点星图先发 refresh 再换屏）。
 *
 * 星图屏自带 <RaceDock/>；这条路由壳只给「从星图跳过去的那些屏」补上同一条，
 * 免得玩家进了商店就出不来。
 *
 * RaceDock 的实现住在这里（六屏共用的全局外框）；screens/route/Hud.tsx 只转发导出名。
 */
export const STUKOV_PANELS = {
  culture: { title: "感染培养处", icon: "btn-upgrade-zerg-stukov-infestedciviliansleap.png" },
  lab: { title: "基因实验室", icon: "btn-upgrade-zerg-rapidgenesis.png" },
} as const;
type StukovPanel = keyof typeof STUKOV_PANELS;
type FacilityPanel = StukovPanel | "bounty" | "cantina" | "leviathan";

export function stukovPanel(value?: string): StukovPanel | undefined {
  if (value === "culture" || value === "lab") return value;
}

export type DockActive = "map" | "shop" | "inventory" | "facility" | "fiscal" | "policy" | FacilityPanel;

const ACTIVE: Partial<Record<ScreenName, DockActive>> = {
  route: "map",
  story: "map", // 事件场景在星图内容格里（Encounter.cs:134 把 Route 一并点亮）
  shop: "shop",
  inventory: "inventory",
  facility: "facility",
  mengsk: "fiscal",
};

/** 这一屏该点亮哪个导航钮；null = 这屏没有 RaceDock（主菜单 / 选角 / 独立窗口）。 */
export function dockActive(screen: ScreenName, mengskTab?: "fiscal" | "policy", facilityPanel?: FacilityPanel): DockActive | null {
  if (screen === "facility" && facilityPanel) return facilityPanel;
  return screen === "mengsk" && mengskTab ? mengskTab : ACTIVE[screen] ?? null;
}

export interface JourneyDockProps {
  frame: RouteFrame | null;
  screen: ScreenName;
  mengskTab?: "fiscal" | "policy";
  facilityPanel?: FacilityPanel;
  onNavigate: (screen: string) => void;
}

/** 星图屏以外、由路由壳补挂的 RaceDock；没有 route 帧就没有旅程，不渲染。 */
export function JourneyDock({ frame, screen, mengskTab, facilityPanel, onNavigate }: JourneyDockProps) {
  const active = dockActive(screen, mengskTab, frame?.commander === "stukov" || frame?.commander === "raynor" || frame?.commander === "kerrigan" ? facilityPanel : undefined);
  if (!frame || active === null) return null;
  return <RaceDock frame={frame} active={active} onNavigate={onNavigate} />;
}

/* ───────────── RaceDock（RouteHud.cs:14-22 DockSelection + xaml:466-470） ───────────── */

export type DockScreen = "route" | "shop" | "inventory" | "facility" | "mengsk" | `facility/${FacilityPanel}`;

export interface RaceDockProps {
  frame: RouteFrame;
  /** 当前停在哪一屏（WPF 的 selectedDock）：默认星图 */
  active?: DockActive;
  /** 换屏由屏幕给：这一层不认识路由（避免 screens/routes.tsx 的循环依赖） */
  onNavigate?: (screen: DockScreen) => void;
}

/** Facility.cs:13-21 —— FacilityTitle（空串表示这一屏不存在） */
export function facilityTitle(commander: string): string {
  switch (commander) {
    case "abathur": return "生物编辑器";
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

export function RaceDock({ frame, active = "map", onNavigate }: RaceDockProps) {
  const send = useSession().send;
  const mengsk = frame.commander === "mengsk";
  const stukov = frame.commander === "stukov";
  const latestFacility = latestOf(useFrames(), "facility");
  const planets = latestFacility?.commander === "kerrigan" && latestFacility.seq >= frame.seq
    ? latestFacility.leviathan?.pending.length ?? 0 : frame.leviathanPending ?? 0;
  const lab = latestFacility?.commander === "stukov" && latestFacility.seq >= frame.seq ? latestFacility.lab : undefined;
  const pendingAscensions = lab?.hero?.ascensions?.filter((entry) => entry.available).length ?? frame.stukovAscensionPending ?? 0;
  const pendingResearch = lab ? lab.protossResearch?.pending ?? 0 : frame.stukovResearchPending ?? 0;
  const labPending = pendingAscensions + pendingResearch;
  const facility = facilityTitle(frame.commander);
  const pending = frame.mengskPending; // session.py:396 —— 无蒙斯克时后端自己给 0
  const theme = accentOf(frame.commander);

  /** 其他入口先发送对应动作。商店由目标页面统一请求新报价。 */
  const go = (screen: DockScreen, send_: () => void) => {
    send_();
    onNavigate?.(screen);
  };

  /** RouteHud.cs:20-22 —— 选中 lit，其余 idle；外观由 ui/dock.tsx 的 DockButton 表达 */
  return (
    <DockBar maxWidth={mengsk || stukov || frame.commander === "kerrigan" ? 1080 : 832} accent={theme.accent} ink={theme.ink} skin={skinOf(frame.commander)}>
      <DockButton index="01" active={active === "map"} onClick={() => go("route", () => send({ action: "refresh" }))}>
        星图
      </DockButton>
      <DockButton index="02" active={active === "shop"} onClick={() => { if (active !== "shop") onNavigate?.("shop"); }}>
        商店
      </DockButton>
      <DockButton index="03" active={active === "inventory"} onClick={() => go("inventory", () => send({ action: "inventory" }))}>
        军备库
      </DockButton>
      {facility && (
        <DockButton index="04" active={active === "facility"} onClick={() => { if (active !== "facility") onNavigate?.("facility"); }}>
          {stukov ? "进化腔" : facility}
        </DockButton>
      )}
      {frame.commander === "kerrigan" && (
        <DockButton index="05" active={active === "leviathan"} onClick={() => onNavigate?.("facility/leviathan")}
          title={planets ? `有 ${planets} 颗星球待处置` : "虫母议会、异变进化与星球征服"}>
          {planets ? `利维坦 (${planets})` : "利维坦"}
        </DockButton>
      )}
      {frame.commander === "raynor" && <>
        <DockButton index="05" active={active === "bounty"} onClick={() => onNavigate?.("facility/bounty")}>悬赏栏</DockButton>
        <DockButton index="06" active={active === "cantina"} onClick={() => onNavigate?.("facility/cantina")}>游骑兵酒吧</DockButton>
      </>}
      {stukov && (["culture", "lab"] as const).map((panel, index) => {
        if (panel === "lab" && !frame.stukovLab) return null;
        const { title, icon } = STUKOV_PANELS[panel];
        return (
          <DockButton key={panel} index={index === 0 ? "05" : "06"} active={active === panel}
            title={panel === "lab" && labPending > 0 ? `${title} · ${labPending} 项待选择` : title}
            onClick={() => onNavigate?.(`facility/${panel}`)}>
            <AssetImage path={`assets/icons/${icon}`} width={16} height={16} fit="contain" className="ss-stukov-dock-icon" />
            {panel === "lab" && labPending > 0 ? `${title} (${labPending})` : title}
          </DockButton>
        );
      })}
      {/* 只要这一局是蒙斯克，或者当前就站在帝国指挥所里，两条主线都要有入口；
          否则进了帝国政策就没有回到帝国财政的路（RouteHud.cs:63 的六钮里有这两个）。 */}
      {(mengsk || active === "fiscal" || active === "policy") && (
        <DockButton index="05" active={active === "fiscal"} onClick={() => go("mengsk", () => send({ action: "mengsk_fiscal" }))}>
          帝国财政
        </DockButton>
      )}
      {(mengsk || active === "fiscal" || active === "policy") && (
        /* RouteHud.cs:63 —— 有待领取时「帝国政策 (n)」 */
        <DockButton index="06" active={active === "policy"} onClick={() => go("mengsk", () => send({ action: "mengsk_policy" }))}>
          {pending > 0 ? `帝国政策 (${pending})` : "帝国政策"}
        </DockButton>
      )}
    </DockBar>
  );
}
