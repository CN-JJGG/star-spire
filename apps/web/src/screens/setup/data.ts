import commandersJson from "../../data/commanders.json";
import runNamesJson from "../../data/run-names.json";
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
  tech_draw_limit: number;
  tech_price_1: number;
  tech_price_2: number;
  tech_price_3: number;
  tech_price_4: number;
  tech_price_5: number;
  item_credit_reward: number;
}

/**
 * 存档随机命名（与 runtime/Runtime/Archipelago/slay_run_names.json 同源）。
 * 结合精选整名与「战区×行动 / 流派×后缀 / 阵营×战役」多组组合池，支持数百种不重样存档名。
 */
interface RunNameCombo {
  prefix: readonly string[];
  suffix: readonly string[];
}

interface RunNamesCatalog {
  zhCN: readonly string[];
  zhCN_combos?: readonly RunNameCombo[];
}

const RUN_NAMES = runNamesJson as RunNamesCatalog;
export const RANDOM_NAMES: readonly string[] = RUN_NAMES.zhCN;

function pickRunNameOnce(): string {
  const fixed = RUN_NAMES.zhCN.filter(Boolean);
  const combos = (RUN_NAMES.zhCN_combos ?? []).filter((g) => g.prefix.length > 0 && g.suffix.length > 0);
  const buckets: Array<{ weight: number; pick: () => string }> = [];
  if (fixed.length > 0) {
    buckets.push({
      weight: Math.max(1, fixed.length * 2),
      pick: () => fixed[Math.floor(Math.random() * fixed.length)],
    });
  }
  for (const group of combos) {
    buckets.push({
      weight: Math.max(1, group.prefix.length + group.suffix.length),
      pick: () =>
        `${group.prefix[Math.floor(Math.random() * group.prefix.length)]}${group.suffix[Math.floor(Math.random() * group.suffix.length)]}`,
    });
  }
  if (buckets.length === 0) return "星际尖塔之旅";
  const total = buckets.reduce((sum, item) => sum + item.weight, 0);
  let roll = Math.random() * total;
  for (const bucket of buckets) {
    if (roll < bucket.weight) return bucket.pick();
    roll -= bucket.weight;
  }
  return fixed[0] ?? "星际尖塔之旅";
}

export const randomJourneyName = (previous?: string) => {
  const prev = previous?.trim();
  for (let i = 0; i < 6; i += 1) {
    const candidate = pickRunNameOnce();
    if (!prev || candidate !== prev) return candidate;
  }
  return pickRunNameOnce();
};

/** Landing.cs:35 —— 选角页的固定排位。 */
const ORDER = ["raynor", "kerrigan", "artanis", "mengsk", "stukov", "dehaka", "abathur"];

export const OFFICERS = ORDER.map((id) => (commandersJson as Officer[]).find((o) => o.Id === id)).filter(
  (o): o is Officer => !!o,
);

/**
 * 主线指挥官解锁链：雷诺、凯瑞甘、阿塔尼斯初始可用；蒙斯克由任意一位初始指挥官通关一周目后解锁。
 * （cleared = 已经通关过一周目的指挥官 Id 列表，来自 /api/progression）
 */
export const CHAIN_ORDER = ["raynor", "kerrigan", "artanis", "mengsk"] as const;
export const UNLOCK_REQUIRES: Record<string, readonly string[]> = {
  mengsk: ["raynor", "kerrigan", "artanis"],
};
/** 其余三位尚未开放：选角页统一显示这句。 */
export const COMING_SOON_LABEL = "开发中，敬请期待";

/** 主线指挥官是否已按解锁链开放（前三位初始开放）。 */
export const isChainUnlocked = (id: string, cleared: readonly string[] = []) => {
  if (!(CHAIN_ORDER as readonly string[]).includes(id)) return true;
  const need = UNLOCK_REQUIRES[id];
  return !need || need.some((required) => cleared.includes(required)) || cleared.includes("unlocked:" + id);
};

/** 主线解锁链上锁着的指挥官（目前只有蒙斯克）。 */
export const isChainLocked = (id: string, cleared: readonly string[] = []) =>
  (CHAIN_ORDER as readonly string[]).includes(id) && !isChainUnlocked(id, cleared);

