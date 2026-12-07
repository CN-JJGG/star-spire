/**
 * 3D 舞台桥的消息契约：照抄 WebView2 版的 PostWebMessageAsJson / WebMessageReceived。
 * 注释里的行号指向 基线源代码/Desktop 下的源码。
 */
export type StagePageMessage =
  | { type: "ready" } // CommanderStage.cs:64；stage.js:205
  | { type: "loaded"; request: number; id: string; renderer: string | null } // CommanderStage.cs:68；stage.js:192
  | { type: "failed"; request?: number; error: string }; // CommanderStage.cs:74；stage.js:193/196、stage.html:9

export type StageHostMessage =
  | { type: "fps"; value: number } // CommanderStage.cs:149
  | { type: "motion"; value: boolean } // CommanderStage.cs:151
  | { type: "select"; id: string; request: number }; // CommanderStage.cs:155

export type PrimalPageMessage =
  | { type: "ready" } // PrimalPreview.cs:83、scene.js:467
  | { type: "model"; clips: string[] } // PrimalPreview.cs:84、scene.js:261
  | { type: "pick"; slot: string; index: number } // PrimalPreview.cs:85
  | { type: "hover"; slot: string; index: number } // PrimalPreview.cs:86
  | { type: "error"; message: string }; // PrimalPreview.cs:87、scene.js:229/459

/** 宿主 → 原始进化腔（PrimalPreview.cs:28-44；scene.js:457-466）。 */
export type PrimalHostMessage =
  | { op: "scene"; value: PrimalScene } // PrimalPreview.cs:34
  | { op: "hover"; value: { slot: string; index: number } } // PrimalPreview.cs:44
  | { op: "pause" | "resume" | "spin" | "clip" | "reset"; value?: string | null };

/** `{op:"scene"}` 的载荷，逐字段照 PrimalChamber.xaml.cs:520-533 的匿名对象。 */
export type PrimalScene = {
  unit: string | null;
  stage: "young" | "mammoth";
  layer: "all" | "internal" | "external";
  mode: "organ" | "gene";
  slot: string | null;
  index: number;
  core: string;
  slots: { id: string; anchor: string; zone: string; name: string; filled: boolean; icon: string }[];
  visuals: string[];
  genes: { module: string; expression: string; quality: number; name: string; icon: string }[];
};

/** 两个页面共认的握手消息（CommanderStage.cs:64、PrimalPreview.cs:83）。 */
export const READY = "ready";
