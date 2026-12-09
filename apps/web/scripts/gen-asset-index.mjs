#!/usr/bin/env node
/**
 * 生成图标名字索引（src/data/asset-index.ts）。
 *
 * 为什么生成：public/assets 是指向运行时素材库的 junction，运行期不能靠发探测请求来
 * 判断「这张图在不在」；itemArt() 需要一张静态表做精确命中与确定性候选匹配。
 *
 * 重新生成（素材库更新后，或 public/assets 还没建链接时先跑 scripts/sync-assets.py）：
 *
 *   cd apps/web
 *   node scripts/gen-asset-index.mjs
 *
 * 数据源：public/assets/icons、public/assets/effects 下的 *.png，以及 public/assets/events 下的
 * *.png / *.jpg（事件图不在图集里，itemArt() 单独按名字归到 assets/events/）。
 */
import { readdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PUBLIC = path.join(APP, "public", "assets");
const OUT = path.join(APP, "src", "data", "asset-index.ts");

const names = async (dir, pattern = /\.png$/i) => {
  try {
    return (await readdir(path.join(PUBLIC, dir)))
      .filter((file) => pattern.test(file))
      .sort((a, b) => a.localeCompare(b));
  } catch {
    throw new Error(`读不到 ${PUBLIC}/${dir}：先跑仓库根的 python scripts/sync-assets.py`);
  }
};

const [icons, effects, events] = await Promise.all([
  names("icons"),
  names("effects"),
  names("events", /\.(png|jpe?g)$/i),
]);
const list = (rows) => rows.map((name) => `  "${name}",`).join("\n");
const text = `/**
 * 图标文件名索引 —— 由 scripts/gen-asset-index.mjs 生成，不要手改。
 *
 * 重新生成：cd apps/web && node scripts/gen-asset-index.mjs
 * 数据源：public/assets/{icons,effects,events}（scripts/sync-assets.py 建的 junction）。
 * 只收文件名：itemArt() 用它在不发请求的前提下做精确命中与候选匹配。
 */
export const ICON_NAMES: readonly string[] = [
${list(icons)}
];

export const EFFECT_NAMES: readonly string[] = [
${list(effects)}
];

export const EVENT_NAMES: readonly string[] = [
${list(events)}
];
`;

await writeFile(OUT, text);
console.log(
  `WROTE ${path.relative(APP, OUT)}  icons=${icons.length} effects=${effects.length} events=${events.length}`,
);
