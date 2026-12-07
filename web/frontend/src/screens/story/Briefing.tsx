import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { closePanel, useSession } from "../../session/store";
import { send } from "../../session/connect";
import { Button } from "../../ui/Button";
import { Tabs } from "../../ui/blocks";
import { t, useLang, type Key } from "../../i18n";
import { planetSource } from "../route/planets";
import { assetUrl, Rich, fill } from "./parts";
import type { BriefingFrame } from "./types";
import "./story.css";

/**
 * 任务简报 —— 移植 slay_mission_briefing.open_briefing（394 行）。
 * 照抄的数值：弹窗 min(1320,96%w)×min(900,94%h)；页头高 62、内边距 26·10、标题 19 + 英文 10；
 * 左栏 45%（内边距 28·24、间距 9）右栏 55%（内边距 25·24、间距 10、左轨 2px）；
 * 星球 side = min((w-48)·.82, h-55, 310)（:143）、任务名 27/45、英文名 12/20、胶囊行 58、
 * 难度 12/24、军费行 48（有其他调整时 66；数字 25、说明 12）、页签高 44 / 间距 14、
 * 页脚高 44 / 间距 10、卡片内边距 11 / 间距 10 / 图标 34 / 标题 13 / 状态 13 / 说明 12、
 * 分组标题 16 / 高 30；窄弹窗（< 850）两栏改上下排、左栏收到 170（:366-376）。
 * 文案照抄：「返回航线」「开始任务」「本关因子」「本关祝福」「已拥有遗物」「物资」
 * 「检查点奖励：」「主要目标」「次要目标」「精通/挑战目标」等。
 * 外壳：全屏遮罩 / Esc / 点遮罩关闭由集成方的 ui/Sheet 提供，本组件只画弹窗本体。
 * 这里与 Kivy 不等价（docs/parity.md 替代表）：
 * - 旋转星球是自写 GLSL 球体（rotating_planet），这里换成 CSS 球体 + 旋转高光（已记录的例外）；
 * - 弹窗底色是 panel(root, starfield, border=False)（:218）：贴图 tint .65 + base@.48 罩层，
 *   没有切角/描边/顶线，所以 story.css 里不用 .sc2-panel；
 * - 页签是 action(...,'tab') 那个变体（:208-209）：无填充无边框、底部 2px 下划线，
 *   骨架仍走 ui/blocks 的 Tabs（方向键 + aria）；
 * - 页脚比 Kivy 多「跳过战斗」「练习模式」两个按钮（帧里的 canSkip / actions/practice.py），
 *   多一条「先知视野预览」说明行（preview 帧），Kivy 的 open_briefing 都没有。
 * 星球贴图走 route/planets.ts（planet_source 的移植），名字取帧里的 world（session.py:168 的
 * info.mission_name）；equipment 的 kind/status/count 由 mission_model 发（slay_mission_briefing.py:66-79）。
 */

type Tab = "intel" | "equipment" | "events" | "checkpoints";

const TABS: { key: Tab; label: Key }[] = [
  { key: "intel", label: "story.brief.tab.intel" },
  { key: "equipment", label: "story.brief.tab.equipment" },
  { key: "events", label: "story.brief.tab.events" },
  { key: "checkpoints", label: "story.brief.tab.checkpoints" },
];

/** open_briefing 的难度表；认不出就原样显示（Kivy 走 tr(str(difficulty))）。 */
const DIFFICULTY: Record<string, Key> = {
  starter: "story.brief.difficulty.starter",
  easy: "story.brief.difficulty.easy",
  medium: "story.brief.difficulty.medium",
  hard: "story.brief.difficulty.hard",
  very_hard: "story.brief.difficulty.veryHard",
};

