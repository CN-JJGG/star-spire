/**
 * public/ 下资源的 URL。
 *
 * 不用相对路径：屏幕挂在 /home 与 /session/:run/route 这类多级路由上，
 * 相对路径会被浏览器按当前页面解析成 /session/theme/... 而 404（PORT-CONTRACT §7「缺图不能被看出来」）。
 */
import { ICON_NAMES } from "../data/asset-index";

const base = import.meta.env.BASE_URL.replace(/\/$/, "");

/** assets/icons 里真实存在的文件名；扁平补目录只在命中它时才做（见 pub 的 flat 规则）。 */
const ICON_SET = new Set(ICON_NAMES.map((name) => name.toLowerCase()));

/** Keep the mod directory for icons issued by the runtime, including absolute paths. */
export function runtimeModArtPath(path: string): string | null {
  const normalized = path.replace(/\\/g, "/");
  const match = /(?:^|\/)\b(slay_[a-z0-9_]+)\/((?:icons|effects)\/.+)$/i.exec(normalized);
  if (!match || match[2].split("/").some((part) => !part || part === "." || part === "..")) return null;
  if (match[1].toLowerCase() === "slay_assets") return null;
  return `Runtime/Archipelago/${match[1]}/${match[2]}`;
}

/** Keep the full relative path of an asset returned by the game runtime. */
export function runtimeAssetPath(path: string): string | null {
  const mod = runtimeModArtPath(path);
  if (mod) return mod;
  const match = /(?:^|\/)slay_assets\/(.+)$/i.exec(path.replace(/\\/g, "/"));
  return match ? `assets/${match[1]}` : null;
}

/** `pub("theme/Blizzard/x.png")` → `/theme/Blizzard/x.png`（带 Vite 的 base）。 */
export const pub = (path: string): string => {
  // 调用方有的给 "assets/icons/x.png"，有的给 "/assets/icons/x.png" 或 "assets//assets/…"，
  // 统一收成一份，避免拼出 /assets//assets/… 这种 404（审计 a01 抓到的同类问题）。
  // 数据里的图标路径是 Windows 写法（见 data/lobby-catalog.json 的 "icons\\x.png"），必须先换成分隔符。
  let clean = path
    .replace(/\\/g, "/")
    .replace(/^\/+/, "")
    .replace(/\/{2,}/g, "/")
    .replace(/^assets\/(?:assets\/)+/, "assets/");
  clean = runtimeAssetPath(clean) ?? clean;
  // mod 内相对路径（数据里写成 "../slay_stukov_heart/icons/x.png"）：文件其实在
  // <root>/Runtime/Archipelago/<mod>/ 下，由 /Runtime 静态路由提供。
  // 不在这里归一会拼出 /assets/../slay_stukov_heart/… —— 既 404，又撞上服务端的路径穿越检查。
  const mod = /^(?:\.\.\/)+(slay_[^/]+)\/(.*)$/.exec(clean);
  if (mod) clean = `Runtime/Archipelago/${mod[1]}/${mod[2]}`;
  // 后端在真实模式下给的是**本机绝对路径**（inventory.py:10 local_item_icon，形如
  // D:/…/slay_assets/icons/x.png）。原样拼进 URL 会变成 /D:/… 而 404，
  // 所以按文件名落到 assets/icons 或 assets/effects（与 itemArt 的规则一致）。
  // 有的调用处先拼了前缀（`assets/icons/${icon}`）再交出绝对路径，所以前缀也要一并吃掉。
  // assets/ 下直接放一张图（没有 icons/ 或 effects/ 子目录）也是错的形状：图集里的图标都在
  // assets/icons。有的调用处把目录拆丢了，只留下文件名。
  // 只在文件名确实是图集里的图标时才补 icons/：assets/ 根下本来就有真图
  // （mainmenustars.png 等），无差别改写会把它们指到不存在的 assets/icons/ 下而 404。
  const flat = /^assets\/([^/]+\.(?:png|jpg|jpeg|webp|gif))$/i.exec(clean);
  if (flat && ICON_SET.has(flat[1].toLowerCase())) clean = `assets/icons/${flat[1]}`;
  const abs = /^(?:assets\/(icons|effects|commanders)\/)?[A-Za-z]:\//.exec(clean);
  if (abs) {
    const name = clean.slice(clean.lastIndexOf("/") + 1);
    // 目录照原路径保留：指挥官头像/遗物在 commanders/，特效图在 effects/，其余才是图标集。
    const folder = abs[1] ?? (/(^|\/)commanders\//.test(clean) ? "commanders" : /(^|\/)effects\//.test(clean) ? "effects" : "icons");
    clean = `assets/${folder}/${name}`;
  }
  return `${base}/${clean}`;
};

export const WIKI_INDEX = pub("assets/wiki/index.html");
