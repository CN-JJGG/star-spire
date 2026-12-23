import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  abathurStageAssets,
  clearPrefetchCache,
  commanderStageAssets,
  deliverPrefetch,
  prefetchAsset,
  primalCatalogAssets,
  primalModelPath,
  primalStageAssets,
  releaseAsset,
  type PrefetchTarget,
} from "./prefetch";

const PRIMAL = "/Runtime/Archipelago/slay_dehaka_preview/model-preview/";

const jsonResponse = (value: unknown) =>
  new Response(JSON.stringify(value), { status: 200, headers: { "content-type": "application/json" } });

function stubFetch(handler: (url: string) => Response | Promise<Response>) {
  const calls: string[] = [];
  const mock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    calls.push(url);
    return handler(url);
  });
  vi.stubGlobal("fetch", mock);
  return { calls, mock };
}

beforeEach(() => clearPrefetchCache());
afterEach(() => {
  clearPrefetchCache();
  vi.unstubAllGlobals();
});

it("原始进化腔：按清单解析当前形态的模型路径", () => {
  const manifest = {
    units: {
      AP_DH_DehakaCoop: { model: "assets/dehaka.glb", stages: [{ id: "young", model: "assets/dehaka.glb" }, { id: "mammoth", model: "assets/dehaka-mammoth.glb" }] },
      AP_PrimalRoach: { model: "assets/spire-roach.glb" },
    },
  };
  expect(primalModelPath(manifest, "AP_DH_DehakaCoop", "mammoth")).toBe("assets/dehaka-mammoth.glb");
  expect(primalModelPath(manifest, "AP_DH_DehakaCoop", "young")).toBe("assets/dehaka.glb");
  expect(primalModelPath(manifest, "AP_PrimalRoach", "young")).toBe("assets/spire-roach.glb");
  expect(primalModelPath(manifest, "AP_Unknown", "young")).toBeNull();
  expect(primalModelPath(manifest, null, "young")).toBeNull();
  expect(primalModelPath(null, "AP_PrimalRoach", "young")).toBeNull();
});

it("原始进化腔：三份清单与当前单位模型（清单仅请求一次）", async () => {
  const { calls } = stubFetch(() =>
    jsonResponse({ units: { AP_PrimalRoach: { model: "assets/spire-roach.glb" } } }),
  );
  const assets = await primalStageAssets("AP_PrimalRoach", "young");
  expect(assets).toEqual([
    `${PRIMAL}asset-manifest.json`,
    `${PRIMAL}anatomy-map.json`,
    `${PRIMAL}external-organ-manifest.json`,
    `${PRIMAL}assets/spire-roach.glb`,
  ]);
  expect(primalCatalogAssets()).toEqual(assets.slice(0, 3));
  // 第二次预热同一单位不再读取清单（缓存命中）
  await primalStageAssets("AP_PrimalRoach", "young");
  expect(calls.filter((url) => url.endsWith("asset-manifest.json"))).toHaveLength(1);
});

it("原始进化腔：清单获取失败时仅预热三份清单，不影响页面自行请求", async () => {
  stubFetch(() => new Response("boom", { status: 500 }));
  const assets = await primalStageAssets("AP_PrimalRoach", "young");
  expect(assets).toEqual(primalCatalogAssets());
});

