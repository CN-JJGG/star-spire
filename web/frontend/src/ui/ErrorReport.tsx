import { useState } from "react";
import { t } from "../i18n";
import { notify, setState } from "../session/store";
import { go } from "./nav";
import "./ui.css";
import "./ErrorReport.css";

/**
 * 后端 error 帧（session/store.ts:104）的可继续操作出口。
 *
 * Kivy 侧这条路是：先 set_busy(False, message) 把消息写到状态行，再开一个可点外面关掉的
 * Popup(title, Label(message), size_hint=(.75,.35)) —— 底下的启动器一直可用（slay_launcher.py:1570-1576）。
 * 本屏被 App.tsx:207-214 拉成整页，所以布局照「消息弹窗」那一版：panel(body) +
 * BoxLayout(padding=dp(24), spacing=dp(12))，标题/消息字号取 dp(22)/dp(14) 的同族值
 * （slay_launcher.py:1559-1563）。外观全部来自 styles/sc2.css 的四个基元，本文件只排结构。
 */
export function ErrorReport({ message }: { message: string }) {
  const [copied, setCopied] = useState(false);
  const [raw, setRaw] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message);
    } catch {
      // 无安全上下文 / 剪贴板被拒：退回选中复制，至少还能手动复制。
      const area = document.createElement("textarea");
      area.value = message;
      area.setAttribute("readonly", "");
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    setCopied(true);
  };
  // E3：不伪造 conn。「返回主菜单」只清错误，连没连上由外壳按真实 conn 决定渲染（App.tsx:267-274）；
  // socket 真断时留在启动屏才是实情 —— 伪造 open 会进一个看起来在线、实际每条 send 都静默排队
  // 的外壳（connect.ts:67-72）。重连由 connect.ts:43-47 的 onopen 写回 conn（那 +1 行不在本文件）。
  const backHome = () => {
    setState({ error: null });
    go("home");
    notify(t("ui.backAtMainMenu"));
  };
  // 重连只能整页重来：connect.ts 的 socket 是模块私有的，再调一次 connect() 会开出第二条连接，
  // 旧那条的 onclose 还会把 conn 打回 closed。重载 = 一次干净的重连，顺手丢掉上次的残留帧。
  const retry = () => location.reload();
  const brief = message.split(/\r?\n/).map((line) => line.trim()).find(Boolean) ?? t("shell.error.empty");
  return (
    <div className="error-report" role="alert">
      <div className="sc2-panel error-report__box">
        <div className="sc2-heading-row">
          <h1 className="sc2-heading">{t("shell.error.title")}</h1>
          <div className="sc2-heading-sub">{t("shell.error.note")}</div>
        </div>
        <p className="error-report__brief">{brief}</p>
        <div className="error-report__actions">
          <button type="button" className="sc2-btn" onClick={backHome}>
            <span className="sc2-btn__glow" />{t("ui.backToMenu")}
          </button>
          <button type="button" className="sc2-btn slay-primary" onClick={retry}>
            <span className="sc2-btn__glow" />{t("ui.retryConnection")}
          </button>
          <button type="button" className="sc2-btn" onClick={copy}>
            <span className="sc2-btn__glow" />{copied ? t("shell.error.copied") : t("shell.error.copy")}
          </button>
        </div>
        <button
          type="button"
          className="sc2-btn sc2-btn--link error-report__toggle"
          aria-expanded={raw}
          onClick={() => setRaw((value) => !value)}
        >
          {t("ui.backendOutput")}
        </button>
        {raw ? <pre className="error-report__raw">{message || t("shell.error.empty")}</pre> : null}
      </div>
    </div>
  );
}
