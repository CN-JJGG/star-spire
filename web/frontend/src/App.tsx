import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { connect, send } from "./session/connect";
import { closePanel, notify, setState, useSession } from "./session/store";
import { useBgm } from "./session/useBgm";
import { Route } from "./screens/route/Route";
import { SaveDialog } from "./screens/route/SaveDialog";
import { Home } from "./screens/home";
import { LaunchOverlay } from "./screens/home/LaunchOverlay";
import { AdventureSummary } from "./screens/home/AdventureSummary";
import { Shop } from "./screens/shop";
import { Inventory } from "./screens/inventory";
import { Console } from "./screens/console";
import { Facility } from "./screens/facility";
import { Developer } from "./screens/developer";
import { Setup } from "./screens/setup";
import type { RunRequest } from "./screens/setup";
import { Settings } from "./screens/settings";
import { keyName, load as loadSettings } from "./screens/settings/types";
import { Briefing, Choices, GiftCatalog, Supplies } from "./screens/story";
import { Sheet } from "./ui/Sheet";
import { Menu } from "./ui/Menu";
import { Effects } from "./ui/Effects";
import { ErrorReport } from "./ui/ErrorReport";
import { installDragPan } from "./ui/pan";
import { go, useScreen } from "./ui/nav";
import { t, useLang } from "./i18n";
import "./App.css";

/**
 * 外壳：基底屏（主菜单/星图/旅程创建/设置）+ 至多一个遮罩面板 + 底部控制台。
 *
 * 面板不保存开关状态，而是由后端帧推导：哪个快照帧非空就显示哪一块
 * （choices > briefing > shop > inventory > facility > developer）。关闭 = 清空该帧，
 * 因此不会出现"帧说商店开着、界面却没开"的分裂。
 */
type PanelName = "choices" | "briefing" | "shop" | "inventory" | "facility" | "developer";

