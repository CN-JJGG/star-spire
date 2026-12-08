#!/usr/bin/env node
/**
 * 图标落点检查：把 src/data/*.json 里引用的每张 .png 按界面的取图规则算出最终位置，
 * 再按静态路由的根去核对文件是否存在。用来抓「数据里写了、磁盘上没有」的图标。
 *
 *   node scripts/check-icons.mjs
 *
 * 规则镜像 src/ui/assets.tsx 的 itemArt：
 *   "../slay_xxx/icons/a.png" → <Archipelago>/slay_xxx/icons/a.png
 *   "commanders/a.png"        → <slay_assets>/commanders/a.png
 *   其它                      → <slay_assets>/icons|effects/a.png
 *
 * shortcut: 规则与 itemArt 是两份实现，改一处必须同步另一处；等本脚本改成 vitest 用例时合并。
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const AP_ROOT = path.resolve(APP, "..", "..", "runtime", "Runtime", "Archipelago");
const ASSETS = path.join(AP_ROOT, "slay_assets");

const leaves = (o, out = []) => {
  if (typeof o === "string") out.push(o);
  else if (o && typeof o === "object") Object.values(o).forEach((v) => leaves(v, out));
  return out;
};

/** 返回 { root, rel }；rel 用 / 分隔。 */
function target(p) {
  const name = p.slice(p.lastIndexOf("/") + 1);
  const mod = /^(?:\.\.\/)+(slay_[^/]+)\/(.*)$/.exec(p);
  if (mod) return { root: AP_ROOT, rel: mod[1] + "/" + mod[2] };
  const sub = /(?:^|\/)(commanders|effects)\//.exec(p);
  if (sub) return { root: ASSETS, rel: sub[1] + "/" + name };
  return { root: ASSETS, rel: (/\/effects\//.test(p) ? "effects/" : "icons/") + name };
}

const missing = [];
const seen = new Set();
for (const file of ["lobby-catalog.json", "commanders.json", "mission-planets.json"]) {
  let data;
  try { data = JSON.parse(readFileSync(path.join(APP, "src", "data", file), "utf8")); } catch { continue; }
  for (const raw of leaves(data)) {
    if (!/\.png$/i.test(raw)) continue;
    const p = raw.replace(/\\/g, "/");
    const found = file === "mission-planets.json"
      ? { root: path.join(ASSETS, "planets"), rel: p }
      : target(p);
    const key = path.relative(AP_ROOT, path.join(found.root, found.rel)).replace(/\\/g, "/");
    if (seen.has(key)) continue;
    seen.add(key);
    let ok = true;
    try { readFileSync(path.join(found.root, found.rel)); } catch { ok = false; }
    if (!ok) missing.push(key + "  <- " + raw);
  }
}

console.log("checked " + seen.size + " 个落点，缺 " + missing.length);
for (const line of missing) console.log("  " + line);
process.exit(missing.length ? 1 : 0);
