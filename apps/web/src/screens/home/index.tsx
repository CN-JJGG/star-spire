import { makeStyles } from "@fluentui/react-components";
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { api, type JourneySummary } from "../../session/http";
import { AssetImage, CommandSkin, DefaultAction, MenuLink } from "../../ui";
import { Button as MonoButton } from "../../ui/monohud";
import { deck } from "./audio";
import { changelogText, loadChangelog, type ChangelogRow } from "./changelog";
import { reportGap } from "../../diag";
import { CREDITS } from "./credits";
import { homeMetrics } from "./layout";
/**
 * 主菜单按钮：monohud 的 Button，换成菜单原本的配色（深海军蓝斜切底板 + #49a6c4 边 + 浅蓝字）。
 * 全部左对齐（按钮内 padding 22px，文字靠左），高度沿用 HomeMenu.cs 的实测值。
 */
const MONO_MENU: CSSProperties = {
  width: "100%",
  justifyContent: "flex-start",
  textAlign: "left",
  paddingInline: "22px",
  ["--mh-fill" as string]: "#0b1a29",
  ["--mh-fill-image" as string]: "linear-gradient(180deg, rgba(30,72,104,0.95), rgba(6,16,26,0.95))",
  ["--mh-edge" as string]: "#49a6c4",
  ["--mh-cut" as string]: "10px",
  color: "var(--ss-home-command-fg)",
};

import { announce } from "./notice";
import { applyDisplay, readDisplay } from "../settings/display";

/**
 * Landing（BridgeWindow.xaml:272-302）+ 主菜单壳（HomeMenu.cs）。
 * 布局数值一律来自 layout.ts 的 homeMetrics —— 那就是 HomeMenu.cs:50-84 的 HomeSizeChanged。
 * 三张子页（更新日志 / 制作 / 语言）是 HomeMenu.cs:109-158 的 SwitchPanel。
 */
type Page = "home" | "history" | "credits" | "languages";