/** 可聚焦控件：遮罩弹窗里的 Tab 循环用它算（与 ui/Sheet 无关，外壳自己管模态焦点）。 */
const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function App() {
  const lang = useLang(); // 订阅语言：setLang 之后外壳与未自己订阅的子组件一起重渲染。
  const s = useSession();
  const screen = useScreen();
  useBgm(); // 背景音乐只挂一次（Kivy attach_music，slay_display.py:67）
  const [consoleOpen, setConsoleOpen] = useState(
    () => new URLSearchParams(location.search).get("panel") === "console",
  );
  const [menuOpen, setMenuOpen] = useState(false);
  const [loadOpen, setLoadOpen] = useState(false);
  const [saves, setSaves] = useState<SaveRow[] | null>(null);
  const [savesError, setSavesError] = useState<string | null>(null);
  // 旅程提交后不本地跳转：等后端换代推来的新 route 帧（新的帧一定是另一个对象）。
  const journey = useRef<{ before: unknown; timer: number; notices: number } | null>(null);
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);

  useEffect(() => {
    const pending = journey.current;
    if (!pending) return;
    if (s.route && s.route !== pending.before) {
      window.clearTimeout(pending.timer);
      journey.current = null;
      setLoadOpen(false);
      go("route");
      return;
    }
    if (s.notices.length > pending.notices) {
      // 后端已经回话（成功或失败）：不再等超时；失败时 ref 留给下一次提交覆盖。
      window.clearTimeout(pending.timer);
      pending.timer = 0;
    }
  }, [s.route, s.notices.length]);

  const watchJourney = (before: unknown) => {
    if (journey.current) window.clearTimeout(journey.current.timer);
    const timer = window.setTimeout(() => {
      journey.current = null;
      notify(L("旅程没有在预期时间内载入。请查看后端日志后重试。",
               "The journey did not load in time. Check the backend log and retry."));
    }, 120000);
    journey.current = { before, timer, notices: s.notices.length + 1 };
  };

  const openLoad = () => {
    setSaves(null);
    setSavesError(null);
    setLoadOpen(true);
    const url = s.port ? `http://${location.hostname}:${s.port}/journeys` : "/journeys";
    fetch(url)
      .then(async (response) => {
        const data = (await response.json().catch(() => ({}))) as { runs?: SaveRow[]; error?: string };
        if (!response.ok) throw new Error(data.error || response.statusText);
        setSaves(Array.isArray(data.runs) ? data.runs : []);
      })
      .catch((error) => setSavesError(String(error instanceof Error ? error.message : error)));
  };

  const generateJourney = (request: RunRequest) => {
    watchJourney(s.route);
    notify(L("正在生成旅程…", "Generating the journey…"));
    send({ action: "generate", request });
  };

  const loadJourney = (row: SaveRow) => {
    watchJourney(s.route);
    setLoadOpen(false);
    notify(L("正在载入旅程…", "Loading the journey…"));
    send({ action: "load_save", name: row.name });
  };

  // 「关闭当前存档」：后端软关闭会话（Runner 关 stdin，不 kill），回到没有旅程的主菜单。
  // 星图快照作废，清掉它；失败（本来就没有会话）由后端回 notice，界面照样停在这里。
  const closeJourney = () => {
    send({ action: "close_run" });
    setState({ route: null });
    go("home");
  };

  // 面板由帧推导（choices > briefing > shop > inventory > facility > developer）：渲染与键盘都要用它，
  // 所以放在早退之前、与其他 hook 同序。
  const active: PanelName | null =
    s.choices ? "choices" :
    s.briefing ? "briefing" :
    s.shop ? "shop" :
    s.inventory ? "inventory" :
    s.facility ? "facility" :
    s.developerShop ? "developer" : null;
  // 存档对话框也是模态：它开着时热键与 Tab 都不该穿到底下的页面。
  const saveOpen = s.savePrompt !== null;
  const modalOpen = active !== null || saveOpen || loadOpen || menuOpen || s.effects !== null || s.eventDetail !== null;

  useEffect(() => connect(), []);
  useEffect(() => installDragPan(), []);

  // 有遮罩弹窗时热键一律不响应 —— Kivy 的 toggle() 开头就是
  // 「任意 Popup 打开就 return」（slay_console.py:124），鼠标点不到、键盘也不该穿透。
  const panelOpen = useRef(false);
  panelOpen.current = modalOpen;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (panelOpen.current) return;
      // 设置页正在捕获热键：这次按键留给捕获按钮，别顺手打开面板（slay_display.py:203-216）。
      if (document.querySelector(".settings__hotkey.is-capturing")) return;
      const settings = loadSettings();
      const target = e.target as HTMLElement | null;
      const typing = !!target?.closest?.("input, textarea, select, [contenteditable='true']");
      const named = keyName(e);
      // Kivy 先判菜单键、再让聚焦的 TextInput 吃掉其它热键（slay_theme.py:571-579）。
      if (e.key === "Escape" || (named !== null && named === settings.menu_hotkey)) {
        e.preventDefault();
        setMenuOpen(true);
        return;
      }
      if (typing || !named) return;
      if (named === settings.console_hotkey) { e.preventDefault(); setConsoleOpen((v) => !v); return; }
      if (named === settings.inventory_hotkey) { e.preventDefault(); send({ action: "inventory" }); return; }
      if (named === settings.shop_hotkey) { e.preventDefault(); send({ action: "shop" }); return; }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // 模态焦点：Kivy 的 Popup 打开即接管焦点、焦点落不到背景控件（slay_room_ui.py:74 的
  // auto_dismiss=False Popup + slay_theme.py:39 的 Enter/Space 触发）。这里的职责是
  // 「打开焦点进窗 → Tab 只在窗内循环」，否则 Tab 会跑到遮罩后面的页面上；
  // 「关闭后焦点还原」由 ui/Sheet 自己记 activeElement（对所有关闭路径都成立）。
  useEffect(() => {
    // 可能同时有面板与存档对话框：取最后挂载的那层（DOM 里最上面）。
    const panel = [...document.querySelectorAll<HTMLElement>(".sheet__body")].pop();
    if (!modalOpen || !panel) return;
    const items = () => Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE));
    items()[0]?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Tab") return;
      const list = items();
      if (!list.length) { event.preventDefault(); return; }
      const index = list.indexOf(document.activeElement as HTMLElement);
      event.preventDefault();
      list[index < 0 ? 0 : (index + (event.shiftKey ? -1 : 1) + list.length) % list.length].focus();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [modalOpen]);

  if (s.conn !== "open") {
    if (s.error) return <ErrorReport message={s.error} />;
    return (
      <div className="app__boot">
        {s.conn === "connecting" ? t("shell.boot.connecting") : t("shell.boot.offline")}
      </div>
    );
  }

  return (
    <div className="app">
      {screen === "route" || screen === "home" ? null : <BackBar screen={screen} />}
      <div className="app__body">
        <Base screen={screen} onGenerate={generateJourney} onLoad={openLoad} />
        {active ? (
          <Sheet
            onClose={() => (active === "developer" ? setState({ developerShop: null }) : closePanel(active))}
            label={active}
          >
            <Panel active={active} />
          </Sheet>
        ) : null}
      </div>
      {loadOpen ? (
        <Sheet onClose={() => setLoadOpen(false)} label={t("home.load")}>
          <div style={{ padding: 18, display: "grid", gap: 12, alignContent: "start", overflow: "auto" }}>
            <h2 style={{ margin: 0, fontSize: 20 }}>{t("home.load")}</h2>
            {savesError ? (
              <p role="alert" style={{ margin: 0, color: "var(--warn)", fontSize: 13 }}>
                {L("读取存档列表失败。", "Could not read the save list.")} {savesError}
              </p>
            ) : saves === null ? (
              <p style={{ margin: 0, color: "var(--muted)", fontSize: 13 }}>
                {L("正在读取存档列表…", "Loading saves…")}
              </p>
            ) : saves.length === 0 ? (
              <p style={{ margin: 0, color: "var(--muted)", fontSize: 13 }}>
                {L("还没有可读取的旅程。", "No journeys to load yet.")}
              </p>
            ) : (
              <div style={{ display: "grid", gap: 8 }}>
                {saves.map((row) => (
                  <button
                    key={row.name}
                    type="button"
                    className="btn"
                    style={{ display: "grid", gap: 4, textAlign: "left" }}
                    onClick={() => loadJourney(row)}
                  >
                    <strong>{row.save_name || row.name}</strong>
                    <span style={{ fontSize: 12, color: "var(--muted)" }}>
                      {[row.mode, row.difficulty, row.player, (row.last_played || row.created || "").slice(0, 10)]
                        .filter(Boolean).join(" · ") || row.name}
                    </span>
                  </button>
                ))}
              </div>
            )}
            {saves !== null && saves.length === 0 ? (
              <button className="btn" type="button" onClick={() => { setLoadOpen(false); go("setup"); }}>
                {L("开始新旅程", "Start a new journey")}
              </button>
            ) : null}
          </div>
        </Sheet>
      ) : null}
      {s.savePrompt ? <SaveDialog /> : null}
      {s.eventDetail ? (
        <Sheet onClose={() => setState({ eventDetail: null })} label={t("shell.eventDetail")}><EventDetail /></Sheet>
      ) : null}
      {s.effects !== null ? (
        <Effects rows={s.effects} onClose={() => setState({ effects: null })} />
      ) : null}
      {menuOpen ? (
        <Menu
          title={t("menu.title")}
          closeLabel={t("menu.close")}
          onClose={() => setMenuOpen(false)}
          items={[
            { id: "closeRun", label: t("menu.closeRun"), onSelect: closeJourney },
            { id: "load", label: t("menu.load"), onSelect: openLoad },
            { id: "briefing", label: t("menu.briefing"), onSelect: () => send({ action: "briefing" }) },
            { id: "difficulty", label: t("menu.difficulty"), onSelect: () => go("setup") },
            { id: "log", label: t("menu.log"), onSelect: () => setConsoleOpen(true) },
          ]}
        />
      ) : null}
      {/* 控制台是后端逐行推的日志：只有这一层是 live region，别下放到每一行（会逐条刷屏）。
          精确落点应是 screens/console 的 .console__log，本轮不动 screens/**，先包在外壳上。 */}
      {consoleOpen ? (
        <div className="app__console" aria-live="polite" aria-atomic="false">
          <Console onCollapse={() => setConsoleOpen(false)} />
        </div>
      ) : null}
      {/* 外壳级遮罩：启动中提示与冒险完成总结。判定都在组件里，外壳只负责挂载。 */}
      <LaunchOverlay />
      <AdventureSummary />
      <Notices />
    </div>
  );
}

