import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import { Button } from "../../ui/Button";
import { go } from "../../ui/nav";
import { t, useLang } from "../../i18n";
import type { Key } from "../../i18n";
import { useSession } from "../../session/store";
import { assetUrl } from "../story/parts";
import { setDraft, useDraft } from "./draft";
import { COMMANDER_DETAIL } from "./commanderData";
import { stageVars } from "./commander-stage";
import { COMMANDERS, PORTRAIT_FRAMING, PREVIEW_COMMANDERS, RACE_KEY } from "./types";
import type { Commander, CommanderCard, RunRequest } from "./types";
import { requestFromDraft, validateRequest } from "./validate";
import "./commander.css";

/**
 * 选择指挥官（?screen=commander）—— Kivy slay_commander_ui.build_page 的 React 版。
 *
 * 视觉基元一律走 styles/sc2.css（panel/button/heading/field 逐条复刻 slay_theme.py）：
 * 面板 sc2-panel、按钮 sc2-btn、区段标题 sc2-heading、输入 sc2-field；尺寸按 Kivy 的
 * dp 原值（1dp = 1px），颜色只取 tokens.css 与 /commanders 的主色。
 *
 * 结构照 build_page 的 BoxLayout（slay_commander_ui.py:92-133）：
 *   root → 背景图 / 3D 舞台(或 PNG 后备) / shade → shell(padding 32,18,32,20, spacing 12)
 *   shell（源码从标题行开始，没有顶栏）→ main（左栏 55% + 右侧留给立绘）→ footer(50)
 *   左栏 → 标题行(34) → 头像行(82) → 名字(58) → info(padding 16 里一个滚动，details 间距 9)
 *   footer → 返回设置(150) → 弹性空白 → 确认指挥官 · 开始旅程(286, slay-primary)
 *
 * 数据：身份字段走 GET /commanders，详情走 commanderData.ts（后端 commander_detail）。
 * 与 Kivy 的差异：头衔与机制介绍两段是本屏补的（Kivy 无此字段），其余顺序照 select() 原样。
 */

/** 头衔：Kivy 只有 specialty（雷诺没有专属机制），这里按各自称号补一行。 */
const TITLES: Record<Commander, [string, string]> = {
  raynor: ["游骑兵指挥官", "Raiders Commander"],
  kerrigan: ["刀锋女王", "Queen of Blades"],
  artanis: ["星灵大主教", "Hierarch of the Daelaam"],
  mengsk: ["帝国元首", "Emperor of the Dominion"],
  stukov: ["感染舰队上将", "Infested Admiral"],
  dehaka: ["原始首领", "Primal Pack Leader"],
};

const LOCK_NOTE = "setup.error.previewCommander";

/**
 * 3D 舞台的宿主页：assets/Theme/Commanders/stage.html 只认 window.chrome.webview（原生 WebView2），
 * 网页里用同源 srcdoc iframe 提供宿主桥；base 指向 /stage，stage.js 的相对贴图/模型路径才不会跑偏。
 * stage.js 在 assets/ 下且被 gitignore，所以桥放在这里，不改外部资源。
 */
const stageHost = () => `<!doctype html><html><head><meta charset="utf-8"><base href="/stage/">
<style>html,body,canvas{margin:0;width:100%;height:100%;display:block;overflow:hidden;background:transparent}</style>
</head><body>
<canvas aria-label="${t("setup.stageLabel")}"></canvas>
<script>
window.chrome = window.chrome || {};
window.chrome.webview = {
  postMessage: (data) => window.parent.postMessage(data, "*"),
  addEventListener: (_type, fn) => window.addEventListener("message", (event) => fn(event)),
};
</script>
<script type="module">
import { start } from "/stage/stage.js";
try { start(document.querySelector("canvas"), window.chrome.webview); }
catch (error) { window.chrome.webview.postMessage({ type: "failed", error: String(error) }); }
</script>
</body></html>`;

