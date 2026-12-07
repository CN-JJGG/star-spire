import { useEffect, useState } from "react";
import type { CSSProperties } from "react";
import { t, useLang, type Key } from "../../i18n";
import { send } from "../../session/connect";
import { useSession } from "../../session/store";
import { SETTINGS_EVENT, load } from "../settings/types";
import { Rich } from "../story/parts";
import { Button } from "../../ui/Button";
import { Sheet } from "../../ui/Sheet";
import { Changelog } from "./Changelog";
import { Credits } from "./Credits";
import { Language } from "./Language";
import "./home.css";

/**
 * 主菜单 —— 移植 slay_home.build_home() 与 MenuCommand。
 *
 * 这里与 Kivy 不等价：球体/行星的 GLSL 昼夜明暗与大气边缘光改用 CSS 径向渐变 +
 * 缓慢旋转的 conic 高光近似（docs/parity.md 允许）；星野/星尘的 Color 染色用 opacity 近似。
 * 行星 (cx, cy, scale, speed, tint)、菜单项字号/位置/高度仍照抄 build_home 的数字。
 * 文案走 i18n：键名对应 build_home 的 lang('en','zh') 原文。
 *
 * 前言正文 = Kivy 的 manager.slay_briefing_text（slay_home.py:226-236 ← slay_theme.py:466），
 * 源是 slay_launcher.BRIEFING_TEXT；后端在 route 帧发 prefaceText（与 briefing 帧同源），
 * 没有该字段时退回占位文案。
 * TODO: 更新日志/语言弹窗由集成方按 onAction('changelog' | 'language') 打开。
 */

interface Planet {
  file: string;
  cx: number;
  cy: number;
  scale: number;
  speed: number;
  /** Kivy 元组里的 atmosphere，不走 PALETTES，故直接给 rgb。 */
  tint: string;
}

// build_home 的 bodies 元组，顺序与数值 1:1。
const PLANETS: Planet[] = [
  { file: "planetviewagria_diff.png", cx: 0.455, cy: 0.70, scale: 0.085, speed: 0.012, tint: "rgb(64 148 184)" },
  { file: "planetviewredstone_diffuse.png", cx: 0.505, cy: 0.39, scale: 0.13, speed: 0.007, tint: "rgb(217 97 43)" },
  { file: "planetviewkaldr_diffuse.png", cx: 0.515, cy: 0.89, scale: 0.06, speed: 0.010, tint: "rgb(97 166 230)" },
  { file: "planetviewmonlyth_diffuse.png", cx: 0.94, cy: 0.145, scale: 0.115, speed: 0.005, tint: "rgb(179 145 87)" },
  { file: "planetviewzerusgrass_diff.png", cx: 0.75, cy: 0.945, scale: 0.067, speed: 0.009, tint: "rgb(64 158 99)" },
];

const PRIMARY: { id: string; label: Key }[] = [
  { id: "new", label: "home.start" },
  { id: "load", label: "home.load" },
];

// 更新日志 / 语言 / 制作 / 设置 / Wiki：Kivy 自下而上排 38 + (4 - index) * 40px。
const SECONDARY: { id: string; label: Key }[] = [
  { id: "changelog", label: "home.changelog" },
  { id: "language", label: "home.language" },
  { id: "credits", label: "home.credits" },
  { id: "options", label: "home.options" },
  { id: "wiki", label: "home.wiki" },
];

type Panel = "credits" | "exit" | "changelog" | "language" | null;

/** ?panel=credits|exit：截图与 e2e 的直达入口，与 App 的 ?panel=console 同一约定。 */
function initialPanel(): Panel {
  const panel = new URLSearchParams(location.search).get("panel");
  return panel === "credits" || panel === "exit" ? panel : null;
}

function planetStyle(p: Planet): CSSProperties & { "--atmosphere": string; "--spin": string } {
  return {
    left: `${p.cx * 100}%`,
    bottom: `${p.cy * 100}%`,
    // 容器高度百分比 + aspect-ratio 1：等价于 Kivy 的 side = h * scale。
    height: `${p.scale * 100}%`,
    "--atmosphere": p.tint,
    "--spin": `${(1 / p.speed).toFixed(2)}s`,
  };
}

