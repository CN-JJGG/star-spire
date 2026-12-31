/**
 * 控制台命令补全候选与语法预览。与 runtime/Theme/command-help.txt 和受保护的开发者命令保持一致：
 * 候选带用法（usage）与说明，输入仍保持在命令本身（空格之后进入参数，不再补全命令）。
 */
export interface ConsoleCommand {
  name: string;
  /** 命令用法，用于预览行与语法高亮（例如 `/credits [数量]`）。 */
  usage: string;
  description: string;
}

export const CONSOLE_COMMANDS: readonly ConsoleCommand[] = [
  { name: "/help", usage: "/help", description: "显示全部命令和参数的说明。" },
  { name: "/license", usage: "/license", description: "显示客户端的许可证信息。" },
  { name: "/exit", usage: "/exit", description: "断开连接并退出客户端。" },
  { name: "/connect", usage: "/connect [服务器地址]", description: "连接群岛服务器；省略地址时重连上次地址。" },
  { name: "/disconnect", usage: "/disconnect", description: "断开当前群岛服务器连接。" },
  { name: "/received", usage: "/received [筛选文字]", description: "按收到时间列出物品，可按名称片段或分类筛选。" },
  { name: "/missing", usage: "/missing [筛选文字]", description: "列出本地记录中尚未完成的检查点。" },
  { name: "/items", usage: "/items", description: "列出当前游戏中的所有物品名称。" },
  { name: "/locations", usage: "/locations", description: "列出当前游戏中的所有检查点名称。" },
  { name: "/item_groups", usage: "/item_groups [分类名称]", description: "列出物品分类，或查看某个分类的物品。" },
  { name: "/location_groups", usage: "/location_groups [分类名称]", description: "列出检查点分类，或查看某个分类的检查点。" },
  { name: "/ready", usage: "/ready", description: "向服务器发送准备就绪状态。" },
  { name: "/rogue_poc", usage: "/rogue_poc [效果列表]", description: "调试命令：没有旅程时覆盖 APRogue 效果。" },
  { name: "/addtest", usage: "/addtest [效果名称]", description: "测试命令：为下一个选中的关卡强制添加指定效果。" },
  { name: "/cleartest", usage: "/cleartest", description: "测试命令：清除下一个选中的关卡中的效果。" },
  { name: "/canceltest", usage: "/canceltest", description: "取消尚未生效的 /addtest 与 /cleartest 测试设置。" },
  { name: "/victory", usage: "/victory", description: "测试命令：自动完成下一个选中的关卡并领取检查点。" },
  { name: "/boon", usage: "/boon [赐福名称]", description: "测试命令：免费授予指定永久赐福，不消耗军费。" },
  { name: "/credits", usage: "/credits [数量]", description: "测试命令：向当前旅程增加指定数量的军费。" },
  { name: "/godmode", usage: "/godmode", description: "测试命令：让下一个选中的关卡获得无限测试资源和极快生产速度。" },
  { name: "/difficulty", usage: "/difficulty [难度]", description: "查看或覆盖战役难度：casual / normal / hard / brutal。" },
  { name: "/game_speed", usage: "/game_speed [速度]", description: "查看或覆盖游戏速度：default / slower / slow / normal / fast / faster。" },
  { name: "/option", usage: "/option [选项名称] [选项值]", description: "修改生成后仍可调整的游戏选项；输入 /option list 查看选项。" },
  { name: "/color", usage: "/color [阵营] [颜色]", description: "修改指定阵营的玩家颜色。" },
  { name: "/windowed_mode", usage: "/windowed_mode [值]", description: "设置星际争霸 II 是否以窗口模式启动并跨会话保存。" },
  { name: "/disable_mission_check", usage: "/disable_mission_check", description: "关闭关卡可用性检查。" },
  { name: "/set_path", usage: "/set_path [安装路径]", description: "自动检测失败时手动指定星际争霸 II 安装目录。" },
  { name: "/download_data", usage: "/download_data", description: "下载群岛所需的地图与模组数据，会覆盖已有文件。" },
  { name: "/unlock-raynor", usage: "/unlock-raynor", description: "解锁主线指挥官：雷诺（默认已解锁）。" },
  { name: "/unlock-kerrigan", usage: "/unlock-kerrigan", description: "解锁主线指挥官：凯瑞甘（需要开发者口令）。" },
  { name: "/unlock-artanis", usage: "/unlock-artanis", description: "解锁主线指挥官：阿塔尼斯（需要开发者口令）。" },
  { name: "/unlock-mengsk", usage: "/unlock-mengsk", description: "解锁主线指挥官：蒙斯克（需要开发者口令）。" },
  { name: "/abathur-lab", usage: "/abathur-lab", description: "解锁实验版：阿巴瑟（需要开发者口令）。" },
  { name: "/unlock-abathur", usage: "/unlock-abathur", description: "解锁实验版：阿巴瑟（需要开发者口令）。" },
  { name: "/dehaka-primal", usage: "/dehaka-primal", description: "解锁实验版：德哈卡（需要开发者口令）。" },
  { name: "/unlock-dehaka", usage: "/unlock-dehaka", description: "解锁实验版：德哈卡（需要开发者口令）。" },
  { name: "/stukov-experiments", usage: "/stukov-experiments", description: "解锁实验版：斯托科夫（需要开发者口令）。" },
  { name: "/unlock-stukov", usage: "/unlock-stukov", description: "解锁实验版：斯托科夫（需要开发者口令）。" },
];