export function Briefing() {
  useLang(); // 订阅语言：setLang 之后本面板重渲染。
  const session = useSession();
  const frame = session.briefing as unknown as BriefingFrame | null;
  const [tab, setTab] = useState<Tab>("intel");
  // E5：Kivy 点「开始任务」立刻置 slay_launch_requested 并 disabled 按钮（slay_mission_briefing.py:343/:350-351）。
  // 这里同样在请求期间置灰，launch 帧（放行或拒绝）一到就解开 —— 被拒时按钮可再点，不会永久灰。
  const [asked, setAsked] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);

  // 弹窗每次新建、末行 show('intel')（slay_mission_briefing.py:392）：换关就回到「任务情报」。
  useEffect(() => { setTab("intel"); }, [frame?.mission]);
  // show() 末尾 scroll.scroll_y = 1（:329）：换页签也要回到顶部。
  useEffect(() => { if (contentRef.current) contentRef.current.scrollTop = 0; }, [tab]);
  // 这次请求有回话了（launch 帧到了）或换了关：解锁按钮。
  useEffect(() => { setAsked(false); }, [session.launchSeq, frame?.mission]);

  if (!frame) return null;

  // E5：启动中 = 帧里的 launch 已置位（accepted）或这次请求还没等到 launch 帧；被拒 accept=false 时
  // store 只清 launch、launchSeq 加一，上面那条 effect 解锁按钮 —— 既不重复发单，也不会永久灰。
  const launching = session.launch !== null;
  const busy = launching || asked;
  // preview 帧 = 先知视野预览（session.py:158-174 的 show_briefing(mid, preview=True)）。
  const preview = frame.preview === true;
  const credits = frame.credits;
  const rawDifficulty = frame.difficulty ?? "";
  const difficulty = rawDifficulty in DIFFICULTY ? t(DIFFICULTY[rawDifficulty]) : rawDifficulty;

  const breakdown: string[] = [];
  if (credits) {
    breakdown.push(fill(t("story.brief.baseCredits"), credits.base));
    breakdown.push(fill(t("story.brief.severityCredits"), credits.severity, credits.factor));
    if (credits.adjustment) {
      breakdown.push(fill(t("story.brief.adjustments"), (credits.adjustment > 0 ? "+" : "") + credits.adjustment));
    }
  }

  const start = () => {
    // E5：Kivy 先判 manager.launching / can_launch，再置 slay_launch_requested 并 disabled 按钮
    // （slay_mission_briefing.py:343-351）；关窗仍交给 launch 帧：accepted 才收起简报。
    if (busy) return;
    setAsked(true);
    send({ action: "launch", mission: frame.mission, windowed: false });
  };

  const skip = () => {
    send({ action: "skip_battle", mission: frame.mission, floorToken: frame.floorToken ?? 0 });
    closePanel("briefing");
  };

  return (
    <div className="story-frame">
      {/* panel(root, '…starfield…', border=False)（slay_mission_briefing.py:218）：贴图走 --panel-image，
           tint .65 + base@.48 罩层与「关掉切角/描边/顶线/颗粒」由 .sc2-panel--image + --borderless 画。 */}
      <div
        className="story-modal story-modal--brief sc2-panel sc2-panel--image sc2-panel--borderless"
        style={{ "--panel-image": 'url("/assets/ui_screens_zeratul_prologue_starfield_generic_diff.png")' } as CSSProperties}
      >
        <header className="brief__header">
          <span className="brief__brand">{t("story.brief.brand")}</span>
          <span className="brief__brand-en">Slay the StarCraft</span>
        </header>
        <div className="story-rule" />
        <div className="brief__body">
          <section className="brief__left">
            <p className="brief__location">
              {fill(t("story.brief.location"), frame.sector ?? t("story.brief.defaultRoute"), frame.floor ?? 0)}
            </p>
            <Planet src={planetSource(frame.world ?? frame.english ?? frame.title)} />
            <div className="story-rule" />
            <h2 className="brief__mission">{frame.title}</h2>
            <p className="brief__english">
              {frame.english && frame.english !== frame.title ? frame.english : ""}
            </p>
            <div className="brief__chips">
              <Chip value={frame.race ?? ""} title={t("story.brief.raceChip")} />
              <Chip value={frame.kind ?? t("story.brief.defaultKind")} title={t("story.brief.kindChip")} />
            </div>
          </section>

          <section className="brief__right">
            <p className="brief__difficulty">{fill(t("story.brief.difficulty"), difficulty)}</p>
            <div className="story-rule" />
            <div className={"brief__reward" + (credits?.adjustment ? " brief__reward--tall" : "")}>
              <div className="brief__money">
                <b>{frame.reward ?? 0}</b>
                <span>{t("story.brief.victoryCredits")}</span>
              </div>
              {breakdown.length ? <p className="brief__breakdown">{breakdown.join("\n")}</p> : null}
            </div>
            <div className="story-rule" />
            <Tabs
              horizontal
              className="brief__tabs"
              label={t("story.brief.tabsLabel")}
              panelId="briefing-panel"
              items={TABS.map((item) => ({ id: item.key, label: t(item.label) }))}
              active={tab}
              onChange={(id) => setTab(id as Tab)}
            />
            <div className="story-rule" />
            <div className="slay-scroll brief__content" id="briefing-panel" role="tabpanel" ref={contentRef}>{tabBody(tab, frame)}</div>
            {preview ? (
              <p className="brief__preview">{t("story.brief.preview")}</p>
            ) : null}
            <div className="brief__footer">
              <Button className="brief__back" onClick={() => closePanel("briefing")}>{t("story.brief.back")}</Button>
              {frame.canSkip ? (
                <Button className="brief__skip" onClick={skip} disabled={launching}>{t("story.brief.skip")}</Button>
              ) : null}
              {/* 练习模式（actions/practice.py）：抄一份临时 run 目录重打这一关，不推进旅程。
                  Kivy 没有这个入口 —— 那边的 --developer-play 只由 slay_free_select.play_copy 起。 */}
              {preview ? null : (
                <Button
                  className="brief__practice"
                  onClick={() => send({ action: "practice", mission: frame.mission, windowed: false })}
                >
                  {t("story.brief.practice")}
                </Button>
              )}
              {/* preview 帧的 canSkip 恒为 false，launch 也会被 battle.py:132-134 拒，按钮留着就是死键。 */}
              {preview ? null : (
                <Button variant="primary" className="brief__start" onClick={start} disabled={busy}>
                  {t("story.brief.start")}
                </Button>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

/** show(tab) 的四块内容。空列表照 Kivy 给一行占位文案。 */
function tabBody(tab: Tab, frame: BriefingFrame): ReactNode {
  switch (tab) {
    case "intel": {
      const factors = frame.factors ?? [];
      const groups: [Key, boolean][] = [["story.brief.mutations", false], ["story.brief.blessings", true]];
      const list = groups.map(([title, blessing]) => {
        const rows = factors.filter((row) => Boolean(row.blessing) === blessing);
        return (
          <section key={title}>
            <Heading title={t(title)} count={rows.length} />
            {rows.length === 0 ? <Row title={t("story.brief.none")} /> : rows.map((row, index) => (
              <Row
                key={index}
                title={row.name}
                description={row.description}
                icon={row.icon}
                status={blessing ? t("story.brief.blessing") : fill(t("story.brief.severity"), row.severity ?? 0)}
                tone={blessing ? "ok" : "danger"}
              />
            ))}
          </section>
        );
      });
      // 只有「本关因子 / 本关祝福」两块（slay_mission_briefing.py:297-303）。
      // 战役简介正文（帧里的 briefingText）是 setup 页与主菜单前言的内容（slay_launcher.py:951、
      // slay_home.py:230），Kivy 的简报页没有它 —— 不在这里再摊一次。
      return <>{list}</>;
    }
    case "equipment": {
      const gear = frame.equipment ?? [];
      // Kivy 分 relic:: / potion:: 两组；帧里没有 kind 时退化成一组，标题写明两块内容。
      const split = gear.some((row) => Boolean(row.kind));
      const groups: [Key, string][] = split
        ? [["story.brief.ownedRelics", "relic::"], ["story.brief.equipmentSupplies", "potion::"]]
        : [["story.brief.equipmentBoth", ""]];
      return groups.map(([title, prefix]) => {
        const rows = split ? gear.filter((row) => (row.kind ?? "") === prefix) : gear;
        return (
          <section key={title}>
            <Heading title={t(title)} count={rows.length} />
            {rows.length === 0 ? <Row title={t("story.brief.none")} /> : rows.map((row, index) => (
              <Row
                key={index}
                title={row.name}
                description={row.description}
                icon={row.icon}
                status={(row.status ?? "") + (row.count && row.count > 1 ? " ×" + row.count : "")}
              />
            ))}
          </section>
        );
      });
    }
    case "events": {
      const rows = frame.events ?? [];
      return (
        <section>
          <Heading title={t("story.brief.effects")} />
          {rows.length === 0
            ? <Row title={t("story.brief.noEffects")} />
            : rows.map((row, index) => (
              <Row
                key={index}
                title={row.name}
                description={row.description}
                status={row.status || t("story.brief.permanent")}
              />
            ))}
        </section>
      );
    }
    default: {
      const groups = frame.checkpoints ?? [];
      const titles: Key[] = ["story.brief.objective.main", "story.brief.objective.secondary", "story.brief.objective.mastery"];
      return titles.map((title, group) => {
        const rows = groups[group] ?? [];
        return (
          <section key={title}>
            <Heading title={t(title)} count={rows.length} />
            {rows.length === 0 ? <Row title={t("story.brief.noCheckpoints")} /> : rows.map((row, index) => {
              const done = Boolean(row.checked);
              return (
                <Row
                  key={index}
                  title={row.objective}
                  description={row.reward ? fill(t("story.brief.checkpointReward"), row.reward) : undefined}
                  // Kivy 的检查点行不带色条（slay_mission_briefing.py:326 只给标题/奖励/状态）
                  status={done ? t("story.brief.done") : t("story.brief.undone")}
                />
              );
            })}
          </section>
        );
      });
    }
  }
}

function Chip({ value, title }: { value: string; title: string }) {
  return (
    <div className="brief__chip">
      <b>{value}</b>
      <span>{title}</span>
    </div>
  );
}

/** heading()：标题 + '  ' + 数量写在同一个 16px accent 标签里（slay_mission_briefing.py:270-271/:299）。 */
function Heading({ title, count }: { title: string; count?: number }) {
  return <h3 className="brief__heading">{count === undefined ? title : `${title}  ${count}`}</h3>;
}

/** row()：左侧 2px 色条 + 34px 图标 + 标题 / 状态 / 说明。 */
function Row({ title, description, status, icon, tone }: {
  title: string;
  description?: string;
  status?: string;
  icon?: string;
  tone?: "ok" | "danger";
}) {
  const src = assetUrl(icon);
  return (
    <div className={"brief__row" + (tone ? " brief__row--" + tone : "")}>
      {src ? <img className="brief__ico" src={src} alt="" /> : null}
      <div className="brief__lines">
        <p className="brief__rowtitle">{title}</p>
        {status ? <p className="brief__rowstatus">{status}</p> : null}
        {description ? <p className="brief__rowdesc"><Rich text={description} /></p> : null}
      </div>
    </div>
  );
}

/**
 * rotating_planet() 的替身（slay_mission_briefing.py:96-163）：Kivy 用自写 GLSL 球体，
 * 这里把 planet_source 的贴图铺在 CSS 球面上。外框 .planet__scene 就是 Kivy 的 side
 * （:143 的 min((w-48)*.82, h-55, dp(310))），两条轨道按它的宽高算百分比。
 */
function Planet({ src }: { src: string }) {
  return (
    <div className="planet" aria-hidden="true">
      <div className="planet__scene">
        <span className="planet__orbit planet__orbit--inner" />
        <span className="planet__orbit planet__orbit--outer" />
        <span className="planet__disc" style={{ backgroundImage: `url(${src})` }}>
          <span className="planet__rock" />
        </span>
      </div>
    </div>
  );
}
