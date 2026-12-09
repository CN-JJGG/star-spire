import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { api, type JourneySummary } from "../../session/http";
import { AssetImage, curtain, HudButton, HudFrame, HudProvider, MenuLink, pub, type HudTone } from "../../ui";
import { inWebViewShell, openExternal } from "../../ui";
import { quitApplication } from "../../ui/external";
import { showNotice } from "../../ui/notify";
import { useAudio } from "../../audio";
import { changelogText, loadChangelog, type ChangelogRow } from "./changelog";
import { reportGap } from "../../diag";
import { CREDITS } from "./credits";
import { homeMetrics } from "./layout";
import { applyDisplay, readDisplay } from "../settings/display";
import "./home.css";

/**
 * Landing（BridgeWindow.xaml:272-302）+ 主菜单壳（HomeMenu.cs）。
 * 布局数值一律来自 layout.ts 的 homeMetrics；皮肤全在 home.css —— 主题色只有阵营强调色，其余都由它派生。
 * 三张子页（更新日志 / 制作 / 语言）是 HomeMenu.cs:109-158 的 SwitchPanel。
 */
type Page = "home" | "history" | "credits" | "languages";

interface MenuRow {
  key: string;
  tone: HudTone;
  /** 左中文右英文；界面语言选英文时对调 —— 左边永远是当前语言。 */
  zh: string;
  en: string;
  disabled?: boolean;
  /** 原生悬停提示（这一行指向哪儿） */
  title?: string;
  run: () => void;
}

const TITLE_ART = "theme/slay-starcraft-title-v1.png";

/** DisplayOptions.cs:23-24 —— int.TryParse，失败取默认。 */
function number(value: unknown, fallback: number): number {
  const parsed = typeof value === "number" ? value : Number.parseInt(String(value ?? ""), 10);
  return Number.isFinite(parsed) ? parsed : fallback;
}

