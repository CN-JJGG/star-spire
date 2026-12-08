import { useCallback, useEffect, useState } from "react";
import { api } from "../../session/http";
import type { CustomPreset } from "./journey";

/**
 * 旅程设置的可变状态。
 *
 * 静态数据（commanders.json / 难度预设）在 data.ts；这里只拉两样可写的 store：
 * desktop_profile.json（玩家名 / 头像）与 desktop-difficulties.json（自定义难度）。
 *
 * shortcut: server/slay_web/layout.py:56 的 CONFIG_FILES 目前只有 slay_display / slay_language /
 * slay_install / slay_hotkeys，这两个文件名会被 404 挡掉；读失败就退回缺省、写失败只留在本会话内存里。
 * 端点放行后可移除这里的 try/catch 兜底，其余不变。
 */
export interface SetupState {
  ready: boolean;
  player: string;
  /** desktop_profile.json 的 avatar；null = 没手动选过，右上角头像跟随当前指挥官。 */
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
    Promise.all([
      api.config("desktop_profile").catch(() => ({}) as Record<string, unknown>),
      api.config(CONFIG).catch(() => null),
    ]).then(([profile, customs]) => {
      if (!alive) return;
      setState((s) => ({
        ...s,
        ready: true,
        player: typeof profile.name === "string" ? profile.name.trim() : "",
        avatar: typeof profile.avatar === "string" && profile.avatar ? profile.avatar : null,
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
      // 端点未放行：留内存，见文件头 shortcut。
    }
    setState((s) => ({ ...s, customs: next }));
    return saved;
  }, [state.customs]);

  return { state, setState, saveCustom };
}
