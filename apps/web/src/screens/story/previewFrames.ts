/**
 * 出图自检用：地址带 ?reward= / ?supply= / ?gift= / ?room= / ?event= / ?detail= 时往帧 store 里推样本帧
 * （形状照 docs/frames/choices.jsonl 与 event_detail.jsonl 的真实帧），浏览器里就能单独看这几块 ——
 * 后端没有进行中的对局时它们根本不渲染。
 * 只在开发环境生效；请与 ?probe=1 一起用（否则帧会把屏拽走），?commander=<id> 决定主题色与种族造型。
 */
import { useEffect } from "react";
import type { Frame } from "../../protocol/frames";
import { frames as frameStore, useFrames } from "../../session/store";
import route from "../../fixtures/json/01-route.json";

const CARDS = [
  { id: "9f2c1d8e4b7a3c5f6d0e1a2b", title: "火蝠：凝固汽油", description: "火蝠的攻击造成范围伤害，并能点燃敌方单位。", icon: "/assets/icons/btn-upgrade-terran-infernalpreigniter.png", quality: 2, rarity: "精良", color: "94D8B6", group: "人族单位", unit: true },
  { id: "3a8b5c9d2e1f4a6b7c8d9e0f", title: "医疗兵：稳定剂", description: "医疗兵的治疗速度提高 30%。", icon: "/assets/icons/btn-upgrade-raynor-stabilizermedpacks.png", quality: 1, rarity: "普通", color: "B0B8C0", group: "人族单位", unit: true },
  { id: "7c1e9a4f6b2d8c3e5a0f1b7d", title: "劫掠者：可携带的药剂", description: "劫掠者可以携带 2 瓶速效兴奋剂。", icon: "/assets/icons/btn-ability-terran-stimpack.png", quality: 3, rarity: "稀有", color: "7ACEEA", group: "人族单位", unit: true },
];
const RELICS = [
  { id: "relic::old_compass", title: "老旧罗盘", description: "已由未知补给节点激活：本关开局额外获得 500 晶体矿和 250 高能瓦斯。", icon: "/assets/icons/btn-upgrade-protoss-groundarmorlevel1.png", quality: 3, rarity: "稀有", color: "7ACEEA", group: "遗物" },
  { id: "potion::combat_1", title: "医疗补给", description: "本关每分钟回复全军 15% 生命值。", icon: "/assets/icons/btn-ability-healthregen-color.png", quality: 1, rarity: "普通", color: "B0B8C0", group: "消耗品" },
];

