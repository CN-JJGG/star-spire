import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useFrames } from "../session/store";
import { showNotice } from "../ui/notify";
import { useScreenNav } from "./useScreenNav";

/**
 * 帧 → 路由。挂一次（App 里），放在 <BrowserRouter> 与 <SessionProvider> 之内，不渲染任何东西。
 *
 * 薄在两点：
 * - 帧不按 event 过滤 —— launch / notice / briefing 这类「不切屏」也要能关掉上一帧打开的屏，
 *   由 routeFrame() 的 stay 分支决定，这里不另判一遍。
 * - 重复跳的闸在 useScreenNav 的 ref 里（上一 seq + 上一 href），没有状态，重渲染也不会连跳。
 */
export function FrameRouter() {
  // 必须是「最近收到的那一帧」：latest 是按 event 归档的，键序不等于到达序（审计 a20 抓到的取错帧）
  const { last } = useFrames();
  const navigate = useNavigate();
  useScreenNav(last);

  // 会话结束（connect.ts 的 CLOSED_EVENT / 后端 closed）要**收尾**：
  // 基线里子进程退出会关掉面板回主菜单；之前这里什么都不做，断线后就停在旧星图上。
  useEffect(() => {
    if (last?.event !== "closed") return;
    showNotice("旅程会话已结束。", "星际尖塔");
    navigate("/home");
  }, [last, navigate]);

  return null;
}
