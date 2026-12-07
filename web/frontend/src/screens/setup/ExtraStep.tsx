import { useId } from "react";
import { useLang } from "../../i18n";
import { GAME_SPEEDS } from "./types";
import type { GameSpeed, SetupDraft } from "./types";
import "./extra-step.css";

/**
 * 额外设置 —— Kivy「Slay Settings」页里的 Additional Settings 段。
 *
 * Kivy 里难度设定 / 额外设置 / 开发者选项三段首尾相接排在同一个滚动页
 * （slay_theme.py:504-516：combined 间距 14，每段 = section_heading(30) + panel(GridLayout)），
 * 每段网格 padding/spacing = dp(14)、行高 dp(76)，列数按页宽 1400/720 分 3/2/1（:511-514）。
 * 这里只搬「额外设置」这一段，页面外壳（滚动、页脚按钮）留给调用方。
 *
 * 字段顺序照 add_field(..., "extra") 的插入次序：固定三族工人祝福 → 战争迷雾 →
 * Extra Shop Slots → Start with Spear of Adun → Start with Kerrigan。
 * Game Speed 在 Kivy 属于 difficulty 组（slay_launcher.py:1440），本页任务要求一并搬来，放在末尾。
 *
 * 文案照抄 Kivy：后三项与 Game Speed 在源码里只有英文（无 tr），中英两种语言都显示原文。
 * 两个勾选行的行内说明是 Kivy 那段 Label 的字面量（:1414、:1420）。
 *
 * 未落地：Kivy 的 extra 组还有 supply/signal 开关、开局三兵、显示后续大层、补给点/情报点数量、
 * 启用消耗品/遗物、全物品解锁、允许商店刷新（slay_run_options.setup_controls），
 * SetupDraft / RunRequest 里没有对应字段，不在这里伪造 UI。
 */
export function ExtraStep({ draft, patch }: { draft: SetupDraft; patch: (value: Partial<SetupDraft>) => void }) {
  const lang = useLang();
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  const id = useId();
  const heading = L("额外设置", "Additional Settings");
  // section_heading：ASCII 标题用 SC2Display 16px，其余 18px（slay_theme.py:50-58）。
  const ascii = /^[\x00-\x7F]*$/.test(heading);
  // make_spinner 的 no/yes 两档（slay_launcher.py:1369）：中文「否/是」，英文 No/Yes。
  const yesNo = [
    { value: "no", label: L("否", "No") },
    { value: "yes", label: L("是", "Yes") },
  ];

  return (
    <section className="extra-step" aria-labelledby={`${id}-heading`}>
      <h2 id={`${id}-heading`} className={`sc2-heading${ascii ? " sc2-heading--ascii" : ""}`}>
        {heading}
      </h2>
      <div className="sc2-panel extra-step__grid">
        {/* 固定三族工人祝福（slay_launcher.py:1411-1415）：CheckBox 宽 30 + 说明 13px */}
        <div className="extra-step__field">
          <span className="extra-step__label">{L("固定三族工人祝福", "Always Enable Multi-Class")}</span>
          <label className="extra-step__check">
            <input
              type="checkbox"
              checked={draft.alwaysMultiClass}
              onChange={(event) => patch({ alwaysMultiClass: event.target.checked })}
            />
            <span className="extra-step__checkLabel">
              {L("每关额外获得1个SCV、工蜂和探机", "Start each mission with an extra SCV, Drone and Probe")}
            </span>
          </label>
        </div>

        {/* 战争迷雾（:1417-1428）：无尽模式整行从表单移除，其余模式常驻。 */}
        {draft.mode === "endless" ? null : (
          <div className="extra-step__field">
            <span className="extra-step__label">{L("战争迷雾", "Fog of War")}</span>
            <label className="extra-step__check">
              <input
                type="checkbox"
                checked={draft.fogOfWar}
                onChange={(event) => patch({ fogOfWar: event.target.checked })}
              />
              <span className="extra-step__checkLabel">
                {L("只显示后面两层的任务详情", "Reveal mission details only two floors ahead")}
              </span>
            </label>
          </div>
        )}

        {/* Extra Shop Slots（:1368、:1449）：Spinner 四档 0-3，默认 0。 */}
        <label className="extra-step__field">
          <span className="extra-step__label">Extra Shop Slots</span>
          <select
            className="sc2-field extra-step__control"
            value={draft.extraShopSlots}
            onChange={(event) => patch({ extraShopSlots: event.target.value })}
          >
            {["0", "1", "2", "3"].map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </select>
        </label>

        {/* Start with Spear of Adun（:1370、:1450）：no/yes，默认 no。 */}
        <label className="extra-step__field">
          <span className="extra-step__label">Start with Spear of Adun</span>
          <select
            className="sc2-field extra-step__control"
            value={draft.startWithSpear ? "yes" : "no"}
            onChange={(event) => patch({ startWithSpear: event.target.value === "yes" })}
          >
            {yesNo.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>

        {/* Start with Kerrigan（:1371、:1451）：大小写与 Kivy 一致。 */}
        <label className="extra-step__field">
          <span className="extra-step__label">Start with Kerrigan</span>
          <select
            className="sc2-field extra-step__control"
            value={draft.startWithKerrigan ? "yes" : "no"}
            onChange={(event) => patch({ startWithKerrigan: event.target.value === "yes" })}
          >
            {yesNo.map((option) => (
              <option key={option.value} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>

        {/* Game Speed（:1357-1361、:1440）：六档，默认 faster；标签是 Kivy 的英文档位。 */}
        <label className="extra-step__field">
          <span className="extra-step__label">Game Speed</span>
          <select
            className="sc2-field extra-step__control"
            value={draft.gameSpeed}
            onChange={(event) => patch({ gameSpeed: event.target.value as GameSpeed })}
          >
            {GAME_SPEEDS.map((speed) => (
              <option key={speed.key} value={speed.key}>{speed.label}</option>
            ))}
          </select>
        </label>
      </div>
    </section>
  );
}
