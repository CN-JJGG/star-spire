import { useState, type ReactNode } from "react";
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
 * 星球缩略图高 160、任务名 27/45、英文名 12/20、胶囊行 58、难度 12/24、
 * 军费行 48（有其他调整时 66；数字 25、说明 12）、页签高 44 / 间距 14、
 * 页脚高 44 / 间距 10、卡片内边距 11 / 间距 10 / 图标 34 / 标题 13 / 状态 13 / 说明 12、
 * 分组标题 16 / 高 30。文案照抄：「返回航线」「开始任务」「本关因子」「本关祝福」
 * 「已拥有遗物」「物资」「检查点奖励：」「主要目标」「次要目标」「精通/挑战目标」等。
 * 外壳：全屏遮罩 / Esc / 点遮罩关闭由集成方的 ui/Sheet 提供，本组件只画弹窗本体。
 * 这里与 Kivy 不等价（docs/parity.md 替代表）：
 * - 旋转星球是自写 GLSL 球体（rotating_planet），这里换成 CSS 球体 + 旋转高光；
 * - 面板底纹、1px 分隔线、左侧色条在 Kivy 是 canvas Color+Line+Rectangle，这里是 CSS；
 * - 页签原本靠自绘按钮（action 的 paint），这里用 :hover + 底部高亮。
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
  // pop.slay_launch_requested：一份简报只放行一次「开始任务」。
  const [launchedFor, setLaunchedFor] = useState<number | null>(null);

  if (!frame) return null;

  const launched = launchedFor === frame.mission;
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
    if (launched) return;
    setLaunchedFor(frame.mission);
    // 关窗交给后端的 launch 帧（store 收到 launch 才清面板）：Kivy 也只置 slay_launch_requested，
    // 等 launch() 回调才 dismiss（slay_mission_briefing.py:350）——被拒时简报要留在原地。
    send({ action: "launch", mission: frame.mission, windowed: false });
  };

  const skip = () => {
    send({ action: "skip_battle", mission: frame.mission, floorToken: frame.floorToken ?? 0 });
    closePanel("briefing");
  };

  return (
    <div className="story-frame">
      <div className="story-modal story-modal--brief">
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
            <div className="slay-scroll brief__content" id="briefing-panel" role="tabpanel">{tabBody(tab, frame)}</div>
            {preview ? (
              <p className="brief__preview">{t("story.brief.preview")}</p>
            ) : null}
            <div className="brief__footer">
              <Button className="brief__back" onClick={() => closePanel("briefing")}>{t("story.brief.back")}</Button>
              {frame.canSkip ? (
                <Button className="brief__skip" onClick={skip} disabled={launched}>{t("story.brief.skip")}</Button>
              ) : null}
              {/* 练习模式（actions/practice.py）：抄一份临时 run 目录重打这一关，不推进旅程。
                  Kivy 没有这个入口 —— 那边的 --developer-play 只由 slay_free_select.play_copy 起。 */}
              {preview ? null : (
                <Button
                  className="brief__practice"
                  onClick={() => send({ action: "practice", mission: frame.mission, windowed: false })}
                >
                  练习模式
                </Button>
              )}
              {/* preview 帧的 canSkip 恒为 false，launch 也会被 battle.py:132-134 拒，按钮留着就是死键。 */}
              {preview ? null : (
                <Button variant="primary" className="brief__start" onClick={start} disabled={launched}>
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
      const intro = frame.briefingText ?? "";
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
      return (
        <>
          {/* 战役简介正文：session.py 发 briefingText（Kivy 只在 setup 页与主菜单前言显示这一段，
              slay_launcher.py:951 / slay_home.py:230）；web 的简报正文区就是这里，放在默认页顶部。 */}
          {intro ? (
            <section>
              <Heading title={t("story.brief.intro")} />
              <p className="brief__intro"><Rich text={intro} /></p>
            </section>
          ) : null}
          {list}
        </>
      );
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
                  status={done ? t("story.brief.done") : t("story.brief.undone")}
                  tone={done ? "ok" : undefined}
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

function Heading({ title, count }: { title: string; count?: number }) {
  return (
    <h3 className="brief__heading">
      {title}
      {count === undefined ? null : <span className="brief__count">{count}</span>}
    </h3>
  );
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

/** rotating_planet() 的替身：Kivy 用 GLSL 球体，这里把 planet_source 的贴图铺在 CSS 球面上。 */
function Planet({ src }: { src: string }) {
  return (
    <div className="planet" aria-hidden="true">
      <span className="planet__orbit planet__orbit--inner" />
      <span className="planet__orbit planet__orbit--outer" />
      <span className="planet__disc" style={{ backgroundImage: `url(${src})` }}>
        <span className="planet__rock" />
      </span>
    </div>
  );
}
