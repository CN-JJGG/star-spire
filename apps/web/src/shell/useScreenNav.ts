import { useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import type { Frame } from "../protocol/frames";
import { routeFrame, type ScreenName, type ViewState } from "./frameRoutes";

/**
 * 帧驱动跳转（FrameRouter 的脑）。渲染期至多 navigate 一次，没有状态，不引状态库。
 *
 * 深链保护：基线只有 EnterCampaign 里那台帧循环（BridgeWindow.xaml.cs:51-117）处理帧，
 * 所以 /session/:run/* 之外的路径（/home、/setup、/saves、/settings）一律不响应。
 * /session/:run/console 是浮窗屏，帧不把它打开也不把它关掉（frameRoutes.ts:console 分支）。
 */

/** routeFrame 的 screen 里能落到路由的那些；home / saves 不归帧管。 */
const PAGE: Partial<Record<ScreenName, string>> = {
  route: "route",
  story: "story",
  shop: "shop",
  inventory: "inventory",
  facility: "facility",
  mengsk: "mengsk",
  primal: "primal",
};

export function useScreenNav(frame: Frame | null) {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  // 上一帧 seq + 上一目标路由：同一帧、同一目标都不重跳。
  const last = useRef("");
  if (!frame) return;
  // 出图/探针用：带 ?probe=1 时不跳，否则一有 route 帧就会被拽回星图，单屏截不到
    if (new URLSearchParams(search).has("probe")) return;
  const session = /^\/session\/([^/]+)/.exec(pathname);
  if (!session) return;
  const page = PAGE[routeFrame(frame, {} as ViewState).screen];
  const href = page ? `/session/${session[1]}/${page}` : "";
  const seen = `${frame.seq} ${href}`;
  if (!href || href === pathname || seen === last.current) return;
  last.current = seen;
  navigate(href);
}
