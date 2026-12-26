import { useEffect, useRef, useState } from "react";
import { api } from "../../session/http";
import { showNotice } from "../../ui/notify";
import { MODES, PRESETS } from "./data";
import { difficultyList, presetMode, selectedDifficulty, type CustomPreset, type DifficultyEntry, type DifficultySelection, type ModeId } from "./journey";

interface JourneyDefaults {
  mode: ModeId;
  selections: Partial<Record<ModeId, DifficultySelection>>;
}

interface SetupState {
  ready: boolean;
  player: string;
  avatar: string | null;
  customs: CustomPreset[];
  defaults: JourneyDefaults;
  name: string;
  seed: string;
}

const CONFIG = "desktop-journey-defaults";
const DEFAULTS: JourneyDefaults = { mode: "expedition", selections: {} };

function readDefaults(raw: Record<string, unknown>): JourneyDefaults {
  const mode = MODES.find((entry) => entry.available && entry.id === raw.mode)?.id ?? DEFAULTS.mode;
  const selections: JourneyDefaults["selections"] = {};
  for (const { id } of MODES) {
    const stored = (raw.selections as Record<string, Partial<DifficultySelection>> | null)?.[id];
    if (typeof stored?.index === "number" && Number.isInteger(stored.index) && PRESETS[stored.index]) {
      selections[id] = { index: stored.index, ...(typeof stored.name === "string" && stored.name ? { name: stored.name } : {}) };
    }
  }
  return { mode, selections };
}

export function useSetup(commander: string) {
  const [state, setState] = useState<SetupState>({
    ready: false, player: "", avatar: null, customs: [], defaults: DEFAULTS, name: "", seed: "",
  });
  const lastQueued = useRef("");
  const writes = useRef(Promise.resolve());

  useEffect(() => {
    let alive = true;
    void Promise.all([
      api.config("desktop-difficulties").catch(() => null),
      api.config(CONFIG).catch(() => ({})),
    ]).then(([list, stored]) => {
      if (!alive) return;
      const defaults = readDefaults(stored);
      lastQueued.current = JSON.stringify(defaults);
      setState((s) => ({ ...s, ready: true, customs: Array.isArray(list?.items) ? list.items as CustomPreset[] : [], defaults }));
    });
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    if (!state.ready) return;
    const defaults = state.defaults;
    const signature = JSON.stringify(defaults);
    if (lastQueued.current === signature) return;
    lastQueued.current = signature;
    // Serialize writes when the player makes several selections in quick succession.
    writes.current = writes.current.then(async () => {
      try {
        await api.saveConfig(CONFIG, { ...defaults });
      } catch {
        showNotice("本次选择已生效，但未能保存为下次旅程的默认设置。", "旅程设置");
      }
    });
  }, [state.defaults, state.ready]);

  const { mode, selections } = state.defaults;
  const entries = difficultyList(PRESETS, state.customs, mode, commander);
  const presetIndex = selectedDifficulty(entries, selections[mode]);

  const selectMode = (next: ModeId) => setState((s) => ({ ...s, defaults: { ...s.defaults, mode: next } }));
  const selectDifficulty = (entry: DifficultyEntry) => {
    const selection = { index: entry.index, ...(entry.custom ? { name: entry.custom.Name } : {}) };
    setState((s) => ({ ...s, defaults: { ...s.defaults, selections: { ...s.defaults.selections, [mode]: selection } } }));
  };
  const updateCustoms = (items: CustomPreset[], selected?: CustomPreset) => setState((s) => {
    const next = { ...s.defaults.selections };
    for (const { id } of MODES) {
      const saved = next[id];
      if (!saved?.name) continue;
      const match = items.find((item) => presetMode(item) === id && item.Name === saved.name);
      next[id] = match ? { index: match.Index, name: match.Name } : { index: saved.index };
    }
    if (selected) next[presetMode(selected)] = { index: selected.Index, name: selected.Name };
    return { ...s, customs: items, defaults: { ...s.defaults, selections: next } };
  });

  return { state, setState, mode, entries, presetIndex, selectMode, selectDifficulty, updateCustoms };
}
