import type { ComponentProps, CSSProperties, ReactNode } from "react";
import { BookOpen, Compass, Gift, Menu, ScrollText, Settings, Trophy, Volume2, VolumeX } from "lucide-react";
import { useSession } from "../../session/client";
import { useSupport, useWallet } from "../../session/store";
import type { GearSlot, RouteFrame } from "../../protocol/frames";
import { accentOf } from "../../screens/setup/data";
import { AssetImage } from "../AssetImage";
import { pub } from "../paths";
import { GameTooltip } from "../primitives";
import "./topbar.css";

/**
 * 54px 顶栏（RouteHud.cs:52-85 RenderLoadout + BridgeWindow.xaml:53-87）。
 *
 * 实现体在 ui/topbar：topbar.css 是基座与六套皮肤（纯 CSS 几何，没有手绘 SVG），
 * 皮肤的辨识靠底板材质、边框造型、两条轨道带与真实美术（指挥官头像）。
 * screens/route/Hud.tsx 只转发这里的导出。
 */

/** RouteChart.cs:168-178 RenderRoute 的 SectorName 文案 */
export function sectorLine(frame: RouteFrame): string {
  const sector = frame.sector ?? "";
  let text = sector.length > 0 ? "冒险航线 · " + sector : "当前航线";
  if (frame.viewAct === frame.activeAct) text = "第 " + frame.floor + " 层 · " + (sector.length > 0 ? sector : "当前航线");
  return text;
}

/** 指挥官 → 皮肤；认不出来就不给 data-skin，顶栏退回基座（也不画头像，免得缺图） */
export type SkinId = "terran" | "zerg" | "protoss" | "dominion" | "infested" | "primal";
const SKIN_OF: Record<string, SkinId> = {
  raynor: "terran",
  kerrigan: "zerg",
  artanis: "protoss",
  mengsk: "dominion",
  stukov: "infested",
  dehaka: "primal",
};

const ICON = { size: 14, strokeWidth: 1.8 } as const;

export type TopBarButtonProps = Omit<ComponentProps<"button">, "children"> & {
  /** 按钮左侧的图标（统一 14px，颜色跟着按钮的态走） */
  icon: ReactNode;
  /** accent = 主题色强调（查看航线）；gold = 皮肤的次色（待领取） */
  tone?: "accent" | "gold";
  children: ReactNode;
};

/** 顶栏的统一按钮：等高、图标 + 文字；悬停亮环、按下压暗、禁用降透明度且不响应悬停。 */
export function TopBarButton({ icon, tone, className, children, ...props }: TopBarButtonProps) {
  return (
    <button type="button" className={className ? "ss-tb__btn " + className : "ss-tb__btn"} data-tone={tone} {...props}>
      <span className="ss-tb__btn-icon" aria-hidden>
        {icon}
      </span>
      <span className="ss-tb__btn-label">{children}</span>
    </button>
  );
}

/** 皮肤 → 种族设计语言：造型（切角 / 圆角 / 环厚）由它决定，底板材质与轨道纹理由 data-skin 决定。 */
const RACE_OF: Record<SkinId, "terran" | "protoss" | "zerg"> = {
  terran: "terran",
  dominion: "terran",
  protoss: "protoss",
  zerg: "zerg",
  infested: "zerg",
  primal: "zerg",
};

/** 皮肤 → 阵营面板（真实美术，CommandSkin.cs 的九宫格）：给头像当框，一眼认出是谁的顶栏。 */
const PANEL_OF: Record<SkinId, string> = {
  terran: "theme/Blizzard/Factions/terran-panel.png",
  zerg: "theme/Blizzard/Factions/swarm-panel.png",
  protoss: "theme/Blizzard/Factions/protoss-panel.png",
  dominion: "theme/Blizzard/Factions/dominion-panel.png",
  infested: "theme/Blizzard/Factions/infested-panel.png",
  primal: "theme/Blizzard/Primal/primal-panel.png",
};

/** 指挥官头像：assets/commanders/<id>_icon.png 的 80×96 胸像（真实美术，缩到 34px 显示，不放大）。 */
export function TopBarPortrait({ commander }: { commander: string }) {
  return (
    <span className="ss-tb__portrait" aria-hidden>
      <AssetImage path={"assets/commanders/" + commander + "_icon.png"} alt="" fit="cover" className="ss-tb__portrait-img" />
    </span>
  );
}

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
  onMenu: () => void;
  onConsole?: () => void;
  onSettings?: () => void;
  onWiki?: () => void;
  onAudio?: () => void;
  audioLabel?: string;
  onInventory?: () => void;
}

