import { HudFrame } from "../../ui";
import { highlightDescription } from "../../ui/textHighlights";

const curses = [
  ["支援受限", "最多携带 6 件支援品，超出的支援品会立即作废。"],
  ["军费缩减", "胜利结算时只获得 80% 的军费。"],
  ["敌军强化", "帝国领域的敌军攻击、护甲、生命和护盾提高 10%。进入边缘星区后，敌军获得三攻三防，护甲、生命和护盾加成升至 20%。从星灵领域起，改为五攻五防。"],
  ["伤害加深", "从边缘星区起，己方受到的伤害提高 20%。"],
  ["科技抉择", "科技抽取固定为二选一，增加选项的科技不再出现。"],
  ["首领集结", "从边缘星区起，高危关有 30% 的概率出现首领因子。首领关有 2 个首领因子，虚空终章增至 3 个。"],
  ["虚空侵袭", "边缘星区的高危关和首领关提前承受星灵领域强度的虚空诅咒。"],
];

const blessings = [
  ["掠夺", "检查点的军费奖励翻倍。"],
  ["坚韧", "每 30 秒积攒 1 次守护之壳，次数无上限。己方单位和建筑共享，抵挡致命伤害后无敌 4 秒。与亚顿之矛的守护之壳独立生效。"],
  ["时运", "商店初始提供 10 个科技栏位、4 个遗物栏位和 6 个支援品栏位。商店扩栏科技不再出现。"],
];

export function NightmareBriefing() {
  return (
    <HudFrame className="ss-nightmare" title="七咒之梦魇" meta="难度锁定为梦魇">
      <div className="ss-nightmare__columns">
        {[curses, blessings].map((group, index) => (
          <section key={index}>
            <h3>{index ? "三项祝福" : "七项诅咒"}</h3>
            <dl>{group.map(([name, text]) => (
              <div key={name}><dt>{name}</dt><dd>{highlightDescription(text)}</dd></div>
            ))}</dl>
            {index === 1 && <div className="ss-nightmare__loot">
              <h3>梦魇专属奖励</h3>
              新增 <strong>66</strong> 件遗物和 <strong>17</strong> 件消耗品，仅在七咒之梦魇中出现。
            </div>}
          </section>
        ))}
      </div>
    </HudFrame>
  );
}
