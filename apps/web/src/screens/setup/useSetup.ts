import { useCallback, useEffect, useState } from "react";
import { api } from "../../session/http";
import type { CustomPreset } from "./journey";

/** 玩家资料仅属于这次新旅程的草稿；只有自定义难度从全局配置读取。 */
export interface SetupState {
  ready: boolean;
  player: string;
  /** null = 没手动选过，头像跟随当前指挥官。 */
  avatar: string | null;
  customs: CustomPreset[];
  modeIndex: number;
  presetIndex: number;
  name: string;
  seed: string;
}

const CONFIG = "desktop-difficulties";

/** CustomDifficulty.cs:25 读的是 JSON 数组；配置端点只收对象，所以两种形状都认。 */
function presetList(raw: unknown): CustomPreset[] {
  if (Array.isArray(raw)) return raw as CustomPreset[];
  const items = (raw as { items?: unknown } | null)?.items;
  return Array.isArray(items) ? (items as CustomPreset[]) : [];
}

export function useSetup() {
  const [state, setState] = useState<SetupState>({
    ready: false,
    /** 留空 = 右上角与后端都用当前指挥官的名字（journey.ts 的 playerName）。 */
    player: "",
    avatar: null,
    customs: [],
    /** JourneySetup.cs:28 —— 开局停在「冒险模式 / 标准档」。 */
    modeIndex: 0,
    presetIndex: 2,
    name: "",
    seed: "",
  });

  useEffect(() => {
    let alive = true;
    api.config(CONFIG).catch(() => null).then((customs) => {
      if (!alive) return;
      setState((s) => ({
        ...s,
        ready: true,
        customs: presetList(customs),
      }));
    });
    return () => {
      alive = false;
    };
  }, []);

  /**
   * CustomDifficulty.cs:89-94 —— 同名同模式的覆盖，否则追加。
   * 返回是否真的落盘（配置端点不可用时只更新内存，界面照常可用）。
   */
  const saveCustom = useCallback(async (preset: CustomPreset): Promise<boolean> => {
    let next = [...state.customs.filter((p) => !(p.Name === preset.Name && p.Mode === preset.Mode)), preset];
    let saved = false;
    try {
      const current = await api.config(CONFIG);
      const list = presetList(current);
      const at = list.findIndex((p) => p.Name === preset.Name && p.Mode === preset.Mode);
      next = at < 0 ? [...list, preset] : list.map((p, i) => (i === at ? preset : p));
      await api.saveConfig(CONFIG, { items: next } as unknown as Record<string, unknown>);
      saved = true;
    } catch {
      // 配置写入失败时保留本次编辑。
    }
    setState((s) => ({ ...s, customs: next }));
    return saved;
  }, [state.customs]);

  return { state, setState, saveCustom };
}
