import { useLang } from "../../i18n";
import { useSession } from "../../session/store";
import "./overlays.css";

/**
 * 启动中提示 —— 移植 slay_command_ui.py:1501-1516（build_mission_table 的 manager.launching 分支）：
 * 启动期间星图上那行字是「正在启动游戏：<关卡>」，Kivy 在 slay_launch.py:380 把 launching 清掉。
 *
 * 不等价的地方（都已按协议现状取最接近的写法）：
 * - Kivy 把字画在星图面板里（不是弹窗），这里是一块**不拦点击**的浮层，玩家仍可操作外壳；
 * - 关卡名来自 launch 之前那张简报帧的 title（launch 帧只有 accepted）；没有简报帧（右键直启）时只写「正在启动游戏」；
 * - 收起时机：下一次 route 快照或重连的 ready（store.ts 的 launch 字段）。
 * TODO(protocol): 后端需要在 launch 帧里带关卡名与 ctx.slay_launch_stage（Kivy 的第二行），
 * 并补一个「游戏已连上」的帧 —— 否则遮罩会一直挂到本关结束后的那次 route 快照
 * （battle.py:178 只发 accepted；session.py 里没有 launch stage 的 emit 点）。
 * ?panel=launch 是截图/深链入口，与主菜单的 ?panel=credits 同一约定。
 */
export function LaunchOverlay() {
  const lang = useLang();
  const frame = useSession().launch;
  const forced = new URLSearchParams(location.search).get("panel") === "launch";
  if (!frame && !forced) return null;
  const title = frame?.title ?? null;
  const label = lang === "enUS" ? "Launching game" : "正在启动游戏";
  return (
    <div className="launch" role="status" aria-live="polite">
      <b className="launch__label">{label}</b>
      {title ? <span className="launch__title">{title}</span> : null}
    </div>
  );
}
