/**
 * 控制台命令帮助 —— slay_console.HELP_ZH 逐字照抄（28 条，源码里就是最终文案）。
 * 参数表由后端 actions/console.py 的 command_table() 用 inspect.signature 现取，随 console 帧的 commands 下发
 * （与 get_help_text() 同一套规则：必填 <参数> / 可选 [参数]）；帧里没有时才退回静态命令名。
 * 文案存 i18n 键：中文是 HELP_ZH 原文，英文取自 Archipelago 的 _cmd_* docstring（见 docs/i18n.md §9）。
 * 命令名与顺序也来自帧，所以模块新增/移除命令后帮助自动跟着变。
 */
import { t, type Key } from "../../i18n";
import type { CommandHelp } from "../../protocol/events";

export const HELP_HEAD: readonly Key[] = ["console.help.head", "console.help.intro"];

export const HELP: Record<string, Key> = {
  help: "console.cmd.help",
  license: "console.cmd.license",
  exit: "console.cmd.exit",
  connect: "console.cmd.connect",
  disconnect: "console.cmd.disconnect",
  received: "console.cmd.received",
  missing: "console.cmd.missing",
  items: "console.cmd.items",
  locations: "console.cmd.locations",
  item_groups: "console.cmd.item_groups",
  location_groups: "console.cmd.location_groups",
  ready: "console.cmd.ready",
  rogue_poc: "console.cmd.rogue_poc",
  addtest: "console.cmd.addtest",
  cleartest: "console.cmd.cleartest",
  canceltest: "console.cmd.canceltest",
  victory: "console.cmd.victory",
  boon: "console.cmd.boon",
  credits: "console.cmd.credits",
  godmode: "console.cmd.godmode",
  difficulty: "console.cmd.difficulty",
  game_speed: "console.cmd.game_speed",
  option: "console.cmd.option",
  color: "console.cmd.color",
  windowed_mode: "console.cmd.windowed_mode",
  disable_mission_check: "console.cmd.disable_mission_check",
  set_path: "console.cmd.set_path",
  download_data: "console.cmd.download_data",
};

export interface HelpBlock { command: string; signature: string; text: string }

/**
 * filter_help 把整篇 get_help_text() 按空行切块过滤（slay_console.py:88-90），
 * 标题与说明也占一块 —— 关键词命中不了它们，弹窗里就只剩命令条目。
 */
export function helpHeaderVisible(query: string): boolean {
  const q = query.trim().toLocaleLowerCase();
  return !q || (t(HELP_HEAD[0]) + "\n" + t(HELP_HEAD[1])).toLocaleLowerCase().includes(q);
}

/** 与 slay_console.open_help 的 filter_help 一致：按空行切块的整块匹配，大小写不敏感。 */
export function helpBlocks(query: string, commands: CommandHelp[] | null = null): HelpBlock[] {
  const q = query.trim().toLocaleLowerCase();
  // 帧里给了命令表就用它（名字与顺序都随运行时注册变化）；没给（离线/未连接）退回静态 28 条。
  const rows = commands?.length ? commands : Object.keys(HELP).map((name) => ({ name, signature: "" }));
  return rows
    .map(({ name, signature }) => ({ command: name, signature, text: HELP[name] ? t(HELP[name]) : "" }))
    .filter((b) => !q || (b.command + " " + b.signature + "\n" + b.text).toLocaleLowerCase().includes(q));
}
