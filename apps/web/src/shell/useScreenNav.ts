import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import type { Frame } from "../protocol/frames";
import { routeFrame, type ScreenName, type ViewState } from "./frameRoutes";

/**
 * 帧驱动跳转（FrameRouter 的脑）。提交后消费路由帧，没有状态，不引状态库。
 *
 * 深链保护：基线只有 EnterCampaign 里那台帧循环（BridgeWindow.xaml.cs:51-117）处理帧，
 * 所以 /session/:run/* 之外的路径（/home、/setup、/saves、/settings）一律不响应。
 * /session/:run/console 是浮窗屏，帧不把它打开也不把它关掉（frameRoutes.ts:console 分支）。
 */

/** routeFrame 的 screen 里能落到路由的那些；home / saves 不归帧管。 */
const PAGE: Partial<Record<ScreenName, string>> = {
  route: "route",
  story: "story",
  victory: "victory",
  shop: "shop",
  inventory: "inventory",
  facility: "facility",
  mengsk: "mengsk",
  primal: "primal",
};

export function useScreenNav(frame: Frame | null) {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const last = useRef<Frame | null>(null);
  useEffect(() => {
    if (!frame) {
      last.current = null;
      return;
    }
    // 浮窗路由暂不切屏，回到旅程后再消费；探针禁止帧驱动跳转。
    if (pathname.endsWith("/saves") || new URLSearchParams(search).has("probe")) return;
    // 通关结算画面是这一程的终点：停在这里，等玩家自己选「返回星图」或「返回主菜单」。
    if (pathname.endsWith("/victory")) return;
    const session = /^\/session\/([^/]+)/.exec(pathname);
    if (!session) return;
    const page = PAGE[routeFrame(frame, {} as ViewState).screen];
    if (!page) return;
    const href = `/session/${session[1]}/${page}`;
    // 就算当前已经在目标屏，也要消费该帧；否则手动导航到商店等屏时会被旧帧拉回。
    // 历史记录恢复的旧 story 路由是例外：它已被新 route 帧清空，必须恢复星图。
    const rewardOverridesShop = frame.event === "choices" && "command" in frame && frame.command === "reward" && pathname.endsWith("/shop");
    if (frame === last.current && !rewardOverridesShop && !(page === "route" && pathname.endsWith("/story"))) return;
    last.current = frame;
    if (href !== pathname) navigate(href, { replace: true });
  }, [frame, pathname, search, navigate]);
}