it("阿巴瑟：按 scene.js 的 native/defs 表将装配节点映射到 GLB 文件", () => {
  const assets = abathurStageAssets(
    [
      { slot: "head", mesh: "jaws" }, // native：使用自带网格，不下载
      { slot: "legs", mesh: "legs" }, // native
      { slot: "arms", mesh: "claws" }, // defs：bodies/claws.glb
      { slot: "crown", mesh: "crest" }, // defs：hydralisk.glb
      { slot: "back", mesh: "sail" }, // 无 defs：bodies/part-back-sail.glb（背部与脊柱带前缀）
      { slot: "spine", mesh: "petals" }, // 无 defs：bodies/part-spine-petals.glb
      { slot: "flanks", mesh: "spines" }, // 无 defs：bodies/part-spines.glb
      { slot: "flanks", mesh: "acid" }, // 程序化网格，无对应文件
      { slot: "spine", mesh: "brood" }, // defs：runtime 中的 organ-brood_sac.glb
      { slot: "arms", mesh: "wings" }, // defs：mutalisk.glb
    ],
    "hydralisk",
  );
  expect(assets).toEqual([
    "/commander-stage/v1/abathur/roach.glb",
    "/commander-stage/v1/abathur/bodies/hydralisk.glb",
    "/commander-stage/v1/abathur/bodies/claws.glb",
    "/commander-stage/v1/abathur/hydralisk.glb",
    "/commander-stage/v1/abathur/bodies/part-back-sail.glb",
    "/commander-stage/v1/abathur/bodies/part-spine-petals.glb",
    "/commander-stage/v1/abathur/bodies/part-spines.glb",
    `${PRIMAL}assets/organ-brood_sac.glb`,
    "/commander-stage/v1/abathur/mutalisk.glb",
  ]);
  // 蟑螂躯体即宿主自身，不重复列出
  expect(abathurStageAssets([], "roach")).toEqual(["/commander-stage/v1/abathur/roach.glb"]);
});

it("指挥官立绘：进入页面所需的四份数据，德哈卡无 AO 烘焙", () => {
  expect(commanderStageAssets("raynor")).toEqual([
    "/commander-stage/v1/Commanders/raynor.json",
    "/commander-stage/v1/Commanders/raynor.skin.gz",
    "/commander-stage/v1/Commanders/raynor.materials.json",
    "/commander-stage/v1/Commanders/framing.json",
    "/commander-stage/v1/Commanders/bake/model-ao-raynor.bin",
  ]);
  expect(commanderStageAssets("dehaka")).not.toContain("/commander-stage/v1/Commanders/bake/model-ao-dehaka.bin");
});

it("同一 URL 仅请求一次；失败不缓存，可再次重试", async () => {
  let fail = true;
  const { calls } = stubFetch(() => (fail ? new Response("", { status: 404 }) : new Response("glb")));
  expect(await prefetchAsset("/a.glb")).toBeNull();
  fail = false;
  const [first, second] = await Promise.all([prefetchAsset("/a.glb"), prefetchAsset("/a.glb")]);
  expect(new TextDecoder().decode(first!.body)).toBe("glb");
  expect(second).toBe(first);
  expect(calls).toHaveLength(2); // 一次失败 + 一次成功
  releaseAsset("/a.glb");
  await prefetchAsset("/a.glb");
  expect(calls).toHaveLength(3);
});

it("向 iframe 投递：字节转交后父窗口不再持有；重复投递时重新获取，不传递空缓冲区", async () => {
  const { calls } = stubFetch(() => new Response("payload", { status: 200, headers: { "content-type": "model/gltf-binary" } }));
  const posted: { message: Record<string, unknown>; transfer?: Transferable[] }[] = [];
  const target: PrefetchTarget = {
    postMessage: (message, _origin, transfer) => void posted.push({ message: message as Record<string, unknown>, transfer }),
  };

  await deliverPrefetch(target, ["/a.glb"], "http://localhost:3000");
  expect(posted).toHaveLength(1);
  expect(posted[0].message).toMatchObject({ __stagePrefetch: { url: "/a.glb", type: "model/gltf-binary" } });
  expect(posted[0].transfer).toHaveLength(1);
  expect(new TextDecoder().decode(new Uint8Array(posted[0].transfer![0] as ArrayBuffer))).toBe("payload");

  // 缓冲区已转交（detach），第二次投递需重新获取完整字节
  await deliverPrefetch(target, ["/a.glb"], "http://localhost:3000");
  expect(calls).toHaveLength(2);
  expect(posted).toHaveLength(2);
  expect(posted[1].transfer).toHaveLength(1);
  expect(new TextDecoder().decode(new Uint8Array(posted[1].transfer![0] as ArrayBuffer))).toBe("payload");
});

it("投递失败时通知 iframe，不抛出异常（页面将自行请求）", async () => {
  stubFetch(() => new Response("", { status: 500 }));
  const posted: unknown[] = [];
  const target: PrefetchTarget = { postMessage: (message) => void posted.push(message) };
  await deliverPrefetch(target, ["/missing.glb"], "http://localhost:3000");
  expect(posted).toEqual([{ __stagePrefetch: { url: "/missing.glb", failed: true } }]);
});
