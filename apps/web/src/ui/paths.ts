/**
 * public/ 下资源的 URL。
 *
 * 不用相对路径：屏幕挂在 /home 与 /session/:run/route 这类多级路由上，
 * 相对路径会被浏览器按当前页面解析成 /session/theme/... 而 404（PORT-CONTRACT §7「缺图不能被看出来」）。
 */
const base = import.meta.env.BASE_URL.replace(/\/$/, "");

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
  // mod 内相对路径（数据里写成 "../slay_stukov_heart/icons/x.png"）：文件其实在
  // <root>/Runtime/Archipelago/<mod>/ 下，由 /Runtime 静态路由提供。
  // 不在这里归一会拼出 /assets/../slay_stukov_heart/… —— 既 404，又撞上服务端的路径穿越检查。
  const mod = /^(?:\.\.\/)+(slay_[^/]+)\/(.*)$/.exec(clean);
  if (mod) clean = `Runtime/Archipelago/${mod[1]}/${mod[2]}`;
  return `${base}/${clean}`;
};
