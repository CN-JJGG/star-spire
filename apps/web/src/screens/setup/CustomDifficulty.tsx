import { useEffect, useRef, useState } from "react";
import type { DifficultyDraft, DifficultyImport } from "../../protocol/difficulties";
import { ApiError, api } from "../../session/http";
import { FeedbackLink, HudButton, HudField, HudInput, HudSelect, HudSwitch, type HudOption } from "../../ui";
import { DIFFICULTIES, difficultyLabel, type CustomPreset, type DifficultyEntry, type ModeId } from "./journey";

const ECONOMY = [
  ["victory_credit_reward_multiplier", "胜利军费倍率"],
  ["tech_draw_limit", "每关科技抽取奖励上限"],
  ["starting_credits", "初始军费"],
  ["item_credit_reward", "检查点军费"],
] as const;
const STANDARD = [
  ["mutation_frequency", "因子倍率"],
  ["blessing_frequency", "祝福倍率"],
  ["minimum_mutators", "因子保底数量"],
  ["minimum_blessings", "祝福保底数量"],
] as const;
const QUALITY = [["mutation_quality", "因子质量提升"], ["blessing_quality", "祝福质量提升"]] as const;
const SECTORS = ["帝国领域", "边缘星区", "星灵之地", "黑暗虚空"];
const SWITCHES = [
  ["developer_mode", "免费商店"],
  ["developer_events_enabled", "手动触发事件"],
  ["developer_skip_battles", "允许跳关"],
  ["developer_free_select", "自由选关"],
  ["developer_all_units", "开局解锁全部单位"],
] as const;
const BATTLE_OPTIONS: HudOption[] = DIFFICULTIES.map((key) => ({ value: key, label: difficultyLabel(key) }));