const BY_NAME = new Map(CONSOLE_COMMANDS.map((command) => [command.name, command]));

export function commandInfo(name: string): ConsoleCommand | undefined {
  return BY_NAME.get(name);
}

/** 返回当前输入的命令候选；输入以 / 开头且尚未输入空格时生效。 */
export function commandMatches(input: string): ConsoleCommand[] {
  if (!input.startsWith("/") || /\s/.test(input)) return [];
  const needle = input.toLowerCase();
  return CONSOLE_COMMANDS.filter((command) => command.name.startsWith(needle));
}

/** 最长公共前缀（用于高亮候选里已匹配的部分与行内预览）。 */
export function commonPrefix(first: string, second: string): string {
  let index = 0;
  const limit = Math.min(first.length, second.length);
  while (index < limit && first[index] === second[index]) index += 1;
  return first.slice(0, index);
}

export type UsageTone = "command" | "argument" | "optional";

export interface UsageToken {
  text: string;
  tone: UsageTone;
}

/** 命令用法的语法高亮：命令名、必选参数、可选参数（[] / <>）分色。 */
export function tokenizeUsage(usage: string): UsageToken[] {
  const tokens = usage.match(/\[[^\]]+\]|<[^>]+>|\S+/g) ?? [];
  return tokens.map((text, index) => {
    if (index === 0) return { text, tone: "command" };
    return { text, tone: text.startsWith("[") || text.startsWith("<") ? "optional" : "argument" };
  });
}

export interface CompletionState {
  /** 首次按 Tab 时的完整候选列表（用于循环切换）。 */
  names: readonly string[];
  index: number;
}

/**
 * Tab / Shift+Tab 的循环补全：
 * 首次按 Tab 从当前前缀的候选里取第一个；之后在候选列表中循环。
 * 没有候选时返回 null，让浏览器保留 Tab 的默认行为。
 */
export function cycleCompletion(
  input: string,
  previous: CompletionState | null,
  backwards = false,
): { value: string; state: CompletionState } | null {
  const prefixMatches = commandMatches(input).map((command) => command.name);
  const canContinue = previous !== null && previous.names.includes(input);
  const names = canContinue ? previous.names : prefixMatches;
  if (names.length === 0) return null;
  const index = canContinue
    ? (previous.index + (backwards ? -1 : 1) + names.length) % names.length
    : (backwards ? names.length - 1 : 0);
  return { value: names[index], state: { names, index } };
}