export function Hud({
  frame,
  title,
  status,
  effects,
  onMenu,
  onConsole,
  onSettings,
  onWiki,
  onAudio,
  audioLabel,
  onInventory,
}: HudProps) {
  const send = useSession().send;
  const skin = SKIN_OF[frame.commander];
  const wallet = useWallet() ?? frame;
  const gear = useSupport() ?? frame;
  const negative = wallet.credits < 0;
  const floor = wallet.creditFloor;
  const tip = floor < 0 ? `当前军费：${wallet.credits}｜透支底线：${floor} 军费` : null;
  /* 调用方把「静音 / 开声」当动作文案给（SessionChrome：静音时给「开声」）；图标按当前状态画 */
  const muted = audioLabel === "开声";

  const credits = (
    <div className="ss-tb__pill">
      {/* xaml:80 —— icon_minerals 16×16 */}
      <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" className="ss-tb__pill-icon" width={16} height={16} alt="军费" />
      {/* RouteHud.cs:69 —— 负数用红字 */}
      <span className="ss-tb__credits" data-negative={negative ? "" : undefined}>
        {wallet.credits}
      </span>
    </div>
  );

  /* 主题色与阵营面板都按指挥官注入：面板只给有皮肤的指挥官，基座保持无框 */
  const theme = {
    "--tb-accent": accentOf(frame.commander).accent,
    ...(skin ? { "--tb-panel": `url("${pub(PANEL_OF[skin])}")` } : null),
  } as CSSProperties;

  return (
    <div className="ss-tb" data-skin={skin} data-race={skin ? RACE_OF[skin] : undefined} style={theme}>
      <span className="ss-tb__top" aria-hidden />
      <span className="ss-tb__rail" aria-hidden />
      <div className="ss-tb__zone ss-tb__left">
        {/* xaml:58-59 —— 菜单 / 日志 */}
        <div className="ss-tb__tools" role="group" aria-label="旅程工具">
          <TopBarButton icon={<Menu {...ICON} />} onClick={onMenu}>
            菜单
          </TopBarButton>
          <TopBarButton icon={<ScrollText {...ICON} />} onClick={onConsole}>
            日志
          </TopBarButton>
        </div>
        <span className="ss-tb__sep" aria-hidden />
        {skin ? <TopBarPortrait commander={frame.commander} /> : null}
        <div className="ss-tb__titles">
          <div className="ss-tb__title" title={title}>
            {title}
          </div>
          <div className="ss-tb__sector" title={sectorLine(frame)}>
            {sectorLine(frame)}
          </div>
        </div>
      </div>

      <div className="ss-tb__zone ss-tb__center">
        {tip ? (
          <GameTooltip frame={`tooltip-${frame.race}`} content={<>{tip}</>} relationship="description">
            {credits}
          </GameTooltip>
        ) : (
          credits
        )}
        {status ? <span className="ss-tb__status">{status}</span> : null}
      </div>

      <div className="ss-tb__zone ss-tb__right">
        {/* xaml:68-73 —— 右侧工具条；回调缺失的按钮照旧禁用 */}
        {effects ? (
          <TopBarButton tone="accent" icon={<Compass {...ICON} />} onClick={effects.onClick}>
            {effects.label}
          </TopBarButton>
        ) : null}
        {/* RouteHud.cs:83 StoredGear —— 待领取 N，只在有存货时出现；点开走 stored */}
        {gear.unclaimed > 0 ? (
          <TopBarButton tone="gold" icon={<Gift {...ICON} />} onClick={() => send({ action: "stored" })}>
            {`待领取 ${gear.unclaimed}`}
          </TopBarButton>
        ) : null}
        {/* 胜利结算已落盘，下一关不靠领奖就能打；这条只是把还没领的战后奖励重新打开（reward 不带 option）。 */}
        {frame.rewardsPending > 0 ? (
          <TopBarButton tone="gold" icon={<Trophy {...ICON} />} onClick={() => send({ action: "reward" })}>
            {`战后奖励 ${frame.rewardsPending}`}
          </TopBarButton>
        ) : null}
        {/* RouteHud.cs:81 GearHud —— gearEnabled 关掉时整条支援栏隐藏 */}
        {gear.gearEnabled ? <SupportStrip entries={gear.support ?? []} onInventory={onInventory} /> : null}
        <span className="ss-tb__sep" aria-hidden />
        <div className="ss-tb__tools" role="group" aria-label="启动器工具">
          <TopBarButton icon={muted ? <VolumeX {...ICON} /> : <Volume2 {...ICON} />} onClick={onAudio} disabled={!onAudio}>
            {audioLabel ?? "静音"}
          </TopBarButton>
          <TopBarButton icon={<BookOpen {...ICON} />} onClick={onWiki} disabled={!onWiki}>
            资料
          </TopBarButton>
          <TopBarButton icon={<Settings {...ICON} />} onClick={onSettings} disabled={!onSettings}>
            设置
          </TopBarButton>
        </div>
      </div>
    </div>
  );
}

/** RouteHud.cs:109-132 DrawSupport —— 「支援 n/6」+ 六个 34×34 小格 */
function SupportStrip({ entries, onInventory }: { entries: GearSlot[]; onInventory?: () => void }) {
  return (
    <div className="ss-tb__gear">
      <span className="ss-tb__gear-label">{`支援 ${entries.length}/6`}</span>
      {Array.from({ length: 6 }, (_, index) => {
        const entry = entries[index];
        if (!entry) {
          return (
            <div key={index} className="ss-tb__slot">
              <span className="ss-tb__slot-empty">＋</span>
            </div>
          );
        }
        return (
          <div key={index} className="ss-tb__slot" data-filled>
            <button type="button" className="ss-tb__slot-btn" onClick={() => onInventory?.()} aria-label={entry.name} title={entry.name + "\n" + entry.detail}>
              <AssetImage path={entry.icon ? "assets/" + String(entry.icon) : ""} alt={entry.name} fit="contain" className="ss-tb__slot-icon" />
              {/* RouteHud.cs:99 —— 序号角标 */}
              <span className="ss-tb__slot-count">{index + 1}</span>
            </button>
          </div>
        );
      })}
    </div>
  );
}
