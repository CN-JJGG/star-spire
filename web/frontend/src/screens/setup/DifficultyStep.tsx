import { Fragment, useId } from "react";
import { t, useLang } from "../../i18n";
import { DIFFICULTIES, DIFFICULTY_KEY, GAME_SPEEDS } from "./types";
import type { Difficulty, GameSpeed, SetupDraft } from "./types";
import "./difficulty-step.css";

/**
 * 难度设定页（Kivy slay_theme.py:507-515 的 difficulty 分组）。
 *
 * 字段与顺序照抄 slay_launcher.py:1417-1429 的 add_field(..., "difficulty")；
 * 控件形态同理：档位走 make_spinner（:1299-1334），数值走 compact_text_input（:1209-1217）。
 * 逐层参数（act_* / *_quality / minimum_*）的 Kivy 控件入口已随客户端退役删除：
 * 字段名、范围与落点取 app/generate.py:82-88（mutation_quality/blessing_quality 0-5，
 * act_{mutations,blessings}_{1..4} 0-20），默认值取 Wiki 机制表:27 的 1/2/3/7 与 1/0/0/0。
 * 视觉基元全部来自 styles/sc2.css；尺寸是 Kivy 的 dp 原值（1dp = 1px）。
 */

/** types.ts 还缺的 10 个字段（见汇报）；键名与 app/generate.py:83 收的 custom 字段一一对应。 */
interface CustomTuning {
  mutationQuality: string;
  blessingQuality: string;
  actMutations1: string;
  actMutations2: string;
  actMutations3: string;
  actMutations4: string;
  actBlessings1: string;
  actBlessings2: string;
  actBlessings3: string;
  actBlessings4: string;
}

/** 默认值：slay_expedition.py:335-336 的 base_mut/base_bless 与 机制表:27 的各大层数字。 */
const TUNING_DEFAULTS: CustomTuning = {
  mutationQuality: "0",
  blessingQuality: "0",
  actMutations1: "1",
  actMutations2: "2",
  actMutations3: "3",
  actMutations4: "7",
  actBlessings1: "1",
  actBlessings2: "0",
  actBlessings3: "0",
  actBlessings4: "0",
};

/** slay_expedition.py:84 的 DIFFICULTY_ACT_TITLES：冒险模式四个大层的正式名字。 */
const ACTS = [
  { n: "1", zh: "帝国领域", en: "Imperial Dominion" },
  { n: "2", zh: "边缘星区", en: "Fringe Sector" },
  { n: "3", zh: "星灵之地", en: "Protoss Lands" },
  { n: "4", zh: "黑暗虚空", en: "Dark Void" },
] as const;

type CellProps = { label: string; disabled: boolean };

/** add_field 的单元格：标签 dp(22) + 控件 dp(34)，纵排间距 dp(4)（slay_launcher.py:1229-1239）。 */
function TextCell({ label, value, onChange, disabled, numeric = false, max }: CellProps & {
  value: string;
  onChange: (next: string) => void;
  /** Kivy 的 input_filter="int"（:1352、:1366）。 */
  numeric?: boolean;
  max?: number;
}) {
  const id = useId();
  return (
    <div className="diffstep__field">
      <label className="diffstep__label" htmlFor={id}>{label}</label>
      <input
        id={id}
        className="sc2-field diffstep__control"
        inputMode={numeric ? "numeric" : "decimal"}
        value={value}
        disabled={disabled}
        onChange={(event) => {
          const cleaned = event.target.value.replace(numeric ? /[^0-9]/g : /[^0-9.]/g, "");
          onChange(max !== undefined && cleaned !== "" ? String(Math.min(max, Number(cleaned))) : cleaned);
        }}
      />
    </div>
  );
}

/** make_spinner（:1299-1334）的 React 版：输入框外观 + 右侧下拉箭头。 */
function SelectCell({ label, value, options, onChange, disabled }: CellProps & {
  value: string;
  options: { value: string; label: string }[];
  onChange: (next: string) => void;
}) {
  const id = useId();
  return (
    <div className="diffstep__field">
      <label className="diffstep__label" htmlFor={id}>{label}</label>
      <span className="diffstep__selectWrap">
        <select
          id={id}
          className="sc2-field diffstep__control diffstep__select"
          value={value}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>
        <span className="diffstep__caret" aria-hidden="true">▾</span>
      </span>
    </div>
  );
}

