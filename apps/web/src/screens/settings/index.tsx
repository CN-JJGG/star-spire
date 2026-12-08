import { Input, makeStyles } from "@fluentui/react-components";
import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { useAudio } from "../../audio";
import { isFixturesEnabled } from "../../fixtures";
import type { RouteFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { api } from "../../session/http";
import { useFrames, useLatest } from "../../session/store";
import { CommandSkin, DefaultAction, SettingsTab, SettingsTabSelected } from "../../ui";
import { overlay } from "../../ui/overlay";
import { showNotice } from "../../ui/notify";
import { openConsole } from "../console";
import { openCommandHelp } from "../console/help";
import { Bar, Check, Combo } from "./controls";
import {
  applyDisplay,
  BINDINGS,
  DEFAULT_DISPLAY,
  gesture,
  RATES,
  readDisplay,
  RESOLUTIONS,
  writeDisplay,
  type Binding,
  type DisplayOptions,
  type Mode,
  type Theme,
} from "./display";

/**
 * OptionsDialog.cs:18-127 —— 启动器设置。
 * 桌面版是 ToolWindow("启动器设置", 800, 550)（OverlayPanel）；这里是 /settings 路由，
 * 所以落成同一块 800×550 的面板：OverlayFrame 皮肤 + 标题 + DockPanel Margin 24,20,24,18。
 * 页内结构逐项照 OptionsDialog.cs:28-126。
 */

const PAGES = ["画面", "音量", "快捷键", "控制台"] as const; // OptionsDialog.cs:95
type Page = (typeof PAGES)[number] | "开发者";

/** OptionsDialog.cs:78 —— 快捷键页的行名 */
const KEY_NAMES = ["菜单（Esc 始终可用）", "背包", "商店", "控制台"];

/** OptionsDialog.cs:59 */
const modeTitle = (mode: Mode) => (mode === "windowed" ? "窗口" : mode === "borderless" ? "无边框窗口全屏" : "全屏");
/** OptionsDialog.cs:63 */
const themeTitle = (theme: Theme) =>
  theme === "terran" ? "人类 · 战术指挥" : theme === "zerg" ? "异虫 · 虫群意志" : "星灵 · 星辉议会";

/** OptionsDialog.cs:14-17 ActionButton：Height 34 · Padding 12,3 · Margin 3 */
const ACTION_STYLE = { height: 34, padding: "3px 12px", margin: "3px" } as const;

const useStyles = makeStyles({
  /** /settings 是顶层路由：整屏居中一块 800×550 的面板 */
  root: {
    position: "absolute",
    inset: 0,
    /** WPF TextBlock 行高 = FontSize × LineSpacing（Microsoft YaHei UI 实测 1.321）；
     *  FluentProvider 把 body1 的 20px 长度继承给所有文字，23px 标题会被压成 20 高。 */
    lineHeight: 1.321,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "var(--ss-main-bg)",
  },
  /** OverlayPanel.cs:16-17 —— Background #06121F · Margin 18 */
  window: {
    position: "relative",
    display: "flex",
    flexDirection: "column",
    width: "800px",
    height: "550px",
    maxWidth: "calc(100vw - 36px)",
    maxHeight: "calc(100vh - 36px)",
    margin: "18px",
    background: "var(--ss-overlay-surface)",
  },
  /** OverlayFrame：Background #071522 + panel 皮肤 */
  frame: { position: "relative", display: "flex", flexDirection: "column", flex: 1, minHeight: 0, background: "var(--ss-overlay-bg)" },
  /** 浮窗标题（overlay.tsx title）：20px · SemiBold · #BCDFF4 · Margin 4,8,9。
   *  OverlayFrame 的 DockPanel Margin 17 在标题**外面**（BridgeWindow.xaml:49），
   *  这里标题与 Dock 是兄弟，17 上边距要算进标题：4 + 17。 */
  title: { margin: "21px 8px 9px", textAlign: "center", fontWeight: 600, fontSize: "20px", color: "var(--ss-overlay-title-fg)" },
  /** OverlayPanel 的 DockPanel Margin 17 */
  /** 标题已吃掉上方 17（见 title），这里只剩左右与下边 */
  dock: { position: "relative", display: "flex", flexDirection: "column", margin: "0 17px 17px", flex: 1, minHeight: 0 },
  /** OptionsDialog.cs:28 DockPanel Margin 24,20,24,18：标题 / 底栏 / 左栏 / 内容框 各占一边 */
  body: {
    position: "relative",
    display: "flex",
    flexDirection: "column",
    height: "100%",
    margin: "20px 24px 18px",
    minHeight: 0,
  },
  /** OptionsDialog.cs:29 —— FontSize 23 · AliceBlue · Margin 3,0,0,15（Dock=Top，独占一行） */
  heading: { flex: "none", fontSize: "23px", color: "aliceblue", margin: "0 0 15px 3px" },
  /** OptionsDialog.cs:31-32 bottom 右对齐（Dock=Bottom，独占一行） */
  footer: { flex: "none", display: "flex", justifyContent: "flex-end" },
  /** OptionsDialog.cs:33-34 左栏 130 + 内容框 1fr（nav Dock=Left，面板填满剩余） */
  main: { display: "flex", flex: 1, minHeight: 0 },
  /** OptionsDialog.cs:33 nav Width 130 · Margin 0,0,20,0（StackPanel 不纵向分配） */
  nav: { flex: "none", display: "flex", flexDirection: "column", width: "130px", marginRight: "20px" },
  /** OptionsDialog.cs:14-17 —— ActionButton Height 34 · Margin 3：页签是 34 高的行，不是等分栏高 */
  navTab: { flex: "none", height: "34px", margin: "3px", justifyContent: "center", alignSelf: "stretch" },
  /** OptionsDialog.cs:34 —— BorderBrush #27455C · 1px · Background #06121E · VerticalScrollBarVisibility Hidden */
  scroll: {
    flex: 1,
    border: "1px solid #27455c",
    background: "#06121e",
    overflow: "auto",
    minHeight: 0,
    scrollbarWidth: "none",
    "::-webkit-scrollbar": { display: "none" },
  },
  /** OptionsDialog.cs:34 body Margin 12,4,14,14 */
  scrollBody: { padding: "4px 14px 14px 12px", display: "flex", flexDirection: "column" },
  /** OptionsDialog.cs:36 Label：Margin 4,8,0,3 · 换行 */
  label: { margin: "8px 0 3px 4px", whiteSpace: "normal" },
  /** OptionsDialog.cs:42 CheckBox Margin 4,12,0,4 */
  toggle: { margin: "12px 0 4px 4px" },
  /** OptionsDialog.cs:66 —— 目录按钮不落在 body 边上 */
  directoryRow: { margin: 0 },
  /** OptionsDialog.cs:132 ConfirmDisplay 面板 Margin 18 */
  confirm: { display: "flex", flexDirection: "column", margin: "18px" },
  confirmRow: { display: "flex", flexDirection: "row" },
  keyRow: { margin: 0 },
  /** OptionsDialog.cs:41-44 —— System.Windows.Forms.FolderBrowserDialog 在浏览器里的替身：粘贴路径 */
  prompt: { display: "flex", flexDirection: "column", gap: "6px", margin: "16px 16px 8px" },
  promptButtons: { display: "flex", justifyContent: "flex-end" },
});

export default function SettingsScreen() {
  const s = useStyles();
  const navigate = useNavigate();
  /** OptionsDialog.cs:124 w.Close()：回到打开设置之前那一屏。 */
  const exit = () => {
    if (window.history.length > 1) navigate(-1);
    else navigate("/home");
  };
  return (
    <div className={s.root} data-screen="settings">
      <div className={s.window}>
        <CommandSkin state="panel" />
        <div className={s.frame}>
          <div className={s.title}>启动器设置</div>
          <div className={s.dock}>
            <OptionsBody exit={exit} />
          </div>
        </div>
      </div>
    </div>
  );
}

function OptionsBody({ exit }: { exit: () => void }) {
  const s = useStyles();
  const audio = useAudio();
  const session = useSession();
  const route = useLatest("route") as RouteFrame | null;
  const { connected } = useFrames();
  /**
   * OptionsDialog.cs:21-22 —— journey = client、hasJourney = journey != null && lastHud 是对象。
   * 在进入设置这一屏之前取一次：会话随路由卸载（session/client.tsx:33-41）之后仍按当时的判断显示「开发者」。
   */
  const [hasJourney] = useState(() => connected && route !== null);
  const running = (route as { running?: boolean } | null)?.running === true; // OptionsDialog.cs:88 deck.InBattle
  const freeBefore = useRef(Boolean(route?.freeSelect)); // OptionsDialog.cs:23-24

  const [page, setPage] = useState<Page>("画面"); // OptionsDialog.cs:126
  const [loaded, setLoaded] = useState(false);
  const [before, setBefore] = useState<DisplayOptions>(DEFAULT_DISPLAY);
  const [draft, setDraft] = useState<DisplayOptions>(DEFAULT_DISPLAY);
  const [base, setBase] = useState<Record<string, unknown>>({});
  const [folder, setFolder] = useState(""); // OptionsDialog.cs:20 runtime.GameDirectory
  const [installed, setInstalled] = useState("");
  const [freeChoice, setFreeChoice] = useState(Boolean(route?.freeSelect));
  const [capturing, setCapturing] = useState<Binding | null>(null);
  /** OptionsDialog.cs:35 / :101 —— 只有被捕获的那一个按钮显示「已被占用」，其余按钮保持各自的键名 */
  const [conflict, setConflict] = useState<Binding | null>(null);
  /** 浮窗栈深度：非空时 Esc 归浮窗（OverlayPanel.cs:61-66），设置自己不去抢。 */
  const [stack, setStack] = useState(() => overlay.size);

  useEffect(() => {
    const unsubscribe = overlay.subscribe(() => setStack(overlay.size));
    return () => {
      unsubscribe();
    };
  }, []);

  /** OptionsDialog.cs:20-23 —— 读一次 slay_display 与安装目录（原版从内存取，这里走 /api）。 */
  useEffect(() => {
    let alive = true;
    const config = isFixturesEnabled()
      ? Promise.resolve({} as Record<string, unknown>)
      : api.config("slay_display").catch(() => ({}) as Record<string, unknown>);
    const install = isFixturesEnabled()
      ? Promise.resolve("")
      : api
          .install()
          // 服务端返回 path / gameDirectory 同值（server/slay_web/store.py install）
          .then((info) => (typeof info.path === "string" ? info.path : typeof info.gameDirectory === "string" ? info.gameDirectory : ""))
          .catch(() => "");
    void Promise.all([config, install]).then(([json, path]) => {
      if (!alive) return;
      const value = readDisplay(json);
      setBase(json);
      setBefore(value);
      setDraft(value);
      setFolder(path);
      setInstalled(path);
      setLoaded(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  /** OptionsDialog.cs:97-103 —— 捕获快捷键：Esc 只对 menu_hotkey 生效，重复的手势报「已被占用」。 */
  useEffect(() => {
    if (!capturing) return;
    const field = capturing;
    const onKey = (event: KeyboardEvent) => {
      event.preventDefault();
      event.stopPropagation();
      const key = gesture(event);
      if (!key) return;
      if (key === "escape" && field !== "menu_hotkey") {
        setCapturing(null);
        setConflict(null);
        return;
      }
      if (BINDINGS.some((other) => other !== field && draft.keys[other] === key)) {
        setConflict(field); // :101 keyButton.Content="已被占用，请重新输入"
        return;
      }
      setDraft((current) => ({ ...current, keys: { ...current.keys, [field]: key } }));
      setConflict(null);
      setCapturing(null);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [capturing, draft.keys]);

  /** DisplayOptions.cs:81-85 —— 主题 / 音量 / 音效当场生效（Resources["FactionAccent"]、deck.SetTheme、deck.SetLevels） */
  const applySound = (value: DisplayOptions) => {
    audio.setTheme(value.theme);
    audio.setLevels(value.sound, value.volume, value.music);
  };

  /** OptionsDialog.cs:104-123 —— 应用：先套用，画面几何变了要确认，失败即回滚。 */
  const apply = async () => {
    const geometry = draft.mode !== before.mode || draft.resolution !== before.resolution; // :106
    applyDisplay(draft);
    applySound(draft);
    let keep = false;
    try {
      if (geometry && !(await confirmDisplay())) return; // :110
      if (isFixturesEnabled()) {
        // 离线样本没有后端：只套用界面状态，不写 /api/config。
        keep = true;
        exit();
        return;
      }
      if (folder && folder !== installed) {
        // :111-116 —— slay_install.json 记 sc2_root + sc2_root_user_selected
        await api.saveConfig("slay_install", { sc2_root: folder, sc2_root_user_selected: true });
      }
      await api.saveConfig("slay_display", writeDisplay(draft, base)); // :117
      if (hasJourney && freeChoice !== freeBefore.current) {
        session.send({ action: "set_free_select", enabled: freeChoice }); // :118-119
      }
      keep = true;
      exit(); // :120
    } catch (error) {
      showNotice(permissionText(error), "设置"); // :122
    } finally {
      if (!keep) {
        applyDisplay(before); // :121
        applySound(before);
      }
    }
  };

  /** OptionsDialog.cs:98 —— 捕获中 Esc 交给捕获逻辑；有浮窗时 Esc 只关栈顶（OverlayPanel.cs:61-66）。 */
  useEffect(() => {
    if (capturing) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || stack > 0) return;
      event.preventDefault();
      exit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [capturing, stack, exit]);

  if (!loaded) return null;

  return (
    <div className={s.body}>
      <div className={s.heading}>{page}</div>
      <div className={s.main}>
        {/* OptionsDialog.cs:52-56 —— 选中 = SemiBold + 白色前景 + SettingsTabSelected 皮肤 */}
        <div className={s.nav}>
          {[...PAGES, ...(hasJourney ? (["开发者"] as const) : [])].map((item) => {
            const Tab = page === item ? SettingsTabSelected : SettingsTab;
            return (
              <Tab
                key={item}
                className={s.navTab}
                style={{ fontWeight: page === item ? 600 : undefined }}
                onClick={() => {
                  setPage(item as Page);
                  setCapturing(null);
                  setConflict(null);
                }}
              >
                {item}
              </Tab>
            );
          })}
        </div>
        <div className={s.scroll}>
          <div className={s.scrollBody}>
            {page === "画面" && (
              <>
                <Pick
                  label="显示模式"
                  value={draft.mode}
                  choices={["windowed", "borderless", "fullscreen"] as const}
                  title={modeTitle}
                  onChange={(mode) => setDraft({ ...draft, mode })}
                />
                <Pick
                  label="窗口／全屏分辨率"
                  value={draft.resolution}
                  choices={RESOLUTIONS}
                  title={(v) => v.replace("x", " × ")}
                  onChange={(v) => setDraft({ ...draft, resolution: v })}
                  disabled={draft.mode === "borderless"} // :61
                />
                <Pick
                  label="帧率上限"
                  value={String(draft.fps)}
                  choices={RATES.map(String)}
                  title={(v) => v + " FPS"}
                  onChange={(v) => setDraft({ ...draft, fps: Number(v) })}
                />
                <Pick
                  label="界面主题"
                  value={draft.theme}
                  choices={["terran", "zerg", "protoss"] as const}
                  title={themeTitle}
                  onChange={(theme) => setDraft({ ...draft, theme })}
                />
                <Check
                  className={s.toggle}
                  checked={draft.gameWindowed}
                  label="星际Ⅱ任务以窗口模式启动"
                  onChange={(gameWindowed) => setDraft({ ...draft, gameWindowed })}
                />
                <Check
                  className={s.toggle}
                  checked={draft.effects}
                  label="界面动画"
                  onChange={(effects) => setDraft({ ...draft, effects })}
                />
                <div className={s.label}>星际Ⅱ安装目录　{folder}</div>
                {/* OptionsDialog.cs:66-72 —— 选目录 → 校验 Versions/Base_/SC2_x64.exe → 通过才收下 */}
                <div className={s.directoryRow}>
                  <DefaultAction style={ACTION_STYLE} onClick={() => pickInstallFolder(folder, setFolder)}>
                    选择安装目录
                  </DefaultAction>
                </div>
              </>
            )}

            {page === "音量" && (
              <>
                <Check
                  className={s.toggle}
                  checked={draft.sound}
                  label="界面音效"
                  onChange={(sound) => setDraft({ ...draft, sound })}
                />
                <Volume caption="界面音量" value={draft.volume} onChange={(volume) => setDraft({ ...draft, volume })} />
                <Volume caption="背景音乐音量" value={draft.music} onChange={(music) => setDraft({ ...draft, music })} />
                <div className={s.label}>进入星际Ⅱ战斗时暂停背景音乐，返回后继续播放。</div>
              </>
            )}

            {page === "快捷键" && (
              <>
                {BINDINGS.map((field, index) => (
                  <div key={field} className={s.keyRow}>
                    <div className={s.label}>{KEY_NAMES[index]}</div>
                    <DefaultAction
                      style={ACTION_STYLE}
                      onClick={() => {
                        // OptionsDialog.cs:82 —— 切换到其他按钮时，上一个按钮先还原成它自己的键名
                        if (capturing && capturing !== field) setConflict(null);
                        setCapturing(field);
                      }}
                    >
                      {capturing === field
                        ? conflict === field
                          ? "已被占用，请重新输入"
                          : "请按快捷键…"
                        : draft.keys[field].toUpperCase()}
                    </DefaultAction>
                  </div>
                ))}
              </>
            )}

            {page === "开发者" && (
              <>
                <Check
                  className={s.toggle}
                  checked={freeChoice}
                  label="当前旅程允许自由选关"
                  // OptionsDialog.cs:88 body.Children[^1].IsEnabled = !deck.InBattle
                  disabled={running}
                  onChange={(checked) => setFreeChoice(checked)}
                />
                <div className={s.label}>
                  星图可跨层进入战斗。右上角的自由选关目录可单独试玩所有已安装关卡。
                </div>
              </>
            )}

            {page === "控制台" && (
              <>
                <div className={s.keyRow}>
                  <DefaultAction style={ACTION_STYLE} onClick={openCommandHelp}>
                    打开命令帮助
                  </DefaultAction>
                </div>
                <div className={s.keyRow}>
                  {/* OptionsDialog.cs:92 —— 控制台是浮窗，不需要有旅程也打不开（基线 OpenConsole 不判 client） */}
                  <DefaultAction style={ACTION_STYLE} onClick={openConsole}>
                    控制台与运行日志
                  </DefaultAction>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
      <div className={s.footer}>
        <DefaultAction style={{ ...ACTION_STYLE, width: 110, height: 36 }} onClick={() => void apply()}>
          应用
        </DefaultAction>
        <DefaultAction style={{ ...ACTION_STYLE, width: 110, height: 36 }} onClick={exit}>
          取消
        </DefaultAction>
      </div>
    </div>
  );
}

/** OptionsDialog.cs:66-72 —— 浏览器里没有原生目录框：粘贴路径，校验通过才收下。 */
function pickInstallFolder(folder: string, accept: (folder: string) => void) {
  overlay.push({
    title: "选择安装目录",
    width: 560,
    render: (handle) => (
      <FolderPrompt
        initial={folder}
        onCancel={handle.close}
        onAccept={(value) => {
          handle.close();
          accept(value);
        }}
      />
    ),
  });
}

function FolderPrompt({
  initial,
  onAccept,
  onCancel,
}: {
  initial: string;
  onAccept: (folder: string) => void;
  onCancel: () => void;
}) {
  const s = useStyles();
  const [value, setValue] = useState(initial);
  const [checking, setChecking] = useState(false);
  const submit = async () => {
    const folder = value.trim().replace(/[\\/]+$/, "");
    if (!folder) {
      showNotice("没有填写安装目录。请粘贴星际争霸 II 的游戏目录后重试。", "选择安装目录");
      return;
    }
    if (!isPlausiblePath(folder)) {
      showNotice(
        "「" + folder + "」不像是本机路径。浏览器没有原生目录框，请粘贴形如 D:\\Game\\BLZ\\StarCraft II 的绝对路径后重试。",
        "选择安装目录",
      );
      return;
    }
    setChecking(true);
    const verdict = await probeInstall(folder);
    setChecking(false);
    if (verdict === false) {
      // OptionsDialog.cs:70 —— 不收下，停在对话框里
      showNotice("请选择含有 Versions 和 SC2_x64.exe 的游戏目录。", "选择安装目录");
      return;
    }
    onAccept(folder);
  };
  const onKey = (event: ReactKeyboardEvent) => {
    if (event.key === "Enter") {
      event.preventDefault();
      void submit();
    }
  };
  return (
    <div className={s.prompt}>
      <div className={s.label}>粘贴星际争霸 II 的游戏目录（含 Versions\\Base&lt;构建号&gt;\\SC2_x64.exe）</div>
      <Input
        style={{ height: 32 }}
        value={value}
        autoFocus
        onChange={(_, data) => setValue(data.value)}
        onKeyDown={onKey}
      />
      <div className={s.promptButtons}>
        <DefaultAction style={ACTION_STYLE} disabled={checking} onClick={() => void submit()}>
          确定
        </DefaultAction>
        <DefaultAction style={ACTION_STYLE} onClick={onCancel}>
          取消
        </DefaultAction>
      </div>
    </div>
  );
}

/** 浏览器里只能读到字符串：形如 D:\… 或 \\主机\共享 才算本机可写盘的路径。 */
function isPlausiblePath(folder: string): boolean {
  return /^[a-zA-Z]:[\\/]/.test(folder) || /^\\\\[^\\]+\\/.test(folder);
}

/**
 * OptionsDialog.cs:66-72 —— 目录必须是「Versions\Base*\SC2_x64.exe」那一层才收下。
 * 浏览器读不了盘，校验交给 /api/install?path=<候选>：后端认这个参数时用返回的 path / found / sc2X64 判定。
 * shortcut: 后端还不认 ?path= 时返回 null（判不了），此时只按路径形状收下；参数落地后这条自动变成真校验。
 */
async function probeInstall(folder: string): Promise<boolean | null> {
  try {
    const response = await fetch("/api/install?path=" + encodeURIComponent(folder));
    if (!response.ok) return null;
    const info = (await response.json()) as { path?: unknown; found?: unknown; sc2X64?: unknown };
    if (typeof info.path !== "string" || !samePath(info.path, folder)) return null;
    if (info.sc2X64 === false) return false;
    return info.found === true;
  } catch {
    return null;
  }
}

/** Windows 路径比较：分隔符统一、去掉尾分隔符、不分大小写。 */
function samePath(left: string, right: string): boolean {
  const norm = (path: string) => path.replace(/[\\/]+/g, "\\").replace(/\\+$/, "").toLowerCase();
  return norm(left) === norm(right);
}

/** OptionsDialog.cs:37-40 —— 一行「标签 + 下拉」（SettingsStyles.xaml:13-33 的 ComboBox）。 */
function Pick<T extends string>({
  label,
  value,
  choices,
  title,
  onChange,
  disabled,
}: {
  label: string;
  value: T;
  choices: readonly T[];
  title: (value: T) => string;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  const s = useStyles();
  return (
    <>
      <div className={s.label}>{label}</div>
      <Combo value={value} choices={choices} title={title} onChange={onChange} disabled={disabled} />
    </>
  );
}

/** OptionsDialog.cs:45-49 —— 音量：标题带百分比，滑块按 1 步进。 */
function Volume({ caption, value, onChange }: { caption: string; value: number; onChange: (value: number) => void }) {
  const s = useStyles();
  return (
    <>
      <div className={s.label}>
        {caption}　{value}%
      </div>
      <Bar value={value} onChange={onChange} />
    </>
  );
}

/** OptionsDialog.cs:128-139 —— 画面设置确认框：15 秒内不点「保留」就恢复原设置。 */
function confirmDisplay(): Promise<boolean> {
  return new Promise((resolve) => {
    let settled = false;
    const done = (value: boolean) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    overlay.push({
      title: "保留画面设置？",
      width: 390,
      height: 180,
      render: (handle) => (
        <ConfirmBody
          onAnswer={(value) => {
            done(value);
            handle.close();
          }}
        />
      ),
    });
  });
}

function ConfirmBody({ onAnswer }: { onAnswer: (value: boolean) => void }) {
  const s = useStyles();
  const [left, setLeft] = useState(15);
  const answered = useRef(false);
  const answer = (value: boolean) => {
    if (answered.current) return;
    answered.current = true;
    onAnswer(value);
  };
  useEffect(() => {
    const deadline = Date.now() + 15_000; // OptionsDialog.cs:136
    const tick = () => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setLeft(seconds);
      if (seconds <= 0) {
        // OptionsDialog.cs:137 —— if(t<=0)Resolve(false)：到点判定「恢复」，关窗并回滚
        answer(false);
        return true;
      }
      return false;
    };
    if (tick()) return;
    const timer = window.setInterval(() => {
      if (tick()) window.clearInterval(timer);
    }, 200);
    return () => {
      window.clearInterval(timer);
      answer(false); // :138 w.Closed → 结果为「恢复」
    };
  }, []);
  return (
    <div className={s.confirm}>
      <div>{left > 0 ? left + " 秒后恢复原设置" : "正在恢复原设置"}</div>
      <div className={s.confirmRow}>
        <DefaultAction style={ACTION_STYLE} onClick={() => answer(true)}>
          保留
        </DefaultAction>
        <DefaultAction style={ACTION_STYLE} onClick={() => answer(false)}>
          恢复
        </DefaultAction>
      </div>
    </div>
  );
}

/**
 * OptionsDialog.cs:122 ShowNotice(ex.Message,"设置") 的权限分支（Web 端新增的提权提示）。
 */
function permissionText(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error);
  const denied = /PERMISSION|EACCES|EPERM|403|拒绝访问/i.test(message);
  return denied
    ? message + "\n\n写入被系统拒绝：该项操作需要管理员权限。以管理员身份重新启动客户端后重试，或改选可写目录。"
    : message;
}
