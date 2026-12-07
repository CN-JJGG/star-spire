import { useEffect, useState } from "react";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Field, Tabs, Toggle } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { fill } from "../facility/parts";
import { ChangelogPanel, LanguagePanel } from "./InfoPanels";
import { InstallDir } from "./InstallDir";
import { HelpDialog } from "../console/HelpDialog";
import { Hotkeys } from "./Hotkeys";
import {
  FPS_OPTIONS,
  RESOLUTIONS,
  THEMES,
  WINDOW_MODES,
  load,
  normalize,
  save,
} from "./types";
import type { SlaySettings, Theme, WindowMode } from "./types";
import "./settings.css";

const TABS = [
  { key: "video", label: "settings.tab.video" },
  { key: "audio", label: "settings.tab.audio" },
  { key: "hotkeys", label: "settings.tab.hotkeys" },
  // Kivy 的四页签是 画面/音量/快捷键/控制台（slay_display.py:163）；后三页是 React 追加的。
  { key: "console", label: "settings.tab.console" },
  { key: "language", label: "settings.tab.language" },
  { key: "changelog", label: "settings.tab.changelog" },
  { key: "developer", label: "settings.tab.developer" },
] as const;
type Tab = (typeof TABS)[number]["key"];

/**
 * 控制台是否开着。外壳只在打开时渲染 .app__console（App.tsx:333），本屏没有别的通路口，
 * 所以观察 .app 的一级子节点：控制台增删会触发，日志逐行追加不会（不监听子树）。
 * 观察而不是读一次：F10 与菜单「日志」都能绕过本屏把它打开（App.tsx:177,294）。
 */
function useConsoleOpen(): boolean {
  const [open, setOpen] = useState(() => !!document.querySelector(".app__console"));
  useEffect(() => {
    const root = document.querySelector(".app");
    if (!root) return;
    const observer = new MutationObserver(() => setOpen(!!document.querySelector(".app__console")));
    observer.observe(root, { childList: true });
    return () => observer.disconnect();
  }, []);
  return open;
}

/**
 * 启动器设置。布局照抄 slay_display.open_settings：
 * 内边距 16、间距 12，标题 19/高 30，正文间距 14，侧栏宽 126/间距 8，页签高 40，
 * 页面行高 72、间距 12，标签 13/高 20，说明 12/高 42。
 * 表单行 / 开关 / 侧栏页签走 ui/blocks 的 Field / Toggle / Tabs，本屏只保留行高与侧栏宽度。
 * 快捷键页在 Hotkeys.tsx（Kivy :157,168-171,196-215），本屏只把草稿交给它。
 * 这里与 Kivy 不等价：
 * - 这里是常驻页面（Kivy 是 Popup），但保留了 draft +「应用／取消」+ 15 秒保留确认
 *   （slay_display.py:235-263）：改动先落草稿（主题即时预览），「应用」才落盘；分辨率或
 *   显示模式变了就弹「保留画面设置？」倒计时 15 秒，超时按「恢复」处理。
 * - 分辨率/窗口模式只落盘（WebView2 的窗口由宿主决定）；帧率由 settings/video-effects.ts
 *   接管全页 rAF（main.tsx 副作用 import），对应 Kivy 改 Clock._max_fps（slay_display.py:114-115）。
 * - 控制台页已补（协议里有 console 的 commands）；安装目录另有 InstallDir 组件。
 * 背景音乐走 session/useBgm.ts，界面音效走 settings/sfx.ts（main.tsx 副作用 import），
 * 两者都订阅 SETTINGS_EVENT，落盘即生效。
 */
