#!/usr/bin/env node
/**
 * 无头验收：把 dist（fixtures 模式另编一份探针构建）用静态服务托起来，用本机 Edge（headless）
 * 逐路由检查渲染 / console 错误 / pageerror / 样式体检 / 零尺寸按钮，输出到 .probe/。
 *
 *   cd apps/web && node scripts/probe.mjs
 *   FIXTURES=0 node scripts/probe.mjs             只跑 dist（不另编 fixtures 构建）
 *   BASE_URL=http://127.0.0.1:8770 node scripts/probe.mjs   复用已在跑的 server
 *
 * 退出码：console 错误 / pageerror / 渲染超时 / 占位屏 / 零尺寸可见按钮 → 1；服务或浏览器起不来 → 2。
 *
 * fixtures 开关：src/session/connect.ts 与 App.tsx 读的是构建期常量 import.meta.env.VITE_FIXTURES，
 * 运行时 URL / localStorage 改不了。所以 fixtures 模式用 vite 的 JS API 另编一份（define 死常量），
 * 产物落在 .probe/tmp/，不碰 dist/、不改别人的文件。
 */
import { spawn } from "node:child_process";
import { copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";
import process from "node:process";
import { fileURLToPath } from "node:url";

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(APP, ".probe");
const TMP = path.join(OUT, "tmp");
const DIST = path.join(APP, "dist");

/** PORT-CONTRACT §8.1 的路由表。screen 决定输出文件名。 */
const ROUTES = [
  { route: "/home", screen: "home" },
  { route: "/setup", screen: "setup" },
  { route: "/saves", screen: "saves" },
  { route: "/settings", screen: "settings" },
  ...["route", "story", "shop", "inventory", "facility", "mengsk", "primal", "console"].map((screen) => ({
    route: "/session/demo/" + screen,
    screen,
  })),
];
const SCREEN_TIMEOUT_MS = 5000;
const SETTLE_MS = 1200;
const EDGE = process.env.EDGE_PATH ?? "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const FIXTURES = (process.env.FIXTURES ?? "1") !== "0";
/** console 杂音：不是我们代码的问题（资源 404 归 AssetImage 管，记在 resourceMisses 里）。 */
const IGNORE_CONSOLE = [/^Failed to load resource/i, /^Download the React DevTools/i, /^\[vite\]/i];
const isIgnored = (text) => IGNORE_CONSOLE.some((re) => re.test(text));

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".glb": "model/gltf-binary",
  ".gz": "application/gzip",
  ".woff2": "font/woff2",
  ".wav": "audio/wav",
  ".mp3": "audio/mpeg",
  ".txt": "text/plain; charset=utf-8",
};

async function healthy(base) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 1500);
  try {
    const res = await fetch(base + "/api/health", { signal: ctl.signal });
    const body = await res.json().catch(() => null);
    return Boolean(res.ok && body && body.ok);
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}

/** 静态服务兜底：只读 dist，防目录穿越，SPA 回落到 index.html。 */
function nodeStatic(dir) {
  const root = path.resolve(dir);
  const server = createServer((req, res) => {
    const url = new URL(req.url, "http://x");
    let file = path.resolve(root, "." + decodeURIComponent(url.pathname));
    if (!file.startsWith(root)) return res.writeHead(403).end();
    try {
      if (statSync(file).isDirectory()) file = path.join(file, "index.html");
      statSync(file);
    } catch {
      file = path.join(root, "index.html");
    }
    if (!existsSync(file)) return res.writeHead(404, { "content-type": "text/plain" }).end("not found");
    res.writeHead(200, {
      "content-type": MIME[path.extname(file).toLowerCase()] ?? "application/octet-stream",
      "cache-control": "no-store",
    });
    res.end(readFileSync(file));
  });
  return new Promise((resolve) => {
    server.listen(0, "127.0.0.1", () => resolve({ server, port: server.address().port }));
  });
}