export function CommanderScreen({ onSubmit }: { onSubmit: (request: RunRequest) => void }) {
  const lang = useLang();
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const draft = useDraft();
  const session = useSession();
  const [cards, setCards] = useState<Record<string, CommanderCard>>({});

  const [error, setError] = useState<Key | null>(null);
  const [model, setModel] = useState<string | null>(null);
  const frame = useRef<HTMLIFrameElement | null>(null);

  // 名册与旅程设置同一条只读通道（server.py 的 GET /commanders，不需要会话）。
  useEffect(() => {
    let live = true;
    const url = session.port ? `http://${location.hostname}:${session.port}/commanders` : "/commanders";
    fetch(url)
      .then((response) => (response.ok ? response.json() : { commanders: [] }))
      .then((data: { commanders?: CommanderCard[] }) => {
        if (live && Array.isArray(data.commanders)) {
          setCards(Object.fromEntries(data.commanders.map((card) => [card.id, card])));
        }
      })
      .catch(() => {});
    return () => { live = false; };
  }, [session.port]);

  // 右侧是 Theme/Commanders 的 three.js 舞台（assets/Theme/Commanders/stage.html，/stage 路由）。
  // iframe 内没有 chrome.webview，所以 stage.html 把宿主桥到了父窗口：这里只发 {type:'select'}。
  // 模型未就绪 / WebGL 不可用时保留 PNG 立绘做后备，不会白屏。
  const selectModel = (id: Commander) => {
    frame.current?.contentWindow?.postMessage({ type: "select", id, request: id }, "*");
  };
  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow) return;
      const data = event.data as { type?: string; id?: string };
      if (data?.type === "loaded" && typeof data.id === "string") setModel(data.id);
      if (data?.type === "failed") setModel(null);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, []);
  useEffect(() => {
    selectModel(draft.commander);
  }, [draft.commander]);

  const cid = draft.commander;
  const card = cards[cid];
  const detail = COMMANDER_DETAIL[cid];
  const accent = card?.accent ?? "var(--accent)";
  const framing = PORTRAIT_FRAMING[cid];
  const portrait = assetUrl(card?.portrait ?? `/assets/commanders/${cid}.png`);
  const background = assetUrl(card?.background);

  const locked = PREVIEW_COMMANDERS.includes(cid);

  const [unitName, unitIcon] = detail.startingUnit;
  const [relicTitle, relicIcon, relicDesc, relicQuality] = detail.startingRelic;
  const [forbiddenTitle, forbiddenCount] = detail.forbidden;
  const [consumablesTitle, consumablesCount, consumables] = detail.consumables;
  const supplyGroups = detail.supplies[3];
  const unitGroup = supplyGroups.find(([id]) => id === "units");
  const techGroup = supplyGroups.find(([id]) => id === "technology");
  const races = card?.races ?? [];
  const dual = races.length > 1;

  // 机制三条：全部来自 Kivy 页面的真实数字（遗物 / 军需品 / 消耗品）。
  const points = [
    L(`初始遗物 ${relicTitle} · ${relicQuality}`, `Starting relic: ${relicTitle} · ${relicQuality}`),
    L(
      `特色军需品 ${detail.supplies[1]} 项（单位与建筑 ${unitGroup?.[2] ?? 0} · 科技 ${techGroup?.[2] ?? 0}）`,
      `Signature supplies: ${detail.supplies[1]} (${unitGroup?.[2] ?? 0} units, ${techGroup?.[2] ?? 0} tech)`,
    ),
    consumablesCount
      ? L(`特色消耗品 ${consumablesCount} 项`, `Signature consumables: ${consumablesCount}`)
      : L(`禁用军需品 ${forbiddenCount} 项`, `Disabled supplies: ${forbiddenCount}`),
  ];

  const pick = (id: Commander) => {
    setDraft({ commander: id, commanderMode: true });
    setError(null);
  };

  // slay_commander_ui.py:132 的 launch：确认后交出去生成（预览指挥官仍由本地校验拦下）。
  const submit = () => {
    const request = requestFromDraft(draft);
    const message = validateRequest(request);
    setError(message);
    if (!message) onSubmit(request);
  };

  // slay_commander_ui.py:126-129：自定义难度且未载入预设 → 回难度设置，否则回旅程设置。
  // 本屏没有「载入预设」入口，所以 draft.custom 就等于「自定义且未载入预设」（同 index.tsx:156）；
  // 难度设定在本版是 setup 页里的一段而不是标签页，所以「回难度设置」= 回去并把它滚进视野（同 index.tsx:164）。
  const back = () => {
    go("setup");
    if (draft.custom) {
      requestAnimationFrame(() => document.querySelector(".diffstep")?.scrollIntoView({ block: "start", behavior: "smooth" }));
    }
  };


  const stageStyle = { "--portrait": `url("${portrait}")`, "--ratio": framing.ratio, "--face": framing.face } as CSSProperties;
  // 3D 舞台的取景：画布 16:9、底边贴窗底、中线 76% 宽（照 Kivy，实测值见 commander-stage.ts）。
  const modelStyle = stageVars(cid);

  return (
    <div className="cmdr" data-model={model ? "3d" : "poster"} data-model-id={model ?? ""} style={{ "--cmdr-accent": accent } as CSSProperties}>
      {background ? <div className="cmdr__bg" style={{ backgroundImage: `url("${background}")` }} aria-hidden="true" /> : null}
      <div className="cmdr__veil" aria-hidden="true" />
      <div className="cmdr__glow" aria-hidden="true" />
      <iframe
        ref={frame}
        className="cmdr__stage3d"
        style={modelStyle}
        srcDoc={stageHost()}
        title={L("指挥官模型", "Commander model")}
        tabIndex={-1}
        aria-hidden="true"
        onLoad={() => {
          setModel(null);
          selectModel(draft.commander);
        }}
      />
      {model ? null : <div className="cmdr__stage" style={stageStyle} aria-hidden="true" />}

      <div className="cmdr__shell">

      <div className="cmdr__main">
      <div className="cmdr__left">
      {/* heading_row（:92-94）：左栏第一项，标题 25 + 右侧「冒险模式」13 muted。 */}
      <div className="cmdr__head">
        <h1 className="cmdr__title">{L("选择指挥官", "Choose Commander")}</h1>
        <span className="cmdr__mode">{L("冒险模式", "Adventure")}</span>
      </div>

      {/* 头像行（:95-113）：边框色是每一项自己的 accents[cid]（:68），不是当前选中者的。 */}
      <div className="cmdr__roster" role="group" aria-label={L("指挥官", "Commanders")}>
        {COMMANDERS.map(({ key }) => {
          const row = cards[key];
          const selected = key === cid;
          const isLocked = PREVIEW_COMMANDERS.includes(key);
          const art = assetUrl(row?.icon ?? `/assets/commanders/${key}_icon.png`);
          return (
            <button
              key={key}
              type="button"
              className={`cmdr__pick${selected ? " is-selected" : ""}${isLocked ? " is-locked" : ""}`}
              aria-pressed={selected}
              style={{ "--pick-accent": row?.accent ?? "var(--accent)" } as CSSProperties}
              title={row ? `${row.name}${isLocked ? " · " + t(LOCK_NOTE) : ""}` : t(LOCK_NOTE)}
              onClick={() => pick(key)}
            >
              <img src={art ?? ""} alt={row?.name ?? key} />
              {isLocked ? <LockIcon /> : null}
            </button>
          );
        })}
      </div>

        <h2 className="cmdr__name">{card?.name ?? t(COMMANDERS.find((item) => item.key === cid)?.label ?? "setup.commander.raynor")}</h2>

        <div className="sc2-panel cmdr__panel slay-scroll">
          <div className="cmdr__details">
            {/* top（:213-226）：种族列与初始兵种列同一行，高 88、间距 20（双种族 40/60）。 */}
            <div className="cmdr__topRow" data-dual={dual ? "" : undefined}>
              <div className="cmdr__raceCol">
                <span className="cmdr__eyebrow">{card?.raceLabel ?? L("种族", "Race")}</span>
                <div className="cmdr__raceRow">
                  {races.map((race, index) => (
                    <span key={race} className="cmdr__race">
                      <img className="cmdr__raceArt" src={assetUrl(card?.raceIcons[index] ?? `/assets/commanders/race_${race}.png`) ?? ""} alt="" />
                      <b className="cmdr__raceName" style={{ color: accent }}>{t(RACE_KEY[race])}</b>
                    </span>
                  ))}
                </div>
              </div>
              <div className="cmdr__unitCol">
                <span className="cmdr__eyebrow">{detail.unitLabel}</span>
                <span className="cmdr__unitTile">
                  <img src={assetUrl(unitIcon) ?? ""} alt="" />
                  <b className="cmdr__unitName">{unitName}</b>
                </span>
              </div>
            </div>

            {/* section(初始遗物)（:236）→ 遗物行 42（:239-242）→ 说明（:243）。 */}
            <div className="cmdr__section"><span>{L("初始遗物", "Starting Relic")}</span></div>
            <div className="cmdr__relicRow">
              <img className="cmdr__relicIcon" src={assetUrl(relicIcon) ?? ""} alt="" />
              <div>
                <b className="cmdr__relicName">{relicTitle}</b>
                <small className="cmdr__relicQuality">{relicQuality}</small>
              </div>
            </div>
            <p className="cmdr__blurb">{relicDesc}</p>

            {/* 头衔与机制介绍：本屏补的两段（Kivy 没有这两个字段），接在遗物说明之后。 */}
            <div className="cmdr__text">
              <span className="cmdr__eyebrow">{L("头衔", "Title")}</span>
              <h3 className="cmdr__headline">{L(...TITLES[cid])}</h3>
              <h4 className="sc2-heading cmdr__subhead">{L("机制介绍", "Mechanics")}</h4>
              <ul className="cmdr__points">
                {points.map((point) => <li key={point}>{point}</li>)}
              </ul>
              {locked ? <p className="cmdr__lockNote">{t(LOCK_NOTE)}</p> : null}
            </div>

            {/* 禁用军需品（:247-249）：数量照 Kivy 接在 section 标题后面。 */}
            {forbiddenCount ? <div className="cmdr__section"><span>{forbiddenTitle}<em>{forbiddenCount}</em></span></div> : null}

            {/* 特色军需品（:252-260）：一个 section + 每组一句 16 的说明 + 46 的图标格。 */}
            <div className="cmdr__section"><span>{detail.supplies[0]}{detail.supplies[1] ? <em>{detail.supplies[1]}</em> : null}</span></div>
            {supplyGroups.length ? supplyGroups.map(([id, label, count, items]) => (
              <section key={id} className="cmdr__group">
                <p className="cmdr__para">{label}<em>{count}</em></p>
                <Tiles items={items} />
              </section>
            )) : <p className="cmdr__para">{detail.supplies[2]}</p>}

            {/* 特色消耗品（:262-264）。 */}
            {consumablesCount ? (
              <>
                <div className="cmdr__section"><span>{consumablesTitle}<em>{consumablesCount}</em></span></div>
                <Tiles items={consumables} />
              </>
            ) : null}
          </div>
        </div>
      </div>
      <div className="cmdr__spacer" aria-hidden="true" />
      </div>

      {/* 页脚（:125-133）：只有这两颗按钮 —— 返回设置(150) / 确认指挥官 · 开始旅程(286, 靠右)。 */}
      <footer className="cmdr__footer">
        <Button className="cmdr__back" onClick={back}>{L("返回设置", "Back to Settings")}</Button>
        <Button variant="primary" className="cmdr__start" onClick={submit}>{L("确认指挥官 · 开始旅程", "Confirm · Start Journey")}</Button>
        {error ? <p className="cmdr__error" role="alert">{t(error)}</p> : null}
      </footer>
      </div>
    </div>
  );
}


/** 军需品/消耗品图标：Kivy 的 SupplyIcon 就是 46x46 的 CommandButton。 */
function Tiles({ items }: { items: [string, string][] }) {
  return (
    <ul className="cmdr__tiles">
      {items.map(([name, icon]) => (
        <li key={name}>
          <span className="sc2-btn cmdr__tile" role="img" aria-label={name} title={name}>
            <img src={assetUrl(icon) ?? ""} alt="" loading="lazy" />
          </span>
        </li>
      ))}
    </ul>
  );
}

function LockIcon() {
  return (
    <svg className="cmdr__lock" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="5" y="10" width="14" height="11" rx="2" fill="currentColor" />
      <path d="M8 10V7a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" strokeWidth="2.2" />
    </svg>
  );
}
