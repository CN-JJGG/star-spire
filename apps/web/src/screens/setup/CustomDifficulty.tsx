import { useState } from "react";
import { HudButton, HudField, HudInput, HudSelect, HudSwitch, type HudOption } from "../../ui";
import { DIFFICULTIES, difficultyLabel, type CustomPreset, type ModeId } from "./journey";
import type { Preset } from "./data";

/**
 * 自定义难度 —— CustomDifficulty.cs:35-98 EditDifficulty。
 * 浮窗由 index.tsx 交给 ui/overlay 的栈，这里只画内容：读取预设 / 预设名称 / 战斗难度 /
 * 四个开发者开关 / 数值字段 / 保存。
 */

/** 字段清单（右侧中文名）。 */
const CREDIT_FIELDS: [string, string][] = [
  ["victory_credit_reward_multiplier", "胜利军费倍率"],
  ["starting_credits", "初始军费"],
  ["item_credit_reward", "检查点军费"],
];
/** 冒险模式的四个区域。 */
const ACT_TITLES = ["帝国领域", "边缘星区", "星灵之地", "黑暗虚空"];

const BATTLE_OPTIONS: HudOption[] = DIFFICULTIES.map((key) => ({ value: key, label: difficultyLabel(key) }));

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

/** 缺字段时的兜底值。 */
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

  /** 换「读取预设」时整体回填。 */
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

  /** 校验与落盘。 */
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

  const sourceOptions: HudOption[] = entries.map((e, i) => ({ value: String(i), label: e.name }));

  return (
    <div className="ss-setup-custom">
      <div className="ss-setup-custom__scroll">
        <HudField label="读取预设" sub="Preset">
          <HudSelect value={String(source)} options={sourceOptions} onChange={(next) => pick(Number(next))} />
        </HudField>
        <HudField label="预设名称" sub="Name">
          <HudInput value={title} ariaLabel="预设名称" onChange={setTitle} />
        </HudField>
        <HudField label="战斗难度" sub="Battle">
          <HudSelect value={battle} options={BATTLE_OPTIONS} onChange={setBattle} />
        </HudField>
        <HudField label="开发者模式 · 免费商店" sub="Free shop">
          <HudSwitch checked={free} label="开发者模式 · 免费商店" onChange={setFree} />
        </HudField>
        <HudField label="开发者模式 · 手动触发事件" sub="Manual events">
          <HudSwitch checked={events} label="开发者模式 · 手动触发事件" onChange={setEvents} />
        </HudField>
        <HudField label="开发者模式 · 允许跳关" sub="Skip battles" hint="在战斗简报中跳过当前战斗，按胜利结算。">
          <HudSwitch checked={skip} label="开发者模式 · 允许跳关" onChange={setSkip} />
        </HudField>
        <HudField label="开发者模式 · 自由选关" sub="Free select" hint="可跨区域、跨楼层进入战斗，并可从关卡目录试玩任意已安装地图。">
          <HudSwitch checked={select} label="开发者模式 · 自由选关" onChange={setSelect} />
        </HudField>
        {fields.map(([key, label]) => (
          <HudField key={key} label={label}>
            <HudInput value={values[key] ?? ""} ariaLabel={label} onChange={(next) => setValues((prev) => ({ ...prev, [key]: next }))} />
          </HudField>
        ))}
      </div>
      <div className="ss-setup-custom__status">{status}</div>
      <div className="ss-setup-custom__actions">
        <HudButton tone="hero" block={false} onClick={save}>
          保存预设
        </HudButton>
        <HudButton tone="action" block={false} onClick={onCancel}>
          取消
        </HudButton>
      </div>
    </div>
  );
}