export function DifficultyStep({ draft, patch }: {
  draft: SetupDraft;
  patch: (value: Partial<SetupDraft>) => void;
}) {
  const lang = useLang();
  const L = (zh: string, en: string) => (lang === "enUS" ? en : zh);
  // 逐层参数的字段还没进 types.ts：先在本地声明，按同一份草稿读写（键名与后端一致）。
  const tuning = draft as unknown as Partial<CustomTuning>;
  const setTuning = patch as unknown as (value: Partial<CustomTuning>) => void;
  const value = (key: keyof CustomTuning) => tuning[key] ?? TUNING_DEFAULTS[key];
  const set = (key: keyof CustomTuning, next: string) => setTuning({ [key]: next } as Partial<CustomTuning>);
  // 这些数值只在「自定义难度」打开时进 request（validate.ts:103 的 custom 分支）。
  const off = !draft.custom;
  const ascii = lang === "enUS" ? " sc2-heading--ascii" : "";
  const expedition = draft.mode === "expedition";

  return (
    <section className="diffstep" aria-label={L("难度设定", "Difficulty Settings")}>
      <div className="diffstep__scroll slay-scroll">
        <h2 className={`sc2-heading${ascii}`}>{L("难度设定", "Difficulty Settings")}</h2>

        <div className="sc2-panel diffstep__grid">
          <SelectCell
            label={t("setup.difficulty.combat")}
            value={draft.customDifficulty}
            options={DIFFICULTIES.map((difficulty) => ({ value: difficulty, label: t(DIFFICULTY_KEY[difficulty]) }))}
            onChange={(next) => patch({ customDifficulty: next as Difficulty })}
            disabled={off}
          />
          <TextCell
            label={t("setup.field.blessing")}
            value={draft.blessing}
            onChange={(blessing) => patch({ blessing })}
            disabled={off}
          />
          <TextCell
            label={t("setup.field.victory")}
            value={draft.victory}
            onChange={(victory) => patch({ victory })}
            disabled={off}
          />
          <TextCell
            label={t("setup.field.credits")}
            value={draft.credits}
            numeric
            onChange={(credits) => patch({ credits })}
            disabled={off}
          />
          <SelectCell
            label="Game Speed"
            value={draft.gameSpeed}
            options={GAME_SPEEDS.map((speed) => ({ value: speed.key, label: speed.label }))}
            onChange={(next) => patch({ gameSpeed: next as GameSpeed })}
            disabled={off}
          />
          <TextCell
            label={t("setup.field.mutation")}
            value={draft.mutation}
            onChange={(mutation) => patch({ mutation })}
            disabled={off}
          />
          <TextCell
            label={t("setup.field.itemCredit")}
            value={draft.itemCredit}
            numeric
            onChange={(itemCredit) => patch({ itemCredit })}
            disabled={off}
          />
        </div>

        <h2 className={`sc2-heading${ascii}`}>{L("自定义参数", "Custom Parameters")}</h2>

        <div className="sc2-panel diffstep__grid">
          {expedition ? (
            <>
              <TextCell
                label={L("因子品质", "Mutation Quality")}
                value={value("mutationQuality")}
                onChange={(next) => set("mutationQuality", next)}
                numeric
                max={5}
                disabled={off}
              />
              <TextCell
                label={L("祝福品质", "Blessing Quality")}
                value={value("blessingQuality")}
                onChange={(next) => set("blessingQuality", next)}
                numeric
                max={5}
                disabled={off}
              />
              {ACTS.map((act) => (
                <Fragment key={act.n}>
                  <TextCell
                    label={`${L(act.zh, act.en)} · ${t("setup.field.minMutators")}`}
                    value={value(`actMutations${act.n}`)}
                    onChange={(next) => set(`actMutations${act.n}`, next)}
                    numeric
                    max={20}
                    disabled={off}
                  />
                  <TextCell
                    label={`${L(act.zh, act.en)} · ${t("setup.field.minBlessings")}`}
                    value={value(`actBlessings${act.n}`)}
                    onChange={(next) => set(`actBlessings${act.n}`, next)}
                    numeric
                    max={20}
                    disabled={off}
                  />
                </Fragment>
              ))}
            </>
          ) : (
            <>
              <TextCell
                label={t("setup.field.minMutators")}
                value={draft.minMutators}
                onChange={(minMutators) => patch({ minMutators })}
                numeric
                max={20}
                disabled={off}
              />
              <TextCell
                label={t("setup.field.minBlessings")}
                value={draft.minBlessings}
                onChange={(minBlessings) => patch({ minBlessings })}
                numeric
                max={20}
                disabled={off}
              />
            </>
          )}
        </div>

        {off ? (
          <p className="diffstep__note">
            {L(
              "打开「自定义难度」后，本页数值才会随旅程提交；否则按上方预设档位生成。",
              "These values are sent only while Custom difficulty is on; otherwise the selected preset is used.",
            )}
          </p>
        ) : null}
      </div>
    </section>
  );
}
