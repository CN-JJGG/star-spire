import { Checkbox, Dropdown, Input, Option, makeStyles } from "@fluentui/react-components";
import { useState } from "react";
import { BlueAction, GoldAction } from "../../ui";
import { DIFFICULTIES, difficultyLabel, type CustomPreset, type ModeId } from "./journey";
import type { Preset } from "./data";

/**
 * 自定义难度 —— CustomDifficulty.cs:35-98 EditDifficulty。
 * ToolWindow("自定义难度",560,540)（CustomDifficulty.cs:36）由 index.tsx 交给 ui/overlay 的栈，
 * 这里只画内容：读取预设 / 预设名称 / 战斗难度 / 四个开发者开关 / 数值字段 / 保存。
 */
const useStyles = makeStyles({
  root: { display: "flex", flexDirection: "column", gap: "4px", padding: "18px", overflowY: "auto", height: "100%" },
  /** CustomDifficulty.cs:39 CardText(...,14,LightBlue) */
  heading: { marginTop: "6px", fontSize: "14px", color: "#add8e6" },
  fieldLabel: { fontSize: "14px", color: "#f0f8ff", width: "150px", flex: "0 0 150px" },
  row: { display: "flex", alignItems: "center", marginTop: "4px" },
  /** CustomDifficulty.cs:77 status：CardText(...,13,Wheat) */
  status: { marginTop: "6px", fontSize: "13px", color: "#f5deb3", minHeight: "18px" },
  actions: { display: "flex", justifyContent: "center", gap: "6px", marginTop: "10px" },
});

/** CustomDifficulty.cs:45-51 —— 字段清单（右侧中文名）。 */
const CREDIT_FIELDS: [string, string][] = [
  ["victory_credit_reward_multiplier", "胜利军费倍率"],
  ["starting_credits", "初始军费"],
  ["item_credit_reward", "检查点军费"],
];
/** CustomDifficulty.cs:48 —— 冒险模式的四个区域。 */
const ACT_TITLES = ["帝国领域", "边缘星区", "星灵之地", "黑暗虚空"];

function fieldsFor(mode: ModeId): [string, string][] {
  if (mode === "expedition") {
    const list: [string, string][] = [
      ...CREDIT_FIELDS,
      ["mutation_quality", "因子质量提升"],
      ["blessing_quality", "祝福质量提升"],
    ];
    for (let i = 1; i <= 4; i += 1) {
      list.push([`act_mutations_${i}`, `${ACT_TITLES[i - 1]} · 基础因子`], [`act_blessings_${i}`, `${ACT_TITLES[i - 1]} · 基础祝福`]);
    }
    return list;
  }
  return [
    ...CREDIT_FIELDS,
    ["mutation_frequency", "因子倍率"],
    ["blessing_frequency", "祝福倍率"],
    ["minimum_mutators", "因子保底数量"],
    ["minimum_blessings", "祝福保底数量"],
  ];
}

/** CustomDifficulty.cs:72 —— 缺字段时的兜底值。 */
function fallback(key: string, mode: ModeId): number {
  if (key.startsWith("minimum")) return mode === "expedition" ? 2 : 0;
  if (key.startsWith("act_mutations_")) return [1, 2, 3, 7][Number(key.slice(-1)) - 1] ?? 0;
  if (key === "act_blessings_1") return 1;
  return 0;
}

