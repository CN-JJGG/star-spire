import { useState, type ReactNode } from "react";
import type { GearSlot, RouteFrame } from "../../protocol/events";
import { Button } from "../../ui/Button";
import { Icon } from "../../ui/Icon";
import { t, useLang } from "../../i18n";
import { send } from "../../session/connect";
import { requestGear } from "../inventory/focus";
import { shopAvailable } from "./panels";
import { useTip } from "./Tip";

/**
 * 星图顶栏 + 物资/遗物条。三处 Kivy 源逐一对应：
 *
 *   slay_header（install_slay.py:1969-1986 装配、:2445-2470 刷新；slay_command_ui.py:1151-1166 给军费加徽章）
 *     48 高、spacing 8、padding [8,4,8,4]；旅程名（:1583-1592 顶掉标题那个 Label，halign left、shorten）
 *     → 军费徽章 172（面板 + 矿图标 28 + 「军费：N」15 号）→ INVENTORY → SHOP。
 *     商店不可用时宽度归零藏起来（:1551-1557）；仓库只在 slay 关闭时禁用（install_slay.py:1975），
 *     不跟商贩门槛走 —— 这一点与旧的 GATED 写法不同。
 *   refresh_dehaka_header（slay_command_ui.py:1435-1456）：只有德哈卡有「原始进化腔」110 宽按钮，
 *     门槛是 state_ready 且未在 launching。
 *   attach_route_hud（退役前快照 slay_adventure_gear.py:640-712；当前文件 :640 只剩注释）：
 *     竖条 96 高（冒险，含 30 高 act 页签行）/ 62；行 spacing 10；
 *     物资面板 60%（padding 8/4、spacing 6、标签 52 宽 11 号、格子 44x44 间距 5、已准备 76、物资/支援 94、待领取 76）、
 *     遗物面板 40%（标签 45 宽、全部 44）。支援视图固定 6 格（:656 的 6 if support_view），
 *     顶着物资栏显示 —— 这是本轮补上的缺项。
 *
 * 格子点开 gear_details（:691 物资 / :707 遗物）：详情数据在 inventory 帧的 archive 里，
 * 这里发 inventory 动作、由仓库面板展开那一条（./focus 的交接）。
 * 「已准备 / 待领取 / 全部」在 Kivy 是三个开合集弹窗的按钮（:690/:694/:708）；Web 的合集在仓库面板的
 * 装备档案里，本屏没有开档案的动作（screens/inventory 不归本屏改），所以仍按计数文字显示。
 */
const SUPPORT_CAPACITY = 6;

/** 本屏没有词条键的文案就地中英双语（词条表不归本屏改）。 */
const L = (lang: string, zh: string, en: string) => (lang === "enUS" ? en : zh);

