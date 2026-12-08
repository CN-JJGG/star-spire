/**
 * CommandSkin 九宫格 —— 逐行照抄 基线源代码/Desktop/CommandSkin.cs。
 *
 * WPF 版把贴图切成 9 块再按 DrawCaps 的边宽铺开；浏览器里 border-image 做的是同一件事：
 * border-image-slice 取贴图上的 capX/capY（= GetSlices 的 capX/capY，CommandSkin.cs:44-49），
 * border-image-width 给铺开后的边宽（= DrawCaps 的 capX/capY，CommandSkin.cs:66-73）。
 * 两套 cap 不一样：切片是贴图像素，铺开是显示像素，与 MenuPlate.cs:6 那句注释是同一件事。
 */

export const SKIN_ROOT = "theme/Blizzard";

/** CommandSkin.cs:13-19 —— 状态 → 贴图（相对 Theme/Blizzard）。 */
export function skinFile(state: string): string {
  // 纯色底的控件（SectorTab 的 Border 背景，BridgeWindow.xaml:21/:26/:28）借皮肤层叠色，没有贴图 —— 载入会得到无提示的 404
  if (/^sector-bg(-hover|-selected)?$/.test(state)) return "__color";
  const panel = state === "panel" || state === "market-frame";
  const primal = state.startsWith("primal-");
  const faction = ["terran-", "protoss-", "swarm-", "infested-", "dominion-"].some((p) => state.startsWith(p));
  let file = primal
    ? "Primal/" + state
    : faction
      ? "Factions/" + state
      : panel
        ? "ui_battlenet_glues_pageassets_dialogstandardborder_noglow"
        : "sc2_ui_glues_bluebuttons_taskbarsmall" + state;
  if (state === "draft") file = "hud_btn_bg_ability_blank";
  if (state.startsWith("row-")) file = "ui_battlenet_glues_pageassets_listitem_" + state.slice(4);
  if (state.startsWith("nav-")) file = state;
  const tooltip = state.startsWith("tooltip-");
  if (tooltip) file = state === "tooltip-lobby" ? "ui_battlenet_tooltip_outline" : "ui_tooltip_frame_" + state.slice(8);
  return file + ".png";
}

/** CommandSkin.cs:44 —— 切片半径（贴图像素）。tooltip 取像素宽/3，所以要以贴图实际宽度算。 */
export function sliceCap(state: string, width: number): number {
  if (state === "draft") return 16;
  if (state.startsWith("tooltip-")) return Math.floor(width / 3);
  if (state === "panel" || state === "market-frame") return 18;
  return 12;
}

/** CommandSkin.cs:44-49 —— capX/capY。贴图尺寸未知时传 0 即可（只用到不依赖宽度的分支）。 */
export function caps(state: string, width = 0, height = 0): { x: number; y: number } {
  // tooltip 的 cap 在 CommandSkin.cs:47 由 TryGetValue 缓存命中时直接复用（不重夹）；
  // 宽度未知时先用一半宽（2 的幂次截图都是等笔宽），量到自然宽度后再用真实宽 /3。
  const cap = sliceCap(state, width || 1000);
  let x = cap;
  let y = cap;
  if (state.startsWith("primal-")) {
    x = primalCapX(state);
    y = primalCapY(state);
  } else if (/^(terran|protoss|swarm|infested|dominion)-/.test(state)) {
    x = factionCapX(state);
    y = factionCapY(state);
  }
  // CommandSkin.cs:35-36 —— Math.Min(cap, (像素-1)/2)。未知尺寸沿用上面的估算宽（恒 ≥1）：
  // 切片为 0 或负数都是非法值，border-image 整条被浏览器丢掉、九宫格退化成整图拉伸。
  const w = width > 0 ? width : 1000;
  const h = height > 0 ? height : w;
  return {
    x: Math.max(1, Math.min(x, Math.floor((w - 1) / 2))),
    y: Math.max(1, Math.min(y, Math.floor((h - 1) / 2))),
  };
}

/** CommandSkin.cs:53 */
function factionCapX(s: string): number {
  if (s.includes("-btn-")) return s.startsWith("protoss-") ? 44 : 26;
  return 22;
}
/** CommandSkin.cs:54 */
function factionCapY(s: string): number {
  return s.includes("-btn-") ? 16 : 22;
}
/** CommandSkin.cs:55-61 */
function primalCapX(s: string): number {
  if (s === "primal-claw-frame") return 44;
  if (s === "primal-panel") return 36;
  if (s.startsWith("primal-btn") || s.startsWith("primal-tab")) return 22;
  return 14;
}
/** CommandSkin.cs:62-68 */
function primalCapY(s: string): number {
  if (s === "primal-claw-frame") return 44;
  if (s === "primal-panel") return 36;
  return 14;
}

/** CommandSkin.cs:69-76 —— 铺开后的边宽（显示像素）。cornerCap = 切片中心块的实际宽。 */
export function drawCaps(state: string, cornerCap: number): { x: number; y: number } {
  if (state === "primal-claw-frame") return { x: 26, y: 26 };
  if (state === "primal-panel") return { x: 22, y: 22 };
  if (state.startsWith("primal-btn") || state.startsWith("primal-tab")) return { x: 14, y: 10 };
  if (state.startsWith("primal-")) return { x: 10, y: 10 };
  if (state.includes("-btn-")) return { x: state.startsWith("protoss-") ? 20 : 14, y: 10 };
  if (state.includes("-panel")) return { x: 16, y: 16 };
  if (state.includes("-card")) return { x: 12, y: 12 };
  if (state.startsWith("tooltip-")) return { x: cornerCap, y: cornerCap };
  return { x: 10, y: 10 };
}

/** CommandSkin.cs:78-84 —— Edges(length, textureCap)：边宽不超过一半。 */
export function edges(length: number, textureCap: number): number[] {
  const cap = Math.min(textureCap, length / 2);
  return [0, cap, length - cap, length];
}
