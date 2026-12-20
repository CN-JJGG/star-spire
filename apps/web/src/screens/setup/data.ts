import commandersJson from "../../data/commanders.json";
import presetsJson from "./presets.json";

/**
 * 选角页的静态数据。
 *
 * officers —— Theme/commanders.json，排位照 Landing.cs:35 的 order（不在表里的 Id 会被 Join 丢掉）。
 * preset  —— generate.py:7-10 presets() 的 _baseline 形状：id/name/difficulty/mutation_frequency/
 *            blessing_frequency/victory_credit_reward_multiplier/starting_credits/item_credit_reward。
 *            真源是 generate.py stdin 的 `--presets` 输出（经 CampaignRuntime 子进程拿），HTTP 表里没有这一项，
 *            所以这里只放一份与 Archipelago/slay_run_options.py:11-17 PRESETS 同值的快照：
 *            shortcut: 换了版本要重跑 `generate.py --presets` 覆盖 presets.json；/api/setup/presets 上线后删掉它。
 */
export interface Officer {
  Id: string;
  Name: string;
  Unit: string;
  Relic: string;
  Description: string;
  Race: string;
  RelicIcon: string;
}

export interface Preset {
  id: string;
  name: string;
  difficulty: "easy" | "medium" | "hard" | "brutal";
  mutation_frequency: number;
  blessing_frequency: number;
  victory_credit_reward_multiplier: number;
  starting_credits: number;
  item_credit_reward: number;
}

/**
 * CommanderLobby.cs:390 「随机命名」→ JourneySetup.cs:46 SetupQuery("--name") → slay_run_names.random_name()。
 * shortcut: 生成器那条 --name 通道没有对应的 HTTP 端点，先在本机表里挑；端点上线后换成请求
 * （真源 _素材库/Runtime/Archipelago/slay_run_names.json 的 zhCN 池）。
 */
export const RANDOM_NAMES = [
  "休伯利安的余烬", "刀锋上的黎明", "虚空回响", "帝国铁潮", "菌毯之下", "达尔姆的誓约",
  "黑暗中的信标", "星海残响", "破碎的王座", "深空猎场", "最后的轨道", "群星的裂隙",
];

export const randomJourneyName = () => RANDOM_NAMES[Math.floor(Math.random() * RANDOM_NAMES.length)];

/** Landing.cs:35 —— 选角页的固定排位。 */
const ORDER = ["raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka", "abathur"];

export const OFFICERS = ORDER.map((id) => (commandersJson as Officer[]).find((o) => o.Id === id)).filter(
  (o): o is Officer => !!o,
);

/**
 * 主线指挥官解锁链：雷诺默认解锁；前一位通关一周目后解锁下一位。
 * （cleared = 已经通关过一周目的指挥官 Id 列表，来自 /api/progression）
 */
export const CHAIN_ORDER = ["raynor", "kerrigan", "artanis", "mengsk"] as const;
export const UNLOCK_REQUIRES: Record<string, string> = { kerrigan: "raynor", artanis: "kerrigan", mengsk: "artanis" };
/** 其余三位尚未开放：选角页统一显示这句。 */
export const COMING_SOON_LABEL = "开发中，敬请期待";

/** 主线指挥官是否已按解锁链开放（雷诺始终开放）。 */
export const isChainUnlocked = (id: string, cleared: readonly string[] = []) => {
  if (!(CHAIN_ORDER as readonly string[]).includes(id)) return true;
  const need = UNLOCK_REQUIRES[id];
  return !need || cleared.includes(need) || cleared.includes("unlocked:" + id);
};

/** 主线解锁链上锁着的指挥官（凯瑞甘 / 阿塔尼斯 / 蒙斯克）。 */
export const isChainLocked = (id: string, cleared: readonly string[] = []) =>
  (CHAIN_ORDER as readonly string[]).includes(id) && !isChainUnlocked(id, cleared);

/** 选角页锁着的主线指挥官的提示：先以谁通关一周目。 */
export const lockHint = (id: string, cleared: readonly string[] = []) => {
  if (!isChainLocked(id, cleared)) return "";
  const need = UNLOCK_REQUIRES[id];
  const name = OFFICERS.find((o) => o.Id === need)?.Name ?? need;
  return `先以${name}通关一周目后解锁。`;
};