export function CustomDifficultyPanel({
  entries, mode, selectedIndex, onSave, onImport, onCancel,
}: {
  entries: DifficultyEntry[];
  mode: ModeId;
  selectedIndex: number;
  onSave: (preset: CustomPreset) => Promise<void>;
  onImport: (result: DifficultyImport) => void;
  onCancel: () => void;
}) {
  const expedition = mode === "expedition";
  const [source, setSource] = useState(selectedIndex);
  const entry = entries[source] ?? entries[0];
  const { index, name } = entry;
  const custom = !!entry.custom;
  const sourceData = JSON.stringify(entry.custom?.Data ?? null);
  const [title, setTitle] = useState("");
  const [draft, setDraft] = useState<DifficultyDraft | null>(null);
  const [edits, setEdits] = useState<Record<string, string | boolean>>({});
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState<{ text: string; error?: boolean } | null>(null);
  const [conflict, setConflict] = useState<File | null>(null);
  const picker = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    setDraft(null);
    setEdits({});
    setTitle(custom ? name : `${name}（自定义）`);
    void api.resolveDifficulty(mode, index, JSON.parse(sourceData) ?? undefined, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setDraft(result); })
      .catch((error) => {
        if (!controller.signal.aborted) setStatus({ text: String(error.message ?? error), error: true });
      });
    return () => controller.abort();
  }, [mode, index, name, custom, sourceData]);

  const value = (key: string) => edits[key] ?? draft?.values[key] ?? "";
  const change = (key: string, next: string | boolean) => setEdits((previous) => ({ ...previous, [key]: next }));
  const numberField = (key: string, label: string, ariaLabel = label) => (
    <HudField key={key} label={label}>
      <HudInput value={String(value(key))} ariaLabel={ariaLabel} onChange={(next) => change(key, next)} />
    </HudField>
  );

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!draft || pending) return;
    const presetName = title.trim();
    if (!presetName || entries.some((item) => !item.custom && item.name === presetName)) {
      setStatus({ text: "请填写独立的预设名称。", error: true });
      return;
    }
    const data = { ...draft.data };
    for (const [key, raw] of Object.entries(edits)) {
      if (typeof raw === "boolean" || key === "difficulty") {
        if (raw !== draft.values[key]) data[key] = raw;
        continue;
      }
      const number = Number(raw);
      const quality = key.endsWith("_quality");
      const quantity = key === "tech_draw_limit" || key.startsWith("act_") || key.startsWith("minimum_");
      if (key.startsWith("tech_price_") && (!Number.isInteger(number) || number < 1 || number > 1_000_000)) {
        setStatus({ text: "科技价格须为 1 至 1000000 的整数。", error: true });
        return;
      }
      const integer = quality || quantity || key.endsWith("_credits") || key === "item_credit_reward";
      const limit = quality ? 5 : quantity ? 20 : 1_000_000;
      if (!raw.trim() || !Number.isFinite(number) || number < 0 || number > limit || (integer && !Number.isInteger(number))) {
        setStatus({ text: "请检查数值。数量为 0–20 的整数，质量提升为 0–5 的整数。", error: true });
        return;
      }
      if (number !== draft.values[key]) data[key] = number;
    }
    setPending(true);
    setStatus(null);
    try {
      await onSave({ Name: presetName, Index: index, Mode: mode, Data: data });
    } catch (error) {
      setStatus({ text: error instanceof Error ? error.message : String(error), error: true });
    } finally {
      setPending(false);
    }
  };

  const importFile = async (file: File, overwrite = false) => {
    if (pending) return;
    setPending(true);
    setConflict(null);
    setStatus(null);
    try {
      const result = await api.importDifficulty(file, mode, overwrite);
      onImport(result);
      setStatus({ text: `导入完成。新增 ${result.added} 项，覆盖 ${result.updated} 项，已存在 ${result.unchanged} 项。` });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setConflict(file);
        setStatus({ text: "此模式已有同名预设。确认后才会覆盖。", error: true });
      } else {
        setStatus({ text: error instanceof Error ? error.message : String(error), error: true });
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <form className="ss-setup-custom" onSubmit={(event) => void save(event)}>
      <div className="ss-setup-custom__toolbar">
        <HudField label="读取预设">
          <HudSelect value={String(source)} options={entries.map((item, i) => ({ value: String(i), label: item.name }))} onChange={(next) => {
            setStatus(null);
            setSource(Number(next));
          }} />
        </HudField>
        <input ref={picker} type="file" accept=".json,application/json" aria-label="选择难度预设文件" hidden onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          event.currentTarget.value = "";
          if (file) void importFile(file);
        }} />
        <HudButton type="button" tone="action" block={false} disabled={pending} onClick={() => picker.current?.click()}>导入难度预设</HudButton>
      </div>
      <div className="ss-setup-custom__scroll" aria-busy={!draft && !status?.error}>
        {draft && (
          <>
            <fieldset className="ss-setup-custom__section">
              <legend>基础设置</legend>
              <div className="ss-setup-custom__fields">
                <HudField label="预设名称"><HudInput value={title} maxLength={100} ariaLabel="预设名称" onChange={setTitle} /></HudField>
                <HudField label="战斗难度"><HudSelect value={String(value("difficulty"))} options={BATTLE_OPTIONS} onChange={(next) => change("difficulty", next)} /></HudField>
              </div>
            </fieldset>
            <fieldset className="ss-setup-custom__section">
              <legend>军费</legend>
              <div className="ss-setup-custom__fields ss-setup-custom__economy">{ECONOMY.map(([key, label]) => numberField(key, label))}</div>
            </fieldset>
            <fieldset className="ss-setup-custom__section">
              <legend>科技价格（军费）</legend>
              <div className="ss-setup-custom__fields ss-setup-custom__prices">
                {["普通", "精良", "稀有", "史诗", "传说"].map((label, i) => numberField("tech_price_" + (i + 1), label))}
              </div>
            </fieldset>
            <fieldset className="ss-setup-custom__section">
              <legend>{expedition ? "冒险模式 · 区域因子与祝福" : "标准模式 · 因子与祝福"}</legend>
              <div className="ss-setup-custom__fields">{(expedition ? QUALITY : STANDARD).map(([key, label]) => numberField(key, label))}</div>
              {expedition && SECTORS.map((sector, i) => (
                <div className="ss-setup-custom__sector" key={sector}>
                  <b>{sector}</b>
                  {numberField(`act_mutations_${i + 1}`, "基础因子", sector + "基础因子")}
                  {numberField(`act_blessings_${i + 1}`, "基础祝福", sector + "基础祝福")}
                </div>
              ))}
            </fieldset>
            <fieldset className="ss-setup-custom__section">
              <legend>开发者选项</legend>
              <div className="ss-setup-custom__fields">
                {SWITCHES.map(([key, label]) => (
                  <HudField key={key} label={label}><HudSwitch checked={value(key) === true} label={label} onChange={(next) => change(key, next)} /></HudField>
                ))}
              </div>
            </fieldset>
          </>
        )}
        {!draft && !status?.error && <p role="status">正在读取预设…</p>}
      </div>
      {status && <div className="ss-setup-custom__status" data-error={status.error || undefined} role="status">{status.text}</div>}
      {status?.error && <FeedbackLink />}
      <div className="ss-setup-custom__actions">
        {conflict && <HudButton type="button" tone="action" block={false} disabled={pending} onClick={() => void importFile(conflict, true)}>覆盖同名预设</HudButton>}
        <HudButton type="submit" tone="hero" block={false} disabled={!draft || pending}>保存预设</HudButton>
        <HudButton type="button" tone="action" block={false} disabled={pending} onClick={onCancel}>取消</HudButton>
      </div>
    </form>
  );
}
