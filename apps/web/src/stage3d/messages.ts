/**
 * 3D 舞台桥的消息契约：照抄 WebView2 版的 PostWebMessageAsJson / WebMessageReceived。
 * 注释里的行号指向 基线源代码/Desktop 下的源码；预热 / 释放一组消息见
 * _技术验证/stage3d-lab/commander-assets/INTEGRATION-PRELOAD.md §3。
 */
export type StagePageMessage =
  | { type: "ready" } // CommanderStage.cs:64；stage.js:205
  | { type: "loaded"; request: number; id: string; renderer: string | null } // CommanderStage.cs:68；stage.js:192
  | { type: "failed"; request?: number; error: string }; // CommanderStage.cs:74；stage.js:193/196、stage.html:9

/** 舞台 → 宿主（预加载接入新增）。 */
export type StageWarmMessage =
  /** 离屏预热完成，可以立即切换。 */
  | { type: "warmed"; id: string }
  /** 单个角色预热失败，其余继续；点选该角色时允许重试。 */
  | { type: "preloadFailed"; id: string; error: string }
  /** 本轮大厅缓存已清理，宿主可以卸载。 */
  | { type: "released" };

export type StageHostMessage =
  | { type: "fps"; value: number } // CommanderStage.cs:149
  | { type: "motion"; value: boolean } // CommanderStage.cs:151
  | { type: "viewport"; leftPadding: number }
  | { type: "select"; id: string; request: number } // CommanderStage.cs:155
  /** 幂等地启动或补齐预热队列。 */
  | { type: "preload"; ids: string[] }
  /** 结束本轮大厅缓存。 */
  | { type: "release" };

export type PrimalPageMessage =
  | { type: "ready" } // PrimalPreview.cs:83、scene.js:467
  | { type: "model"; clips: string[] } // PrimalPreview.cs:84、scene.js:261
  | { type: "pick"; slot: string; index: number } // PrimalPreview.cs:85
  | { type: "hover"; slot: string; index: number } // PrimalPreview.cs:86
  | { type: "error"; message: string }; // PrimalPreview.cs:87、scene.js:229/459

/** `{op:"scene"}` 的载荷，逐字段照 PrimalChamber.xaml.cs:520-533 的匿名对象。 */
export type PrimalScene = {
  unit: string | null;
  stage: "young" | "mammoth";
  layer: "all" | "internal" | "external";
  mode: "organ" | "gene";
  slot: string | null;
  index: number;
  core: string;
  slots: { id: string; anchor: string; zone: string; module: string; rank: string; editable: boolean; filled: boolean; icon: string }[];
  visuals: string[];
  genes: { module: string; expression: string; quality: number; name: string; icon: string }[];
};

/** 两个页面共认的握手消息（CommanderStage.cs:64、PrimalPreview.cs:83）。 */
export const READY = "ready";