function Base({ screen, onGenerate, onLoad }: {
  screen: string;
  onGenerate: (request: RunRequest) => void;
  onLoad: () => void;
}) {
  if (screen === "home") return <Home onAction={(id) => homeAction(id, onLoad)} />;
  if (screen === "setup") return <Setup onSubmit={onGenerate} />;
  if (screen === "settings") return <Settings />;
  return <Route />;
}

/** 面板都在这一个 switch 里接线：屏与屏之间不互相 import。 */
function Panel({ active }: { active: PanelName }): ReactNode {
  switch (active) {
    case "shop": return <Shop />;
    case "inventory": return <Inventory />;
    case "facility": return <Facility />;
    case "developer": return <Developer />;
    case "briefing": return <Briefing />;
    // 奖励帧也走 choices 事件，靠 command 字段区分（D 的接线约定）。
    case "choices": return <StoryChoices />;
  }
}

function StoryChoices() {
  const choices = useSession().choices;
  const command = (choices as { command?: string } | null)?.command;
  // 后端 gift_catalog() 发 command="catalog"（原先误发 choose，导致目录永远打不开）
  if (command === "catalog") return <GiftCatalog />;
  if (command === "reward") return <Supplies />;
  return <Choices />;
}

/**
 * 事件详情（event_detail 帧）：Kivy 侧是带 [ref=] 链接的富文本弹窗。
 * 这里先做纯文本 + 「相关科技」可点列表（点一条再发一次 event_detail）。
 */
