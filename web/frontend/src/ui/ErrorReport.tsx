import { useState } from "react";
import { t } from "../i18n";
import { Button } from "./Button";
import "./ui.css";

/** 后端 error 帧的正文：人话标题 + 可复制原文（之前只显示「离线」）。 */
export function ErrorReport({ message }: { message: string }) {
  const [copied, setCopied] = useState(false);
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
  return (
    <div className="error-report" role="alert">
      <div className="panel error-report__panel">
        <h1 className="error-report__title">{t("shell.error.title")}</h1>
        <p className="error-report__note">{t("shell.error.note")}</p>
        <pre className="error-report__message">{message || t("shell.error.empty")}</pre>
        <Button onClick={copy}>{copied ? t("shell.error.copied") : t("shell.error.copy")}</Button>
      </div>
    </div>
  );
}
