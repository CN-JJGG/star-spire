import type { ReactNode } from "react";
import type { RouteFrame } from "../../protocol/events";
import { Icon } from "../../ui/Icon";
import { t } from "../../i18n";
import { send } from "../../session/connect";
import { requestGear } from "../inventory/focus";
import { useTip } from "./Tip";

/**
 * 左上 HUD —— 移植 build_chart 顶部的军费徽章与 slay_adventure_gear.attach_route_hud 的物资/遗物条：
 * 徽章 172 宽（矿图标 28 + 数字），物资格 44×44、间距 5、容量数字，遗物格 44×44 带计数。
 * 格子可点：attach_route_hud 的 on_release 直接开 gear_details（退役前快照的 :691 物资 / :707 遗物），
 * 这里发 inventory 动作，由仓库面板的装备档案展开那一条（详情数据在 inventory 帧的 archive 里）。
 * 「已准备 / 待领取」仍不可点（入口在仓库面板）。
 * tooltip 走 ./Tip 的 markup 卡片：格子里是 `[b]名称[/b] + 说明`（slay_room_ui.gear_details
 * :192-236 的正文，ServerToolTip 同 Tab），原生 title 做不到加粗与多行。
 * 格子里的物资/遗物名与说明是后端帧字段，不进词条表；标签文案走 i18n。
 */
export function RouteHud({ route }: { route: RouteFrame }) {
  const supplies = route.supplies ?? [];
  const relics = route.relics ?? [];
  const capacity = route.capacity ?? supplies.length;
  const tip = useTip();
  // gear_details 的正文 = 名称 + 详情；遗物带右下角计数（:152-163）。
  const gear = (item: { name: string; detail: string; counter?: number | null }): ReactNode => (
    <>
      <b>{item.name}</b>{"\n"}{item.detail}
      {item.counter != null ? `\n×${item.counter}` : ""}
    </>
  );

  // Kivy 的 GearButton.on_release 直接调 gear_details：这里记下点的是哪一件，再让仓库面板去开档案。
  const openGear = (item: { name: string }) => {
    requestGear(item.name);
    send({ action: "inventory" });
  };

  return (
    <div className="route-hud">
      <div className="route-hud__row">
        <span className="route-hud__credits">
          <span className="route-hud__label">{t("route.hud.credits")}</span>
          <Icon name="icon-mineral-nobg.png" size={28} alt={t("route.hud.mineral")} />
          <b>{route.credits}</b>
        </span>
        <span className="route-hud__stat">
          <span className="route-hud__label">{t("route.hud.commander")}</span>
          <b>{route.commander || "—"}</b>
        </span>
        {/* 顶栏旅程名：Kivy 的 manager.slay_run_name（slay_command_ui.py:1583-1592）。 */}
        {route.runName ? <span className="route-hud__run">{route.runName}</span> : null}
      </div>
      <div className="route-hud__gear">
        <div className="route-gear">
          <span className="route-gear__label">{t("route.hud.supplies")}<br />{supplies.length}/{capacity}</span>
          <div className="route-gear__bank">
            {Array.from({ length: capacity }, (_, index) => {
              const item = supplies[index];
              // 空格子照 Kivy 是 disabled 的按钮（:689），只留序号，点不开详情。
              if (!item) {
                return (
                  <span key={index} className="route-gear__slot route-gear__slot--empty">
                    <em>{index + 1}</em>
                  </span>
                );
              }
              return (
                <button
                  key={item.name}
                  type="button"
                  className="route-gear__slot"
                  style={{ padding: 0 }}
                  aria-label={item.name}
                  onClick={() => openGear(item)}
                  {...tip.bind(gear(item))}
                >
                  <Icon name={item.icon} size={40} alt="" />
                  <em>{index + 1}</em>
                </button>
              );
            })}
          </div>
          {route.prepared > 0 && <span className="route-gear__note">{t("route.hud.prepared")} {route.prepared}</span>}
          {route.unclaimed > 0 && <span className="route-gear__note">{t("route.hud.unclaimed")} {route.unclaimed}</span>}
        </div>
        <div className="route-gear">
          <span className="route-gear__label route-gear__label--relics">{t("route.hud.relics")}<br />{relics.length}</span>
          <div className="route-gear__bank">
            {relics.length === 0 && <span className="route-gear__empty">{t("route.hud.noRelics")}</span>}
            {relics.map((item) => (
              <button
                key={item.name}
                type="button"
                className="route-gear__slot"
                style={{ padding: 0 }}
                aria-label={item.name}
                onClick={() => openGear(item)}
                {...tip.bind(gear(item))}
              >
                <Icon name={item.icon} size={40} alt="" />
                {item.counter != null && <em>{item.counter}</em>}
              </button>
            ))}
          </div>
        </div>
      </div>
      {tip.card}
    </div>
  );
}