function EventDetail() {
  const frame = useSession().eventDetail as
    { title?: string; description?: string; related?: { key: string; title: string; owned?: boolean }[] } | null;
  if (!frame) return null;
  return (
    <div style={{ padding: 18, display: "grid", gap: 12, overflow: "auto" }}>
      <h2 style={{ margin: 0, fontSize: 20 }}>{frame.title ?? t("shell.eventDetail")}</h2>
      <p style={{ margin: 0, fontSize: 13, lineHeight: 1.6, color: "var(--muted)", whiteSpace: "pre-wrap" }}>
        {frame.description ?? ""}
      </p>
      {frame.related?.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {frame.related.map((item) => (
            <button key={item.key} className="btn" onClick={() => send({ action: "event_detail", key: item.key })}>
              {item.title}{item.owned ? t("shell.owned") : ""}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function BackBar({ screen }: { screen: string }) {
  return (
    <div className="app__bar">
      <button className="btn" onClick={() => go("route")}>{t("shell.backToRoute")}</button>
      <span className="app__bar-label">{screen.toUpperCase()}</span>
      <button className="btn" style={{ marginLeft: "auto" }} onClick={() => go("home")}>{t("shell.mainMenu")}</button>
    </div>
  );
}

/** 主菜单回调：只接已有动作；更新日志/语言在设置页里有对应页签。 */
function homeAction(id: string, onLoad: () => void) {
  switch (id) {
    case "new": go("setup"); return;
    case "options": case "changelog": case "language": go("settings"); return;
    case "wiki": window.open("/wiki/index.html", "_blank", "noopener"); return;
    case "load": onLoad(); return;
    default: notify(t("shell.notice.unwired") + id); return;
  }
}

/** /journeys 的一行（后端 actions/journey.py 的 list_saves）。 */
interface SaveRow {
  name: string;
  save_name?: string;
  mode?: string;
  difficulty?: string;
  player?: string;
  created?: string;
  last_played?: string;
}

function Notices() {
  const items = useSession().notices;
  // 容器常驻：live region 必须在内容出现之前就在 DOM 里，否则第一条通知读屏不播报。
  return (
    <div className="app__notices" role="status" aria-live="polite">
      {items.slice(-3).map((n) => (
        <div key={n.id} className="panel" style={{ padding: "10px 14px", fontSize: 13, color: "var(--warn)" }}>{n.message}</div>
      ))}
    </div>
  );
}
