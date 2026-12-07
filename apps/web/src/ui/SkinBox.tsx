import type { CSSProperties } from "react";
import { makeStyles } from "@fluentui/react-components";
import { CommandSkin } from "./Skin";

/**
 * 贴图盒 —— 外层固定框管定位与裁剪，内层 CommandSkin 按贴图自身尺寸铺。
 *
 * 不传 natural 的 CommandSkin 会按「宽 1000」估切片（Skin.tsx:29-30），贴在一个小框上只画得到
 * 中间一块（深色方块盖住字、边缘对不上就是这么来的）。这里给足尺寸：取材质的实际像素。
 * 新增贴图就补一行尺寸。
 */
const NATURAL: Record<string, { w: number; h: number }> = {
  "terran-btn-up": { w: 256, h: 54 },
  "terran-btn-over": { w: 256, h: 54 },
  "protoss-btn-up": { w: 256, h: 54 },
  "protoss-btn-over": { w: 256, h: 54 },
  "swarm-btn-up": { w: 256, h: 54 },
  "swarm-btn-over": { w: 256, h: 54 },
  "infested-btn-up": { w: 256, h: 54 },
  "infested-btn-over": { w: 256, h: 54 },
  "dominion-btn-up": { w: 256, h: 54 },
  "dominion-btn-over": { w: 256, h: 54 },
  "terran-panel": { w: 128, h: 128 },
  "protoss-panel": { w: 128, h: 128 },
  "swarm-panel": { w: 128, h: 128 },
  "infested-panel": { w: 128, h: 128 },
  "dominion-panel": { w: 128, h: 128 },
  "terran-card": { w: 96, h: 96 },
  "terran-card-hover": { w: 96, h: 96 },
  "swarm-card": { w: 96, h: 96 },
  "swarm-card-hover": { w: 96, h: 96 },
  "infested-card": { w: 96, h: 96 },
  "infested-card-hover": { w: 96, h: 96 },
  "dominion-card": { w: 96, h: 96 },
  "dominion-card-hover": { w: 96, h: 96 },
  "protoss-card": { w: 200, h: 96 },
  "protoss-card-hover": { w: 200, h: 96 },
};

/** 贴图形制推定：-btn-* 256×54；-panel 128×128；-card* 96×96（表里有的以表为准）。 */
export function naturalSize(state: string): { w: number; h: number } {
  const known = NATURAL[state];
  if (known) return known;
  if (state.includes("-btn-")) return { w: 256, h: 54 };
  if (state.endsWith("-panel")) return { w: 128, h: 128 };
  return { w: 96, h: 96 };
}

const useStyles = makeStyles({
  /** 自然尺寸用：内联盒，按贴图大小撑开 */
  natural: { position: "relative", overflow: "hidden", display: "inline-block", boxSizing: "content-box" },
  /** 拉满用：只当一层普通盒子，贴图仍是它自己的 absolute+inset:0（同 CommandSkin 的常规用法） */
  fill: { position: "relative", overflow: "hidden" },
  /** 自然尺寸时贴图跟盒子同位；clear:both 挡住外层 float（Fluent 根节点的尾随 span 会被菜单的 float:left 带偏） */
  own: { clear: "both", maxWidth: "none", maxHeight: "none" },
});

/**
 * @param state   CommandSkin 状态。
 * @param stretch true：贴图拉满外层（外层必须是已有尺寸的定位盒）；false：外层按贴图尺寸撑开，
 *                切片照样按自然宽算 —— 这正是 Image Stretch="Fill"/自然大小 的两种用法。
 */
export function SkinBox({ state, stretch, style, className }: { state: string; stretch?: boolean; style?: CSSProperties; className?: string }) {
  const s = useStyles();
  const size = naturalSize(state);
  if (stretch) {
    return (
      <span aria-hidden className={(s.fill + (className ? " " + className : "")) || undefined} style={style}>
        <CommandSkin state={state} natural={size} />
      </span>
    );
  }
  return (
    <span aria-hidden className={s.natural + (className ? " " + className : "")} style={{ width: size.w, height: size.h, ...style }}>
      <CommandSkin state={state} natural={size} className={s.own} />
    </span>
  );
}
