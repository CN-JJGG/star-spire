import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { LockBanner } from "../../ui/blocks";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { CommanderPanels, Services } from "./Panels";
import { CommanderPanel } from "./CommanderPanel";
import { PrimalPanels } from "./PrimalChamber";
import { fillNodes, identity, raceName } from "./parts";
import { t, useLang } from "../../i18n";
import type { ShellFrame } from "../../protocol/events";
import "./facility.css";

/**
 * 设施（指挥官设施）—— 读 useSession().facility 的全量快照；facility.running 为真时只读，
 * 与商店同一把战斗锁（session.py 的 _FACILITY_AND_SHOP_ACTIONS）；提示条走共享 LockBanner。
 *
 * Kivy 源：slay_commander_ui.build_page（指挥官身份：种族 14/值 17、初始兵种、特色军需品；
 * 外壳 padding 32/18/32/20、spacing 12、标题 25、副标 13）、slay_mengsk_statecraft.ui_snapshot、
 * slay_dehaka_ui.EvolutionEditor。数值在 facility.css 里按 dp 1:1 抄。
 *
 * 德哈卡页两张卡同屏：指挥官卡在左（build_page 的 details 区 :204-262，:224-228 给他换成
 * 「初始军团」与「跳虫 · 刺蛇 · 蟑螂」），原始进化腔在右（slay_dehaka_ui.EvolutionEditor:135，
 * Kivy 侧由 open_panel:998 单独开窗，不是这一页的一块）。
 *
 * 与 Kivy 不等价：
 * - 面板底纹/描边是 CSS 渐变 + border（Kivy 是 canvas Color+Rectangle），见 web/docs/parity.md。
 * - 指挥官详情卡（CommanderPanel）的数据是 facility 帧的 detail 键：立绘/背景走 /assets/commanders，
 *   由后端 actions/facility.py 的 commander_detail() 发（旧帧没有这个键就不画）。
 * - 标题「指挥官设施」与 HUD 的军费行是新增的（Kivy 侧这一页没有这两块），其余文案照抄。
 */
/** 与 session.py 抛出的 BATTLE_LOCK_NOTICE（web/backend/slay_web/actions/battle.py:11）逐字一致。 */
const LOCK_KEY = "shop.lockBanner" as const;

export function Facility() {
  useLang(); // 订阅语言：setLang 之后本屏（含子面板）重渲染。
  const facility = useSession().facility;
  if (!facility) return <div className="facility__empty">{t("facility.waiting")}</div>;

  const locked = facility.running;
  const primal = facility.commander === "dehaka";
  return (
    <section className="facility">
      <Hud frame={facility} />
      {locked ? (
        <LockBanner text={t(LOCK_KEY)} />
      ) : null}
      <div className={gridClass(primal, Boolean(facility.detail))}>
        <CommanderPanel frame={facility} />
        {primal ? <PrimalPanels locked={locked} /> : <CommanderPanels frame={facility} locked={locked} />}
      </div>
      <Services
        frame={facility}
        locked={locked}
        includeOffers={primal || facility.commander === "mengsk"}
      />
    </section>
  );
}

/** 列数跟着「卡片在不在」走：德哈卡多一张指挥官卡，网格多一列（detail 缺席的旧帧不留空列）。 */
function gridClass(primal: boolean, detail: boolean) {
  if (primal) return detail
    ? "facility__grid facility__grid--primal facility__grid--primal-cmdr"
    : "facility__grid facility__grid--primal";
  return detail ? "facility__grid facility__grid--cmdr" : "facility__grid";
}

function Hud({ frame }: { frame: ShellFrame }) {
  const who = identity(frame.commander);
  return (
    <Panel variant="flat" className="facility__hud">
      <h1 className="facility__title">{t("facility.title")}</h1>
      <span className="facility__sub">{t("facility.subtitle")}</span>
      <span className="facility__identity">
        <b>{t(who.name)}</b>
        {who.races.map((race) => <span key={race}>{raceName(race)}</span>)}
        <span>{fillNodes(t("facility.armyLine"), t(who.armyLabel), t(who.army))}</span>
      </span>
      <span className="facility__stat"><span>{t("route.hud.credits")}</span><b>{frame.credits}</b></span>
      <span className="facility__stat"><span>{t("facility.creditFloor")}</span><b>{frame.creditFloor}</b></span>
      <span className="facility__hud-actions">
        <Button onClick={() => send({ action: "facility" })}>{t("facility.refresh")}</Button>
      </span>
    </Panel>
  );
}
