import type { CSSProperties } from "react";
import { useSession } from "../../session/client";
import type { RouteFrame } from "../../protocol/frames";
import { accentOf } from "../../screens/setup/data";
import { AssetImage } from "../AssetImage";
import { GameTooltip } from "../primitives";
import { SkinEmblem, SkinOrnament, type SkinId } from "./ornaments";
import "./topbar.css";

/**
 * 54px 顶栏（RouteHud.cs:52-85 RenderLoadout + BridgeWindow.xaml:53-87）。
 *
 * 实现体在 ui/topbar：topbar.css 是基座与六套皮肤，ornaments.tsx 是皮肤的几何。
 * screens/route/Hud.tsx 只转发这里的导出（它还要留 RaceDock 给底栏那条线）。
 */

/** RouteChart.cs:168-178 RenderRoute 的 SectorName 文案 */
export function sectorLine(frame: RouteFrame): string {
  const sector = frame.sector ?? "";
  let text = sector.length > 0 ? "冒险航线 · " + sector : "当前航线";
  if (frame.viewAct === frame.activeAct) text = "第 " + frame.floor + " 层 · " + (sector.length > 0 ? sector : "当前航线");
  if (frame.outdated) text += " · " + (frame.dataIssue || "请检查地图和模组版本");
  return text;
}

/** 指挥官 → 皮肤；认不出来就不给 data-skin，顶栏退回基座 */
const SKIN_OF: Record<string, SkinId> = {
  raynor: "terran",
  kerrigan: "zerg",
  artanis: "protoss",
  mengsk: "dominion",
  stukov: "infested",
  dehaka: "primal",
};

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
  const negative = frame.credits < 0;
  const floor = frame.creditFloor;
  const tip = floor < 0 ? `当前军费：${frame.credits}｜透支底线：${floor} 军费` : null;

  const credits = (
    <div className="ss-tb__pill">
      {/* xaml:80 —— icon_minerals 16×16 */}
      <AssetImage path="theme/Blizzard/Factions/icon_minerals.png" className="ss-tb__pill-icon" width={16} height={16} alt="军费" />
      {/* RouteHud.cs:69 —— 负数用红字 */}
      <span className="ss-tb__credits" data-negative={negative ? "" : undefined}>
        {frame.credits}
      </span>
    </div>
  );

  return (
    <div className="ss-tb" data-skin={skin} style={{ "--tb-accent": accentOf(frame.commander).accent } as CSSProperties}>
      <SkinOrnament skin={skin} />
      <span className="ss-tb__rail" aria-hidden />
      <div className="ss-tb__zone ss-tb__left">
        {/* xaml:58-59 —— 菜单 / 日志 */}
        <button type="button" className="ss-tb__btn" onClick={onMenu}>
          菜单
        </button>
        <button type="button" className="ss-tb__btn" onClick={onConsole}>
          日志
        </button>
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
        <SkinEmblem skin={skin} />
      </div>

      <div className="ss-tb__zone ss-tb__right">
        {/* xaml:68-73 —— 右侧工具条；回调缺失的按钮照旧禁用 */}
        {effects ? (
          <button type="button" className="ss-tb__btn" data-tone="accent" onClick={effects.onClick}>
            {effects.label}
          </button>
        ) : null}
        {/* RouteHud.cs:83 StoredGear —— 待领取 N，只在有存货时出现；点开走 stored */}
        {frame.unclaimed > 0 ? (
          <button type="button" className="ss-tb__btn" data-tone="gold" onClick={() => send({ action: "stored" })}>
            待领取 {frame.unclaimed}
          </button>
        ) : null}
        {/* RouteHud.cs:81 GearHud —— gearEnabled 关掉时整条支援栏隐藏 */}
        {frame.gearEnabled ? <SupportStrip frame={frame} onInventory={onInventory} /> : null}
        <button type="button" className="ss-tb__btn" onClick={onAudio} disabled={!onAudio}>
          {audioLabel ?? "静音"}
        </button>
        <button type="button" className="ss-tb__btn" onClick={onWiki} disabled={!onWiki}>
          资料
        </button>
        <button type="button" className="ss-tb__btn" onClick={onSettings} disabled={!onSettings}>
          设置
        </button>
      </div>
    </div>
  );
}

/** RouteHud.cs:109-132 DrawSupport —— 「支援 n/6」+ 六个 34×34 小格 */
function SupportStrip({ frame, onInventory }: { frame: RouteFrame; onInventory?: () => void }) {
  const entries = frame.support ?? [];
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