/** 四个形状各推一份：带丢弃与刷新的奖励帧、军需补给点、阶层馈赠（带简报与导航）、列表式房间。 */
const FRAMES: Record<string, object> = {
  reward: {
    event: "choices", mission: 0, title: "战后军需补给", layout: "cards", unit: true, command: "reward", options: CARDS,
    refresh: { id: "5e6f7a8b9c0d1e2f3a4b5c6d", count: 1 },
    drops: [{ id: "drop::1", title: "速效兴奋剂", kind: "消耗品", description: "丢弃后本轮不再出现。", quality: 2, icon: "/assets/icons/btn-ability-terran-stimpack.png" }],
  },
  supply: { event: "choices", mission: 1012, title: "军需补给点", layout: "cards", preview: false, unit: false, options: RELICS, navigation: [], refresh: { id: "@reroll", count: 0 } },
  gift: {
    event: "choices", mission: 0, title: "阶层馈赠", layout: "cards", unit: false, command: "choose", options: RELICS,
    navigation: [{ id: "@next", title: "下一页" }],
    briefingTitle: "塔萨达的馈赠",
    briefingStory: "你走到了[color=E9C987]阶层馈赠[/color]前。[ref=item:Colossus][color=7ACEEA][u]巨像[/u][/color][/ref]的圣堂武士执行官看着你。\n\n从下列遗物中挑一件带走。",
  },
  room: {
    event: "choices", mission: 0, title: "待领取物资", command: "collect",
    options: [{ id: "combat_5", title: "超级大和炮", description: "开场即拥有 1 艘超级大和舰。" }, { id: "combat_9", title: "轨道轰炸", description: "本关可呼叫 3 次轨道轰炸。" }],
  },
  /** 事件点的预览（preview=true 才出「返回航线」）；正文与选项各带一个遗物 ref，供悬停说明出图。 */
  event: {
    event: "choices", mission: 1, scene: "event", preview: true, title: "废弃的补给站", ancient: "ouros", art: "",
    story: "探测器在一座废弃的补给站里发现了仍有反应的信号。舱门半掩，值守的机械哨兵早已离线。\n角落里压着[ref=item:relic::old_compass][color=C4D96C][u]老旧罗盘[/u][/color][/ref]，指针还在微微发抖。",
    options: [
      { id: "opt-enter", title: "进入补给站", description: "带队进去搜刮，运气好能带回一批军需。" },
      {
        id: "opt-mark",
        title: "标记坐标",
        description: "把位置记进星图，留给后续的航线。\n[color=94D8B6]获得事件遗物：[ref=item:relic::old_compass][color=C4D96C][u]老旧罗盘[/u][/color][/ref][/color]",
      },
    ],
  },
  detail: {
    event: "event_detail", title: "火蝠", description: "重型近战步兵，攻击对前方扇形范围内的地面单位造成溅射伤害。", quality: 3, icon: "/assets/icons/btn-unit-firebat.png",
    related: [
      { key: "item:Firebat_WeaponLevel1", title: "步兵武器等级 1", owned: true, quality: 1, icon: "/assets/icons/btn-upgrade-terran-infantryweaponslevel1.png" },
      { key: "item:Firebat_ArmorLevel1", title: "步兵护甲等级 1", owned: false, quality: 1, icon: "/assets/icons/btn-upgrade-terran-infantryarmorlevel1.png" },
    ],
  },
};

/**
 * 事件遗物悬停说明的样张帧：与 FRAMES.event 正文 / 选项里的 ref 同 key。
 * 形状照 event_detail.jsonl，多出的 key / source 是会话回显（session.py 的 event_detail 分支），
 * source="hover" 才进 RelicTip 的缓存 —— 后端没有进行中的对局时也能单独看这张卡。
 */
const RELIC_HOVER = {
  event: "event_detail",
  key: "item:relic::old_compass",
  source: "hover",
  title: "老旧罗盘",
  description: "已由未知补给节点激活：本关开局额外获得 500 晶体矿和 250 高能瓦斯。\n获得后在本次旅程中被动生效\n\n事件遗物",
  quality: 7,
  icon: "/assets/icons/btn-upgrade-protoss-groundarmorlevel1.png",
  related: [],
};

export function usePreviewChoices(): void {
  const state = useFrames();
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    const query = new URLSearchParams(location.search);
    const kind = ["reward", "supply", "gift", "room", "event", "detail"].find((key) => query.has(key));
    if (!kind || state.latest.choices || state.latest.event_detail) return;
    const commander = query.get("commander") ?? "raynor";
    const frame = { ...FRAMES[kind] } as { options?: Record<string, unknown>[] };
    // 出图自检用的两个态：?empty= 军需补给点的空态，?locked= 第一张卡「条件不符」
    if (query.has("empty")) frame.options = [];
    if (query.has("locked")) frame.options = (frame.options ?? []).map((option, index) => (index === 0 ? { ...option, available: false } : option));
    // seq 用时间戳：后端重连会 frames.reset()，重推的帧必须比屏里记下的那一帧新，否则屏会一直等
    const base = Date.now();
    frameStore.push({ ...(route as object), commander, seq: base + 1 } as unknown as Frame);
    frameStore.push({ ...frame, seq: base + 2 } as unknown as Frame);
    // 事件预览：顺带把悬停说明的样张帧推进来，鼠标停到正文 / 选项里的遗物上就有内容
    if (kind === "event") frameStore.push({ ...RELIC_HOVER, seq: base + 3 } as unknown as Frame);
  }, [state]);
}
