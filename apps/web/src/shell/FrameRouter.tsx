import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useFrames } from "../session/store";
import { showNotice } from "../ui/notify";
import { useScreenNav } from "./useScreenNav";

/**
 * 帧 → 路由。挂一次（App 里），放在 <BrowserRouter> 与 <SessionProvider> 之内，不渲染任何东西。
 *
 * 薄在两点：
 * - 一次轮询可能同时推送多种帧，按 seq 取最后一份切屏帧，避免日志或提示吞掉跳转。
 * - useScreenNav 只消费每份切屏帧一次，手动导航不会被旧帧拉回。
 */
export function FrameRouter() {
  const { last, latest } = useFrames();
  const navigate = useNavigate();
  const screenFrame = [latest.route, latest.choices, latest.briefing].reduce(
    (newest, frame) => frame && (!newest || frame.seq > newest.seq) ? frame : newest,
    undefined,
  );
  useScreenNav(screenFrame ?? null);

  // 会话结束（connect.ts 的 CLOSED_EVENT / 后端 closed）要**收尾**：
  // 基线里子进程退出会关掉面板回主菜单；之前这里什么都不做，断线后就停在旧星图上。
  useEffect(() => {
    if (last?.event !== "closed") return;
    showNotice("旅程会话已结束。", "星际尖塔");
    navigate("/home");
  }, [last, navigate]);

  return null;
}
