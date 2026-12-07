import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { connect, send } from "./session/connect";
import { closePanel, notify, setState, useSession, type SessionState } from "./session/store";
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
import { CommanderScreen } from "./screens/setup/CommanderScreen";
import { BusyModal } from "./screens/setup/BusyModal";
import type { RunRequest } from "./screens/setup";
import { Settings } from "./screens/settings";
import { keyName, load as loadSettings } from "./screens/settings/types";
import { Briefing, Choices, GiftCatalog, Supplies } from "./screens/story";
import { EventDetail } from "./screens/story/EventDetail";
import { MODAL_LAYER, Sheet } from "./ui/Sheet";
import { NavBar, type NavItem } from "./ui/NavBar";
import { Menu } from "./ui/Menu";
import { Effects } from "./ui/Effects";
import { ErrorReport } from "./ui/ErrorReport";
import { installDragPan } from "./ui/pan";
import { go, useScreen, type Screen } from "./ui/nav";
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

/** 面板帧同组互斥：后收到的那帧留下，其它槽清空（否则一次 Esc 只是换面板，刷新还会恢复旧面板）。 */
const PANEL_KEYS = ["choices", "briefing", "shop", "inventory", "facility", "developerShop"] as const;

export function App() {
  const lang = useLang(); // 订阅语言：setLang 之后外壳与未自己订阅的子组件一起重渲染。
  const s = useSession();
  const screen = useScreen();
  useBgm(); // 背景音乐只挂一次（Kivy attach_music，slay_display.py:67）
  // 控制台是整页（slay_console.py:113,119 把它挂成独立页签），不是 260px 抽屉：
  // ?screen=console 深链与顶栏「运行日志」都切到这一页（panel=console 保留给旧截图脚本）。
  const [consoleOpen, setConsoleOpen] = useState(() => {
    const params = new URLSearchParams(location.search);
    return params.get("screen") === "console" || params.get("panel") === "console";
  });
  const [menuOpen, setMenuOpen] = useState(false);
  const [loadOpen, setLoadOpen] = useState(false);
  const [saves, setSaves] = useState<SaveRow[] | null>(null);
  const [savesError, setSavesError] = useState<string | null>(null);
  // 旅程生成/载入期间的阻断弹窗文案（slay_launcher.py:1552-1565 的 set_busy 弹窗）；null = 关上。
  const [busy, setBusy] = useState<string | null>(null);
  // 旅程提交后不本地跳转：等后端换代推来的新 route 帧（新的帧一定是另一个对象）。
  const journey = useRef<{ before: unknown; timer: number; notices: number } | null>(null);
  // 关闭旅程的等待（Kivy 的 slay_transition_pending + close_run 的 15s，slay_launcher.py:1650-1660）。
  const closeWatch = useRef(0);
  // 点「关闭当前存档」那一刻有没有旅程：没有的话后端只回一句「无需关闭」（server.py:95），
  // 这时不该把人弹回主菜单 —— 菜单里这条在 idle 下只是同位的占位（slay_theme.py:641）。
  const closeToHome = useRef(false);
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);

  // 没有旅程时不跳页：星图自己就是空状态（Route.tsx:128 的 .route--empty），Kivy 的
  // slay_expedition 同样停在提示上，深链 ?screen=route 也停在这里，不再 800ms 弹回主菜单。

  useEffect(() => {
    const pending = journey.current;
    if (!pending) return;
    if (s.route && s.route !== pending.before) {
      window.clearTimeout(pending.timer);
      journey.current = null;
      setBusy(null);   // 新旅程帧到了（slay_launcher.py:1724 的 set_busy(False)）
      setLoadOpen(false);
      go("route");
      return;
    }
    if (s.notices.length > pending.notices) {
      // 后端已经回话（成功或失败）：不再等超时；失败时 ref 留给下一次提交覆盖。
      window.clearTimeout(pending.timer);
      pending.timer = 0;
      setBusy(null);   // 后端回话（成功或失败，:1572 的 show_error）都收弹窗
    }
  }, [s.route, s.notices.length]);

  const watchJourney = (before: unknown) => {
    if (journey.current) window.clearTimeout(journey.current.timer);
    const timer = window.setTimeout(() => {
      journey.current = null;
      setBusy(null);   // 120s 兜底：弹窗不能一直挂着挡住界面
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
    setBusy(L("正在生成旅程…", "Generating the journey…"));
    send({ action: "generate", request });
  };

  const loadJourney = (row: SaveRow) => {
    watchJourney(s.route);
    setLoadOpen(false);
    notify(L("正在载入旅程…", "Loading the journey…"));
    setBusy(L("正在载入旅程…", "Loading the journey…"));
    send({ action: "load_save", name: row.name });
  };

  // 「关闭当前存档」：后端软关闭会话（Runner 关 stdin，不 kill），回到没有旅程的主菜单。
  // E4：Kivy 的 request_close 先查 slay_transition_pending、set_busy(True,'正在关闭旅程…')，等关卡退出
  // 最多 15s，超时报「当前游戏仍在退出」（slay_launcher.py:1650-1660）。这里同样：忙碌弹窗挡住二次
  // 点击，星图快照等后端那条 notice（server.py:89-94，成功/无需关闭都会回一条）到了再清。
  const closeJourney = () => {
    if (closeWatch.current) return;                 // slay_transition_pending：过渡中再点无效
    closeToHome.current = s.route !== null;
    send({ action: "close_run" });
    setBusy(L("正在关闭旅程…", "Closing the journey…"));
    closeWatch.current = window.setTimeout(() => {
      closeWatch.current = 0;
      setBusy(null);
      notify(L("当前游戏仍在退出，请稍后再关闭存档。",
               "The current game is still exiting. Please retry shortly."));
    }, 15000);
  };

  // 关闭旅程的后端回话到了：收弹窗、清快照、回主菜单（Kivy 的 close_requested 收尾，:1656-1660）。
  useEffect(() => {
    if (!closeWatch.current) return;
    window.clearTimeout(closeWatch.current);
    closeWatch.current = 0;
    setBusy(null);
    if (!closeToHome.current) return;                // idle：后端只回「无需关闭」，页面不动
    // 收尾照 close_run（slay_launcher.py:1633-1648）：面板弹窗全收，再回主菜单。
    setState({
      route: null, shop: null, inventory: null, facility: null, choices: null,
      briefing: null, eventDetail: null, effects: null, launch: null, savePrompt: null,
    });
    go("home");
  }, [s.notices.length]);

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
  // 各屏自己的 Sheet（主菜单的「制作/语言/更新日志/退出」、旅程创建等）、命令帮助与设置保留确认
  // 也算模态：Kivy 的 menu_key 开头就是「任意 ModalView 打开就 return」（slay_console.py:124），
  // 否则 Esc 会在它们下面再叠一个导航菜单。屏内 Sheet 由子组件状态打开、外壳看不见，所以读 DOM。
  const [modalTop, setModalTop] = useState<HTMLElement | null>(null);
  const modalOpen =
    active !== null || saveOpen || loadOpen || menuOpen || modalTop !== null || s.effects !== null || s.eventDetail !== null;

  // 顶栏目的地照 slay_theme.py:551-557 的四项（主菜单不进顶栏，:563 从 destinations[1:] 开始）：
  // 旅程设置 / 难度设置 / 当前航线 / 运行日志。禁用照 settings_accessible（:606-608）：有旅程时
  // 旅程设置与难度设置都进不去；运行日志从不置灰。
  // Kivy 的难度设置与控制台是另两种页签（:519、:550），这里落在 setup 的难度锚点与控制台抽屉上——
  // go("difficulty") / go("log") 不是 Screen，由 navigate 截走，不进路由表。
  const navItems: NavItem<string>[] = [
    { screen: "setup", label: t("menu.setup"), disabled: !!s.route },
    { screen: "difficulty", label: t("menu.difficulty"), disabled: !!s.route },
    { screen: "route", label: t("menu.route"), disabled: !s.route },
    // 链接文字写「运行日志」，页名取 destinations 的 caption（slay_theme.py:564 caption / :565 link.text）。
    { screen: "log", label: t("menu.log"), caption: t("console.title") },
  ];
  // 难度设定是 setup 里的一段（Kivy 是独立页，这里锚点跳转代替切页）。切屏要等这一帧渲染完，
  // 所以等两帧再滚；落点与 setup 页「下一步 · 难度设定」同一处（screens/setup/index.tsx:164）。
  const openDifficulty = () => {
    go("setup");
    requestAnimationFrame(() => requestAnimationFrame(() =>
      document.querySelector(".diffstep")?.scrollIntoView({ block: "start", behavior: "smooth" })));
  };
  // 「运行日志」是页签不是弹层：再点一次收起（Kivy 的 toggle，slay_console.py:123-130）；
  // 切到别的目的地则离开控制台页。菜单里的目的地是直接 go() 的，由下面那条 effect 收尾。
  const navigate = (target: string) => {
    if (target === "log") setConsoleOpen((open) => !open);
    else if (target === "difficulty") { setConsoleOpen(false); openDifficulty(); }
    else { setConsoleOpen(false); go(target as Screen); }
  };
  const shownScreen = useRef<Screen>(screen);
  useEffect(() => {
    if (shownScreen.current === screen) return;   // 首次不跑：?screen=console 深链不能被自己关掉
    shownScreen.current = screen;
    setConsoleOpen(false);
  }, [screen]);
  /** 收起控制台回到来处；?screen=console 没有来处，回星图（否则停在未定义的屏上）。 */
  const closeConsole = () => {
    setConsoleOpen(false);
    if ((screen as string) === "console") go("route");
  };

  useEffect(() => connect(), []);
  useEffect(() => installDragPan(), []);

  // 模态判定读 DOM：帮助/确认不是 Sheet，屏内 Sheet 又由子组件状态持有 —— 订阅 body 的挂载变化，
  // 记下 DOM 里最后一个模态层（与 Sheet 的 Esc 判定、焦点陷阱同一顺序）。渲染期查询会晚一帧。
  useEffect(() => {
    const sync = () => {
      const layers = document.querySelectorAll<HTMLElement>(MODAL_LAYER);
      const top = layers.length ? layers[layers.length - 1] : null;
      setModalTop((prev) => (prev === top ? prev : top));
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.body, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, []);

  // 面板帧同组互斥：新到的那帧留下，清掉兄弟槽。否则 3 个面板帧要按 3 次 Esc，
  // 重连重放时还会恢复先开的那一个。帧的先后只能从状态变化看出来（store 不记 seq）。
  const frames = useRef<Record<string, unknown>>({});
  useLayoutEffect(() => {
    const prev = frames.current;
    const opened = PANEL_KEYS.filter((key) => s[key] != null && s[key] !== prev[key]);
    frames.current = Object.fromEntries(PANEL_KEYS.map((key) => [key, s[key]]));
    const keep = opened[opened.length - 1];
    if (!keep) return;
    const stale = PANEL_KEYS.filter((key) => key !== keep && s[key] != null);
    if (stale.length) setState(Object.fromEntries(stale.map((key) => [key, null])) as Partial<SessionState>);
  }, [s]);

  // 有遮罩弹窗时热键一律不响应 —— Kivy 的 toggle() 开头就是
  // 「任意 Popup 打开就 return」（slay_console.py:124），鼠标点不到、键盘也不该穿透。
  const panelOpen = useRef(false);
  panelOpen.current = modalOpen;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // 本屏自己的模态（主菜单的 Sheet、命令帮助、设置保留确认）不一定进 modalOpen：
      // 渲染时算出的值可能落后一帧（Sheet 刚挂上、外壳还没重渲染），这里直接查 DOM
      // 兜住那一帧 —— 否则 Esc 会在它们下面再叠一个导航菜单，F2/F3 也会开在下面。
      if (panelOpen.current || document.querySelector(MODAL_LAYER)) return;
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
      if (!named) return;
      // 控制台热键要能穿透输入框：控制台一打开焦点就落在命令输入框上，
      // 若被 typing 守卫拦掉，第二次 F10 关不掉（Kivy 是把 <F10> 绑在 Window 上，
      // 见 slay_console.py:131-136；slay_theme.py:571-579 只让 TextInput 吃掉其它键）。
      if (named === settings.console_hotkey) { e.preventDefault(); setConsoleOpen((v) => !v); return; }
      if (typing) return;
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
  // 顶层按 DOM 顺序取（与 ui/Sheet 的 Esc 判定同一规则），帮助/确认也算模态；
  // Tab 每次按键现查顶层，嵌套 Sheet 时不会把被盖住的外层控件收进来。
  useLayoutEffect(() => {
    if (!modalOpen) return;
    const layers = () => {
      const list = document.querySelectorAll<HTMLElement>(MODAL_LAYER);
      return list.length ? list[list.length - 1] : null;
    };
    const items = () => {
      const layer = layers();
      return layer ? Array.from(layer.querySelectorAll<HTMLElement>(FOCUSABLE)) : [];
    };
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
  }, [modalOpen, modalTop]);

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
      <NavBar
        screen={consoleOpen ? "log" : screen}
        items={navItems}
        onNavigate={navigate}
        onMenu={() => setMenuOpen(true)}
        onSettings={() => go("settings")}
      />
      {/* 控制台开着时基底屏整块让位（Kivy 里它是另一个页签）；hidden 而不是卸载，
          回来的屏还留着滚动与缩放。 */}
      <div className="app__body" hidden={consoleOpen}>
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
          /* 条目与顺序照 slay_theme.py:641-667：目的地 → 保存/读取 → 启动器设置 → 简报 → 关闭。
             没有会话时「旅程设置/难度设置/当前航线」置灰；「关闭当前存档」常驻（见下条），
             没有会话时另列一条「主菜单」。 */
          items={[
            /* 「关闭当前存档」常驻（slay_theme.py:641）：Kivy 在同一个位上按 slot 换标签，Web 的菜单
               没有「目的地」列表可换，所以固定成这一条；没有旅程时后端回「当前没有运行中的旅程，
               无需关闭。」（server.py:95），点了不会误伤，也不会跳页（closeToHome）。
               主菜单另列一条：没有旅程时它是从设置/旅程设置回首页的唯一入口（首页整条顶栏不显示）。 */
            { id: "closeRun", label: t("menu.closeRun"), onSelect: closeJourney },
            ...(s.route ? [] : [{ id: "home", label: t("menu.home"), onSelect: () => go("home") }]),
            { id: "setup", label: t("menu.setup"), disabled: !!s.route, onSelect: () => go("setup") },
            { id: "difficulty", label: t("menu.difficulty"), disabled: !!s.route, onSelect: openDifficulty },
            { id: "route", label: t("menu.route"), disabled: !s.route, onSelect: () => go("route") },
            /* 菜单项用 destinations 的 caption，不是顶栏那个链接文字（slay_theme.py:641）。 */
            { id: "log", label: t("console.title"), onSelect: () => setConsoleOpen(true) },
            { id: "save", label: t("menu.save"), disabled: !s.route, onSelect: () => send({ action: "save_prompt" }) },
            { id: "load", label: t("menu.load"), onSelect: openLoad },
            { id: "settings", label: t("menu.settings"), onSelect: () => go("settings") },
            { id: "briefing", label: t("menu.briefing"), onSelect: () => send({ action: "briefing" }) },
          ]}
        />
      ) : null}
      {/* 控制台整页（slay_console.py:113,119）：占满顶栏以下的区域，不再压在星图下面。
          后端逐行推的日志只有这一层是 live region，别下放到每一行（会逐条刷屏）。 */}
      {consoleOpen ? (
        <div className="app__console" aria-live="polite" aria-atomic="false">
          <Console onCollapse={closeConsole} />
        </div>
      ) : null}
      {/* 外壳级遮罩：启动中提示、冒险完成总结与旅程生成的阻断弹窗。判定都在组件里，外壳只负责挂载。 */}
      <LaunchOverlay />
      <AdventureSummary />
      <BusyModal open={busy !== null} message={busy ?? undefined} />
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
  if (screen === "commander") return <CommanderScreen onSubmit={onGenerate} />;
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
      {/* 空 message 的 notice 帧会渲染成一条没有一个字的提示条：没有可读内容就不挂上去。 */}
      {items.filter((n) => n.message).slice(-3).map((n) => (
        <div key={n.id} className="panel" style={{ padding: "10px 14px", fontSize: 13, color: "var(--warn)" }}>{n.message}</div>
      ))}
    </div>
  );
}
