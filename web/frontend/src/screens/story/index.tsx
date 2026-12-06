/**
 * 工作流 D：任务简报 / 事件场景（馈赠·宝箱） / 战斗胜利奖励 / 阶层馈赠目录。由集成方在 App.tsx 里挂载。
 * 三块都是「面板本体」，全屏遮罩与 Esc 由 ui/Sheet 提供：<Sheet onClose={() => closePanel(帧名)}>面板</Sheet>。
 * choices 帧要分两路：s.choices?.command === "reward" 用 <Supplies />，
 * command === "catalog" 用 <GiftCatalog />（slay_adventure_gear.gift_catalog），其余用 <Choices />。
 */
export { Briefing } from "./Briefing";
export { Choices } from "./Choices";
export { Supplies } from "./Supplies";
export { GiftCatalog } from "./GiftCatalog";
