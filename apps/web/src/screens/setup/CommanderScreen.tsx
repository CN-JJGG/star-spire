import { highlightDescription } from "../../ui/textHighlights";
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import lobbyJson from "../../data/lobby-catalog.json";
import { useCommanderStage } from "../../stage3d/CommanderStageProvider";
import {
  AssetImage,
  HudButton,
  HudDataList,
  HudDossier,
  HudPanel,
  HudPortrait,
  HudProvider,
  HudTabBar,
  HudTile,
  HudTooltip,
  openExternal,
  type HudTabItem,
} from "../../ui";
import { ACCENT, accentOf, BIO, COMING_SOON_LABEL, isChainLocked, isComingSoon, isPreviewOnly, lockHint, PREVIEW_NOTE, PREVIEW_URL, selectionLabel, type Officer } from "./data";
import "./setup.css";

/**
 * 选指挥官页。行为照 CommanderLobby.cs（选人 / 三页签 / 开始 / 页内浮窗），视觉是 HUD 控件那一套：
 * 整屏按 1120×746 设计稿等比缩放，主题色 = 所选指挥官的强调色（写进 --ss-home-accent）。
 *
 * 画布取窗口换算回设计稿的宽高（不是固定 1120×746），所以宽屏多出来的宽度归舞台、
 * 高屏多出来的高度归左下信息块上方的留白；本文件里的像素都是设计稿坐标。
 */
export type SetupTab = "info" | "units" | "supplies";

const DESIGN_W = 1120;
const DESIGN_H = 746;
/** 顶栏高（设计稿坐标）。 */
const BAR_H = 56;
/** 左下信息块离窗口左缘 / 底边的距离。 */
const INSET = 36;
const BOTTOM = 28;
const BLOCK_MIN_W = 500;
const BLOCK_MAX_W = 640;
/** 名册区离顶栏的距离，以及它与左下信息块之间的最小间距。 */
const TOP_GAP = 22;
const GROUP_GAP = 14;
/** 名册区（提示 / 名册 / 名字）占掉的高度。 */
const TOP_H = 134;
/** 左下信息块里除信息面板外各行的合计高度（页签 / 按钮）。 */
const BLOCK_FIXED_H = 90;
/** 未解锁 / 开发中指挥官的「抢先预览」条占掉的高度（面板要让出这一条）。 */
const PREVIEW_H = 68;
/** 名册下方常驻的「解锁方式」数据行占掉的高度（只显示当前选中的那一位，一行）。 */
const UNLOCK_H = 36;
function layoutMetrics() {
  const w = window.innerWidth;
  const h = window.innerHeight;
  const scale = Math.min(w / DESIGN_W, h / DESIGN_H);
  const width = w / scale;
  const height = h / scale;
  const blockWidth = Math.min(BLOCK_MAX_W, Math.max(BLOCK_MIN_W, width * 0.4));
  /** 信息面板按内容收高；内容比「名册区与开始按钮之间放得下的」还多时才在面板里滚动。 */
  const panelMax = Math.max(200, height - BAR_H - TOP_GAP - TOP_H - GROUP_GAP - BOTTOM - BLOCK_FIXED_H);
  const stageLeft = INSET + blockWidth + 20;
  // 舞台占满整屏高度（不再让出顶栏）：取景按容器宽高算，画布越矮模型越容易被上下裁掉
  return { scale, width, height, blockWidth, panelMax, stageLeft };
}