/** 优先复用已在跑的 server（/api/health 通），其次 node 静态托管（MIME 齐全，ES module 才不会被拒），最后 python http.server。 */
async function startStatic(dir, reuse = true) {
  for (const port of reuse ? [8770, 8771, 8780, 8781] : []) {
    const base = "http://127.0.0.1:" + port;
    if (await healthy(base)) return { base, via: "复用 server :" + port, stop: () => {} };
  }
  const node = await nodeStatic(dir);
  const nodeBase = "http://127.0.0.1:" + node.port;
  try {
    if ((await fetch(nodeBase + "/index.html")).ok) return { base: nodeBase, via: "node 静态托管", stop: () => node.server.close() };
  } catch {
    node.server.close();
  }
  // python http.server 0：随机端口，"Serving HTTP on 127.0.0.1 port N" 发给 stderr
  try {
    const child = spawn("python", ["-m", "http.server", "0", "--bind", "127.0.0.1", "--directory", dir], {
      cwd: dir,
      stdio: ["ignore", "pipe", "pipe"],
      windowsHide: true,
    });
    const base = await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("python http.server 5s 内没起来")), 5000);
      let buf = "";
      const onData = (d) => {
        buf += d;
        const m = /port (\d{2,5})/.exec(buf);
        if (m) {
          clearTimeout(timer);
          resolve("http://127.0.0.1:" + m[1]);
        }
      };
      child.stdout.on("data", onData);
      child.stderr.on("data", onData);
      child.on("error", (e) => (clearTimeout(timer), reject(e)));
      child.on("exit", (code) => (clearTimeout(timer), reject(new Error("python http.server 退出 " + code))));
    });
    return { base, via: "python http.server", stop: () => child.kill() };
  } catch (err) {
    node.server.close();
    throw new Error("没有可用的静态服务：server 没在跑，python http.server 也起不来（" + err.message + "）");
  }
}

