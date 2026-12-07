/**
 * 界面点击音：slay_theme.play_button_sound / bind_button_sound（slay_theme.py:170-184）在浏览器里的对应。
 * Kivy 把播放绑在 ButtonBehavior 的 on_release 上，所以每个按钮都响；放的是
 * slay_assets/sounds/ui_pushbuttonselect.wav（slay_theme.py:167 的 'click' 那一份，13 KiB），
 * 音量 = volume/100、sound 关掉就是 0（slay_display.py:126-129），75ms 内的连点只响一次（slay_theme.py:174）。
 * 网页端同一份文件由 /assets 挂载提供（vite.config.ts 把 /assets 反代到后端），
 * 播放走 WebAudio 的 AudioBufferSource + GainNode：采样原样、音量就是 Gain 值，与 Kivy 的 Sound 等价。
 *
 * 不改 ui/Button.tsx：在 document 冒泡阶段收所有按钮的 click（.sc2-btn 也是 <button>，里面那层
 * span.sc2-btn__glow 用 closest 归到按钮上）。用冒泡而非捕获，是为了让 stopPropagation 掉的假点击
 * 不响 —— 例如 pan.ts:52 拖拽结束后那一下 click。
 * 浏览器自动播放策略：AudioContext 到第一次交互才建（pointerdown/keydown 先解锁），交互之前一个声音都不发。
 *
 * 生效方式：在入口处按副作用 import 一次（main.tsx 或 App.tsx）。
 */
import { SETTINGS_EVENT, load } from "./types";

const CLICK_URL = "/assets/sounds/ui_pushbuttonselect.wav";
const GAP = 75; // slay_theme.py:174 —— 75 毫秒内的连点只响一次
let volume = 0;
let last = 0;
let armed = false;
let context: AudioContext | null = null;
let click: AudioBuffer | null = null; // 解码后的那份；拿不到就静音（Kivy 的 SoundLoader 失败也是 None）

function sync() {
  const settings = load();
  volume = settings.sound ? settings.volume / 100 : 0;
}
sync();
window.addEventListener(SETTINGS_EVENT, sync);

/** 首个交互：建 AudioContext、先把采样解好，这样第一次点击就已经有声。 */
function arm() {
  if (armed) return;
  armed = true;
  const audio = context ?? (context = new AudioContext());
  void audio.resume().catch(() => {});
  fetch(CLICK_URL)
    .then((response) => (response.ok ? response.arrayBuffer() : Promise.reject(new Error(String(response.status)))))
    .then((bytes) => audio.decodeAudioData(bytes))
    .then((decoded) => {
      click = decoded;
    })
    .catch((error: unknown) => console.warn("ui click sound unavailable", error));
}
window.addEventListener("pointerdown", arm, { capture: true, once: true });
window.addEventListener("keydown", arm, { capture: true, once: true });

document.addEventListener("click", (event) => {
  const audio = context;
  const buffer = click;
  if (!volume || !audio || !buffer) return;
  const target = event.target instanceof Element ? event.target.closest("button, [role='button']") : null;
  if (!target || target.closest("[disabled], [aria-disabled='true']")) return;
  const now = performance.now();
  if (now - last < GAP) return;
  last = now;

  // Kivy 是 sound.stop() 再 sound.play()（从头播）；BufferSource 每次新建，同样从 0 开始。
  const source = audio.createBufferSource();
  const gain = audio.createGain();
  source.buffer = buffer;
  gain.gain.value = volume;
  source.connect(gain).connect(audio.destination);
  source.onended = () => {
    source.disconnect();
    gain.disconnect();
  };
  source.start();
});
