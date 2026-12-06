import { useEffect, useState } from "react";
import { Button } from "../../ui/Button";
import { Field } from "../../ui/blocks";
import { t } from "../../i18n";

/**
 * 星际2 安装目录（slay_display.py:182-185 的路径标签 +「选择星际2安装目录」按钮；
 * 目录校验与回报照 slay_theme.select_installation，见 slay_theme.py:223-252）。
 * 这里只读展示 + 手动输入，不扫盘：校验由后端 /config/install 做（存在、Versions/、SC2_x64.exe）。
 * 读写走 HTTP 而不是 WS 动作 —— 它是启动器级设置，不属于游戏会话状态（backend/slay_web/installation.py）。
 */
interface Installation {
  status: "loading" | "ready" | "error";
  path: string;
}

export function InstallDir() {
  const [state, setState] = useState<Installation>({ status: "loading", path: "" });
  const [draft, setDraft] = useState("");
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let alive = true;
    fetch("/config/install")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((data: { path?: string }) => {
        if (alive) setState({ status: "ready", path: String(data.path ?? "") });
      })
      .catch(() => {
        if (alive) setState({ status: "error", path: "" });
      });
    return () => {
      alive = false;
    };
  }, []);

  const apply = () => {
    const path = draft.trim();
    if (!path) return;
    setMessage(null);
    fetch("/config/install", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    })
      .then(async (response) => {
        const data = (await response.json()) as { path?: string; error?: string };
        if (!response.ok) throw new Error(data.error ?? t("settings.install.failed"));
        setState({ status: "ready", path: String(data.path ?? path) });
        setMessage({ ok: true, text: t("settings.install.saved") });
      })
      .catch((error: unknown) => {
        setMessage({ ok: false, text: error instanceof Error ? error.message : t("settings.install.failed") });
      });
  };

  return (
    <>
      <div className="settings__field">
        <span className="settings__label">{t("settings.install")}</span>
        <p className="settings__path" aria-live="polite">
          {state.status === "loading"
            ? t("settings.install.loading")
            : state.status === "error"
              ? t("settings.install.unavailable")
              : state.path}
        </p>
      </div>
      <Field
        className="settings__field"
        label={t("settings.install.input")}
        hint={t("settings.install.hint")}
        placeholder={state.path}
        value={draft}
        onChange={setDraft}
      />
      <div className="settings__actions">
        <Button onClick={apply} disabled={!draft.trim()}>{t("settings.install.apply")}</Button>
      </div>
      {message ? (
        <p className={`settings__note${message.ok ? "" : " settings__note--bad"}`} role="status">{message.text}</p>
      ) : null}
    </>
  );
}