/** 选角页锁着的主线指挥官的提示：先以谁通关一周目。 */
export const lockHint = (id: string, cleared: readonly string[] = []) => {
  if (!isChainLocked(id, cleared)) return "";
  const need = UNLOCK_REQUIRES[id];
  const names = need.map((required) => OFFICERS.find((o) => o.Id === required)?.Name ?? required).join("、");
  return `以${names}任意一位通关一周目后解锁。`;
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

/** JourneySetup.cs:32 —— 六档徽标的贴图后缀，与 PRESETS 下标一一对应（梦魇沿用最高档徽标）。 */
export const PRESET_BADGES = ["veryeasy", "easy", "medium", "hard", "veryhard", "veryhard"];

/** JourneySetup.cs:40-44 —— 游戏模式。endless 在 OpenPicker 里标「（暂未开放）」（CommanderLobby.cs:273）。 */
export const MODES = [
  {
    id: "expedition",
    name: "冒险模式",
    detail: "包含随机事件！从帝国边境启程，穿过战争迷雾踏入虚空，最终击败堕落的萨尔纳加——埃蒙。",
    art: "ui_screen_mainmenunovalow.jpg",
    available: true,
  },
  {
    id: "adventure",
    name: "标准模式",
    detail: "不含随机事件，一路正面迎战各路敌军，直抵最终决战。",
    art: "ui_screens_mainmenuvoidlow.jpg",
    available: true,
  },
  {
    id: "endless",
    name: "无尽模式",
    detail: "不断挑战更高层数，检验你的部队成型极限。",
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
    "吉姆·雷诺领着游骑兵和各路雇佣兵四处救急，打不过的时候，就把休伯利安号直接折跃到敌人头顶。",
    "•  在乔伊雷酒吧接取悬赏并雇佣精锐佣兵，用战利品滚起军费。\n•  以生化步兵与机械化重炮稳扎稳打，应对各类正面战局。\n•  每 5 场战斗获赠休伯利安呼叫器，召唤可亲自操控的旗舰支援战场。",
  ],
  kerrigan: [
    "刀锋女王",
    "凯瑞甘从不躲在后方发号施令。她亲自冲进敌阵撕开缺口，身后则是随战局不断进化的虫群。",
    "•  操控凯瑞甘亲自作战，随胜利升级并在进化腔自由分配英雄属性。\n•  每获得新的生物兵种，随机解锁该单位的一项专属科技。\n•  解锁异虫佣兵权限，与高机动虫群配合快速清扫战场。",
  ],
  artanis: [
    "达拉姆大主教",
    "阿塔尼斯将艾尔、奈拉齐姆、塔达林与净化者收归同一面旗帜，在亚顿之矛的轨道掩护下步步推进。",
    "•  收集四大派系兵种叠加「团结之力」，为全军提供生命、护盾、攻速、伤害与护甲。\n•  在光影议会解锁并强化亚顿之矛的各项轨道技能。\n•  通过顶部面板释放轨道轰炸、护盾与折跃增援，稳住每场正面交战。",
  ],
  mengsk: [
    "泰伦帝国元首",
    "阿克图尔斯·蒙斯克坐镇铁巢指挥所，一手抓帝国冲锋队与皇家卫队，一手靠法令与国库调度整场战役。",
    "•  开局拥有可成长的铁巢指挥所，冲锋队可随时换装，皇家卫队随战斗晋升军衔。\n•  在帝国指挥所颁布政策、调节军费预算与稳定度，统筹后勤与前线。\n•  积攒天命皇权，通过顶部面板呼叫核弹灭绝与污染打击等帝国支援。",
  ],
  abathur: [
    "虫群进化大师",
    "躯体只是载体，组件决定用途。阿巴瑟将 14 种异虫躯体拆解重组，按战场需求量身拼出全新的实验体。",
    "•  在星图打开生物编辑器，按节点与生物质上限为每种躯体自由装配组件。\n•  特定组件组合会激活隐藏能力，商店购入新组件并用催化剂同步强化全部方案。\n•  单次旅程最多保存 12 套配装方案，局内从主基地直接选择「实验体孵化」。",
  ],
  stukov: [
    "被感染的元帅",
    "阿列克谢·斯托科夫将人类军工焊进异虫菌毯，让源源不断的感染部队和改造机械一起碾平防线。",
    "•  所有主基地自带无尽菌毯并可孵化感染 SCV，把前线一路铺进敌军阵地。\n•  同时收编人类、异虫与感染兵种，彼此叠加伤害、生命加成并降低训练费用。\n•  在感染培养处解锁感染部队与嫁接变异，将常规单位转化为高阶感染兵器。",
  ],
  dehaka: [
    "原始族群首领",
    "在泽鲁斯，唯有吞噬强者才能活下来。德哈卡带着原始族群狩猎精华，每一仗都在改写自己的血肉。",
    "•  操控德哈卡吞噬敌军汲取精华升级，并在原始进化腔自由装配器官与显隐性基因。\n•  在商店直接购入各级原始单位，并通过原始决斗激活隐性基因。\n•  召唤格里维格、穆尔瓦、达克伦三大原始首领，强行撕开敌方防线。",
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