export function RouteHud({ route }: { route: RouteFrame }) {
  const lang = useLang();
  const tip = useTip();
  // 物资/支援两栏：attach_route_hud 的 slay_consumable_view（:655/:685-687）。
  const [supportView, setSupportView] = useState(false);

  const ready = route.stateReady === true;
  const launching = route.launching === true;   // Kivy 的 manager.launching
  const supplies = route.supplies ?? [];
  const support = route.support ?? [];
  const relics = route.relics ?? [];
  const values = supportView ? support : supplies;
  const capacity = supportView ? SUPPORT_CAPACITY : route.capacity ?? supplies.length;
  const shop = shopAvailable(route);

  // gear_details 的正文 = 名称 + 详情；遗物带右下角计数（:707 的 slot(counter=…)）。
  const gear = (item: GearSlot): ReactNode => (
    <>
      <b>{item.name}</b>{"\n"}{item.detail}
      {item.counter != null ? "\n×" + item.counter : ""}
    </>
  );

  // Kivy 的 GearButton.on_release 直接调 gear_details：这里记下点的是哪一件，再让仓库面板去开档案。
  const openGear = (item: GearSlot) => {
    requestGear(item.name);
    send({ action: "inventory" });
  };

  const creditText = t("route.hud.credits") + (lang === "enUS" ? ": " : "：")
    + (ready ? route.credits : L(lang, "载入中…", "loading..."));

  return (
    <div className="route-hud">
      <div className="route-hud__bar">
        {/* 顶栏主题 —— slay_command_ui.py:1583-1592 用旅程名顶掉标题那个 Label，超长省略。 */}
        <span className="route-hud__run" title={route.runName}>{route.runName}</span>
        {/* 军费徽章（install_slay.py:2450-2465）：172 宽面板，图标 28，字 15，未就绪时是「载入中」。 */}
        <span className="route-hud__badge sc2-panel">
          <Icon name="icon-mineral-nobg.png" size={28} alt={t("route.hud.mineral")} />
          <b className="route-hud__credits">{creditText}</b>
        </span>
        <span className="route-hud__stat">
          <span className="route-hud__label">{t("route.hud.commander")}</span>
          <b>{route.commander || "—"}</b>
        </span>
        {/* 德哈卡入口（slay_command_ui.py:1444-1449）：110 宽，state_ready 且未 launching。 */}
        {route.commander === "dehaka" ? (
          <Button
            className="route-hud__action"
            disabled={!ready || launching}
            title={L(lang, "原始进化腔 · 原始器官与基因改造", "Primal Evolution Chamber · primal organs and gene editing")}
            onClick={() => send({ action: "facility" })}
          >
            {L(lang, "原始进化腔", "Primal Evolution Chamber")}
          </Button>
        ) : null}
        {/* 设施：Web 把指挥官设施/孟斯克国策/赏金合成一页（screens/facility），门槛跟德哈卡入口同一组。 */}
        <Button
          className="route-hud__action"
          disabled={!ready || launching}
          title={L(lang, "指挥官设施", "Commander facilities")}
          onClick={() => send({ action: "facility" })}
        >
          {t("route.entryFacility")}
        </Button>
        {/* 仓库（install_slay.py:1980）：只在 slay 关闭时禁用，不跟商贩门槛走。 */}
        <Button className="route-hud__action" onClick={() => send({ action: "inventory" })}>
          {t("route.entryInventory")}
        </Button>
        {/* 商店（slay_command_ui.py:1551-1557）：不可用时宽度归零藏起来；无尽模式一律放行。 */}
        {shop ? (
          <Button className="route-hud__action" onClick={() => send({ action: "shop" })}>
            {t("route.entryShop")}
          </Button>
        ) : null}
        {/* 自由选关是 Web 的开发者开关（run.json 的 developer_free_select），Kivy 只在旅程设置里写它；
            入口条件与后端同一组：标准冒险模式、且不在关卡中（actions/route.py:8 的 set_free_select 门槛）。
            注意 adventureMode 是远征模式（protocol/events.ts 的 adventure_mode），不是 game_mode 的 "adventure"。
            样式是 Kivy 的 slay_active 按钮（accent 边 + 0.9 发光条），开 = 按下。 */}
        {route.mode === "adventure" && !route.running ? (
          <Button
            className="route-hud__action"
            variant={route.freeSelect ? "primary" : "default"}
            aria-pressed={route.freeSelect}
            title={t("route.freeSelectHint")}
            onClick={() => send({ action: "set_free_select", enabled: !route.freeSelect })}
          >
            {t("route.freeSelect")}
          </Button>
        ) : null}
      </div>

      {/* act 页签（attach_route_hud:663-668）：30 高、spacing 6，只有冒险模式有；当前页 slay_active。 */}
      {route.adventureMode === true && (route.sectors ?? []).length ? (
        <div className="route-hud__pages" role="tablist" aria-label={t("route.sectors")}>
          {(route.sectors ?? []).map((sector) => (
            <Button
              key={sector.id}
              className="route-hud__page"
              role="tab"
              aria-selected={sector.id === route.viewAct}
              variant={sector.id === route.viewAct ? "primary" : "default"}
              disabled={!sector.enabled}
              onClick={() => send({ action: "sector", sector: sector.id })}
            >
              {sector.name}
            </Button>
          ))}
        </div>
      ) : null}

      <div className="route-hud__gear">
        {/* 物资栏 60%（:669-690）。 */}
        <div className="route-gear sc2-panel">
          <span className="route-gear__label">
            {supportView ? L(lang, "支援", "Support") : t("route.hud.supplies")}<br />{values.length}/{capacity}
          </span>
          <div className="route-gear__bank">
            {Array.from({ length: capacity }, (_, index) => {
              const item = values[index];
              // 空格子照 Kivy 是 disabled 的槽位（:678），只留序号，点不开详情。
              if (!item) {
                return (
                  <span key={index} className="route-gear__slot route-gear__slot--empty">
                    <em>{index + 1}</em>
                  </span>
                );
              }
              return (
                <button
                  key={item.name + index}
                  type="button"
                  className="route-gear__slot"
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
          {/* 已准备一直显示（:690 无条件 add_widget），计数为 0 也是「已准备 0」。 */}
          <span className="route-gear__note">{t("route.hud.prepared")} {route.prepared}</span>
          {/* 物资 / 支援（:685-687 的 toggle，94 宽）。 */}
          <Button className="route-gear__action" onClick={() => setSupportView((on) => !on)}>
            {L(lang, "物资 / 支援", "Supplies / Support")}
          </Button>
          {route.unclaimed > 0 && <span className="route-gear__note">{t("route.hud.unclaimed")} {route.unclaimed}</span>}
        </div>
        {/* 遗物栏 40%（:692-709）。 */}
        <div className="route-gear sc2-panel">
          <span className="route-gear__label route-gear__label--relics">{t("route.hud.relics")}<br />{relics.length}</span>
          <div className="route-gear__bank">
            {relics.length === 0 && <span className="route-gear__empty">{t("route.hud.noRelics")}</span>}
            {relics.map((item, index) => (
              <button
                key={item.name + index}
                type="button"
                className="route-gear__slot"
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
