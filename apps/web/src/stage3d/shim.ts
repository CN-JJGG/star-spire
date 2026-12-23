/**
 * 注入到 3D 页面 iframe 的桩脚本：`window.chrome.webview` 与预取缓存。
 *
 * 宿主通过 `document.write` 将页面原文写入 about:blank iframe，桩必须先于页面脚本执行，
 * 因此以字符串形式内联到 HTML 中。不使用 `fn.toString()`，因为打包器会重写函数体
 * （例如 keepNames 注入的 `__name`），序列化后的代码可能引用模块作用域符号，注入后抛错。
 *
 * 桩负责两件事：
 *  1. 按 WebView2 接口补齐 `chrome.webview`：`postMessage` 转发到 `parent.postMessage`，
 *     `addEventListener` 收集监听器并由宿主转发。
 *  2. 预取缓存：宿主（`stage3d/prefetch`）直接传入模型/清单字节，页面对同一 URL 的 `fetch`
 *     命中缓存后不再访问网络，避免预热导致重复下载。three.js 的 `FileLoader` 与 `fetch(...)`
 *     均通过 `window.fetch`，因此可在此层拦截。
 *
 * 脚本必须自包含，不得引用本模块的其他绑定，因为它在 iframe 中独立执行。
 */

/** 宿主发往桩的预取消息键；页面的消息处理器不会收到此类消息。 */
export const STAGE_PREFETCH_KEY = "__stagePrefetch";

export const STAGE_SHIM_JS = `(function (win, parentWin) {
  var handlers = [];
  var cache = new Map();
  var realFetch = typeof win.fetch === "function" ? win.fetch.bind(win) : null;
  function absolute(input) {
    try {
      var raw = typeof input === "string" ? input : input && input.url ? input.url : String(input);
      return new URL(raw, win.document.baseURI || win.location.href).href;
    } catch (error) { return ""; }
  }
  function respond(entry) {
    var headers = { "Content-Length": String(entry.body.byteLength) };
    if (entry.type) headers["Content-Type"] = entry.type;
    return new win.Response(entry.body, { status: 200, statusText: "OK", headers: headers });
  }
  if (realFetch) {
    win.fetch = function (input, init) {
      var url = absolute(input);
      var entry = url ? cache.get(url) : null;
      if (entry) return Promise.resolve(respond(entry));
      return realFetch(input, init);
    };
  }
  win.chrome = { webview: {
    addEventListener: function (_type, fn) { handlers.push(fn); },
    postMessage: function (data) { parentWin.postMessage(data, "*"); }
  } };
  win.addEventListener("message", function (event) {
    if (event.source !== parentWin) return;
    var data = event.data;
    var prefetch = data && data.${STAGE_PREFETCH_KEY};
    if (prefetch) {
      if (prefetch.url && prefetch.body) {
        cache.set(absolute(prefetch.url), { body: prefetch.body, type: prefetch.type || "" });
      }
      return;
    }
    for (var i = 0; i < handlers.length; i += 1) handlers[i]({ data: data });
  });
})(window, parent);`;

/** 注入页面的完整 `<script>` 元素（宿主按 `<script` 位置插入）。 */
export const STAGE_SHIM = `<script>${STAGE_SHIM_JS}</script>`;
