import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useNavigate } from "react-router-dom";
import { inWebViewShell } from "../../ui/external";
import { isFixturesEnabled } from "../../fixtures";
import type { RouteFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { api } from "../../session/http";
import { useConnected, useLatest } from "../../session/store";
import {
  AssetImage,
  HudButton,
  HudField,
  HudFrame,
  HudNotice,
  HudProvider,
  HudSelect,
  HudSlider,
  HudSwitch,
  HudTabs,
  type HudOption,
  type HudTabItem,
} from "../../ui";
import { Input } from "../../ui/monohud";
import { overlay } from "../../ui/overlay";
import { showNotice } from "../../ui/notify";
import { openConsole } from "../console";
import { openCommandHelp } from "../console/help";
import {
  acceptedKey,
  applyDisplay,
  applyWindowGeometry,
  BINDINGS,
  CONTROL_SCALES,
  controlScaleTitle,
  DEFAULT_DISPLAY,
  GAME_DISPLAY_MODES,
  gameDisplayModeTitle,
  gesture,
  keyLabel,
  RATES,
  readDisplay,
  RESOLUTIONS,
  writeDisplay,
  type Binding,
  type DisplayOptions,
  type Mode,
  type Theme,
} from "./display";
import { pickNativeInstallFolder } from "./installFolder";
import "./settings.css";

/**
 * OptionsDialog.cs:18-127 —— 启动器设置。
 * 桌面版是 ToolWindow("启动器设置", 800, 550)（OverlayPanel）；这里是 /settings 路由，
 * 所以落成同一块浮窗框：HudFrame（斜切毛玻璃）+ 左侧页签 + 右侧表单行。
 * 页内结构与行为逐项照 OptionsDialog.cs:28-126。
 */

const PAGES = ["画面", "音量", "快捷键", "控制台"] as const; // OptionsDialog.cs:95
type Page = (typeof PAGES)[number] | "开发者";

/** 页签与页标题右侧的英文小字 */
const PAGE_SUB: Record<Page, string> = {
  画面: "Display",
  音量: "Audio",
  快捷键: "Hotkeys",
  控制台: "Console",
  开发者: "Developer",
};

/** OptionsDialog.cs:78 —— 快捷键页的行名（中文 + 英文小字） */
const KEY_NAMES = ["菜单（Esc 始终可用）", "背包", "商店", "控制台"];
const KEY_SUBS = ["Menu", "Inventory", "Shop", "Console"];

/** OptionsDialog.cs:59 */
const modeTitle = (mode: Mode) => (mode === "windowed" ? "窗口" : mode === "borderless" ? "无边框窗口全屏" : "全屏");
/** OptionsDialog.cs:63 */
const themeTitle = (theme: Theme) =>
  theme === "terran" ? "人类 · 战术指挥" : theme === "zerg" ? "异虫 · 虫群意志" : "星灵 · 星辉议会";

export default function SettingsScreen() {
  const navigate = useNavigate();
  /** OptionsDialog.cs:124 w.Close()：回到打开设置之前那一屏。 */
  const exit = () => {
    if (window.history.length > 1) navigate(-1);
    else navigate("/home");
  };
  return (
    <HudProvider className="ss-settings">
      <AssetImage path="theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png" className="ss-settings__bg" fit="cover" />
      <AssetImage path="theme/Blizzard/ui_screens_multiplayer_bg_nebula01.png" className="ss-settings__bg" fit="cover" style={{ opacity: 0.4 }} />
      <div className="ss-settings__stage" data-screen="settings">
        <HudFrame className="ss-settings__window" title="启动器设置" meta="OPTIONS">
          <OptionsBody exit={exit} />
        </HudFrame>
      </div>
    </HudProvider>
  );
}

function OptionsBody({ exit }: { exit: () => void }) {
  const desktop = inWebViewShell();
  const session = useSession();
  const route = useLatest("route") as RouteFrame | null;
  const connected = useConnected();
  /**
   * OptionsDialog.cs:21-22 —— journey = client、hasJourney = journey != null && lastHud 是对象。
   * 在进入设置这一屏之前取一次：会话随路由卸载（session/client.tsx:33-41）之后仍按当时的判断显示「开发者」。
   */
  const [hasJourney] = useState(() => connected && route !== null);
  const running = (route as { running?: boolean } | null)?.running === true; // OptionsDialog.cs:88 deck.InBattle
  const freeBefore = useRef(Boolean(route?.freeSelect)); // OptionsDialog.cs:23-24

  const [page, setPage] = useState<Page>("画面"); // OptionsDialog.cs:126
  const [loaded, setLoaded] = useState(false);
  const [applying, setApplying] = useState(false);
  const applyPending = useRef(false);
  const [before, setBefore] = useState<DisplayOptions>(DEFAULT_DISPLAY);
  const [draft, setDraft] = useState<DisplayOptions>(DEFAULT_DISPLAY);
  const [base, setBase] = useState<Record<string, unknown>>({});
  const [folder, setFolder] = useState(""); // OptionsDialog.cs:20 runtime.GameDirectory
  const [pickingFolder, setPickingFolder] = useState(false);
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
      if (!acceptedKey(field, key)) return;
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

  const chooseFolder = async () => {
    if (!desktop) {
      pickInstallFolder(folder, setFolder);
      return;
    }
    setPickingFolder(true);
    try {
      const selected = await pickNativeInstallFolder(folder);
      if (selected === null) return;
      const verdict = await probeInstall(selected);
      if (verdict === true) setFolder(selected);
      else showNotice(verdict === false
        ? "请选择含有 Versions 和 SC2_x64.exe 的游戏目录。"
        : "无法校验游戏目录，请重试。", "选择安装目录");
    } catch (error) {
      showNotice(error instanceof Error ? error.message : "无法打开 Windows 文件夹选择器。", "选择安装目录");
    } finally {
      setPickingFolder(false);
    }
  };

  /** OptionsDialog.cs:104-123 —— 应用：先套用，画面几何变了要确认，失败即回滚。 */
  const apply = async () => {
    if (applyPending.current) return;
    applyPending.current = true;
    setApplying(true);
    const geometry = desktop && (draft.mode !== before.mode || draft.resolution !== before.resolution);
    let keep = false;
    try {
      if (geometry) await applyWindowGeometry(draft);
      applyDisplay(draft);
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
        applyDisplay(before);
        if (geometry) {
          await applyWindowGeometry(before).catch((error) => showNotice(error.message, "恢复画面设置"));
        }
      }
      applyPending.current = false;
      setApplying(false);
    }
  };

  /** OptionsDialog.cs:98 —— 捕获中 Esc 交给捕获逻辑；有浮窗时 Esc 只关栈顶（OverlayPanel.cs:61-66）。 */
  useEffect(() => {
    if (capturing) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || stack > 0 || applyPending.current || pickingFolder) return;
      event.preventDefault();
      exit();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [capturing, stack, exit, pickingFolder]);

  if (!loaded) return null;

  const tabs: HudTabItem<Page>[] = [...PAGES, ...(hasJourney ? (["开发者"] as const) : [])].map((item) => ({
    value: item as Page,
    label: item,
    sub: PAGE_SUB[item as Page],
  }));

  return (
    <div className="ss-settings__body">
      <div className="ss-settings__main">
        {/* OptionsDialog.cs:52-56 —— 选中态由 HudTabs 表达 */}
        <HudTabs
          className="ss-settings__nav"
          items={tabs}
          value={page}
          onChange={(next) => {
            setPage(next);
            setCapturing(null);
            setConflict(null);
          }}
        />
        <div className="ss-settings__content">
          <div className="ss-settings__heading">
            {page}
            <span>{PAGE_SUB[page]}</span>
          </div>
          <div className="ss-settings__scroll">
            {page === "画面" && (
              <>
                <Pick
                  label="显示模式"
                  sub="Display mode"
                  value={draft.mode}
                  choices={["windowed", "borderless", "fullscreen"] as const}
                  title={modeTitle}
                  onChange={(mode) => setDraft({ ...draft, mode })}
                  disabled={!desktop}
                />
                <Pick
                  label="窗口／全屏分辨率"
                  sub="Resolution"
                  value={draft.resolution}
                  choices={RESOLUTIONS}
                  title={(v) => v.replace("x", " × ")}
                  onChange={(v) => setDraft({ ...draft, resolution: v })}
                  disabled={!desktop || draft.mode === "borderless"} // :61
                />
                {!desktop && <p className="ss-settings__note">请在桌面启动器中调整显示模式和分辨率。</p>}
                {desktop && draft.mode === "fullscreen" && <p className="ss-settings__note">全屏时按所选分辨率缩放界面。</p>}
                <Pick
                  label="3D 预览帧率上限"
                  sub="3D preview frame rate"
                  value={String(draft.fps)}
                  choices={RATES.map(String)}
                  title={(v) => v + " FPS"}
                  onChange={(v) => setDraft({ ...draft, fps: Number(v) })}
                />
                <Pick
                  label="界面主题"
                  sub="Theme"
                  value={draft.theme}
                  choices={["terran", "zerg", "protoss"] as const}
                  title={themeTitle}
                  onChange={(theme) => setDraft({ ...draft, theme })}
                />
                {/* Web 端新增（基线没有这一项）：控件尺寸档位，套用后整屏按钮/输入框/文字一起缩放。 */}
                <Pick
                  label="控件尺寸"
                  sub="Control size"
                  value={String(draft.controlScale)}
                  choices={CONTROL_SCALES.map(String)}
                  title={(v) => controlScaleTitle(Number(v))}
                  onChange={(v) => setDraft({ ...draft, controlScale: Number(v) })}
                />
                <p className="ss-settings__note">调整按钮、导航、下拉框与输入框等控件的尺寸，适合大屏幕使用。</p>
                <Pick
                  label="星际争霸 II 显示模式"
                  sub="StarCraft II display mode"
                  value={draft.gameDisplayMode}
                  choices={GAME_DISPLAY_MODES}
                  title={gameDisplayModeTitle}
                  onChange={(gameDisplayMode) => setDraft({ ...draft, gameDisplayMode })}
                />
                <p className="ss-settings__note">选择星际Ⅱ任务的启动方式：窗口化、全屏无边框或独占全屏。下次开始关卡时生效。</p>
                <HudField label="界面动画" sub="Interface animation">
                  <HudSwitch checked={draft.effects} label="界面动画" onChange={(effects) => setDraft({ ...draft, effects })} />
                </HudField>
                {/* OptionsDialog.cs:66-72 —— 选目录 → 校验 Versions/Base_/SC2_x64.exe → 通过才收下 */}
                <HudField label="星际Ⅱ安装目录" sub="StarCraft II folder" hint={folder || "尚未指定安装目录"}>
                  <HudButton tone="action" block={false} disabled={pickingFolder || applying} onClick={() => void chooseFolder()}>
                    选择安装目录
                  </HudButton>
                </HudField>
              </>
            )}

            {page === "音量" && (
              <>
                <HudField label="界面音效" sub="Interface sound">
                  <HudSwitch checked={draft.sound} label="界面音效" onChange={(sound) => setDraft({ ...draft, sound })} />
                </HudField>
                <Volume label="界面音量" sub="Interface volume" value={draft.volume} onChange={(volume) => setDraft({ ...draft, volume })} />
                <Volume label="背景音乐音量" sub="Music volume" value={draft.music} onChange={(music) => setDraft({ ...draft, music })} />
                <p className="ss-settings__note">进入星际Ⅱ战斗时暂停背景音乐，返回后继续播放。</p>
              </>
            )}

            {page === "快捷键" && (
              <>
                {BINDINGS.map((field, index) => (
                  <HudField key={field} label={KEY_NAMES[index]} sub={KEY_SUBS[index]}>
                    <HudButton
                      tone={capturing === field ? "hero" : "action"}
                      block={false}
                      className="ss-settings__key"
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
                        : keyLabel(draft.keys[field])}
                    </HudButton>
                  </HudField>
                ))}
              </>
            )}

            {page === "开发者" && (
              <>
                <HudField label="当前旅程允许自由选关" sub="Free mission select">
                  <HudSwitch
                    checked={freeChoice}
                    label="当前旅程允许自由选关"
                    // OptionsDialog.cs:88 body.Children[^1].IsEnabled = !deck.InBattle
                    disabled={running}
                    onChange={(checked) => setFreeChoice(checked)}
                  />
                </HudField>
                <p className="ss-settings__note">星图可跨层进入战斗。右上角的自由选关目录可单独试玩所有已安装关卡。</p>
              </>
            )}

            {page === "控制台" && (
              <>
                <HudField label="命令帮助" sub="Command help">
                  <HudButton tone="action" block={false} onClick={openCommandHelp}>
                    打开
                  </HudButton>
                </HudField>
                <HudField label="控制台与运行日志" sub="Console & logs">
                  {/* OptionsDialog.cs:92 —— 控制台是浮窗，不需要有旅程也打不开（基线 OpenConsole 不判 client） */}
                  <HudButton tone="action" block={false} onClick={openConsole}>
                    打开
                  </HudButton>
                </HudField>
              </>
            )}
          </div>
        </div>
      </div>
      <div className="ss-settings__footer">
        <HudButton tone="action" block={false} onClick={exit} disabled={applying || pickingFolder}>
          取消
        </HudButton>
        <HudButton tone="hero" block={false} onClick={() => void apply()} disabled={applying || pickingFolder}>
          应用
        </HudButton>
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
    <div className="ss-settings__prompt">
      <div className="ss-settings__prompt-label">粘贴星际争霸 II 的游戏目录（含 Versions\\Base&lt;构建号&gt;\\SC2_x64.exe）</div>
      <Input value={value} autoFocus onValueChange={(next: string) => setValue(next)} onKeyDown={onKey} />
      <div className="ss-settings__prompt-buttons">
        <HudButton tone="action" block={false} onClick={onCancel}>
          取消
        </HudButton>
        <HudButton tone="hero" block={false} disabled={checking} onClick={() => void submit()}>
          确定
        </HudButton>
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

/** OptionsDialog.cs:37-40 —— 一行「标签 + 下拉」。 */
function Pick<T extends string>({
  label,
  sub,
  value,
  choices,
  title,
  onChange,
  disabled,
}: {
  label: string;
  sub: string;
  value: T;
  choices: readonly T[];
  title: (value: T) => string;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  const options: HudOption<T>[] = choices.map((choice) => ({ value: choice, label: title(choice) }));
  return (
    <HudField label={label} sub={sub}>
      <HudSelect value={value} options={options} onChange={onChange} disabled={disabled} />
    </HudField>
  );
}

/** OptionsDialog.cs:45-49 —— 音量：滑块按 1 步进，右端显示当前值。 */
function Volume({
  label,
  sub,
  value,
  onChange,
}: {
  label: string;
  sub: string;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <HudField label={label} sub={sub}>
      <HudSlider value={value} onChange={onChange} label={label} />
    </HudField>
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
      onClose: () => done(false),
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
    return () => window.clearInterval(timer);
  }, []);
  return (
    <HudNotice
      tone="warn"
      message={left > 0 ? left + " 秒后恢复原设置" : "正在恢复原设置"}
      actions={
        <>
          <HudButton tone="danger" block={false} onClick={() => answer(false)}>
            恢复
          </HudButton>
          <HudButton tone="hero" block={false} autoFocus onClick={() => answer(true)}>
            保留
          </HudButton>
        </>
      }
    />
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
