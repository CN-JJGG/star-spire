/**
 * 「界面动画」总闸 —— 基线 AnimateMenu（HomeMenu.cs:85）：设置里的开关 **且** 系统「在 Windows 中显示动画」
 * （SystemParameters.ClientAreaAnimation）；浏览器里系统的那个就是 prefers-reduced-motion。
 * 基线 22 处淡入 / 滑入 / 3D 运动都判它（BridgeWindow.xaml.cs:91、Market.cs:309），关掉就一律立即到达。
 *
 * 用法：`style={{ ...motion.reveal }}`。关掉时给的是 `undefined` 字段而不是「另一条更短的动画」——
 * 少一条分支，也就不存在「想关却淡入」。
 * 设置值由 screens/home 读到 slay_display.json 后交给 motion.setEnabled（DisplayOptions.cs:64）。
 * 没人交就是「开」：与基线 AnimateMenu 缺省 menuMotion=true 一致。
 */
const keyframes = "@keyframes ss-reveal{from{opacity:0}to{opacity:1}}";

let installed = false;
function ensureKeyframes(): void {
  if (installed) return;
  installed = true;
  const style = document.createElement("style");
  style.id = "ss-anim";
  style.textContent = keyframes;
  document.head.appendChild(style);
}

/** SystemParameters.ClientAreaAnimation：没有 matchMedia（测试环境）时算「有动画」。 */
function systemAllows(): boolean {
  return typeof matchMedia !== "function" || matchMedia("(prefers-reduced-motion: no-preference)").matches;
}

function allowed(): boolean {
  return systemAllows() && document.documentElement.dataset.anim !== "off";
}

// 模块加载即挂（懒加载的屏也能在首帧拿到 keyframes）；jsdom 里 document 也在，测试不受影响。
if (typeof document !== "undefined") ensureKeyframes();

export const motion = {
  /** 屏幕读了 slay_display.json 之后调用（DisplayOptions.cs:64 `menuMotion=value.Effects`）。 */
  setEnabled(on: boolean): void {
    document.documentElement.dataset.anim = on ? "on" : "off";
  },
  /** CommandDeck.cs:163-168 Reveal：0→1 淡入 220ms；换一屏就重挂一次，于是再淡一次。 */
  get reveal(): { animation: string } | undefined {
    return allowed() ? { animation: "ss-reveal 220ms linear" } : undefined;
  },
};
