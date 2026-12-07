import { useLang } from "../../i18n";
import { Button } from "../../ui/Button";
import { Sheet } from "../../ui/Sheet";
import "./busy-modal.css";

/** Sheet 的 Esc 监听以 onClose 为依赖；引用必须稳定，否则每帧重挂。 */
const noop = () => {};

/**
 * 「正在准备旅程」阻断弹窗 —— 抄 slay_launcher.py:1552-1565 的 set_busy 弹窗分支：
 * Popup(title='', size_hint=(.60,.28), auto_dismiss=False)，内容是 BoxLayout(padding=dp(24),
 * spacing=dp(12)) 里的两个 Label —— 标题 22px（:1560）、正文 14px（:1561，随 set_busy 的
 * message 变：:1658 关闭中 / :1664 准备中 / :1689 连存档 / :1707 读检查点 / :1740 起服务端 /
 * :1892 生成 / :1980 载入存档）。
 *
 * auto_dismiss=False 的语义：Kivy 那边遮罩点不动、也没有关闭按钮，只有流程自己
 * set_busy(False) 才收（成功 :1724，失败 :1572 show_error）。这里照做 —— Sheet 的 onClose
 * 是空函数，Esc 与点遮罩都关不掉；onCancel 不传时关闭按钮保持禁用。
 *
 * 取消：Kivy 生成期间**不能**取消（Popup 里一个按钮都没有），后端也没有取消生成的 action
 * （web/backend/slay_web/actions/journey.py:64-66 只拦 generate / close_run / load_save）。
 * 所以 onCancel 默认不传；真要接取消，先补后端 action 再传进来。
 */
export function BusyModal({ open, message, onCancel }: {
  /** = Kivy 的 manager.slay_busy_popup 是否打开（set_busy(True/False)）。 */
  open: boolean;
  /** = set_busy 的 message 原文；不给就用 Kivy 打开时那条。 */
  message?: string;
  /** 不传 = 关闭按钮禁用（Kivy 的常态）。 */
  onCancel?: () => void;
}) {
  const lang = useLang(); // 订阅语言：setLang 之后本弹窗重渲染。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  if (!open) return null;
  const title = L("正在准备旅程", "Preparing journey");
  return (
    <Sheet onClose={noop} label={title}>
      <div className="busy sc2-panel">
        <div className="busy__title">{title}</div>
        <p className="busy__message" role="status" aria-live="polite">
          {message ?? L("正在准备旅程…", "Preparing journey…")}
        </p>
        <Button className="busy__close" disabled={!onCancel} onClick={onCancel}>
          {L("取消", "Cancel")}
        </Button>
      </div>
    </Sheet>
  );
}