export function Settings() {
  // settings = 草稿（表单显示这份）；applied = 已落盘的那份（应用后同步，「恢复」回滚到它）。
  const [settings, setSettings] = useState<SlaySettings>(load);
  const [applied, setApplied] = useState<SlaySettings>(settings);
  // 订阅语言：setLang 后整屏重渲染，t() 读的是 i18n 的当前语言。
  const lang = useLang();
  // 本轮可改范围不含 i18n 词条表，新增文案先用行内双语（与 App.tsx 的 L() 同一写法）。
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const [tab, setTab] = useState<Tab>(() => {
    // ?tab=language 供截图与深链用；不是合法页签就回到画面页。
    const wanted = new URLSearchParams(location.search).get("tab");
    return TABS.some((item) => item.key === wanted) ? (wanted as Tab) : "video";
  });
  const [helpOpen, setHelpOpen] = useState(false);
  const consoleOpen = useConsoleOpen();
  // 15 秒保留确认（slay_display.py:243-260）：previous = 应用前的那份，超时或「恢复」都回到它。
  const [confirm, setConfirm] = useState<{ previous: SlaySettings } | null>(null);
  const [remaining, setRemaining] = useState(15);

  const update = (value: Partial<SlaySettings>) => setSettings((prev) => normalize({ ...prev, ...value }));

  // 草稿只做即时预览：Kivy 的 apply(draft) 在「应用」那一刻套用，这里让主题先跟着草稿走，
  // 「取消」/「恢复」把草稿换回 applied 时会自然复原（同一处写 document.documentElement.dataset.theme）。
  useEffect(() => {
    document.documentElement.dataset.theme = settings.theme;
  }, [settings.theme]);

  // 开发者开关只是本机偏好，真放行在后端（slay_developer_mode.enabled 读本局 ctx.slay_config）。
  // 与 Kivy 一样「应用」后才推给会话：后端写 run.json 并改 ctx（actions/settings.py）。
  useEffect(() => {
    send({ action: "set_developer_mode", enabled: applied.developer_mode });
  }, [applied.developer_mode]);
  useEffect(() => {
    send({ action: "set_developer_events", enabled: applied.developer_events_enabled });
  }, [applied.developer_events_enabled]);
  useEffect(() => {
    send({ action: "set_developer_skip_battles", enabled: applied.developer_skip_battles });
  }, [applied.developer_skip_battles]);

  const revert = (previous: SlaySettings) => {
    save(previous);
    setApplied(previous);
    setSettings(previous);
    setConfirm(null);
  };

  const apply = () => {
    const next = normalize(settings);
    const previous = applied;
    setSettings(next);
    setApplied(next);
    save(next);
    // 只有分辨率 / 显示模式变了才要确认（slay_display.py:236-237 的 changed 判定）。
    if (next.resolution !== previous.resolution || next.window_mode !== previous.window_mode) {
      setRemaining(15);
      setConfirm({ previous });
    }
  };

  /** 「取消」= 丢掉草稿（Kivy 直接 dismiss，不留痕迹）。 */
  const cancel = () => setSettings(applied);

  // 倒计时：每秒减一，到 0 按「恢复」处理（slay_display.py:256-260 的 tick）。
  useEffect(() => {
    if (!confirm) return;
    if (remaining <= 0) {
      revert(confirm.previous);
      return;
    }
    const timer = window.setTimeout(() => setRemaining((value) => value - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [confirm, remaining]);

  /**
   * 开关控制台（Kivy 的 open_console 也是 toggle，slay_display.py:220-223）。外壳的开关只挂在
   * window 的 keydown 上（App.tsx:159-183），键名由 types.keyName 读 event.code 得出 ——
   * 合成事件不填 code 就永远对不上（旧实现的 bug）。这里派发「按了当前控制台热键」那一份事件：
   * 键取自已落盘的 applied（外壳读的也是它，App.tsx:166），不是还没「应用」的草稿。
   * 改 App 的 consoleOpen 需要动 App.tsx / ui/nav.ts，不在本屏（那两个文件归 wire-app）。
   */
  const toggleConsole = () => {
    const name = applied.console_hotkey;
    const base = name.slice(name.lastIndexOf("+") + 1);
    const mods = name.slice(0, name.length - base.length);
    const code =
      /^f(?:[1-9]|1[0-2])$/.test(base) ? base.toUpperCase() :
      /^[a-z]$/.test(base) ? `Key${base.toUpperCase()}` :
      /^[0-9]$/.test(base) ? `Digit${base}` : "Backquote";
    window.dispatchEvent(new KeyboardEvent("keydown", {
      code,
      key: base.toUpperCase(),
      ctrlKey: mods.includes("ctrl"),
      altKey: mods.includes("alt"),
      shiftKey: mods.includes("shift"),
    }));
  };

  return (
    <div className="settings">
      <Panel className="settings__root">
        <h1 className="settings__intro">{t("settings.title")}</h1>

        <div className="settings__body">
          <Tabs
            vertical
            className="settings__sidebar"
            label={t("settings.tabsLabel")}
            panelId="settings-panel"
            items={TABS.map((item) => ({ id: item.key, label: t(item.label) }))}
            active={tab}
            onChange={(id) => setTab(id as Tab)}
          />

          <div
            className="settings__content slay-scroll"
            id="settings-panel"
            role="tabpanel"
            aria-label={t((TABS.find((item) => item.key === tab) ?? TABS[0]).label)}
          >
            {tab === "video" ? (
              <div className="settings__page">
                <Field
                  className="settings__field"
                  label={t("settings.resolution")}
                  value={settings.resolution}
                  disabled={settings.window_mode === "borderless"}
                  options={RESOLUTIONS.map((resolution) => ({ value: resolution, label: resolution.replace("x", " × ") }))}
                  onChange={(resolution) => update({ resolution })}
                />
                <Field
                  className="settings__field"
                  label={t("settings.displayMode")}
                  value={settings.window_mode}
                  options={WINDOW_MODES.map((mode) => ({ value: mode.key, label: t(mode.label) }))}
                  onChange={(value) => update({ window_mode: value as WindowMode })}
                />
                <Field
                  className="settings__field"
                  label={t("settings.fps")}
                  value={String(settings.fps)}
                  options={FPS_OPTIONS.map((fps) => ({ value: String(fps), label: `${fps} FPS` }))}
                  onChange={(value) => update({ fps: Number(value) })}
                />
                <Field
                  className="settings__field"
                  label={t("settings.theme")}
                  value={settings.theme}
                  options={THEMES.map((theme) => ({ value: theme.key, label: t(theme.label) }))}
                  onChange={(value) => update({ theme: value as Theme })}
                />
                <InstallDir />
                <Toggle
                  className="settings__field settings__field--check"
                  label={t("settings.effects")}
                  checked={settings.effects}
                  onChange={(effects) => update({ effects })}
                />
              </div>
            ) : null}

            {tab === "audio" ? (
              <div className="settings__page">
                <Toggle
                  className="settings__field settings__field--check"
                  label={t("settings.sound")}
                  checked={settings.sound}
                  onChange={(sound) => update({ sound })}
                />
                <Field
                  className="settings__field settings__field--range"
                  label={t("settings.volume")}
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={String(settings.volume)}
                  onChange={(value) => update({ volume: Number(value) })}
                />
                <Field
                  className="settings__field settings__field--range"
                  label={t("settings.bgmVolume")}
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={String(settings.bgm_volume)}
                  onChange={(value) => update({ bgm_volume: Number(value) })}
                />
                <div className="settings__field">
                  <span className="settings__label">{t("settings.battleMusic")}</span>
                  <p className="settings__note">{t("settings.battleMusicNote")}</p>
                </div>
              </div>
            ) : null}

            {tab === "hotkeys" ? <Hotkeys value={settings} onChange={update} /> : null}

            {/* 控制台页（slay_display.py:219-223）：两个按钮 —— 打开命令帮助、开启控制台。
                Kivy 的「开启控制台」是关掉设置弹窗再切页（open_console → slay_toggle_console）；
                外壳的开关是 window 上的 keydown（App.tsx:159-183），按钮就派发同一份按键。 */}
            {tab === "console" ? (
              <div className="settings__page">
                <div className="settings__field">
                  <span className="settings__label">{t("settings.console.helpLabel")}</span>
                  <div className="settings__actions settings__actions--wide">
                    <Button onClick={() => setHelpOpen(true)}>{t("settings.console.help")}</Button>
                  </div>
                </div>
                <div className="settings__field">
                  <span className="settings__label">{t("settings.console.openLabel")}</span>
                  <div className="settings__actions settings__actions--wide">
                    {/* Kivy 的按钮文案固定写「开启控制台」（slay_display.py:220），但按下是 toggle；
                        开着的时候这里老实写成「关闭控制台」，别让人点了才发现是开关。 */}
                    <Button onClick={toggleConsole}>
                      {consoleOpen ? L("关闭控制台", "Close Console") : t("settings.console.open")}
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
            {helpOpen ? <HelpDialog onClose={() => setHelpOpen(false)} /> : null}

            {tab === "language" ? <LanguagePanel lang={lang} /> : null}
            {tab === "changelog" ? <ChangelogPanel /> : null}

            {/* 开发者模式：Kivy 是启动器设置页的「开发者」分组（slay_launcher.py:1223-1226），
                勾上才在运行界面露出入口（slay_command_ui.py:1554,1574）。这里开关落本机偏好，
                入口跟着显隐；真放行在后端（actions/shop.py:9 读本局 slay_config）。 */}
            {tab === "developer" ? (
              <div className="settings__page">
                <Toggle
                  className="settings__field settings__field--check"
                  label={t("settings.developerMode")}
                  hint={t("settings.developerMode.hint")}
                  checked={settings.developer_mode}
                  onChange={(developer_mode) => update({ developer_mode })}
                />
                <Toggle
                  className="settings__field settings__field--check"
                  label={t("settings.developerEvents")}
                  hint={t("settings.developerEvents.hint")}
                  checked={settings.developer_events_enabled}
                  onChange={(developer_events_enabled) => update({ developer_events_enabled })}
                />
                <Toggle
                  className="settings__field settings__field--check"
                  label={t("settings.developerSkipBattles")}
                  hint={t("settings.developerSkipBattles.hint")}
                  checked={settings.developer_skip_battles}
                  onChange={(developer_skip_battles) => update({ developer_skip_battles })}
                />
                {settings.developer_mode ? (
                  <div className="settings__actions">
                    <Button onClick={() => send({ action: "developer_shop" })}>{t("settings.developerEntry")}</Button>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>

        {/* 底部动作行（slay_display.py:228-234 的 actions + :262-263 的「应用」「取消」）。 */}
        <div className="settings__footer">
          <Button variant="primary" onClick={apply}>{t("settings.apply")}</Button>
          <Button onClick={cancel}>{t("route.save.cancel")}</Button>
        </div>

        <p className="settings__note settings__footnote">
          {t("settings.footnote")}
        </p>
      </Panel>

      {/* 15 秒保留确认（slay_display.py:243-260）：auto_dismiss=False，所以不用 Sheet，点外面不关。 */}
      {confirm ? (
        <div
          className="settings__confirm"
          role="alertdialog"
          aria-modal="true"
          aria-label={t("settings.keepTitle")}
        >
          <div className="settings__confirmBody">
            <p className="settings__confirmText" aria-live="polite">
              {remaining > 0
                ? fill(t("settings.revertingIn"), remaining)
                : t("settings.revertingNow")}
            </p>
            <div className="settings__actions">
              {/* autoFocus：Kivy 的 Popup 打开即接管焦点（auto_dismiss=False），键盘用户从「保留」开始。 */}
              <Button autoFocus onClick={() => setConfirm(null)}>{t("settings.keep")}</Button>
              <Button onClick={() => revert(confirm.previous)}>{t("settings.revert")}</Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