/** 尚未开放的指挥官（斯托科夫 / 德哈卡 / 阿巴瑟）：未通过实验通道解锁时显示「开发中，敬请期待」。 */
export const isComingSoon = (id: string, stukovUnlocked = false, abathurUnlocked = false, dehakaUnlocked = false) =>
  (id === "abathur" && !abathurUnlocked) || (id === "dehaka" && !dehakaUnlocked) || (id === "stukov" && !stukovUnlocked);

/** 不能开始旅程的指挥官：开发中的三位 + 解锁链上还没解锁的主线指挥官。 */
export const isPreviewOnly = (id: string, stukovUnlocked = false, abathurUnlocked = false, dehakaUnlocked = false, cleared: readonly string[] = []) =>
  isComingSoon(id, stukovUnlocked, abathurUnlocked, dehakaUnlocked) || isChainLocked(id, cleared);

/** 未解锁 / 开发中指挥官的抢先预览入口：UP主的 Bilibili 空间。 */
export const PREVIEW_URL = "https://space.bilibili.com/32724316?spm_id_from=333.337.0.0";
/** 抢先预览的说明文案。 */
export const PREVIEW_NOTE = "指挥官发布前会发布实况视频，可关注UP主获取更新消息";

/** 列表里的选择标签：开发中 → 「（开发中，敬请期待）」，未解锁 → 「（未解锁）」。 */
export const selectionLabel = (o: Officer, stukovUnlocked = false, abathurUnlocked = false, dehakaUnlocked = false, cleared: readonly string[] = []) => {
  if (isComingSoon(o.Id, stukovUnlocked, abathurUnlocked, dehakaUnlocked)) return `${o.Name}（${COMING_SOON_LABEL}）`;
  if (isChainLocked(o.Id, cleared)) return `${o.Name}（未解锁）`;
  return o.Name;
};

/** Landing.cs:18 / OfficerImage —— slay_assets/commanders/<id>_icon.png（本机只有 2 张，其余走占位）。 */
export const officerIcon = (id: string) => `assets/commanders/${id}_icon.png`;

export const PRESETS = presetsJson as Preset[];

/** JourneySetup.cs:32 —— 五档徽标的贴图后缀，与 PRESETS 下标一一对应。 */
export const PRESET_BADGES = ["veryeasy", "easy", "medium", "hard", "veryhard"];

/** JourneySetup.cs:40-44 —— 游戏模式。endless 在 OpenPicker 里标「（暂未开放）」（CommanderLobby.cs:273）。 */
export const MODES = [
  {
    id: "expedition",
    name: "冒险模式",
    detail: "加入了事件系统！从帝国领地开始，闯过战争迷雾，进入黑暗的虚空，并在最后击败堕落的萨尔那加——埃蒙",
    art: "ui_screen_mainmenunovalow.jpg",
    available: true,
  },
  {
    id: "adventure",
    name: "标准模式",
    detail: "在没有事件的情况下，单纯的一路战斗下去！直到最后的终点。",
    art: "ui_screens_mainmenuvoidlow.jpg",
    available: true,
  },
  {
    id: "endless",
    name: "无尽模式",
    detail: "持续推进你的构筑",
    art: "mainmenuswarmlow.jpg",
    available: false,
  },
] as const;

/** CommanderLobby.cs:18 / JourneySetup.cs:55 —— SetupRequest 的 layers，恒定 `"30"`。 */
export const LAYER_COUNT = 30;

