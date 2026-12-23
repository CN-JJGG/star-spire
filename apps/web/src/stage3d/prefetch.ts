import { pub } from "../ui/paths";
import { STAGE_PREFETCH_KEY } from "./shim";

/**
 * 3D 页面的资源预热。
 *
 * 选指挥官页使用常驻宿主（`CommanderStageProvider`）；原始进化腔（`primal/scene.html`）与
 * 阿巴瑟装配预览（`abathur/scene.html`）的宿主在进入页面时才挂载，页面随后才请求 three.js、
 * 清单和 GLB。此模块在父窗口中提前获取页面随后必定会请求的资源，经 `WebViewHost` 转入
 * iframe 内的桩缓存（`stage3d/shim`），页面的 `fetch` 可直接命中。由于服务器对
 * .json/.js 返回 `no-store`，仅依赖 HTTP 缓存会导致重复下载，因此采用“父窗口获取一次、
 * 字节转交”的方式。
 *
 * 仅在对应的 3D 组件挂载时预热，不做空闲预热；失败时忽略错误，由页面自行请求。
 */

/** 父窗口取到的一份资源：缓冲区原样转交给 iframe。 */
export type StageAsset = { url: string; body: ArrayBuffer; type: string };

/** 能把消息投进 iframe 的目标（iframe 的 contentWindow）。 */
export type PrefetchTarget = {
  postMessage: (message: unknown, targetOrigin: string, transfer?: Transferable[]) => void;
};

/** 预热清单：固定列表，或者要先读清单才知道模型名的情况（原始进化腔）。 */
export type PrefetchSource = string[] | (() => Promise<string[]>);

/** 原始进化腔的模型与三份清单都在 runtime 的 model-preview 目录下（见 vite.config 的 /Runtime 路由）。 */
const PRIMAL = "Runtime/Archipelago/slay_dehaka_preview/model-preview/";
/** `primal/scene.js:9` 一进来就并行拉这三份。 */
const PRIMAL_CATALOGS = ["asset-manifest", "anatomy-map", "external-organ-manifest"];
const ABATHUR = "commander-stage/v1/abathur/";
const COMMANDERS = "commander-stage/v1/Commanders/";

/**
 * `abathur/scene.js` 的 native / defs 表（改资产包时两边要一起改）。
 * native 用宿主自带的网格，不下载；defs 的值是 public 相对路径（不带 .glb），
 * null = 程序化网格（酸囊），不下载。表里没有的走 `bodies/part-<slot>-<mesh>.glb`。
 */
const ABATHUR_NATIVE = new Set(["jaws", "sickles", "legs"]);
const ABATHUR_DEFS: Record<string, string | null> = {
  hooks: `${ABATHUR}bodies/hooks`,
  tusks: `${ABATHUR}bodies/tusks`,
  claws: `${ABATHUR}bodies/claws`,
  optic: `${ABATHUR}bodies/optic`,
  rearOptic: `${ABATHUR}bodies/optic`,
  crown: `${ABATHUR}hydralisk`,
  extra: `${ABATHUR}hydralisk`,
  crest: `${ABATHUR}hydralisk`,
  blades: `${ABATHUR}hydralisk`,
  wings: `${ABATHUR}mutalisk`,
  rearWings: `${ABATHUR}mutalisk`,
  brood: `${PRIMAL}assets/organ-brood_sac`,
  rearBrood: `${PRIMAL}assets/organ-brood_sac`,
  acid: null,
};

const pending = new Map<string, Promise<StageAsset | null>>();
/** 已解析的清单（原始进化腔 asset-manifest），切换单位时无需重复下载与解析。 */
const catalogs = new Map<string, unknown>();

/** 获取一份资源（同一 URL 仅请求一次）。失败返回 null 且不缓存，允许后续重试。 */
export function prefetchAsset(url: string): Promise<StageAsset | null> {
  const cached = pending.get(url);
  if (cached) return cached;
  const task = (async (): Promise<StageAsset | null> => {
    if (typeof fetch !== "function") return null;
    try {
      const response = await fetch(url, { credentials: "same-origin" });
      if (!response.ok) return null;
      return { url, body: await response.arrayBuffer(), type: response.headers.get("content-type") ?? "" };
    } catch {
      return null;
    }
  })();
  pending.set(url, task);
  void task.then((asset) => {
    if (!asset) pending.delete(url);
  });
  return task;
}

/** 缓冲区转交给 iframe 后（transfer 会使父窗口副本 detach），从缓存中移除该项。 */
export function releaseAsset(url: string): void {
  pending.delete(url);
}

/** 测试用：清空预取缓存。 */
export function clearPrefetchCache(): void {
  pending.clear();
  catalogs.clear();
}

