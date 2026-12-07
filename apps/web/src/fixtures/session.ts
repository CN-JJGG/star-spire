import type { Dict, Frame } from "../protocol/frames";
import type { FixturePlayer } from "../session/connect";

/**
 * fixture 会话 —— VITE_FIXTURES=1 时 src/session/connect.ts 的回放源。
 *
 * 来源约定：真实帧样本由 fixtures 代理产出到 docs/frames/*.json（LINE 协议：一行一帧），
 * 这里按文件名顺序回放；文件名前缀的数字决定顺序（01-route.json、02-choices.json …）。
 * 具体文件在 src/fixtures/frames.ts 里静态列出，Vite 打包时才拿得到。
 */
export interface FixtureScript {
  /** 相对 src/fixtures 的文件名 → 帧数组。 */
  channels: Record<string, unknown[]>;
  /** 会话里屏与屏之间的停顿（毫秒）。 */
  delayMs?: number;
}

let cursor = 0;

/** 把任意 JSON 行规整成 Frame；缺 event 的丢掉。 */
const asFrames = (raw: unknown[]): Frame[] =>
  raw.flatMap((row) => {
    if (!row || typeof row !== "object") return [];
    const obj = row as Dict;
    if (typeof obj.event !== "string") return [];
    return [{ ...obj, seq: 0 } as unknown as Frame];
  });

/** 造一个只认 script.channels 的 FixturePlayer。 */
export function createFixturePlayer(script: FixtureScript): FixturePlayer & { reset(): void } {
  const names = Object.keys(script.channels).sort();
  return {
    async next() {
      const name = names[cursor];
      if (!name) return [];
      cursor += 1;
      return asFrames(script.channels[name]);
    },
    reset() {
      cursor = 0;
    },
  };
}