const useStyles = makeStyles({
  /** BridgeWindow.xaml:272 —— Landing: Background #030911 · ClipToBounds=True · UseLayoutRounding=True */
  landing: {
    position: "absolute",
    inset: 0,
    overflow: "hidden",
    background: "#030911",
    color: "var(--ss-window-fg)",
    // HomeMenu.cs:86-90 —— Fade(.22,1,300) + QuadraticEase EaseOut
    transition: "opacity 300ms cubic-bezier(0.25, 0.46, 0.45, 0.94)",
  },
  /** BridgeWindow.xaml:274-276 —— 三层 Stretch=UniformToFill 背景 */
  background: { position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" },
  /** BridgeWindow.xaml:277 —— Canvas SkyObjects · IsHitTestVisible=False · ClipToBounds=True */
  sky: { position: "absolute", inset: 0, overflow: "hidden", pointerEvents: "none" },
  /** BridgeWindow.xaml:278 —— Ellipse（描边颜色两种，放 inline style） */
  orbit: { position: "absolute", borderRadius: "50%" },
  /** BridgeWindow.xaml:282 —— HomeLayout：三列 1.12 : .19 : 1，两行 星形 + Auto；Margin 由 HomeSizeChanged 给 */
  layout: { position: "absolute", display: "grid", gridTemplateColumns: "1.12fr .19fr 1fr", gridTemplateRows: "1fr auto" },
  /** BridgeWindow.xaml:283 —— HomeBrand（Grid.Row=0 · Grid.Column=0 · 左上） */
  brand: { gridColumn: "1", gridRow: "1", alignSelf: "start", justifySelf: "start" },
  /** BridgeWindow.xaml:285 —— HomeSubtitle：TextAlignment=Center · Foreground #D0E1EC */
  subtitle: { textAlign: "center", color: "#d0e1ec" },
  /**
   * BridgeWindow.xaml:287 —— StartActions（同一格，靠 Margin.Top 压下去）。
   * HorizontalAlignment="Left" 管的是「这一格之内靠左再说」：StackPanel 的子项默认 Stretch，读成 flex 的 stretch，不是 flex-start。
   */
  start: { gridColumn: "1", gridRow: "1", alignSelf: "start", justifySelf: "start", display: "flex", flexDirection: "column", alignItems: "stretch" },
  /** BridgeWindow.xaml:300 —— HomeTools · Grid.Row=1（HorizontalAlignment=Left 同上，子项 Stretch） */
  tools: { gridColumn: "1", gridRow: "2", alignSelf: "start", justifySelf: "start", display: "flex", flexDirection: "column", alignItems: "stretch" },
  /** BridgeWindow.xaml:291-292 —— HomeConsole：Grid.Column=2 · RowSpan=2 · MaxWidth 620 · VerticalAlignment=Center */
  console: {
    gridColumn: "3",
    gridRow: "1 / span 2",
    position: "relative",
    alignSelf: "center",
    justifySelf: "center",
    width: "100%",
    maxWidth: "620px",
  },
  /** BridgeWindow.xaml:292 —— Border Background #EB050E18 · Margin 4 */
  consoleFace: { position: "absolute", inset: "4px", background: "#eb050e18" },
  /**
   * BridgeWindow.xaml:293 —— DockPanel Margin 25,22。
   * Margin 缩的是可用空间、不缩盒子本身：要写成 position:absolute + inset，写成 margin + height:100% 会满高再往下推 22px。
   */
  consoleDock: { position: "absolute", inset: "22px 25px", display: "flex", flexDirection: "column" },
  consoleHead: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" },
  /** BridgeWindow.xaml:293 —— BriefTitle：Foreground #84DBFC · FontSize 24 · SemiBold */
  consoleTitle: { color: "#84dbfc", fontSize: "24px", fontWeight: 600 },
  /** BridgeWindow.xaml:293 —— HomeVersion：Foreground #89B0C8 · FontSize 13 */
  consoleVersion: { color: "#89b0c8", fontSize: "13px", whiteSpace: "nowrap" },
  /** BridgeWindow.xaml:294 —— panelborder：Height 3 · Stretch=Fill · Margin 0,10,0,12 · Opacity .7 */
  consoleRule: { display: "block", width: "100%", height: "3px", margin: "10px 0 12px", opacity: 0.7 },
  /** BridgeWindow.xaml:296 —— BriefScroll：纵向滚动 · Brief 文字 #C9DAE6 */
  consoleBody: { flex: 1, minHeight: 0, overflow: "auto", scrollbarWidth: "none", color: "#c9dae6" },
  /** BridgeWindow.xaml:295 —— PanelBack：Dock=Bottom · HorizontalAlignment=Left · Margin 0,6,0,0 · Padding 0,5 */
  // MenuLink 的 Padding 10,7 只剩上下（0,5）；左右再留 10 会让 Dock=Bottom 的它比表头右缩 10px，
  // 那就没法在任何一侧和上面「更新日志」标题对齐，Shaft 的内边距与所有实例都无关。
  back: { alignSelf: "flex-start", marginTop: "6px", padding: "5px 0" },
  /** BridgeWindow.xaml:297 —— HomeOptions：Margin 0,10,0,0 */
  options: { display: "flex", flexDirection: "column", alignItems: "flex-start", marginTop: "10px" },
  // HomeMenu.cs:106 —— Option(): MinWidth 145 · Margin 0,4,0,4 · HorizontalAlignment=Left。
  // StackPanel 里 HorizontalAlignment=Left 取「按内容量宽」，不是「宽 145」（那样按钮会拉满）。外层 items 是 flex-start，此处 alignSelf 固定为 flex-start。
  option: { minWidth: "145px", margin: "4px 0", alignSelf: "flex-start" },
  /** HomeMenu.cs:145 —— 每条之间两次 LineBreak，继承 Brief 的行高与字号（bodySize） */
  gap: { whiteSpace: "pre" },
  /** HomeMenu.cs:143-149 —— 名单条目之间是两次 LineBreak */
  credits: { whiteSpace: "normal" },
  creditName: { whiteSpace: "normal" },
  creditDesc: { whiteSpace: "normal" },
  /** BridgeWindow.xaml:301 —— QuitLink：Grid.Column=2 · Grid.Row=1 · 右下 */
  quit: { gridColumn: "3", gridRow: "2", alignSelf: "end", justifySelf: "end" },
  changelog: { whiteSpace: "pre-wrap" },
});

/** DisplayOptions.cs:23-24 —— int.TryParse，失败取默认。 */
function number(value: unknown, fallback: number): number {
  const parsed = typeof value === "number" ? value : Number.parseInt(String(value ?? ""), 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export default function HomeScreen() {
  const s = useStyles();
  const navigate = useNavigate();
  const outlet = useOutletContext<{ journeys?: JourneySummary[] } | null>();
  const [loaded, setLoaded] = useState<JourneySummary[] | null>(null);
  const journeys = loaded ?? outlet?.journeys ?? [];
  const landingRef = useRef<HTMLDivElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const bodyRef = useRef<HTMLDivElement>(null);
  const leaving = useRef(false);

  const [box, setBox] = useState({ w: 0, h: 0 });
  const [page, setPage] = useState<Page>("home");
  const [english, setEnglish] = useState(false);
  const [language, setLanguage] = useState<Record<string, unknown>>({});
  const [effects, setEffects] = useState(true);
  const [changelog, setChangelog] = useState<ChangelogRow[] | null>(null);
  const [version, setVersion] = useState("");
  const [opacity, setOpacity] = useState(1);
  const [bodyOpacity, setBodyOpacity] = useState(1);

  const m = homeMetrics(box.w, box.h);
  const local = useCallback((zh: string, en: string) => (english ? en : zh), [english]);

  // BridgeWindow.xaml:272 SizeChanged="HomeSizeChanged"
  useEffect(() => {
    const element = landingRef.current;
    if (!element) return;
    const measure = () => {
      const rect = element.getBoundingClientRect();
      setBox({ w: rect.width, h: rect.height });
    };
    if (typeof ResizeObserver === "undefined") {
      // 老 WebView2 / jsdom 没有 ResizeObserver：退化成挂载时量一次 + 窗口变化时重量
      measure();
      window.addEventListener("resize", measure);
      return () => window.removeEventListener("resize", measure);
    }
    const observer = new ResizeObserver(([entry]) => {
      setBox({ w: entry.contentRect.width, h: entry.contentRect.height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // BridgeWindow.xaml.cs:46,121 —— ReadJourney.IsEnabled 每次回到首页都重新求值
  useEffect(() => {
    const controller = new AbortController();
    void api
      .journeys(controller.signal)
      .then((result) => setLoaded(result.items))
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  // HomeMenu.cs:28-31 InitHome —— 语言与画面选项
  useEffect(() => {
    const controller = new AbortController();
    void api
      .config("slay_language", controller.signal)
      .then((config) => {
        setLanguage(config);
        setEnglish(config.language === "enUS"); // HomeMenu.cs:29
      })
      .catch(() => undefined);
    void api
      .config("slay_display", controller.signal)
      .then((config) => {
        // DisplayOptions.cs:19-45 —— sound/effects 缺省为 true，音量 0-100，主题三选一
        deck.setLevels(config.sound !== false, number(config.volume, 32), number(config.bgm_volume, 20));
        deck.setTheme(typeof config.theme === "string" ? config.theme : "terran");
        applyDisplay(readDisplay(config)); // HomeMenu.cs:32 ApplyDisplay 的 FactionAccent
        setEffects(config.effects !== false);
      })
      .catch(() => {
        // 读不到 slay_display.json 就用 DisplayOptions.cs:14-16 的默认值（theme=terran）
        applyDisplay(readDisplay({}));
        deck.setLevels(true, 32, 20);
      });
    return () => controller.abort();
  }, []);

  // HomeMenu.cs:34 —— HomeVersion.Text = "v" + VERSION.txt；没有这个文件就不显示
  useEffect(() => {
    const controller = new AbortController();
    void fetch(`${import.meta.env.BASE_URL}VERSION.txt`, { signal: controller.signal })
      .then((response) => {
        // 基线 HomeMenu.cs:34 直接 File.ReadAllText(VERSTION.txt)，缺文件会抛；这里登记缺口而不是静默隐藏
        if (!response.ok) {
          reportGap({ kind: "asset", where: "home:version", expected: "VERSION.txt（HomeMenu.cs:34）", got: String(response.status) });
          return "";
        }
        return response.text();
      })
      .then((text) => {
        const line = text.split(/\r?\n/)[0]?.trim() ?? "";
        setVersion(/^[0-9][0-9A-Za-z.+\-]*$/.test(line) ? line : "");
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  // HomeMenu.cs:88-92 OpenHomeScene —— 只在开启动画时 Fade(.22,1,300)
  useEffect(() => {
    if (!effects) {
      setOpacity(1);
      return;
    }
    setOpacity(0.22);
    const frame = requestAnimationFrame(() => setOpacity(1));
    return () => cancelAnimationFrame(frame);
  }, [effects]);

  // HomeMenu.cs:117-121 —— 进入更新日志时才读 changelog.json
  useEffect(() => {
    if (page !== "history" || changelog !== null) return;
    const controller = new AbortController();
    void loadChangelog(controller.signal).then(setChangelog);
    return () => controller.abort();
  }, [page, changelog]);

  const focusMenu = useCallback(() => {
    menuRef.current?.querySelector("button")?.focus();
  }, []);

  // HomeMenu.cs:39-41 —— Esc 只把子页退回主菜单
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape" || page === "home") return;
      event.preventDefault();
      setPage("home");
      focusMenu();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [page, focusMenu]);

  // HomeMenu.cs:110-111 —— SwitchPanel 先把说明滚回顶部
  useEffect(() => {
    if (bodyRef.current) bodyRef.current.scrollTop = 0;
  }, [page]);

  // HomeMenu.cs:157 —— 每次 SwitchPanel 都给 BriefScroll 一次 Fade(.55,1,160)
  useLayoutEffect(() => {
    if (!effects || page === "home") {
      setBodyOpacity(1);
      return;
    }
    setBodyOpacity(0.55);
    const frame = requestAnimationFrame(() => setBodyOpacity(1));
    return () => cancelAnimationFrame(frame);
  }, [page, effects]);

  // HomeMenu.cs:93-101 GoFromHome —— 有动画时先 Fade(1,0,130) 再跳
  const go = useCallback(
    (to: string) => {
      if (leaving.current) return;
      if (!effects) {
        navigate(to);
        return;
      }
      leaving.current = true;
      setOpacity(0);
      // HomeMenu.cs:98 —— Fade 的 .Completed 里复位 leavingHome 并清掉动画
      window.setTimeout(() => {
        navigate(to);
        leaving.current = false;
        setOpacity(1);
      }, 130);
    },
    [effects, navigate],
  );

  // HomeMenu.cs:154 —— 语言选项：写 slay_language.json 后重进本页
  const pickLanguage = useCallback(
    (en: boolean) => {
      const next = { ...language, language: en ? "enUS" : "zhCN" };
      setLanguage(next);
      setEnglish(en);
      // HomeMenu.cs:21-27 SaveOption —— 先读盘、只改一个键、再写回
    void api
      .config("slay_language")
      .then((disk) => api.saveConfig("slay_language", { ...disk, language: next.language }))
      .catch(() => undefined);
      setPage("languages");
    },
    [language],
  );

  // WikiWindow.cs:18-24 —— 找不到 Wiki/index.html 就提示，不白屏
  const openWiki = useCallback(async () => {
    try {
      const wiki = `${import.meta.env.BASE_URL}wiki/index.html`;
      const response = await fetch(wiki, { method: "HEAD" });
      if (response.ok) {
        window.open(wiki, "_blank", "noopener");
        return;
      }
    } catch {
      // 落空走同一条提示
    }
    announce("资料库", "未找到 Wiki/index.html 文件。");
  }, []);

  // BridgeWindow.xaml.cs:30-40 —— Landing 里的按钮：点击 Navigation、悬停 Hover
  const menu = (onClick: () => void) => ({
    onMouseEnter: () => deck.click("hover"),
    onClick: () => {
      deck.click("nav");
      onClick();
    },
  });

  // PORT-CONTRACT §8.1 —— 主菜单三条顶层路由：/setup、/saves、/settings
  const canLoad = journeys.length > 0; // BridgeWindow.xaml.cs:46 ReadJourney.IsEnabled

  if (!m) {
    return <div className={s.landing} ref={landingRef} data-screen="home" />;
  }

  const bodySize = Math.min(Math.max(m.brief.fontSize - 1, 13.5), 16.5); // HomeMenu.cs:142

  const pageTitle =
    page === "history"
      ? local("更新日志", "Patch notes")
      : page === "credits"
        ? local("制作", "Credits")
        : page === "languages"
          ? "语言 / Language"
          : "";

  const changelogRows = changelog ?? [];

  return (
    <div
      className={s.landing}
      ref={landingRef}
      data-screen="home"
      // MenuStyles.xaml:9 —— HomeCommand 的前景是 DynamicResource FactionAccent（DisplayOptions.cs:81-82）
      style={{ opacity, "--ss-home-command-fg": "var(--ss-faction-accent, #45c2ff)" } as CSSProperties}
    >
      {/* BridgeWindow.xaml:274-276 */}
      <AssetImage path="theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png" className={s.background} />
      <AssetImage path="theme/Blizzard/ui_screens_multiplayer_bg_nebula01.png" className={s.background} style={{ opacity: 0.45 }} />
      <AssetImage path="theme/Blizzard/mainmenustars.png" className={s.background} style={{ opacity: 0.95 }} />

      {/* BridgeWindow.xaml:277-281 SkyObjects */}
      <div className={s.sky}>
        {/* BridgeWindow.xaml:278 —— OrbitFar Stroke #14496D8F / OrbitNear Stroke #124D7698 */}
        <div
          className={s.orbit}
          style={{
            width: m.orbitFar.width,
            height: m.orbitFar.height,
            left: m.orbitFar.left,
            top: m.orbitFar.top,
            border: "1px solid rgba(73, 109, 143, 0.08)",
          }}
        />
        <div
          className={s.orbit}
          style={{
            width: m.orbitNear.width,
            height: m.orbitNear.height,
            left: m.orbitNear.left,
            top: m.orbitNear.top,
            border: "1px solid rgba(77, 118, 152, 0.07)",
          }}
        />
        {/* BridgeWindow.xaml:279 —— Moon：Opacity .76 · RotateTransform Angle=-72 */}
        <AssetImage
          path="theme/Blizzard/prologue-planet.png"
          style={{
            position: "absolute",
            left: m.moon.left,
            top: m.moon.top,
            width: m.moon.size,
            height: m.moon.size,
            opacity: 0.76,
            transform: "rotate(-72deg)",
          }}
        />
        {/*
         * BridgeWindow.xaml:280 —— World：OrbitPlanet。
         * 原版是 **3D 球体 + 两盏灯**（OrbitPlanet.cs:13/27-29）：
         *   环境光 rgb(21,27,37)（几乎全黑）+ 方向光 rgb(151,182,212)，方向 (.82,-.48,.57)，
         *   所以球面大部分是暗的，只有朝光的一侧有一道亮边。
         * 之前直接贴 prologue-surface.jpg（全亮 JPEG），所以比原版亮很多。
         * 这里用三层近似：底色球 + 压暗并做明暗交界的贴图 + OrbitPlanet.cs:31-38 的外发光环。
         */}
        <div
          style={{
            position: "absolute",
            left: m.world.left,
            top: m.world.top,
            width: m.world.size,
            height: m.world.size,
            borderRadius: "50%",
            background: "rgb(21, 27, 37)",
            overflow: "hidden",
          }}
        >
          <AssetImage
            path="theme/Blizzard/prologue-surface.jpg"
            style={{
              width: "100%",
              height: "100%",
              // 方向光的近似：整体压到环境光水平，再让左上到右下逐渐入夜
              filter: "brightness(0.42) saturate(0.85) contrast(1.06)",
            }}
          />
          {/* 明暗交界（方向 .82,-.48,.57 换算成约 100° 的线性渐变） */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              background:
                "linear-gradient(100deg, rgba(4,8,14,0.10) 0%, rgba(4,8,14,0.35) 34%, rgba(4,8,14,0.78) 58%, rgba(4,8,14,0.94) 100%)",
            }}
          />
          {/* 朝光侧的高光边（DirectionalLight rgb(151,182,212) 打亮的边缘） */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              background:
                "radial-gradient(circle at 26% 18%, rgba(151,182,212,0.20) 0%, rgba(151,182,212,0.06) 28%, transparent 52%)",
            }}
          />
        </div>
        {/* OrbitPlanet.cs:31-38 —— 外发光环：五段色标 + 由左上到右下的线性 OpacityMask */}
        <div
          style={{
            position: "absolute",
            left: m.world.left,
            top: m.world.top,
            width: m.world.size,
            height: m.world.size,
            borderRadius: "50%",
            pointerEvents: "none",
            background:
              "radial-gradient(circle at 50% 50%, transparent 0%, transparent 90%, rgba(75,147,186,0.10) 94.5%, rgba(122,208,252,0.63) 96.1%, rgba(50,120,191,0.14) 96.6%, transparent 98.6%)",
            WebkitMaskImage: "linear-gradient(112deg, rgba(255,255,255,0.92) 0%, rgba(255,255,255,0.55) 45%, transparent 78%)",
            maskImage: "linear-gradient(112deg, rgba(255,255,255,0.92) 0%, rgba(255,255,255,0.55) 45%, transparent 78%)",
          }}
        />
      </div>

      {/* BridgeWindow.xaml:282-302 HomeLayout */}
      <div className={s.layout} style={{ left: m.layout.left, top: m.layout.top, right: m.layout.right, bottom: m.layout.bottom }}>
        <div className={s.brand} style={{ width: m.columnWidth }}>
          {/* BridgeWindow.xaml:284 —— TitleArt：Stretch=Uniform */}
          <AssetImage
            path="theme/slay-starcraft-title-v1.png"
            alt="星际争霸：杀戮之星际尖塔"
            fit="contain"
            style={{ width: "100%", height: m.titleHeight }}
          />
          {/* BridgeWindow.xaml:285 / HomeMenu.cs:44 */}
          <div className={s.subtitle} style={{ fontSize: m.subtitle.fontSize, marginTop: m.subtitle.marginTop }}>
            {local("向新的星区进发", "A new frontier awaits")}
          </div>
        </div>

        {/* BridgeWindow.xaml:287-290 / HomeMenu.cs:45-46 */}
        <div className={s.start} style={{ width: m.columnWidth, marginTop: m.startMarginTop }} ref={menuRef}>
          <MonoButton
            {...menu(() => go("/setup"))}
            size="lg"
            style={{ ...MONO_MENU, height: m.newJourney.height, fontSize: m.newJourney.fontSize }}
          >
            {local("开始冒险", "Start adventure")}
          </MonoButton>
          <MonoButton
            {...menu(() => go("/saves"))}
            size="lg"
            disabled={!canLoad}
            style={{ ...MONO_MENU, marginTop: m.readJourney.marginTop, height: m.readJourney.height, fontSize: m.readJourney.fontSize }}
          >
            {local("读取旅程", "Load journey")}
          </MonoButton>
        </div>

        {/* BridgeWindow.xaml:300 / HomeMenu.cs:46-47 */}
        <div className={s.tools} style={{ width: m.columnWidth }}>
          <MonoButton {...menu(() => setPage("history"))} style={{ ...MONO_MENU, fontSize: m.toolLink.fontSize, height: m.toolLink.height }}>
            {local("更新日志", "Patch notes")}
          </MonoButton>
          <MonoButton {...menu(() => setPage("languages"))} style={{ ...MONO_MENU, fontSize: m.toolLink.fontSize, height: m.toolLink.height }}>
            语言 / Language
          </MonoButton>
          <MonoButton {...menu(() => setPage("credits"))} style={{ ...MONO_MENU, fontSize: m.toolLink.fontSize, height: m.toolLink.height }}>
            {local("制作", "Credits")}
          </MonoButton>
          <MonoButton
            {...menu(() => go("/settings"))}
            style={{ ...MONO_MENU, fontSize: m.toolLink.fontSize, height: m.toolLink.height }}
          >
            {local("设置 / 选项", "Options")}
          </MonoButton>
          <MonoButton {...menu(() => void openWiki())} style={{ ...MONO_MENU, fontSize: m.toolLink.fontSize, height: m.toolLink.height }}>
            Wiki
          </MonoButton>
        </div>

        {/* BridgeWindow.xaml:291-299 HomeConsole */}
        {page !== "home" && (
          <div className={s.console} style={{ height: m.consoleHeight }}>
            <div className={s.consoleFace} />
            <CommandSkin state="panel" />
            <div className={s.consoleDock}>
              <div className={s.consoleHead}>
                <span className={s.consoleTitle}>{pageTitle}</span>
                <span className={s.consoleVersion}>{version ? `v${version}` : ""}</span>
              </div>
              <AssetImage path="theme/Blizzard/ui_battlenet_glue_campaign_panelborder.png" className={s.consoleRule} />
              <div
                className={s.consoleBody}
                ref={bodyRef}
                style={{
                  fontSize: m.brief.fontSize,
                  lineHeight: `${m.brief.lineHeight}px`,
                  opacity: bodyOpacity,
                  transition: "opacity 160ms cubic-bezier(0.25, 0.46, 0.45, 0.94)",
                }}
              >
                {page === "history" &&
                  (changelogRows.length > 0 ? (
                    <div className={s.changelog}>{changelogText(changelogRows, english)}</div>
                  ) : (
                    // 基线 HomeMenu.cs:118-120：文件在、内容为空 → 正文就是空白（本作真实数据确实是 []）。
                    // 缺文件的情形在 loadChangelog 里登记缺口，这里不再自造说明文字。
                    <div className={s.changelog} />
                  ))}
                {page === "credits" && (
                  <div className={s.credits}>
                    {CREDITS.map((entry, index) => (
                      <div key={entry.nameEn}>
                        {index > 0 && <div className={s.gap} style={{ fontSize: bodySize }}>{"\n\n"}</div>}
                        <div
                          className={s.creditName}
                          style={{
                            fontSize: entry.lead ? bodySize + 3.5 : bodySize + 2,
                            fontWeight: entry.lead ? 700 : 600,
                            color: entry.lead ? "#f6d27a" : "#7ae2ff",
                          }}
                        >
                          {english ? entry.nameEn : entry.name}
                        </div>
                        <div className={s.creditDesc} style={{ fontSize: bodySize, color: "#dce7f4" }}>
                          {english ? entry.descEn : entry.desc}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                {page === "languages" && (
                  <div>
                    <div className={s.changelog}>{local("主菜单语言", "Main menu language")}</div>
                    <div className={s.options}>
                      {/* HomeMenu.cs:106/155 —— 选项按钮 MinWidth 145，当前语言带 ✓ */}
                      <DefaultAction className={s.option} {...menu(() => pickLanguage(false))}>
                        {english ? "" : "✓  "}简体中文
                      </DefaultAction>
                      <DefaultAction className={s.option} {...menu(() => pickLanguage(true))}>
                        {english ? "✓  " : ""}English
                      </DefaultAction>
                    </div>
                  </div>
                )}
              </div>
              {/* BridgeWindow.xaml:295 / HomeMenu.cs:48 */}
              <MenuLink
                className={s.back}
                {...menu(() => setPage("home"))}
              >
                {local("‹  返回主菜单", "‹  Back to menu")}
              </MenuLink>
            </div>
          </div>
        )}

        {/* BridgeWindow.xaml:301 QuitLink */}
        <div className={s.quit} style={{ width: m.quit.width, height: m.quit.height, marginBottom: m.quit.marginBottom }}>
          <MonoButton
            variant="danger"
            size="lg"
            {...menu(() => window.close())}
            style={{ width: "100%", height: "100%", fontSize: m.quit.fontSize, justifyContent: "center", ["--mh-cut" as string]: "10px" }}
          >
            {local("退出", "Exit")}
          </MonoButton>
        </div>
      </div>
    </div>
  );
}
