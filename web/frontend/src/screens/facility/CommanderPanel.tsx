import { Fragment } from "react";
import type { CommanderSupply, ShellFrame } from "../../protocol/events";
import { send } from "../../session/connect";
import { t } from "../../i18n";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { useTip } from "../route/Tip";
import { Rich, assetUrl } from "../story/parts";
import { raceName } from "./parts";

/**
 * 指挥官详情 —— slay_commander_ui.build_page(:203-264) 的信息区，几何按 dp 原值 1:1：
 * - 顶部行高 88、间距 20；种族列 40%（双种族）／30%，兵种列 60%／70%（:213-226）；
 * - 两侧标签行高 22、14 号 muted（:216、:224）；种族图标 32（首个）／27，种族名 15／17 强调色（:219-222）；
 * - 初始单位块 258／248 宽、间距 12、内边距 [6,0,10,0]，图标 52、名字 17（:226-228）；
 * - section() 行高 22、标签列 124、一条 1dp 线（:134-140）；
 * - 初始遗物行 42、间距 12：图标 42、名 19 加粗强调色、品质行 12 金色（:236-242）；说明段落 16/1.25（:141-143）；
 * - 图标格 46、间距 6，列数 int((宽+6)/52)（:189-192）。
 * 立绘／背景／种族图标、遗物与军需品数据都由 actions/facility.py 的 commander_detail() 算好，本组件只排版。
 * 与 Kivy 不等价：整页的立绘舞台（:81-89、:269-289）是选择页的背景，这里降为卡片横幅；见汇报。
 */
export function CommanderPanel({ frame }: { frame: ShellFrame }) {
  const detail = frame.detail;
  if (!detail) return null;
  const tip = useTip();
  const open = (key: string) => send({
    action: "event_detail",
    key: key === "starting-unit" ? detail.startingUnit.key : key,
  });
  const dual = detail.races.length > 1;

  // SupplyIcon（:149-164）：46 格、图标内缩 3、hover 出「[b]名[/b]\n说明」，点击开 item:<名>。
  const grid = (items: CommanderSupply[]) => (
    <ul className="facility__supply-grid">
      {items.map((item) => (
        <li key={item.key}>
          <Button
            className="facility__supply-tile"
            aria-label={item.name}
            {...tip.bind(<><b>{item.name}</b>{"\n"}{item.description}</>)}
            onClick={() => open(item.key)}
          >
            <img src={assetUrl(item.icon) ?? ""} alt="" />
          </Button>
        </li>
      ))}
    </ul>
  );

  const background = assetUrl(detail.background);
  return (
    <Panel className="facility__card facility__cmdr">
      <div
        className="facility__cmdr-banner"
        style={background ? { backgroundImage: "url(" + background + ")" } : undefined}
      >
        <img className="facility__cmdr-art" src={assetUrl(detail.portrait) ?? ""} alt="" />
        <h2 className="facility__cmdr-name" style={{ color: detail.accent }}>{detail.name}</h2>
      </div>

      <div className="facility__body slay-scroll">
        <div className={dual ? "facility__cmdr-top facility__cmdr-top--dual" : "facility__cmdr-top"}>
          <div className="facility__cmdr-col facility__cmdr-col--race">
            <span className="facility__cmdr-label">{detail.raceLabel}</span>
            <span className="facility__cmdr-raceline">
              {detail.races.map((race, index) => (
                <Fragment key={race}>
                  <img
                    className={index ? "facility__race-icon facility__race-icon--sub" : "facility__race-icon"}
                    src={assetUrl(detail.raceIcons[index]) ?? ""}
                    alt=""
                  />
                  <b style={{ color: detail.accent }}>{raceName(race)}</b>
                </Fragment>
              ))}
            </span>
          </div>
          <div className="facility__cmdr-col facility__cmdr-col--unit">
            <span className="facility__cmdr-label">{detail.unitLabel}</span>
            <span className="facility__cmdr-unit">
              <img src={assetUrl(detail.startingUnit.icon) ?? ""} alt="" />
              <span className="facility__cmdr-link">
                <Rich text={detail.startingUnit.markup} onRef={open} />
              </span>
            </span>
          </div>
        </div>

        <Section title={t("facility.startingRelic")} />
        <div className="facility__cmdr-relic">
          <img src={assetUrl(detail.startingRelic.icon) ?? ""} alt="" />
          <span className="facility__cmdr-relic-id">
            <b style={{ color: detail.accent }}>{detail.startingRelic.title}</b>
            <span style={{ color: detail.startingRelic.color }}>{detail.startingRelic.qualityLine}</span>
          </span>
        </div>
        <p className="facility__cmdr-text">{detail.startingRelic.description}</p>

        {detail.forbidden.count ? (
          <>
            <Section title={detail.forbidden.title} count={detail.forbidden.count} />
            {grid(detail.forbidden.items)}
          </>
        ) : null}

        <Section title={detail.supplies.title} count={detail.supplies.count || undefined} />
        {detail.supplies.groups.length ? detail.supplies.groups.map((group) => (
          <Fragment key={group.id}>
            <p className="facility__cmdr-group">{group.label}{"  "}{group.count}</p>
            {grid(group.items)}
          </Fragment>
        )) : <p className="facility__cmdr-text">{detail.supplies.empty}</p>}

        {detail.consumables.count ? (
          <>
            <Section title={detail.consumables.title} count={detail.consumables.count} />
            {grid(detail.consumables.items)}
          </>
        ) : null}
      </div>
      {tip.card}
    </Panel>
  );
}

/** build_page 的 section()（:134-140）：22 高、标签 14 muted、一条 fill(edge@.27) 的 1dp 线。 */
function Section({ title, count }: { title: string; count?: number }) {
  return (
    <div className="facility__cmdr-section">
      <span className="facility__cmdr-section-label">{title}{count ? "  " + count : ""}</span>
      <i className="facility__cmdr-rule" aria-hidden />
    </div>
  );
}
