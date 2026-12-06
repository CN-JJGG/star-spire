import { useEffect, useState } from "react";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Field, Tabs, Toggle } from "../../ui/blocks";
import { t, useLang } from "../../i18n";
import { ChangelogPanel, LanguagePanel } from "./InfoPanels";
import { InstallDir } from "./InstallDir";
import { HelpDialog } from "../console/HelpDialog";
import {
  FPS_OPTIONS,
  HOTKEYS,
  RESOLUTIONS,
  THEMES,
  WINDOW_MODES,
  keyName,
  load,
  normalize,
  save,
} from "./types";
import type { HotkeyField, SlaySettings, Theme, WindowMode } from "./types";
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
 * 启动器设置。布局照抄 slay_display.open_settings：
 * 内边距 16、间距 12，标题 19/高 30，正文间距 14，侧栏宽 126/间距 8，页签高 40，
 * 页面行高 72、间距 12，标签 13/高 20，说明 12/高 42。
 * 表单行 / 开关 / 侧栏页签走 ui/blocks 的 Field / Toggle / Tabs，本屏只保留行高与侧栏宽度。
 * 这里与 Kivy 不等价：
 * - 这里是常驻页面（Kivy 是 Popup），但保留了 draft +「应用／取消」+ 15 秒保留确认
 *   （slay_display.py:235-263）：改动先落草稿（主题即时预览），「应用」才落盘；分辨率或
 *   显示模式变了就弹「保留画面设置？」倒计时 15 秒，超时按「恢复」处理。
 * - 分辨率/窗口模式/帧率只落盘（WebView2 的窗口由宿主决定）。
 * - 控制台页已补（协议里有 console 的 commands）；安装目录另有 InstallDir 组件。
 * 背景音乐已接（session/useBgm.ts 订阅 SETTINGS_EVENT，音量与主题即时生效）；界面音效仍未消费。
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
  const [capturing, setCapturing] = useState<HotkeyField | null>(null);
  const [hint, setHint] = useState<"taken" | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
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

  useEffect(() => {
    if (!capturing) return;
    const onKey = (event: KeyboardEvent) => {
      event.preventDefault();
      // Esc 随时可作菜单键（Kivy capture_key）。
      if (event.key === "Escape") {
        if (capturing === "menu_hotkey") update({ menu_hotkey: "escape" });
        setCapturing(null);
        setHint(null);
        return;
      }
      const name = keyName(event);
      if (!name) return;
      if (HOTKEYS.some((item) => item.key !== capturing && settings[item.key] === name)) {
        setHint("taken");
        return;
      }
      update({ [capturing]: name } as Partial<SlaySettings>);
      setCapturing(null);
      setHint(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [capturing, settings]);

  const hotkey = (key: HotkeyField) => {
    const capturingThis = capturing === key;
    return (
      <button
        type="button"
        className={`settings__hotkey${capturingThis ? " is-capturing" : ""}`}
        onClick={() => {
          setCapturing(key);
          setHint(null);
        }}
      >
        {capturingThis ? t(hint === "taken" ? "settings.hotkey.taken" : "settings.hotkey.press") : settings[key].toUpperCase()}
      </button>
    );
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

            {tab === "hotkeys" ? (
              <div className="settings__page">
                {HOTKEYS.map((item) => (
                  <div className="settings__field" key={item.key}>
                    <span className="settings__label">{t(item.label)}</span>
                    {hotkey(item.key)}
                  </div>
                ))}
              </div>
            ) : null}

            {/* 控制台页（slay_display.py:217-223）：两个按钮 —— 打开命令帮助、开启控制台。
                Kivy 的「开启控制台」是关掉设置弹窗再切页；这里是常驻页面，F10 是外壳公开的开关（App.tsx:63-72）。 */}
            {tab === "console" ? (
              <div className="settings__page">
                <div className="settings__field">
                  <span className="settings__label">{t("settings.console.helpLabel")}</span>
                  <div className="settings__actions">
                    <Button onClick={() => setHelpOpen(true)}>{t("settings.console.help")}</Button>
                  </div>
                </div>
                <div className="settings__field">
                  <span className="settings__label">{t("settings.console.openLabel")}</span>
                  <div className="settings__actions">
                    <Button onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "F10" }))}>
                      {t("settings.console.open")}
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
          <Button variant="primary" onClick={apply}>{L("应用", "Apply")}</Button>
          <Button onClick={cancel}>{L("取消", "Cancel")}</Button>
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
          aria-label={L("保留画面设置？", "Keep display settings?")}
        >
          <div className="settings__confirmBody">
            <p className="settings__confirmText" aria-live="polite">
              {remaining > 0
                ? L(`${remaining}秒后恢复原设置。`, `Reverting in ${remaining} seconds.`)
                : L("正在恢复原设置。", "Reverting now.")}
            </p>
            <div className="settings__actions">
              {/* autoFocus：Kivy 的 Popup 打开即接管焦点（auto_dismiss=False），键盘用户从「保留」开始。 */}
              <Button autoFocus onClick={() => setConfirm(null)}>{L("保留", "Keep")}</Button>
              <Button onClick={() => revert(confirm.previous)}>{L("恢复", "Revert")}</Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
