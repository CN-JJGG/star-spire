import type { CommanderSupply, ShellFrame } from "../../protocol/events";
import { send } from "../../session/connect";
import { Panel } from "../../ui/Panel";
import { useTip } from "../route/Tip";
import { Rich, assetUrl } from "../story/parts";
import { raceName } from "./parts";

/**
 * 指挥官详情 —— 移植 slay_commander_ui.build_page(:120-262) 的信息区。
 *
 * 立绘/背景/种族图标（:71-73、:176-179）、初始遗物（:236-243）、禁用军需品（:244-249）、
 * 特色军需品与消耗品（:250-262）都由后端 actions/facility.py 的 commander_detail() 算好；
 * 本组件只排版，文案（种族/初始兵种/章节标题）也是帧字段，跟着 slay_zhcn 的语言走。
 * 初始单位的名称是 Kivy 的 [ref=starting-unit] 链接（:188-190）：键原样保留，点下去落到
 * c['unit'] 的 item 详情（Kivy 的 on_ref_press → show_unit）。
 * 图标 hover 用 route/Tip 的 markup 卡片：正文照 SupplyIcon 的 [b]名称[/b] + 说明（:170-172）。
 */
export function CommanderPanel({ frame }: { frame: ShellFrame }) {
  const detail = frame.detail;
  if (!detail) return null;
  const tip = useTip();
  const open = (key: string) => send({
    action: "event_detail",
    key: key === "starting-unit" ? detail.startingUnit.key : key,
  });

  const tiles = (items: CommanderSupply[]) => (
    <ul className="facility__cmdr-tiles">
      {items.map((item) => (
        <li key={item.key}>
          <button
            type="button"
            className="facility__cmdr-tile"
            aria-label={item.name}
            {...tip.bind(<><b>{item.name}</b>{"\n"}{item.description}</>)}
            onClick={() => open(item.key)}
          >
            <img src={assetUrl(item.icon) ?? ""} alt="" />
          </button>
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
        <div className="facility__cmdr-who">
          <h2 style={{ color: detail.accent }}>{detail.name}</h2>
          <span className="facility__cmdr-line">
            <em>{detail.raceLabel}</em>
            {detail.races.map((race, index) => (
              <img key={race} className="facility__cmdr-race" src={assetUrl(detail.raceIcons[index]) ?? ""} alt="" />
            ))}
            <b>{detail.races.map(raceName).join(" / ")}</b>
          </span>
          <span className="facility__cmdr-line">
            <em>{detail.unitLabel}</em>
            <img className="facility__cmdr-race" src={assetUrl(detail.startingUnit.icon) ?? ""} alt="" />
            <span className="facility__cmdr-link">
              <Rich text={detail.startingUnit.markup} onRef={open} />
            </span>
          </span>
        </div>
      </div>

      <div className="facility__body slay-scroll">
        <Section title={detail.startingRelic.qualityLine} />
        <div className="facility__cmdr-relic">
          <img src={assetUrl(detail.startingRelic.icon) ?? ""} alt="" />
          <div>
            <b style={{ color: detail.startingRelic.color }}>{detail.startingRelic.title}</b>
            <p>{detail.startingRelic.description}</p>
          </div>
        </div>

        {detail.forbidden.count ? (
          <>
            <Section title={detail.forbidden.title} note={String(detail.forbidden.count)} />
            {tiles(detail.forbidden.items)}
          </>
        ) : null}

        <Section title={detail.supplies.title} note={detail.supplies.count ? String(detail.supplies.count) : undefined} />
        {detail.supplies.groups.length ? detail.supplies.groups.map((group) => (
          <div key={group.id} className="facility__cmdr-group">
            <p>{group.label} <em>{group.count}</em></p>
            {tiles(group.items)}
          </div>
        )) : <p className="facility__cmdr-empty">{detail.supplies.empty}</p>}

        {detail.consumables.count ? (
          <>
            <Section title={detail.consumables.title} note={String(detail.consumables.count)} />
            {tiles(detail.consumables.items)}
          </>
        ) : null}
      </div>
      {tip.card}
    </Panel>
  );
}

/** build_page 的 section()：14px 灰标签 + 一条 1px 线（:204-211）。 */
function Section({ title, note }: { title: string; note?: string }) {
  return (
    <div className="facility__cmdr-section">
      <span>{title}</span>
      {note ? <em>{note}</em> : null}
    </div>
  );
}
