import { useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Card, Empty } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { assetUrl, Rich, fill } from "./parts";
import type { RewardDrop, RewardFrame } from "./types";
import "./story.css";
import "./supply.css";

/**
 * 战斗胜利奖励 / 检查点抽取 —— 房间弹窗，照 slay_room_ui 的三件基元逐层还原。
 *
 * Kivy 的 open_reward 弹窗入口已删（slay_battle_supplies.py:236 留注），控件形态只剩：
 *   heading(root,'chest')   slay_room_ui.py:99-108  行高 70 / 内衬 8 / 间距 14 / 图标定宽 52 /
 *                          标题 20 / 副标题 12 · accent@.85；行本身是 panel()（slay_theme.py:287-322）
 *   choices(root,…)         slay_room_ui.py:110-121 滚动网格：间距 12、行高 260
 *                          （最小宽 220 / 最多 3 列是前一轮对已删弹窗的还原，源码已删、无法再核对）
 *   reward_card(grid,…)     slay_room_ui.py:123-150 内衬 12 / 间距 8 / 头条 50 / 间距 10 / 图标 46 /
 *                          徽章 11 / 标题 15（item_color 上色）/ 说明 13（不低于 36、内部滚动）/ 按钮 34；
 *                          卡片本体是 panel()（slay_theme.py:287-322）
 *   按钮                    slay_theme.button()（:325-362）→ .sc2-btn（四态贴图 + 底部发光条）
 * 弹窗本体 padding 14 / spacing 10、Popup size_hint (.92,.78)（同上，前一轮的还原值）；
 * 全屏遮罩与 Esc 由集成方的 ui/Sheet 提供（Kivy 是 auto_dismiss=False 的 Popup），本组件只画弹窗内容根。
 *
 * 帧（app/rewards.py:44-65）：command="reward"、title、
 *   options[]（rewards.card_fields 的 icon/quality/rarity/color/group→badge）、
 *   refresh={id,count}（count = slay_checkpoint_cards.charges，:17-23）、
 *   drops[]（随机消耗品/遗物，:45-57）。
 *
 * 丢弃：drops[i].id 就是 RewardQueue 的令牌，发 {action:"reward", option:<id>} 落到
 *   slay_battle_supplies.discard_drop（:170-180）。上一版只把掉落画成一行字、按钮不可达
 *   （parity-shop-facility.md 的 M12）。
 * 次数：refresh.count 是「还能抽几次」，以前只拿来 disable；现在写在按钮上（×N）
 *   （parity-battle.md 的「抽取次数不显示」）。
 *
 * 这里与 Kivy 不等价：
 *  - 卡片描边 / 选中态在 Kivy 是 canvas 指令，这里走 .sc2-panel 的切角线与 CSS；
 *  - 标题品质色取帧里的 card_fields.color（QUALITIES[grade][2] 的六位十六进制，app/rewards.py:8-15），
 *    前缀 # 由 ink() 补 —— 与 actions/inventory.py:47 给装备档案补 # 的做法一致；
 *  - 卡片内的相关科技小格（reward_card 的 related 参数）帧里没有：rewards.card_fields 不发 related，
 *    React 无源可画（要补得改 app/rewards.py，不在本次可改范围）；
 *  - 帧里的 layout("list") / unit 未移植：本屏恒按卡片画。
 */

/** 六位十六进制 → CSS 颜色；已带 # 的原样返回（card_fields 发的是 QUALITIES 的裸值）。 */
export function ink(hex: string | null | undefined): string | undefined {
  if (!hex) return undefined;
  return hex.startsWith("#") ? hex : "#" + hex;
}

/** drops[i] 比 protocol 的 RewardDrop 多带 item_visuals 的 icon 与 gear.effect_description 的正文（app/rewards.py:52-53）。 */
type DropView = RewardDrop & { icon?: string; description?: string };

/** 房间标题行（slay_room_ui.heading，:99-108）：军需补给点/宝箱共用，Choices 的宝箱分支也用它。 */
export function RoomHead({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <header className="sc2-panel room__head">
      <img
        className="room__head-ico"
        src="/assets/icons/btn-ability-hornerhan-salvagebonus.png"
        alt=""
      />
      <div className="room__head-text">
        <h2 className="room__head-title">{title}</h2>
        {subtitle ? <p className="room__head-sub">{subtitle}</p> : null}
      </div>
    </header>
  );
}

export function Supplies() {
  const lang = useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const frame = useSession().choices as unknown as RewardFrame | null;
  if (!frame || frame.command !== "reward") return null;

  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const claim = (option: string) => send({ action: "reward", option });
  const refresh = frame.refresh;
  const drops = (frame.drops ?? []) as DropView[];
  const options = frame.options ?? [];

  return (
    <div className="story-frame">
      <div className="sc2-panel room">
        {/* ROOMS['chest'] 的文案与图标：标题写死为「军需补给点」，帧里的 title 当副标题（如「战后军需补给」）。 */}
        <RoomHead title={t("story.reward.title")} subtitle={frame.title} />

        {drops.map((drop) => (
          <div key={drop.id} className="sc2-panel room__drop">
            {drop.icon ? <img className="room__drop-ico" src={assetUrl(drop.icon) ?? ""} alt="" /> : null}
            <div className="room__drop-text">
              <p className="room__drop-name">
                {fill(t("story.reward.random"), drop.kind ?? t("story.reward.defaultKind"), drop.title)}
              </p>
              {drop.description ? <p className="room__drop-desc"><Rich text={drop.description} /></p> : null}
            </div>
            {/* 丢弃这一件随机掉落：令牌就是 drops[i].id（rewards.py:49-53）。 */}
            <button
              type="button"
              className="sc2-btn"
              aria-label={L("丢弃 ", "Discard ") + drop.title}
              onClick={() => claim(drop.id)}
            >
              <span className="sc2-btn__glow" aria-hidden="true" />
              {L("丢弃", "Discard")}
            </button>
          </div>
        ))}

        {/* 抽取次数：charges 为 0 时按钮禁用，数字照写（Kivy 在 SC2 内面板显示 charges）。 */}
        {refresh ? (
          <button
            type="button"
            className="sc2-btn room__reroll"
            disabled={refresh.count < 1}
            onClick={() => claim(refresh.id)}
          >
            <span className="sc2-btn__glow" aria-hidden="true" />
            {t("story.reward.reroll")}
            <span className="room__charges">{"×" + refresh.count}</span>
          </button>
        ) : null}

        <div className="block-grid room__grid slay-scroll">
          {options.map((option) => (
            <Card
              key={option.id}
              className="sc2-panel room__card"
              layout="reward"
              icon={option.icon ? <img className="room__card-ico" src={assetUrl(option.icon) ?? ""} alt="" /> : undefined}
              /* reward_card 的 badge 行：dp(11)，在标题上方（slay_room_ui.py:133）。 */
              badge={option.badge}
              title={<span style={{ color: ink(option.color) }}>{option.title}</span>}
              desc={<Rich text={option.description ?? ""} />}
              actions={
                <button type="button" className="sc2-btn" onClick={() => claim(option.id)}>
                  <span className="sc2-btn__glow" aria-hidden="true" />
                  {t("story.reward.claim")}
                </button>
              }
            />
          ))}
          {options.length === 0 ? <Empty text={t("story.reward.empty")} /> : null}
        </div>
      </div>
    </div>
  );
}