/** 读取一份 JSON 清单；失败返回 null，由页面自行请求。 */
async function readCatalog(url: string): Promise<unknown> {
  if (catalogs.has(url)) return catalogs.get(url);
  for (let attempt = 0; attempt < 2; attempt += 1) {
    const asset = await prefetchAsset(url);
    if (!asset) return null;
    if (asset.body.byteLength === 0) {
      releaseAsset(url); // 已被其他宿主转交，重新获取
      continue;
    }
    try {
      const value = JSON.parse(new TextDecoder().decode(asset.body));
      catalogs.set(url, value);
      return value;
    } catch {
      return null;
    }
  }
  return null;
}

/**
 * 将预取字节传递到 iframe 的桩缓存。先获取后转交：同一 URL 并发投递时，
 * 若缓冲区已 detach 则重新获取，避免传递空缓冲区。
 */
export async function deliverPrefetch(
  target: PrefetchTarget,
  urls: readonly string[],
  origin: string = window.location.origin,
): Promise<void> {
  await Promise.all(
    urls.map(async (url) => {
      let asset = await prefetchAsset(url);
      if (asset && asset.body.byteLength === 0) {
        releaseAsset(url);
        asset = await prefetchAsset(url);
      }
      try {
        if (!asset || asset.body.byteLength === 0) {
          target.postMessage({ [STAGE_PREFETCH_KEY]: { url, failed: true } }, origin);
          return;
        }
        releaseAsset(url); // 即将转交，父窗口不再保留该缓冲区
        target.postMessage({ [STAGE_PREFETCH_KEY]: { url, body: asset.body, type: asset.type } }, origin, [asset.body]);
      } catch {
        // 转交失败时由 iframe 中的页面自行请求
      }
    }),
  );
}

/** 原始进化腔：页面加载时即请求的三份清单。 */
export function primalCatalogAssets(): string[] {
  return PRIMAL_CATALOGS.map((name) => pub(`${PRIMAL}${name}.json`));
}

/** 清单中当前单位的模型路径（对应 `primal/scene.js` 的 `{...info, ...variant}` 逻辑）。 */
export function primalModelPath(manifest: unknown, unit: string | null, stage: string): string | null {
  if (!unit) return null;
  const units = (manifest as { units?: Record<string, { model?: string; stages?: { id?: string; model?: string }[] }> } | null)?.units;
  const info = units?.[unit];
  if (!info) return null;
  const variant = info.stages?.find((entry) => entry.id === stage);
  return variant?.model ?? info.model ?? null;
}

/**
 * 原始进化腔的预热清单：三份清单与当前单位模型。模型路径位于 asset-manifest 中，
 * 需先读取该清单；该清单共用同一缓存，页面请求时不会重复下载。
 */
export async function primalStageAssets(unit: string | null, stage: string): Promise<string[]> {
  const catalogs = primalCatalogAssets();
  const manifest = await readCatalog(catalogs[0]);
  const model = primalModelPath(manifest, unit, stage);
  return model ? [...catalogs, pub(`${PRIMAL}${model}`)] : catalogs;
}

/**
 * 阿巴瑟装配预览的预热清单：`scene.js` 启动时加载的 `roach.glb`、当前躯体，
 * 以及每个装配组件对应的 GLB。`parts` 为 `scene.js` 接收的 `{slot, mesh}` 对。
 */
export function abathurStageAssets(parts: readonly { slot: string; mesh: string }[], body: string): string[] {
  const files = new Set<string>([`${ABATHUR}roach.glb`]);
  if (body && body !== "roach") files.add(`${ABATHUR}bodies/${body}.glb`);
  for (const { slot, mesh } of parts) {
    if (!mesh || ABATHUR_NATIVE.has(mesh)) continue;
    const defined = Object.prototype.hasOwnProperty.call(ABATHUR_DEFS, mesh) ? ABATHUR_DEFS[mesh] : undefined;
    if (defined === null) continue; // 程序化网格（酸囊），没有文件
    const file = defined ?? `${ABATHUR}bodies/part-${slot === "spine" || slot === "back" ? `${slot}-` : ""}${mesh}`;
    files.add(file.endsWith(".glb") ? file : `${file}.glb`);
  }
  return [...files].map(pub);
}

/** 指挥官立绘模型（`Commanders/compact.html` 使用同一份 stage.js，资源文件与全身舞台一致）。 */
export function commanderStageAssets(id: string): string[] {
  const files = [
    `${COMMANDERS}${id}.json`,
    `${COMMANDERS}${id}.skin.gz`,
    `${COMMANDERS}${id}.materials.json`,
    `${COMMANDERS}framing.json`,
  ];
  if (id !== "dehaka") files.push(`${COMMANDERS}bake/model-ao-${id}.bin`);
  return files.map(pub);
}
