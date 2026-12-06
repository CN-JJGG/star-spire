import type { ReactNode } from "react";
import { Button } from "../../ui/Button";
import { Panel } from "../../ui/Panel";
import { Field, Toggle } from "../../ui/blocks";
import { t } from "../../i18n";
import { DIFFICULTY_KEY, PRESETS, PRESET_BADGES } from "./types";

/**
 * 旅程难度面板：slay_run_options.setup_controls 的 root（高 220、内边距 12、间距 5）。
 * 5 档滑杆 + 徽章（34×34，贴图 ui_glues_icons_gamemode_difficulty_*.png）+ 名称（字号 13）+ 说明（字号 13）。
 * 滑杆 / 自定义难度开关走 ui/blocks 的 Field / Toggle；档位按钮走 Button。
 * 这里与 Kivy 不等价：Kivy 把自定义难度的逐项参数放在「难度设定」下一页，这里由 children 折进本面板，
 * 所以「下一步可在难度设定页面逐项调整参数。」这句文案不再适用，改为指向下方的逐项参数。
 */
export function PresetPanel({ preset, onPreset, custom, onCustom, children }: {
  preset: number;
  onPreset: (index: number) => void;
  custom: boolean;
  onCustom: (value: boolean) => void;
  children?: ReactNode;
}) {
  const row = PRESETS[preset];
  return (
    <Panel className="setup__diff">
      <div className="setup__diff-head">
        <span className="setup__diff-title">{t("setup.difficulty.title")}</span>
        <Toggle className="setup__check" label={t("setup.difficulty.custom")} checked={custom} onChange={onCustom} />
      </div>

      <Field
        className="setup__slider"
        ariaLabel={t("setup.difficulty.slider")}
        type="range"
        min={0}
        max={PRESETS.length - 1}
        step={1}
        value={String(preset)}
        disabled={custom}
        onChange={(value) => onPreset(Number(value))}
      />

      <ol className="setup__stops">
        {PRESETS.map((stop, index) => (
          <li key={stop.id}>
            <Button
              type="button"
              className={`setup__stop${index === preset && !custom ? " is-active" : ""}`}
              disabled={custom}
              onClick={() => onPreset(index)}
            >
              <img
                className="setup__badge"
                src={`/assets/command/ui_glues_icons_gamemode_difficulty_${PRESET_BADGES[index]}.png`}
                alt=""
                draggable={false}
              />
              <span>{t(stop.label)}</span>
            </Button>
          </li>
        ))}
      </ol>

      <p className="setup__desc">
        {custom
          ? t("setup.difficulty.customNote")
          : `${t(row.label)}${t("setup.preset.colon")}${[
            `${t("setup.preset.difficulty")} ${t(DIFFICULTY_KEY[row.difficulty])}`,
            `${t("setup.preset.mutation")} ×${row.mutation_frequency}`,
            `${t("setup.preset.blessing")} ×${row.blessing_frequency}`,
            `${t("setup.preset.victory")} ×${row.victory_credit_reward_multiplier}`,
          ].join(" · ")}\n${[
            `${t("setup.preset.starting")} ${row.starting_credits}`,
            `${t("setup.preset.itemCredit")} ${row.item_credit_reward}`,
            t("setup.preset.speed"),
          ].join(" · ")}`}
      </p>
      {custom ? <div className="setup__custom">{children}</div> : null}
    </Panel>
  );
}
