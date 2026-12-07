import { useState } from "react";
import { setLang, useLang } from "../../i18n";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";

/**
 * 语言面板（slay_home.py:84-107 open_language）：两个按钮 + 状态行 + 关闭。
 * Kivy 要重启启动器才生效（字符串在启动时取）；我们当场重渲染，所以状态写「已保存」。
 */
export function Language({ onClose }: { onClose: () => void }) {
  const lang = useLang();
  const [saved, setSaved] = useState<string | null>(null);
  const pick = (code: "zhCN" | "enUS") => {
    // E1：先落本机 —— setLang 写 localStorage["slay.language.v1"] 并当场重渲染（i18n/index.ts:52-62），
    // 与会话无关，Kivy 的 save_language 也是这一步（slay_home.py:98-101）。
    setLang(code);
    // 后端的 Config/slay_language.json 只在会话子进程里写（actions/settings.py:11-22）：idle 时被
    // session_proc.py:159-172 换成一条「还没有旅程」，要等 server.py:135 的前置分支补上才落盘。
    send({ action: "set_language", lang: code });
    setSaved(code);
  };
  return (
    <div className="home__credits">
      <h2 className="home__credits-title">{lang === "zhCN" ? "语言 / Language" : "Language / 语言"}</h2>
      <p className="home__credits-desc">
        {saved
          ? (lang === "zhCN" ? "界面语言已切换，立即生效。" : "Interface language switched. It applies immediately.")
          : (lang === "zhCN" ? "选择界面语言。界面文案立即切换。" : "Choose the interface language. The text switches immediately.")}
      </p>
      <div className="home__exit-actions">
        <Button onClick={() => pick("zhCN")} disabled={lang === "zhCN"}>简体中文</Button>
        <Button onClick={() => pick("enUS")} disabled={lang === "enUS"}>English</Button>
      </div>
      <Button className="home__credits-close" onClick={onClose}>{lang === "zhCN" ? "关闭" : "Close"}</Button>
    </div>
  );
}