export function Home({ onAction }: { onAction?: (id: string) => void }) {
  const zh = useLang() === "zhCN"; // 订阅语言：setLang 之后本屏重渲染。
  const session = useSession();
  // 前言正文来自 route 帧（session.py report_snapshot）；与简报同一段文本，解析也用同一套 Rich。
  const preface = session.route?.prefaceText;
  const [panel, setPanel] = useState<Panel>(initialPanel);
  const [exiting, setExiting] = useState(false);
  const [saved, setSaved] = useState(false);
  // 标题图不存在时退回文字标题（slay_home.py:189-197）；不另造一套 logo。
  const [logoMissing, setLogoMissing] = useState(false);
  // 自转 = 设置页「特效」（slay_home.py:294-299 的 PREFERENCES['effects']）：与背景音乐读同一份
  // localStorage，靠 SETTINGS_EVENT 广播刷新。
  const [effects, setEffects] = useState(() => load().effects);

  useEffect(() => {
    const sync = () => setEffects(load().effects);
    window.addEventListener(SETTINGS_EVENT, sync);
    return () => window.removeEventListener(SETTINGS_EVENT, sync);
  }, []);

  // 有旅程存档时禁用「开始冒险」（Kivy：slay_theme.py:603
  // slay_home_commands['new'].disabled = bool(ctx.slot)）。两个来源都不编造：
  // - route 帧的 stateReady：本局旅程已载入 = Kivy 的 ctx.slot 已立（route 帧没有 slot 字段，
  //   见 docs/parity-gaps.md §1.1）；
  // - /journeys 端点：磁盘上真有存档（server.py:117-131，App.tsx:82-107 的读取存档对话框同源）。
  useEffect(() => {
    let live = true;
    const url = session.port ? `http://${location.hostname}:${session.port}/journeys` : "/journeys";
    fetch(url)
      .then((response) => (response.ok ? response.json() : { runs: [] }))
      .then((data: { runs?: unknown[] }) => { if (live) setSaved(Array.isArray(data.runs) && data.runs.length > 0); })
      // 端点不可用时不拦「开始冒险」：禁用只在确认有存档时生效。
      .catch(() => {});
    return () => { live = false; };
  }, [session.port]);

  const open = (id: string) => {
    // 「制作」「退出」「更新日志」「语言」原来落到 App 的 default「未接线」分支；
    // 面板在本屏内闭环，不依赖外壳（Kivy 也是本屏的 Popup，slay_home.py:21/84）。
    if (id === "credits" || id === "exit" || id === "changelog" || id === "language") {
      setExiting(false);
      setPanel(id);
      return;
    }
    onAction?.(id);
  };

  // 通道：既有的 close 动作（actions/console.py：autosave + env.stop）结束会话。
  // 桌面外壳打开的是 app 窗口（单条历史记录），Chrome/Edge 允许 window.close() 关窗；
  // 宿主看到窗口退出后收掉后端（web/host/launcher.py:392-394）。浏览器里关不掉就留下提示。
  const quit = () => {
    send({ action: "close" });
    setExiting(true);
    setTimeout(() => window.close(), 250);
  };

  return (
    <div className={`home${effects ? " home--effects" : ""}`}>
      <div className="home__stars" aria-hidden />
      <div className="home__haze" aria-hidden />
      <div className="home__globe" aria-hidden />
      {PLANETS.map((p) => (
        <div key={p.file} className="home__planet" style={planetStyle(p)} aria-hidden>
          <img src={`/assets/planets/${p.file}`} alt="" draggable={false} />
        </div>
      ))}
      <div className="home__orbit home__orbit--inner" aria-hidden />
      <div className="home__orbit home__orbit--outer" aria-hidden />

      <header className="home__brand">
        {logoMissing ? (
          // Kivy 同款兜底：Label(26dp, 居中)，文案就是 home.title。
          <span className="home__brand-title">{t("home.title")}</span>
        ) : (
          <img
            src="/assets/slay-starcraft-title-v1.png"
            alt={t("home.title")}
            draggable={false}
            onError={() => setLogoMissing(true)}
          />
        )}
      </header>
      <p className="home__subtitle">{t("home.subtitle")}</p>

      <nav className="home__menu" aria-label={t("home.menuLabel")}>
        {PRIMARY.map((item) => {
          // 「开始冒险」在有存档时禁用；「读取旅程」不受影响（Kivy 只禁 new，slay_theme.py:603）。
          const blocked = item.id === "new" && (saved || session.route?.stateReady === true);
          return (
            <button
              key={item.id}
              type="button"
              className={`home__item home__item--major home__item--${item.id}`}
              disabled={blocked}
              title={blocked
                ? (zh ? "已有旅程存档。" : "A journey save exists.")
                : undefined}
              onClick={() => open(item.id)}
            >
              {t(item.label)}
            </button>
          );
        })}
        {SECONDARY.map((item, index) => (
          <button
            key={item.id}
            type="button"
            className="home__item home__item--minor"
            style={{ bottom: `${38 + (4 - index) * 40}px` }}
            onClick={() => open(item.id)}
          >
            {t(item.label)}
          </button>
        ))}
        <button
          type="button"
          className="home__item home__item--major home__item--exit"
          onClick={() => open("exit")}
        >
          {t("home.exit")}
        </button>
      </nav>

      <section className="home__frame" aria-labelledby="home-preface-title">
        <h2 id="home-preface-title" className="home__heading">{t("home.preface")}</h2>
        <div className="home__preface" tabIndex={0}>
          {preface ? <Rich text={preface} /> : t("home.prefacePending")}
        </div>
      </section>

      {panel === "credits" ? (
        <Sheet onClose={() => setPanel(null)} label={t("home.credits")}>
          <Credits onClose={() => setPanel(null)} />
        </Sheet>
      ) : null}
      {panel === "changelog" ? (
        <Sheet onClose={() => setPanel(null)} label={t("home.changelog")}>
          <Changelog onClose={() => setPanel(null)} />
        </Sheet>
      ) : null}
      {panel === "language" ? (
        <Sheet onClose={() => setPanel(null)} label={t("home.language")}>
          <Language onClose={() => setPanel(null)} />
        </Sheet>
      ) : null}
      {panel === "exit" ? (
        <Sheet onClose={() => setPanel(null)} label={t("home.exit")}>
          {exiting ? (
            <div className="home__exit">
              <h2 className="home__exit-title">{zh ? "已断开连接" : "Disconnected"}</h2>
              <p className="home__exit-note">
                {zh
                  ? "窗口若没有自动关闭，可直接关闭本窗口或此标签页。"
                  : "If the window did not close by itself, close this window or tab."}
              </p>
              <div className="home__exit-actions">
                <Button onClick={() => setPanel(null)}>{zh ? "返回" : "Back"}</Button>
              </div>
            </div>
          ) : (
            <div className="home__exit">
              <h2 className="home__exit-title">{zh ? "退出星际尖塔？" : "Exit Slay the StarCraft?"}</h2>
              <p className="home__exit-note">
                {zh
                  ? "退出会结束当前会话（进度自动保存）。桌面版会同时关闭窗口；在浏览器中会断开连接，随后可关闭此标签页。"
                  : "Exiting ends the current session (progress is saved). The desktop build also closes its window; in a browser the connection drops and you can close the tab."}
              </p>
              <div className="home__exit-actions">
                <Button onClick={() => setPanel(null)}>{zh ? "取消" : "Cancel"}</Button>
                <Button variant="primary" onClick={quit}>{zh ? "退出" : "Exit"}</Button>
              </div>
            </div>
          )}
        </Sheet>
      ) : null}
    </div>
  );
}
