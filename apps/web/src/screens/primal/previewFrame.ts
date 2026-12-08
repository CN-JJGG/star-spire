/**
 * 出图用：?commander=dehaka 时用样本帧顶掉会话里的 primal 帧。
 *
 * fixtures 回放（server/slay_web/session.py 的 _fixture_action）不认 primal_open，
 * 脚本里的 primal 帧又带着固定的 visit，浏览器里这一屏永远停在「正在读取原始部队…」。
 * 只影响带 ?commander=dehaka 的地址，正常游玩不经过这里；visit 仍由本屏自己生成。
 */
import { previewCommander } from "../../dev/commanderPreview";
import sample from "../../fixtures/json/primal.json";
import type { PrimalFrame } from "../../protocol/frames";

export function previewPrimalFrame(): PrimalFrame | null {
  return previewCommander() === "dehaka" ? (sample as unknown as PrimalFrame) : null;
}