function useLayoutMetrics() {
  const [m, setM] = useState(layoutMetrics);
  useEffect(() => {
    const fit = () => setM(layoutMetrics());
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, []);
  return m;
}

const TABS: HudTabItem<SetupTab>[] = [
  { value: "info", label: "信息", sub: "Bio" },
  { value: "units", label: "单位池", sub: "Units" },
  { value: "supplies", label: "初始军备", sub: "Supply" },
];

export function CommanderScreen({
  officer,
  officers,
  tab,
  player,
  avatar,
  modeLabel,
  difficultyLabel,
  hint,
  canStart,
  abathurUnlocked,
  stukovUnlocked = false,
  dehakaUnlocked = false,
  cleared = [],
  busy,
  onSelect,
  onTab,
  onBack,
  onProfile,
  onMode,
  nightmare, onNightmare, onDifficulty,
  onStart,
  children,
}: {
  officer: Officer | undefined;
  officers: Officer[];
  tab: SetupTab;
  /** 右上角显示的名字（index.tsx 已按「玩家名，否则指挥官名」算好）。 */
  player: string;
  /** 本次旅程草稿的头像标识。 */
  avatar: string;
  modeLabel: string;
  difficultyLabel: string;
  hint: string;
  canStart: boolean;
  abathurUnlocked: boolean;
  stukovUnlocked?: boolean;
  dehakaUnlocked?: boolean;
  /** 已通关一周目的主线指挥官（解锁链依据）。 */
  cleared?: string[];
  busy: boolean;
  onSelect: (o: Officer) => void;
  onTab: (t: SetupTab) => void;
  onBack: () => void;
  onProfile: () => void;
  onMode: () => void;
  nightmare?: boolean;
  onNightmare?: () => void;
  onDifficulty: () => void;
  onStart: () => void;
  /** 页内浮窗（模式 / 难度 / 玩家资料）。 */
  children?: ReactNode;
}) {
  const { scale, width, height, blockWidth, panelMax, stageLeft } = useLayoutMetrics();
  const accent = ACCENT[officer?.Id ?? ""] ?? [92, 184, 255];
  const theme = accentOf(officer?.Id ?? "");

  const preview = officer ? isPreviewOnly(officer.Id, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared) : false;
  const comingSoon = officer ? isComingSoon(officer.Id, stukovUnlocked, abathurUnlocked, dehakaUnlocked) : false;
  const lockedHint = officer ? lockHint(officer.Id, cleared) : "";
  /** 当前选中的指挥官若还没解锁，就在名册下方只显示这一位的解锁方式（常驻，不靠悬停）。 */
  const lockedOfficer = officer && isChainLocked(officer.Id, cleared) ? officer : null;

  // 舞台由常驻宿主渲染（首页预热、选人页复用）：这里只把占位节点的视口矩形和当前角色交给它。
  const stage = useCommanderStage();
  const placeholder = useRef<HTMLDivElement>(null);
  const stageSelect = stage?.select;
  const stageSetRect = stage?.setRect;
  const officerId = officer?.Id;

  useEffect(() => {
    if (officerId && stageSelect) stageSelect(officerId);
  }, [stageSelect, officerId]);

  useLayoutEffect(() => {
    const el = placeholder.current;
    if (!el || !stageSetRect) return;
    const sync = () => {
      const r = el.getBoundingClientRect();
      stageSetRect({ left: r.left, top: r.top, width: r.width, height: r.height });
    };
    sync();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(sync);
    observer?.observe(el);
    window.addEventListener("resize", sync);
    // 换屏动效那一层（.ss-screen-enter）用 transform 把整屏下移并缩放，占位节点的视口矩形会跟着变，
    // 而 ResizeObserver 只看尺寸、不看 transform —— 动效结束时再量一次，否则舞台停在动效中途的位置。
    const frame = el.closest(".ss-screen-enter");
    const onEnd = (event: Event) => {
      if (event.target === frame) sync();
    };
    frame?.addEventListener("animationend", onEnd);
    const timer = window.setTimeout(sync, 400);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", sync);
      frame?.removeEventListener("animationend", onEnd);
      window.clearTimeout(timer);
      stageSetRect(null);
    };
  }, [stageSetRect, officerId]);

  /** 信息面板的高度跟着内容走；切页签时靠 CSS 过渡补间，而不是硬切。 */
  const sizer = useRef<HTMLDivElement>(null);
  const [panelHeight, setPanelHeight] = useState<number>();
  useLayoutEffect(() => {
    const el = sizer.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => setPanelHeight(el.offsetHeight);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <HudProvider
      className="ss-setup"
      data-screen="setup"
      style={{
        ["--ss-home-accent" as string]: theme.accent,
        ["--ss-scale" as string]: scale,
        ...(theme.ink ? { ["--ss-home-ink" as string]: theme.ink } : null),
      }}
    >
      {/* 背景星空挂在 [data-main] 上（常驻舞台宿主也在那里）：叠放次序 = 星空 0 < 舞台 1 < 整屏 UI 2。
          整屏 UI 由 .ss-screen-enter[data-screen-frame="setup"] 提到 2，舞台就不会再盖住介绍面板与页内浮窗。 */}
      {createPortal(
        <AssetImage path="theme/Blizzard/coop-lobby-camera.jpg" fit="cover" className="ss-setup__sky" style={{ width: "100%", height: "100%" }} />,
        document.querySelector("[data-main]") ?? document.body,
      )}
      {/* 3D 舞台的占位：常驻宿主（stage3d/CommanderStageProvider）按这个节点的视口矩形贴上来 */}
      <div
        ref={placeholder}
        className="ss-setup__stage"
        style={{ left: stageLeft * scale, top: 0, width: (width - stageLeft) * scale, height: height * scale }}
      >
      </div>

      <div className="ss-setup__canvas" style={{ width, height, transform: `scale(${scale})` }}>
        <header className="ss-setup__bar">
          <HudButton tone="action" block={false} style={{ ["--_h" as string]: "36px", ["--_min" as string]: "84px" }} onClick={onBack}>
            <span className="ss-setup__back-chevron" aria-hidden="true" />
            返回
          </HudButton>
          <div className="ss-setup__bar-title">
            <span className="ss-setup__bar-name">选择指挥官</span>
            <span className="ss-setup__bar-sub">Commander</span>
          </div>
          <div className="ss-setup__bar-rule" />
          <HudTooltip content="编辑玩家名称和头像">
            <HudButton tone="action" block={false} className="ss-setup__profile" style={{ ["--_h" as string]: "44px" }} onClick={onProfile} aria-label="编辑玩家资料">
              <AssetImage path={`assets/commanders/${avatar}_icon.png`} fit="cover" className="ss-setup__profile-avatar" style={{ width: 32, height: 32 }} />
              <span className="ss-setup__profile-text">
                <span className="ss-setup__profile-name">{player}</span>
                <span className="ss-setup__profile-sub">玩家资料</span>
              </span>
            </HudButton>
          </HudTooltip>
        </header>

        {/* 名册与当前指挥官：钉在顶栏下面，切页签时不跟着信息面板上下移动 */}
        <div className="ss-setup__top" style={{ left: INSET, width: blockWidth }}>
          <div className="ss-setup__hint">{stage?.failed ? "模型暂时无法播放。" : comingSoon ? `该指挥官${COMING_SOON_LABEL}。` : lockedHint || (officerId === "abathur" ? "进入旅程后，从星图底栏打开生物编辑器" : hint)}</div>

          <div className="ss-setup__roster" role="radiogroup" aria-label="指挥官">
            {officers.map((o) => {
              const coming = isComingSoon(o.Id, stukovUnlocked, abathurUnlocked, dehakaUnlocked);
              const chainLocked = !coming && isChainLocked(o.Id, cleared);
              const tip = chainLocked ? (
                <span className="ss-setup__tip">
                  <span>{selectionLabel(o, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared)}</span>
                  <span className="ss-setup__tip-cond">{lockHint(o.Id, cleared)}</span>
                </span>
              ) : (
                selectionLabel(o, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared)
              );
              return (
                <HudTooltip key={o.Id} content={tip}>
                  <HudPortrait
                    src={`assets/commanders/${o.Id}_icon.png`}
                    label={selectionLabel(o, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared)}
                    selected={o.Id === officer?.Id}
                    locked={isPreviewOnly(o.Id, stukovUnlocked, abathurUnlocked, dehakaUnlocked, cleared)}
                    accent={`rgb(${(ACCENT[o.Id] ?? accent).join(",")})`}
                    onClick={() => onSelect(o)}
                  />
                </HudTooltip>
              );
            })}
          </div>

          <div className="ss-setup__officer">
            <span className="ss-setup__officer-name">{officer?.Name ?? ""}</span>
            <span className="ss-setup__officer-race">{officer?.Race ?? ""}</span>
            {preview && <span className="ss-setup__tag">{comingSoon ? COMING_SOON_LABEL : "未解锁"}</span>}
          </div>

          {lockedOfficer && (
            <HudDataList
              className="ss-setup__unlock-list"
              aria-label="解锁方式"
              rows={[{ label: `${lockedOfficer.Name} · 未解锁`, value: lockHint(lockedOfficer.Id, cleared) }]}
            />
          )}
        </div>

        {/* 介绍页签 + 信息面板 + 开始按钮：贴左下角，面板按内容收高 */}
        <div className="ss-setup__block" style={{ left: INSET, width: blockWidth }}>
          <HudTabBar className="ss-setup__tabs" items={TABS} value={tab} onChange={onTab} />

          <HudPanel className="ss-setup__panel" style={{ height: panelHeight != null ? Math.min(panelHeight, panelMax - (preview ? PREVIEW_H : 0) - (lockedOfficer ? UNLOCK_H : 0)) : undefined }}>
            <div className="ss-setup__panel-scroll">
              <div className="ss-setup__panel-sizer" ref={sizer}>
                <div key={tab} className="ss-setup__panel-content">
                  {tab === "info" ? <InfoTab officer={officer} onTab={onTab} /> : <Catalog officer={officer} tab={tab} />}
                </div>
              </div>
            </div>
          </HudPanel>

          {preview && (
            <div className="ss-setup__preview">
              <HudButton
                tone="action"
                block={false}
                sub="Bilibili"
                arrow
                className="ss-setup__preview-btn"
                onClick={() => openExternal(PREVIEW_URL)}
              >
                抢先预览
              </HudButton>
              <div className="ss-setup__preview-note">
                <span>{PREVIEW_NOTE}</span>
                <button type="button" className="ss-setup__preview-link" onClick={() => openExternal(PREVIEW_URL)}>
                  跳转到：{PREVIEW_URL}
                </button>
              </div>
            </div>
          )}

          <div className="ss-setup__actions" data-nightmare-available={!!onNightmare}>
            <HudButton tone="hero" arrow disabled={!canStart || busy} onClick={onStart}>
              {comingSoon ? "暂未开放" : preview ? "未解锁" : "开始游戏"}
            </HudButton>
            <HudButton tone="action" arrow disabled={busy} onClick={onMode}>
              {modeLabel}
            </HudButton>
            <HudButton tone="action" sub={nightmare ? "锁定" : difficultyLabel.length > 2 ? undefined : "难度"} arrow={!nightmare} disabled={busy || nightmare} onClick={onDifficulty}>
              {difficultyLabel}
            </HudButton>
            {onNightmare && <HudTooltip content={
              <HudDossier name="七咒之梦魇" meta="锁定残酷" detail={[
                "1. 支援品最多保留 6 件，满额后再获得的支援品将直接作废。",
                "2. 关卡胜利军费锁定为 80%。",
                "3. 帝国领域的敌军攻击、护甲、生命与护盾提高 10%。边缘星区的敌军获得 3 攻 3 防，星灵领域起获得 5 攻 5 防。自边缘星区起，敌军护甲、生命与护盾提高 20%。",
                "4. 自边缘星区起，己方受到的伤害提高 50%。",
                "5. 科技奖励固定为二选一，且不会出现增加选项数的科技。",
                "6. 自边缘星区起，高危关卡有 30% 概率附带首领因子；首领关固定 2 个，虚空终章固定 3 个。",
                "7. 边缘星区的高危与首领关将提前承受星灵领域强度的虚空诅咒。",
              ].join("\n")} />
            }>
              <HudButton tone={nightmare ? "danger" : "action"} sub={nightmare ? "已启用" : "未启用"}
                aria-label="七咒之梦魇" aria-pressed={!!nightmare} disabled={busy} onClick={onNightmare}>
                七咒之梦魇
              </HudButton>
            </HudTooltip>}
          </div>
        </div>

        {children}
      </div>
    </HudProvider>
  );
}

/** 信息页：左阵营徽记 + 初始遗物入口，右简介与机制。 */
function InfoTab({ officer, onTab }: { officer: Officer | undefined; onTab: (t: SetupTab) => void }) {
  const bio = BIO[officer?.Id ?? ""];
  return (
    <div className="ss-setup__info">
      <div className="ss-setup__emblem">
        <div className="ss-setup__emblem-icons">
          <AssetImage path={`assets/commanders/race_${raceIcon(officer?.Id)}.png`} style={{ width: officer?.Id === "stukov" ? 62 : 78, height: officer?.Id === "stukov" ? 62 : 78 }} />
          {officer?.Id === "stukov" && <AssetImage path="assets/commanders/race_zerg.png" style={{ width: 46, height: 46 }} />}
        </div>
        <div className="ss-setup__emblem-race">{officer?.Race ?? ""}</div>
        {/* 遗物简介来自 commanders.json 的 Description（后端 slay_assets/adventure_gear_catalog.json 的 commander_* 遗物） */}
        <HudTooltip content={<HudDossier name={officer?.Relic ?? ""} detail={officer?.Description ?? ""} meta="初始遗物" />}>
          <HudTile
            className="ss-setup__relic"
            icon={`assets/${(officer?.RelicIcon ?? "").replace(/\\/g, "/")}`}
            label={`初始遗物 ${officer?.Relic ?? ""}`}
            text={
              <>
                <small>初始遗物</small>
                {officer?.Relic ?? ""}
              </>
            }
            onClick={() => onTab("supplies")}
          />
        </HudTooltip>
      </div>
      <div className="ss-setup__bio">
        <div className="ss-setup__bio-title">{bio?.[0] ?? ""}</div>
        <div className="ss-setup__bio-text">{bio?.[1] ?? ""}</div>
        <div className="ss-setup__bio-rule" />
        <div className="ss-setup__bio-sub">机制介绍</div>
        <div className="ss-setup__bio-mechanics">{highlightDescription(bio?.[2] ?? "")}</div>
      </div>
    </div>
  );
}

/** 单族名（stukov 是双族，图标并排）。 */
function raceIcon(id?: string) {
  if (!id) return "terran";
  return ["raynor", "mengsk", "stukov"].includes(id) ? "terran" : ["kerrigan", "dehaka", "abathur"].includes(id) ? "zerg" : "protoss";
}

/** 单位池 / 初始军备两页。 */
function Catalog({ officer, tab }: { officer: Officer | undefined; tab: "units" | "supplies" }) {
  const dossier = officer ? LOBBY[officer.Id] : undefined;
  if (!officer || !dossier) return <div className="ss-setup__empty">本指挥官没有专属军需品。</div>;

  const rows =
    tab === "units"
      ? dossier.Units
      : [
          ...dossier.StartingUnits.map((x) => ({ ...x, Group: "初始兵种" })),
          ...dossier.Defenses.map((x) => ({ ...x, Group: "初始建筑" })),
          { Name: officer.Relic, Group: "指挥官遗物", Icon: officer.RelicIcon, Detail: officer.Description },
        ];
  if (rows.length === 0) return <div className="ss-setup__empty">本指挥官没有专属军需品。</div>;

  const groups = new Map<string, typeof rows>();
  for (const row of rows) groups.set(row.Group, [...(groups.get(row.Group) ?? []), row]);

  return (
    <div className="ss-setup__catalog">
      {tab === "units" && dossier.Mechanic && <MechanicBanner id={officer.Id} mechanic={dossier.Mechanic} />}
      {[...groups].map(([groupId, entries]) => (
        <div className="ss-setup__group" key={groupId}>
          <div className="ss-setup__group-head">
            <span className="ss-setup__group-pip" />
            <span className="ss-setup__group-title">{groupId}</span>
            <span className="ss-setup__group-rule" />
          </div>
          <div className="ss-setup__tiles">
            {entries.map((entry) => (
              <HudTooltip key={entry.Name} content={<HudDossier name={entry.Name} detail={entry.Detail} meta={entry.Group} />}>
                <HudTile icon={`assets/${(entry.Icon ?? "").replace(/\\/g, "/")}`} label={entry.Name} text={tab === "supplies" ? entry.Name : undefined} />
              </HudTooltip>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}



/** 获取方式横幅。 */
function MechanicBanner({ id, mechanic }: { id: string; mechanic: string }) {
  const match = /每(?:累计|完成)\s*(\d+)\s*(场战斗胜利|个楼层)/.exec(mechanic);
  const headline =
    id === "dehaka"
      ? "商店购买 · 随商店刷新"
      : match
        ? match[2] === "个楼层"
          ? `楼层招募 · 每完成 ${match[1]} 层`
          : `战后招募 · 每胜 ${match[1]} 场`
        : mechanic.split("。")[0];
  const subline =
    id === "dehaka"
      ? "使用军费购买商店中出现的原始单位。"
      : id === "stukov"
        ? "每次从最多 3 个未拥有的基础单位中选 1 个。" + mechanic.split("。").slice(1).join("。")
        : match
          ? "从最多 3 个未拥有的单位中选择 1 个。单位池集齐后，改选已拥有单位的关联科技。"
          : mechanic.split("。").slice(1).join("。");
  return (
    <div className="ss-setup__banner">
      <span className="ss-setup__banner-rail" />
      <div className="ss-setup__banner-body">
        <div className="ss-setup__banner-top">
          <span className="ss-setup__banner-badge">获取方式</span>
          <span className="ss-setup__banner-head">{headline}</span>
        </div>
        {subline && <div className="ss-setup__banner-sub">{subline}</div>}
      </div>
    </div>
  );
}

/** Theme/lobby-catalog.json 的 Dossier。 */
interface CatalogEntry {
  Name: string;
  Group: string;
  Icon: string;
  Detail: string;
}
interface Dossier {
  Units: CatalogEntry[];
  StartingUnit: CatalogEntry;
  StartingUnits: CatalogEntry[];
  Defenses: CatalogEntry[];
  Mechanic: string;
}
const LOBBY = lobbyJson as unknown as Record<string, Dossier>;