export default function HomeScreen() {
  const navigate = useNavigate();
  const audio = useAudio();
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
        if (controller.signal.aborted) return;
        audio.setLevels(config.sound !== false, number(config.volume, 32), number(config.bgm_volume, 20));
        audio.setTheme(typeof config.theme === "string" ? config.theme : "terran");
        applyDisplay(readDisplay(config)); // HomeMenu.cs:32 ApplyDisplay 的 FactionAccent
        setEffects(config.effects !== false);
      })
      .catch(() => {
        // 读不到 slay_display.json 就用 DisplayOptions.cs:14-16 的默认值（theme=terran）
        if (controller.signal.aborted) return;
        applyDisplay(readDisplay({}));
        audio.setLevels(true, 32, 20);
      });
    return () => controller.abort();
  }, [audio]);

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
        openExternal(wiki);
        return;
      }
    } catch {
      // 落空走同一条提示
    }
    showNotice("未找到 Wiki/index.html 文件。", "资料库");
  }, []);

  // BridgeWindow.xaml.cs:30-40 —— Landing 里的按钮：点击 Navigation、悬停 Hover
  const menu = (onClick: () => void) => ({
    onMouseEnter: () => audio.click("Hover"),
    onClick: () => {
      audio.click("Navigation");
      onClick();
    },
  });

  // PORT-CONTRACT §8.1 —— 主菜单三条顶层路由：/setup、/saves、/settings
  const canLoad = journeys.length > 0; // BridgeWindow.xaml.cs:46 ReadJourney.IsEnabled
  /** 快捷读档指向的那一局：lastPlayed 最大的一局；都解析不出来就按列表顺序（后端新的在前）。 */
  const last = journeys.reduce<JourneySummary | undefined>((best, item) => {
    if (!best) return item;
    const a = Date.parse(item.lastPlayed);
    const b = Date.parse(best.lastPlayed);
    return Number.isFinite(a) && (!Number.isFinite(b) || a > b) ? item : best;
  }, undefined);

  if (!m) {
    return <div className="ss-home" ref={landingRef} data-screen="home" />;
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

  const rows: MenuRow[] = [
    { key: "start", tone: "hero", zh: "开始冒险", en: "Start adventure", run: () => go("/setup") },
    {
      key: "continue",
      tone: "action",
      zh: "继续上一次的旅程",
      // 英文只留一个词：这一行的中文已经够长，行尾小字再长会把标签挤掉
      en: "Continue",
      title: last?.name,
      disabled: !last,
      run: () => {
        if (!last) return;
        // 直接开最近那一局的当前进度；幕布先盖住换屏那一帧（和生成完进游戏同一条路）。
        void curtain.cover().then(() => navigate(`/session/${encodeURIComponent(last.id)}/route`, { state: { loadJourney: true } }));
      },
    },
    { key: "load", tone: "action", zh: "读取旅程", en: "Load journey", run: () => navigate("/saves", { state: { saveFrom: "/home" } }), disabled: !canLoad },
    { key: "history", tone: "row", zh: "更新日志", en: "Patch notes", run: () => setPage("history") },
    { key: "languages", tone: "row", zh: "语言", en: "Language", run: () => setPage("languages") },
    { key: "credits", tone: "row", zh: "制作", en: "Credits", run: () => setPage("credits") },
    { key: "settings", tone: "row", zh: "设置", en: "Settings", run: () => go("/settings") },
    // 网页版开独立标签页；WebView2 外壳里没有标签页，交给外壳用系统浏览器打开
    {
      key: "wiki",
      tone: "row",
      zh: inWebViewShell() ? "在浏览器中打开资料库" : "在新标签页打开资料库",
      en: inWebViewShell() ? "Open wiki in browser" : "Open wiki in a new tab",
      run: () => void openWiki(),
    },
    { key: "quit", tone: "danger", zh: "退出", en: "Exit", run: () => quitApplication(() => showNotice(
      local("此标签页无法由网页自动关闭，请使用浏览器的关闭标签页按钮。", "This tab cannot close itself. Close it using your browser."),
      local("退出", "Exit"),
    )) },
  ];

  return (
    <div className="ss-home" ref={landingRef} data-screen="home" style={{ opacity }}>
      {/* 整屏包在 HUD Provider 里（按钮与控制台都是 src/ui/hud 的控件）；effects=false 时关掉全部动画 */}
      <HudProvider className="ss-home__mh" motion={effects ? "full" : "off"}>
        {/* BridgeWindow.xaml:274-276 —— 三层背景 */}
        <AssetImage path="theme/Blizzard/ui_screens_zeratul_prologue_starfield_generic_diff.png" className="ss-home__bg ss-home__bg--drift" fit="cover" />
        <AssetImage path="theme/Blizzard/ui_screens_multiplayer_bg_nebula01.png" className="ss-home__bg ss-home__bg--drift" fit="cover" style={{ opacity: 0.45 }} />
        <AssetImage path="theme/Blizzard/mainmenustars.png" className="ss-home__bg" fit="cover" style={{ opacity: 0.95 }} />

        {/* BridgeWindow.xaml:277-281 SkyObjects */}
        <div className="ss-home__sky">
          <div
            className="ss-home__orbit"
            style={{
              width: m.orbitFar.width,
              height: m.orbitFar.height,
              left: m.orbitFar.left,
              top: m.orbitFar.top,
              ["--_o" as string]: "color-mix(in srgb, var(--_a) 20%, transparent)",
            }}
          />
          <div
            className="ss-home__orbit"
            style={{
              width: m.orbitNear.width,
              height: m.orbitNear.height,
              left: m.orbitNear.left,
              top: m.orbitNear.top,
              ["--_o" as string]: "color-mix(in srgb, var(--_a) 16%, transparent)",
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
           * BridgeWindow.xaml:280 —— World：OrbitPlanet。原版是 3D 球体 + 两盏灯（OrbitPlanet.cs:13/27-29）：
           * 环境光 rgb(21,27,37) + 方向光 rgb(151,182,212)，方向 (.82,-.48,.57)，所以球面大部分是暗的，
           * 只有朝光一侧有一道亮边。这里用三层近似：底色球 + 压暗并做明暗交界的贴图 + 外发光环。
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
              style={{ width: "100%", height: "100%", filter: "brightness(0.42) saturate(0.85) contrast(1.06)" }}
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
            {/* 朝光侧的高光边 */}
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

        <div className="ss-home__scrim" />
        <div className="ss-home__frame" aria-hidden="true" />

        {/* BridgeWindow.xaml:282-302 HomeLayout */}
        <div
          className="ss-home__layout"
          style={{ left: m.layout.left, top: m.layout.top, right: m.layout.right, bottom: m.layout.bottom }}
        >
          <div className="ss-home__brand" style={{ width: m.titleWidth }}>
            {/* BridgeWindow.xaml:284 —— TitleArt：扫光用标题图自身做遮罩 */}
            <div className="ss-home__title" style={{ ["--_art" as string]: `url("${pub(TITLE_ART)}")` }}>
              <AssetImage
                path={TITLE_ART}
                alt="星际争霸：杀戮之星际尖塔"
                fit="contain"
                className="ss-home__title-art"
                style={{ width: "100%", height: m.titleHeight }}
              />
            </div>
            {/* BridgeWindow.xaml:285 / HomeMenu.cs:44 */}
            <div className="ss-home__subtitle" style={{ fontSize: m.subtitle.fontSize, marginTop: m.subtitle.marginTop }}>
              <span>{local("向新的星区进发", "A new frontier awaits")}</span>
            </div>
          </div>

          {/* BridgeWindow.xaml:287-290 / HomeMenu.cs:45-46 —— 八行命令 */}
          <div className="ss-home__menu" style={{ width: m.menu.width, marginTop: m.menu.top }} ref={menuRef}>
            {rows.map((row, index) => {
              const hero = row.tone === "hero";
              const action = row.tone === "action";
              const height = hero ? m.menu.heroHeight : action ? m.menu.actionHeight : m.menu.rowHeight;
              const fontSize = hero ? m.menu.heroFontSize : action ? m.menu.actionFontSize : m.menu.rowFontSize;
              // 次按钮之后、退出之前各留一段分组间距，其余是行距
              const gap = index === 0 ? 0 : row.tone === "danger" || (rows[index - 1].tone === "action" && row.tone !== "action") ? m.menu.sectionGap : m.menu.gap;
              return (
                <HudButton
                  key={row.key}
                  tone={row.tone}
                  index={hero ? undefined : String(index).padStart(2, "0")}
                  sub={english ? row.zh : row.en}
                  title={row.title}
                  arrow
                  {...menu(row.run)}
                  disabled={row.disabled}
                  style={{
                    ["--_h" as string]: `${height}px`,
                    ["--_fs" as string]: `${fontSize}px`,
                    ["--_mt" as string]: `${gap}px`,
                    ["--_i" as string]: index,
                  }}
                >
                  {english ? row.en : row.zh}
                </HudButton>
              );
            })}
          </div>

          {/* BridgeWindow.xaml:291-299 HomeConsole */}
          {page !== "home" && (
            <HudFrame
              className="ss-home-console"
              style={{ height: m.consoleHeight }}
              title={pageTitle}
              meta={version ? `v${version}` : undefined}
            >
              <div
                className="ss-home-console__body"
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
                      <div className="ss-home-console__text">{changelogText(changelogRows, english)}</div>
                    ) : (
                      // 基线 HomeMenu.cs:118-120：文件在、内容为空 → 正文就是空白（本作真实数据确实是 []）。
                      // 缺文件的情形在 loadChangelog 里登记缺口，这里不再自造说明文字。
                      <div className="ss-home-console__text" />
                    ))}
                  {page === "credits" && (
                    <div>
                      {CREDITS.map((entry, index) => (
                        <div key={entry.nameEn}>
                          {index > 0 && <div className="ss-home-console__gap" style={{ fontSize: bodySize }}>{"\n\n"}</div>}
                          <div
                            style={{
                              fontSize: entry.lead ? bodySize + 3.5 : bodySize + 2,
                              fontWeight: entry.lead ? 700 : 600,
                              color: entry.lead ? "#f6d27a" : "#7ae2ff",
                            }}
                          >
                            {english ? entry.nameEn : entry.name}
                          </div>
                          <div style={{ fontSize: bodySize, color: "#dce7f4" }}>{english ? entry.descEn : entry.desc}</div>
                        </div>
                      ))}
                    </div>
                  )}
                  {page === "languages" && (
                    <div>
                      <div className="ss-home-console__text">{local("主菜单语言", "Main menu language")}</div>
                      <div className="ss-home-console__options">
                        {/* HomeMenu.cs:106/155 —— 选项按钮 MinWidth 145，当前语言带 ✓ */}
                        <HudButton
                          tone={english ? "action" : "hero"}
                          block={false}
                          className="ss-home-console__option"
                          {...menu(() => pickLanguage(false))}
                        >
                          {english ? "" : "✓  "}简体中文
                        </HudButton>
                        <HudButton
                          tone={english ? "hero" : "action"}
                          block={false}
                          className="ss-home-console__option"
                          {...menu(() => pickLanguage(true))}
                        >
                          {english ? "✓  " : ""}English
                        </HudButton>
                      </div>
                    </div>
                  )}
                </div>
                {/* BridgeWindow.xaml:295 / HomeMenu.cs:48 */}
                <MenuLink className="ss-home-console__back" {...menu(() => setPage("home"))}>
                  {local("‹  返回主菜单", "‹  Back to menu")}
                </MenuLink>
            </HudFrame>
          )}
        </div>

        {version && <div className="ss-home__foot">v{version}</div>}
      </HudProvider>
    </div>
  );
}
