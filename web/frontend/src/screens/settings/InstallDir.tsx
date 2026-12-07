import { useEffect, useId, useState } from "react";
import { t } from "../../i18n";
import { Button } from "../../ui/Button";
import "./install-dir.css";

/**
 * 星际2 安装目录（slay_display.py:182-185 的路径标签 +「选择星际2安装目录」按钮）。
 * Kivy 的目录选择是 slay_theme.py:254-291 的 directory_picker（Popup：输入框 + FileChooserListView），
 * 「使用此目录」调 select_installation 校验（Versions/ + SC2_x64.exe），失败把原文写回弹窗。
 * Web 端没有原生目录选择（<input webkitdirectory> 只给入口目录、拿不到绝对路径），所以弹窗里
 * 只剩「手动输入 + 常见路径候选 + 校验」：校验直接走 POST /config/install 的校验分支
 * （backend/slay_web/installation.py 的 save_installation），失败时原样显示后端错误文本。
 * GET /config/install 回填的 {path, updated} 两个字段全部展示（server.py 的 get_installation）。
 * 视觉走 sc2.css 基元（sc2-field / sc2-btn），尺寸照 Kivy 的 dp 原值。
 * 读写走 HTTP 而不是 WS 动作 —— 它是启动器级设置，不属于游戏会话状态。
 */
interface Installation {
  status: "loading" | "ready" | "error";
  path: string;
  /** 后端 sc2_root_user_selected：true = 用户指定过，false = 自动探测（installation.py 的 read_installation）。 */
  updated: boolean;
}

/** 后端 DEFAULT（installation.py）与 64 位同位置；点候选只填进输入框，仍要校验。 */
const CANDIDATES = ["C:/Program Files (x86)/StarCraft II", "C:/Program Files/StarCraft II"];

export function InstallDir() {
  // 本轮不改 i18n 词条表（另有代理在改），新增文案用行内双语。
  const hintId = useId();
  const [state, setState] = useState<Installation>({ status: "loading", path: "", updated: false });
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let alive = true;
    fetch("/config/install")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((data: { path?: unknown; updated?: unknown }) => {
        if (!alive) return;
        const path = String(data.path ?? "");
        setState({ status: "ready", path, updated: Boolean(data.updated) });
        // 照 Kivy：目录弹窗的输入框预填 installation_root()；已输入的草稿不覆盖。
        setDraft((current) => current || path);
      })
      .catch(() => {
        if (alive) setState({ status: "error", path: "", updated: false });
      });
    return () => {
      alive = false;
    };
  }, []);

  const check = () => {
    const path = draft.trim();
    if (!path || busy) return;
    setBusy(true);
    setMessage(null);
    fetch("/config/install", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    })
      .then(async (response) => {
        // 非 JSON（中间件 500）也按状态码处理，不让 JSON 解析错误替掉后端原文。
        const raw = await response.text();
        let data: { path?: string; updated?: boolean; error?: string } = {};
        try {
          data = JSON.parse(raw) as { path?: string; updated?: boolean; error?: string };
        } catch {
          // 不是 JSON 就留空对象，下面用通用文案。
        }
        // 后端拒绝时 error 是给人看的原文（installation.py 里 ValueError 的文案）。
        if (!response.ok) throw new Error(data.error ?? t("settings.install.failed"));
        // 后端 resolve() 过，回报的是规范路径；直接拿它回填显示。
        const resolved = String(data.path ?? path);
        setState({ status: "ready", path: resolved, updated: Boolean(data.updated) });
        setDraft(resolved);
        setMessage({ ok: true, text: t("settings.install.saved") });
      })
      .catch((error: unknown) => {
        setMessage({ ok: false, text: error instanceof Error ? error.message : t("settings.install.failed") });
      })
      .finally(() => setBusy(false));
  };

  return (
    <>
      {/* field()：标签 13/20 + 间距 4（slay_display.py:163-168）。 */}
      <div className="settings__field">
        <span className="settings__label">{t("settings.install")}</span>
        <p className="settings__path" aria-live="polite">
          {state.status === "loading"
            ? t("settings.install.loading")
            : state.status === "error"
              ? t("settings.install.unavailable")
              : state.path}
        </p>
        {state.status === "ready" ? (
          <span className={`install__source${state.updated ? " install__source--user" : ""}`}>
            {state.updated
              ? t("settings.install.sourceUser")
              : t("settings.install.sourceAuto")}
          </span>
        ) : null}
      </div>
      <div className="settings__field">
        <label className="settings__label" htmlFor={hintId}>{t("settings.install.input")}</label>
        <input
          id={hintId}
          className="sc2-field install__input"
          value={draft}
          placeholder={t("settings.install.placeholder")}
          aria-describedby={`${hintId}-hint`}
          spellCheck={false}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") check();
          }}
        />
        <span className="install__hint" id={`${hintId}-hint`}>{t("settings.install.hint")}</span>
      </div>
      <div className="install__candidates">
        <span className="install__source">{t("settings.install.commonPaths")}</span>
        {CANDIDATES.map((path) => (
          <button
            key={path}
            type="button"
            className="sc2-btn sc2-btn--link install__candidate"
            onClick={() => {
              setDraft(path);
              setMessage(null);
            }}
          >
            {path}
          </button>
        ))}
      </div>
      <div className="install__actions">
        <Button onClick={check} disabled={!draft.trim() || busy}>
          {busy ? t("settings.install.checking") : t("settings.install.checkAndUse")}
        </Button>
      </div>
      {message ? (
        <p className={`settings__note${message.ok ? "" : " settings__note--bad"}`} role={message.ok ? "status" : "alert"}>
          {message.text}
        </p>
      ) : null}
    </>
  );
}
