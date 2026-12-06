import { useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Card, CardGrid, Empty } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { assetUrl, Rich, fill } from "./parts";
import type { RewardFrame } from "./types";
import "./story.css";

/**
 * 战斗胜利奖励 —— 移植 slay_battle_supplies.open_reward()（三选一卡片）。
 * 照抄的数值：弹窗 92%w×78%h（Popup size_hint .92/.78）、外壳内边距 14 / 间距 10、
 * 房间标题行高 70 / 内衬 8 / 间距 14 / 图标 52（标题 20、副标题 12）、
 * 卡片高 260 / 内边距 12 / 间距 8、卡片头条 50、图标 46、标题 15、
 * 说明 13（不低于 36）、「领取」34、刷新按钮 36 / 文案「刷新一次」。
 * 图标与文案照抄 slay_room_ui.ROOMS['chest']：btn-ability-hornerhan-salvagebonus.png、「军需补给点」。
 * 徽章：option.badge（rewards.card_fields 的 group）照 reward_card 画在标题上方（dp(11)）。
 * 外壳：全屏遮罩由集成方的 ui/Sheet 提供（Kivy 是 auto_dismiss=False 的 Popup），本组件只画弹窗本体。
 * 卡片骨架 / 网格 / 空态改用 ui/blocks 的 Card + CardGrid + Empty，本屏只覆盖 260 高与底纹。
 * 这里与 Kivy 不等价（docs/parity.md 替代表）：卡片描边 / 选中状态是 canvas 绘制，这里用 CSS；
 * reward_card 按品质给标题上色（item_color）没有移植 —— 颜色只走令牌。
 * 领取与刷新都发 {action:"reward", option:<token>}（protocol/actions.ts）；后端 actions/events.py:34
 * 读 command["option"]，token 是一次性的（rewards.py 的 RewardQueue.actions）。
 * 随机消耗品 / 遗物的百分比提示（slay_battle_supplies.records_chance 的 30%）帧里没有，未显示。
 */

export function Supplies() {
  useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const frame = useSession().choices as unknown as RewardFrame | null;
  if (!frame || frame.command !== "reward") return null;

  const claim = (option: string) => send({ action: "reward", option });
  const refresh = frame.refresh;
  const drops = frame.drops ?? [];
  const options = frame.options ?? [];

  return (
    <div className="story-frame">
      <div className="story-modal story-modal--reward">
        <div className="supply">
          <div className="supply__head">
            <img
              className="supply__head-ico"
              src="/assets/icons/btn-ability-hornerhan-salvagebonus.png"
              alt=""
            />
            <div>
              <div className="supply__head-title">{t("story.reward.title")}</div>
              <div className="supply__head-sub">{frame.title}</div>
            </div>
          </div>

          {drops.map((drop) => (
            <p key={drop.id} className="supply__drop">
              {fill(t("story.reward.random"), drop.kind ?? t("story.reward.defaultKind"), drop.title)}
            </p>
          ))}

          {refresh ? (
            <Button className="supply__reroll" disabled={refresh.count < 1} onClick={() => claim(refresh.id)}>
              {t("story.reward.reroll")}
            </Button>
          ) : null}

          <CardGrid className="supply__grid slay-scroll">
            {options.map((option) => (
              <Card
                key={option.id}
                className="supply__card"
                layout="reward"
                icon={option.icon ? <img className="supply__ico" src={assetUrl(option.icon) ?? ""} alt="" /> : undefined}
                /* slay_room_ui.reward_card 的 badge 行：dp(11)，在标题上方。 */
                badge={option.badge}
                title={option.title}
                desc={<Rich text={option.description ?? ""} />}
                actions={<Button variant="primary" onClick={() => claim(option.id)}>{t("story.reward.claim")}</Button>}
              />
            ))}
            {options.length === 0 ? <Empty text={t("story.reward.empty")} /> : null}
          </CardGrid>
        </div>
      </div>
    </div>
  );
}