/** CommanderLobby.cs:105-111 —— 信息页三块文案（BioTitle / Bio / OfficerMechanics），按 Id 取。 */
export const BIO: Record<string, [string, string, string]> = {
  raynor: [
    "游骑兵指挥官",
    "雷诺率领游骑兵与佣兵并肩作战，以休伯利安号支援前线。",
    "•  以步兵和重型机械协同推进。\n•  派出精锐佣兵补强火力。\n•  使用呼叫器让休伯利安号跃迁至战场。",
  ],
  kerrigan: [
    "刀锋女王",
    "凯瑞甘亲率虫群冲锋，将母巢的进化力量带到前线。",
    "•  操控凯瑞甘，以灵能和利爪突破敌阵。\n•  在进化腔分配属性点，强化英雄技能。\n•  新加入的生物兵种可带来专属科技。",
  ],
  artanis: [
    "达拉姆大主教",
    "阿塔尼斯统率来自四大派系的星灵部队，在亚顿之矛的掩护下作战。",
    "•  汇集四大派系，以团结之力强化全军。\n•  在光影议会研究亚顿之矛。\n•  通过顶部面板从轨道支援地面部队。",
  ],
  mengsk: [
    "泰伦帝国元首",
    "蒙斯克坐镇铁巢指挥所，以帝国冲锋队和皇家卫队征战。",
    "•  为冲锋队配发重武器，以皇家卫队突破防线。\n•  消耗天命皇权呼叫战场支援。\n•  颁布政策、分配预算，平衡军费与稳定度。",
  ],
  abathur: [
    "虫群进化大师",
    "阿巴瑟能用同一种躯体培育出截然不同的虫群。为破坏者装上棘角与侧鳃，就能激活高压酸炮。",
    "•  在星图打开生物编辑器，按躯体节点装配。\n•  在商店购买新组件，用催化剂强化旧组件。\n•  保存方案，在主基地选择「实验体孵化」。",
  ],
  stukov: [
    "被感染的将领",
    "斯托科夫把人类军工与异虫母巢结合，让感染大军沿着菌毯推进。",
    "•  从基地向外铺展无尽菌毯。\n•  搭配人类、异虫和感染兵种，强化彼此。\n•  在感染培养处培育感染部队。",
  ],
  dehaka: [
    "原始族群首领",
    "德哈卡率领原始族群狩猎强敌，从猎物身上汲取精华。",
    "•  操控德哈卡吞食猎物，收集精华成长。\n•  召唤巢穴首领支援战斗。\n•  装配器官、调整基因，改变原始部队的能力。",
  ],
};

/**
 * 六套取色（基线 CommanderLobby.cs:68-75，缺省 #5CB8FF），按需求改了四处：
 * 雷诺与阿塔尼斯对调；斯托科夫从青绿改成紫色主题，比凯瑞甘的紫深一档；蒙斯克从橘红改成暗红。
 */
export const ACCENT: Record<string, [number, number, number]> = {
  mengsk: [172, 30, 40],
  abathur: [112, 229, 185],
  stukov: [142, 79, 214],
  kerrigan: [202, 122, 245],
  dehaka: [142, 224, 90],
  artanis: [92, 184, 255],
  // 雷诺：泰伦墨绿配色 —— 亮绿是字形色（#7CCB8A，降过一档饱和度），深绿底与金属灰框见 styles/commander-skins.css
  raynor: [124, 203, 138],
};

/**
 * 这一局的主题色与压在它上面的字色：按指挥官取 ACCENT，认不出来用 CommanderLobby.cs:68-75 的缺省 #5CB8FF。
 * 字色按 WCAG 相对亮度挑 —— 暗色主题（蒙斯克的暗红、斯托科夫的深紫）上深墨字看不清，换浅字；
 * 亮色主题不返回字色（保持页面默认的 --ss-home-ink）。
 */
export function accentOf(id: string): { accent: string; ink?: string } {
  const rgb = ACCENT[id] ?? [92, 184, 255];
  const linear = rgb.map((v) => v / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  const luminance = 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
  return { accent: `rgb(${rgb.join(",")})`, ...(luminance < 0.18 ? { ink: "var(--ss-home-ink-on-dark)" } : null) };
}

/** CommanderLobby.cs:79 —— 头像格与阵营栏用的单族；stukov 是双族（CommanderLobby.cs:95-98）。 */
export const raceOf = (id: string) =>
  ["raynor", "mengsk", "stukov"].includes(id) ? "terran" : ["kerrigan", "dehaka", "abathur"].includes(id) ? "zerg" : "protoss";