/** fixtures 构建：同 dist 一样吃现有源码，只是把构建期常量 VITE_FIXTURES 定成 "1"。 */
async function buildFixtures() {
  mkdirSync(TMP, { recursive: true });
  const entryHtml = path.join(TMP, "probe-entry.html");
  const configPath = path.join(TMP, "probe.vite.config.mjs");
  const outDir = path.join(TMP, "probe-out");
  writeFileSync(
    entryHtml,
    '<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>星际尖塔 · probe</title></head><body><div id="root"></div><script type="module" src="/src/main.tsx"></script></body></html>\n',
  );
  writeFileSync(
    configPath,
    'import react from "@vitejs/plugin-react";\n' +
      'export default { configFile: false, plugins: [react()], define: { "import.meta.env.VITE_FIXTURES": JSON.stringify("1") } };\n',
  );
  const { build } = await import("vite");
  await build({
    configFile: configPath,
    root: APP,
    logLevel: "warn",
    build: { outDir, emptyOutDir: true, rollupOptions: { input: entryHtml } },
  });
  // vite 把 html 入口重排到 outDir 下；拷一份到根。App 用 BrowserRouter，深链由静态服务的 index.html 回落兜住。
  copyFileSync(path.join(outDir, path.relative(APP, entryHtml)), path.join(outDir, "index.html"));
  return { dir: outDir };
}
/** 每页体检：在页面里跑，只读 DOM + getComputedStyle。 */
function collect() {
  const describe = (el) => ({
    tag: el.tagName.toLowerCase(),
    id: el.id || null,
    className: (el.getAttribute("class") ?? "").split(/\s+/).filter(Boolean).slice(0, 3).join(" "),
    role: el.getAttribute("role"),
    text: (el.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 30),
  });
  const BUTTONISH = "button, [role=button], [role=tab], [role=menuitem], [role=option], [role=switch], a[href], input[type=button], input[type=submit], input[type=reset]";

  const elements = [];
  const zeroSizeButtons = [];
  // Fluent 控件大多有 shadow root，querySelectorAll 默认看不见，手动穿进去
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      inspect(el);
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  const inspect = (el) => {
    // checkVisibility 连祖先的 display:none / opacity:0 一起算，比自己看 computed 准
    if (el.checkVisibility && !el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return;
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden" || cs.opacity === "0") return;
    const box = el.getBoundingClientRect();
    const entry = {
      ...describe(el),
      width: Math.round(box.width * 100) / 100,
      height: Math.round(box.height * 100) / 100,
      fontSize: cs.fontSize,
      color: cs.color,
      backgroundColor: cs.backgroundColor,
      backgroundImage: cs.backgroundImage === "none" ? null : cs.backgroundImage.slice(0, 200),
      borderImage: cs.borderImageSource === "none" ? null : cs.borderImageSource.slice(0, 200),
    };
    elements.push(entry);
    const disabled = el.disabled === true || el.getAttribute("aria-disabled") === "true";
    if (!disabled && el.matches(BUTTONISH) && (box.width < 1 || box.height < 1)) {
      zeroSizeButtons.push({ ...describe(el), width: entry.width, height: entry.height });
    }
  };
  walk(document);

  const mount = document.querySelector("[data-screen]");
  const mountBox = mount?.getBoundingClientRect();
  return {
    title: document.title,
    url: location.pathname + location.search,
    screen: mount?.getAttribute("data-screen") ?? null,
    screenText: (mount?.textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 120),
    screenSize: mountBox ? { width: Math.round(mountBox.width), height: Math.round(mountBox.height) } : null,
    // 占位屏：data-screen 铺满整屏、里面空着、只有它自己一个 div
    placeholder:
      !!mountBox &&
      mountBox.width >= innerWidth * 0.98 &&
      mountBox.height >= innerHeight * 0.98 &&
      (mount.textContent ?? "").trim() === "" &&
      mount.children.length === 0,
    counts: { dom: document.querySelectorAll("*").length, measured: elements.length },
    zeroSizeButtons,
    elements,
  };
}

async function probeRoute(browser, base, { route, screen }, fixtures) {
  const context = await browser.newContext({ viewport: { width: 1600, height: 900 } });
  const page = await context.newPage();
  // 同一条错误 React 会连着重放十几次，只留首行并去重
  const errors = [];
  const pushError = (line) => {
    const text = line.split("\n")[0].slice(0, 240);
    if (!errors.includes(text)) errors.push(text);
  };
  const resourceMisses = new Set();
  page.on("console", (msg) => {
    if (msg.type() === "error" && !isIgnored(msg.text())) pushError("console: " + msg.text());
  });
  page.on("pageerror", (err) => pushError("pageerror: " + String(err && err.message ? err.message : err)));
  page.on("response", (res) => {
    if (res.status() >= 400) resourceMisses.add(res.status() + " " + new URL(res.url()).pathname);
  });
  let rendered = false;
  try {
    await page.goto(base + route, { waitUntil: "domcontentloaded", timeout: 15000 });
    await page.waitForSelector("[data-screen]", { state: "attached", timeout: SCREEN_TIMEOUT_MS });
    rendered = true;
    await page.waitForTimeout(SETTLE_MS);
    // 出图：每屏一张 PNG，人工验收靠它（headless，不开窗口、不抢焦点）
    mkdirSync(path.join(OUT, "shots"), { recursive: true });
    await page
      .screenshot({ path: path.join(OUT, "shots", screen + (fixtures ? "-fixtures" : "") + ".png"), fullPage: false })
      .catch(() => undefined);
  } catch (err) {
    pushError("render: " + String(err && err.message ? err.message : err));
  }
  let report = null;
  if (rendered) {
    report = await page.evaluate(collect).catch((err) => {
      pushError("inspect: " + String(err && err.message ? err.message : err));
      return null;
    });
  }
  // 渲染失败也把当时 DOM 存下来 —— 排障时 "空页面" 与 "没挂载" 只能这样区分
  {
    const suffix = fixtures ? "-fixtures" : "";
    mkdirSync(path.join(OUT, "dom"), { recursive: true });
    mkdirSync(path.join(OUT, "style"), { recursive: true });
    writeFileSync(path.join(OUT, "dom", screen + suffix + ".html"), await page.content());
    if (report) writeFileSync(path.join(OUT, "style", screen + suffix + ".json"), JSON.stringify(report, null, 2));
  }
  await context.close();
  const zero = report ? report.zeroSizeButtons.length : 0;
  const placeholder = report ? report.placeholder : false;
  return {
    screen,
    route,
    fixtures,
    rendered,
    placeholder,
    zero,
    errors,
    resourceMisses: [...resourceMisses].slice(0, 20),
    screenSize: report ? report.screenSize : null,
    measured: report ? report.counts.measured : 0,
    ok: rendered && !placeholder && zero === 0 && errors.length === 0,
  };
}

function printTable(rows) {
  const cols = [
    ["路由", (r) => r.route],
    ["屏", (r) => r.screen],
    ["模式", (r) => (r.fixtures ? "fixtures" : "dist")],
    ["渲染", (r) => (r.rendered ? "OK" : "TIMEOUT")],
    ["屏尺寸", (r) => (r.screenSize ? r.screenSize.width + "x" + r.screenSize.height : "-")],
    ["元素", (r) => String(r.measured)],
    ["零尺寸钮", (r) => String(r.zero)],
    ["占位", (r) => (r.placeholder ? "是" : "-")],
    ["错误", (r) => String(r.errors.length)],
    ["结论", (r) => (r.ok ? "PASS" : "FAIL")],
  ];
  const width = (s) => [...s].reduce((n, ch) => n + (ch.charCodeAt(0) > 0xff ? 2 : 1), 0);
  const pad = (s, n) => s + " ".repeat(Math.max(0, n - width(s)));
  const table = [cols.map((c) => c[0]), ...rows.map((r) => cols.map((c) => c[1](r)))];
  const widths = cols.map((_, i) => Math.max(...table.map((row) => width(row[i]))));
  const line = (row) => "| " + row.map((cell, i) => pad(cell, widths[i])).join(" | ") + " |";
  console.log(line(table[0]));
  console.log("|" + widths.map((w) => "-".repeat(w + 2)).join("|") + "|");
  for (const row of table.slice(1)) console.log(line(row));
}

async function main() {
  rmSync(path.join(OUT, "dom"), { recursive: true, force: true });
  rmSync(path.join(OUT, "style"), { recursive: true, force: true });
  mkdirSync(TMP, { recursive: true });

  const services = [];
  let base;
  let via = "—";
  if (process.env.BASE_URL) {
    base = process.env.BASE_URL.replace(/\/$/, "");
    via = "BASE_URL";
  } else if (existsSync(path.join(DIST, "index.html"))) {
    const dist = await startStatic(DIST);
    services.push(dist);
    base = dist.base;
    via = dist.via;
  }
  if (!base && !FIXTURES) {
    throw new Error("dist/index.html 不存在（先在 apps/web 跑 vite build），且 FIXTURES=0 关掉了探针构建");
  }

  // dist 是别人跑 `pnpm build` 的产物；没编出来就跳过那一组，fixtures 组照跑
  const groups = [];
  if (base) groups.push({ fixtures: false, base, routes: ROUTES });
  else console.warn("[probe] 没有 dist/index.html（vite build 失败或没跑），只跑 fixtures 组");
  if (FIXTURES) {
    const built = await buildFixtures();
    // fixtures 构建必须自己托管：在跑的 server 只会吐它自己的 dist
    const fx = await startStatic(built.dir, false);
    services.push(fx);
    groups.push({ fixtures: true, base: fx.base, routes: ROUTES });
  }

  const { chromium } = await import("playwright-core");
  const browser = await chromium.launch({ headless: true, executablePath: EDGE });
  const rows = [];
  try {
    for (const group of groups) {
      for (const item of group.routes) rows.push(await probeRoute(browser, group.base, item, group.fixtures));
    }
  } finally {
    await browser.close();
    for (const s of services) s.stop();
  }

  const ok = rows.every((r) => r.ok);
  writeFileSync(
    path.join(OUT, "report.json"),
    JSON.stringify({ at: new Date().toISOString(), edge: EDGE, staticServer: via, ok, rows }, null, 2),
  );
  printTable(rows);
  for (const row of rows.filter((r) => !r.ok)) {
    const tag = row.route + (row.fixtures ? "  (fixtures)" : "");
    console.log("\n" + tag);
    for (const e of row.errors) console.log("  ! " + e);
    if (row.zero) console.log("  ! " + row.zero + " 个可见按钮宽或高为 0 —— 明细在 .probe/style/" + row.screen + ".json 的 zeroSizeButtons");
    if (row.placeholder) console.log("  ! 屏还没实现：data-screen 铺满整屏且里面是空的");
  }
  const misses = [...new Set(rows.flatMap((r) => r.resourceMisses))];
  if (misses.length) console.log("\n· 资源 4xx（" + misses.length + " 条，AssetImage 该兜住，不计失败）：" + misses.slice(0, 8).join("  "));
  console.log("\n静态服务：" + via + " · 汇总：.probe/report.json · DOM：.probe/dom/<screen>[-fixtures].html · 样式体检：.probe/style/<screen>[-fixtures].json");
  return ok ? 0 : 1;
}

main()
  .then((code) => process.exit(code))
  .catch((err) => {
    console.error("[probe] " + (err && err.message ? err.message : err));
    process.exit(2);
  });