export function CustomDifficultyPanel({
  defaults,
  entries,
  mode,
  selectedIndex,
  onSave,
  onCancel,
}: {
  defaults: Preset[];
  entries: { name: string; index: number; custom?: CustomPreset }[];
  mode: ModeId;
  selectedIndex: number;
  onSave: (preset: CustomPreset) => void;
  onCancel: () => void;
}) {
  const s = useStyles();
  const fields = fieldsFor(mode);
  const [source, setSource] = useState(Math.max(0, selectedIndex));
  const entry = entries[source] ?? entries[0];
  const initial = { ...defaults[entry?.index ?? 0], ...(entry?.custom?.Data ?? {}) } as Record<string, unknown>;

  const [title, setTitle] = useState(`${entry?.name ?? ""}${source < defaults.length ? "（自定义）" : ""}`);
  const [battle, setBattle] = useState(String(initial.difficulty ?? "medium"));
  const [free, setFree] = useState(initial.developer_mode === true);
  const [events, setEvents] = useState(initial.developer_events_enabled === true);
  const [skip, setSkip] = useState(initial.developer_skip_battles === true);
  const [select, setSelect] = useState(initial.developer_free_select === true);
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(fields.map(([key]) => [key, String(initial[key] ?? fallback(key, mode))])),
  );
  const [status, setStatus] = useState("");

  /** CustomDifficulty.cs:61-75 —— 换「读取预设」时整体回填。 */
  const pick = (i: number) => {
    const next = entries[i];
    if (!next) return;
    const data = { ...defaults[next.index], ...(next.custom?.Data ?? {}) } as Record<string, unknown>;
    setSource(i);
    setTitle(`${next.name}${i < defaults.length ? "（自定义）" : ""}`);
    setBattle(String(data.difficulty ?? "medium"));
    setFree(data.developer_mode === true);
    setEvents(data.developer_events_enabled === true);
    setSkip(data.developer_skip_battles === true);
    setSelect(data.developer_free_select === true);
    setValues(Object.fromEntries(fields.map(([key]) => [key, String(data[key] ?? fallback(key, mode))])));
  };

  /** CustomDifficulty.cs:78-95 —— 校验与落盘。 */
  const save = () => {
    const name = title.trim();
    if (!name || defaults.some((p) => p.name === name)) {
      setStatus("请填写独立的预设名称。");
      return;
    }
    const data: Record<string, unknown> = {
      difficulty: battle,
      developer_mode: free,
      developer_events_enabled: events,
      developer_skip_battles: skip,
      developer_free_select: select,
    };
    for (const [key] of fields) {
      const raw = values[key] ?? "";
      const n = Number(raw);
      if (!/^-?\d+(\.\d+)?$/.test(raw.trim()) || !Number.isFinite(n) || n < 0 || n > 1000000 || (key.includes("credit") && !key.endsWith("multiplier") && !Number.isInteger(n))) {
        setStatus("请检查倍率及军费数值。");
        return;
      }
      const quantity = key.startsWith("act_") || key.startsWith("minimum") || key.endsWith("_quality");
      if (quantity && (!Number.isInteger(n) || n > (key.endsWith("_quality") ? 5 : 20))) {
        setStatus("数量范围为 0–20，质量提升为 0–5。");
        return;
      }
      data[key] = n;
    }
    onSave({ Name: name, Index: entry?.index ?? 0, Data: data, Mode: mode });
  };

  return (
    <div className={s.root}>
      <span className={s.heading}>读取预设</span>
      <Dropdown
        value={entries[source]?.name ?? ""}
        selectedOptions={[String(source)]}
        onOptionSelect={(_, d) => pick(Number(d.optionValue))}
      >
        {entries.map((e, i) => (
          <Option key={e.name + i} value={String(i)} text={e.name}>
            {e.name}
          </Option>
        ))}
      </Dropdown>

      <span className={s.heading}>预设名称</span>
      <Input value={title} onChange={(_, d) => setTitle(d.value)} />

      <span className={s.heading}>战斗难度</span>
      <Dropdown value={difficultyLabel(battle)} selectedOptions={[battle]} onOptionSelect={(_, d) => setBattle(d.optionValue ?? "medium")}>
        {DIFFICULTIES.map((key) => (
          <Option key={key} value={key}>
            {difficultyLabel(key)}
          </Option>
        ))}
      </Dropdown>

      <Checkbox label="开发者模式 · 免费商店" checked={free} onChange={(_, d) => setFree(!!d.checked)} />
      <Checkbox label="开发者模式 · 手动触发事件" checked={events} onChange={(_, d) => setEvents(!!d.checked)} />
      <Checkbox
        label="开发者模式 · 允许跳关"
        title="在战斗简报中跳过当前战斗，按胜利结算。"
        checked={skip}
        onChange={(_, d) => setSkip(!!d.checked)}
      />
      <Checkbox
        label="开发者模式 · 自由选关"
        title="可跨区域、跨楼层进入战斗，并可从关卡目录试玩任意已安装地图。"
        checked={select}
        onChange={(_, d) => setSelect(!!d.checked)}
      />

      {fields.map(([key, label]) => (
        <div key={key} className={s.row}>
          <span className={s.fieldLabel}>{label}</span>
          <Input
            style={{ flex: 1 }}
            value={values[key] ?? ""}
            onChange={(_, d) => setValues((v) => ({ ...v, [key]: d.value }))}
          />
        </div>
      ))}

      <div className={s.status}>{status}</div>
      <div className={s.actions}>
        <GoldAction style={{ width: "160px", fontSize: "14px", fontWeight: 700 }} onClick={save}>
          保存预设
        </GoldAction>
        <BlueAction style={{ width: "160px", fontSize: "14px" }} onClick={onCancel}>
          取消
        </BlueAction>
      </div>
    </div>
  );
}
