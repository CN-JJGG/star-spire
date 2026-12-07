import { useLang } from "../../i18n";
import { useSession } from "../../session/store";
import "./overlays.css";

/**
 * 启动中提示 —— 移植 slay_command_ui.py:1501-1516（build_mission_table 的 manager.launching 分支）：
 * 启动期间星图上那行字是「正在启动游戏：<关卡>」，Kivy 在 slay_launch.py:380 把 launching 清掉。
 *
 * 收起时机 = Kivy 的同一事实：launch 帧 accepted 起挂上，直到某帧 route 的 launching 为 false。
 * Kivy 的 manager.launching 只在 play_mission 成功时置位（worlds/sc2/client_gui.py:153/:1695），
 * 任务结束或本关 bot 连上（setup_done）后由 finish_launching 看门狗清掉
 * （slay_command_ui.py:1479-1488；slay_launch.py:380 的 finally 再兜底）。后端 route 帧的
 * launching 是 session.py 的 launching()，同一个条件。
 * route 是全量快照，store 收到 route 会清空 launch 字段，所以遮罩直接看快照里的 launching。
 *
 * 不等价的地方（都已按协议现状取最接近的写法）：
 * - Kivy 把字画在星图面板里（不是弹窗），这里是一块**不拦点击**的浮层，玩家仍可操作外壳；
 * - 关卡名来自 launch 之前那张简报帧的 title（launch 帧只有 accepted，route 帧不重复关卡名）；
 *   没有简报帧（右键直启）时只写「正在启动游戏」；
 * - 阶段行：Kivy 的第二行是 ctx.slay_launch_stage（slay_command_ui.py:1515），由 slay_launch.py:232-238
 *   的 stage() 写入，只有三条文案（正在准备地图和模组 / 正在准备快捷键配置 /
 *   正在启动星际2并连接本地接口）。它在本进程的启动协程里产生，前端帧里没有、也无法从前端推导，
 *   所以这里按可选键读 route.launchStage：后端一补上就显示，没补上就不占行（见汇报）。
 * ?panel=launch 是截图/深链入口，与主菜单的 ?panel=credits 同一约定。
 */
export function LaunchOverlay() {
  const lang = useLang();
  const session = useSession();
  const forced = new URLSearchParams(location.search).get("panel") === "launch";
  // accepted 先挂上；之后靠 route 快照的 launching 维持到它变 false。
  const active = session.launch !== null || session.route?.launching === true;
  if (!active && !forced) return null;
  const title = session.launch?.title ?? null;
  // route 帧目前只发 launching（app/session.py:353-359）；后端补 launchStage=getattr(ctx,"slay_launch_stage","")
  // 之后这里自动出现第二行，与 Kivy 的 view.text（slay_command_ui.py:1515）同形。
  const stage = (session.route as { launchStage?: string } | null | undefined)?.launchStage ?? "";
  const label = lang === "enUS" ? "Launching game" : "正在启动游戏";
  return (
    <div className="launch" role="status" aria-live="polite">
      <b className="launch__label">{label}</b>
      {title || stage ? (
        <span className="launch__title">
          {title}
          {title && stage ? <br /> : null}
          {stage}
        </span>
      ) : null}
    </div>
  );
}
