import { useEffect, useState } from "react";
import { Button } from "../../ui/Button";
import { send } from "../../session/connect";
import { setLang, t, useLang } from "../../i18n";
import type { Lang } from "../../i18n";

/**
 * 语言面板（slay_home.open_language）：界面文案走 setLang() 立即生效；
 * 后端数据（任务名/商店/事件）由 slay_zhcn 按 Config/slay_language.json 生成，
 * 该模块在会话进程启动时只读一次语言，所以要发 set_language 落盘并提示重启。
 */
export function LanguagePanel({ lang }: { lang: Lang }) {
  const [changed, setChanged] = useState(false);
  const choose = (code: Lang) => {
    setLang(code);
    send({ action: "set_language", lang: code });
    setChanged(true);
  };
  return (
    <div className="settings__page">
      <p className="settings__note">{t(changed ? "settings.language.changed" : "settings.language.hint")}</p>
      <div className="settings__actions">
        {(["zhCN", "enUS"] as const).map((code) => (
          <Button key={code} disabled={lang === code} onClick={() => choose(code)}>
            {t(code === "zhCN" ? "settings.language.zh" : "settings.language.en")}
          </Button>
        ))}
      </div>
    </div>
  );
}

interface ChangelogRecord {
  version: string;
  zh?: string[];
  en?: string[];
}

/**
 * 更新日志面板（slay_home.open_changelog）：折叠版本列表，默认展开最新一条，
 * 标题前缀 +（收起）/ −（展开），条目逐行加 • 。数据取 /assets/changelog.json。
 */
export function ChangelogPanel() {
  const lang = useLang();
  const [state, setState] = useState<{ status: "loading" | "ok" | "error"; records: ChangelogRecord[] }>({
    status: "loading",
    records: [],
  });
  const [open, setOpen] = useState<string[]>([]);

  useEffect(() => {
    let alive = true;
    fetch("/assets/changelog.json")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error(String(response.status)))))
      .then((data: unknown) => {
        if (!alive) return;
        const records = Array.isArray(data) ? (data as ChangelogRecord[]) : [];
        setState({ status: "ok", records });
        setOpen(records.slice(0, 1).map((record) => record.version));
      })
      .catch(() => {
        if (alive) setState({ status: "error", records: [] });
      });
    return () => {
      alive = false;
    };
  }, []);

  if (state.status === "error") {
    return (
      <div className="settings__page">
        <p className="settings__note">{t("settings.changelog.unavailable")}</p>
      </div>
    );
  }
  if (state.status === "loading") return <div className="settings__page" />;

  return (
    <div className="settings__page settings__changelog">
      {state.records.length === 0 ? <p className="settings__note">{t("settings.changelog.empty")}</p> : null}
      {state.records.map((record) => {
        const expanded = open.includes(record.version);
        const lines = (lang === "zhCN" ? record.zh : record.en) ?? [];
        return (
          <section key={record.version}>
            <button
              type="button"
              className="settings__version"
              onClick={() =>
                setOpen((prev) =>
                  prev.includes(record.version) ? prev.filter((version) => version !== record.version) : [...prev, record.version],
                )
              }
            >
              {(expanded ? "−  " : "+  ") + record.version}
            </button>
            {expanded ? (
              <ul className="settings__changes">
                {lines.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}
