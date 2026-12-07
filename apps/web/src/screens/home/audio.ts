/**
 * CommandDeck.cs —— 界面音效（BGM 规则同样照它）。
 *
 * PORT-CONTRACT §7：sounds/*.wav 本机不存在，Theme/Audio/*.wav 存在。
 * 缺失的文件由 `play()` 的 reject + error 事件静默跳过，等价 CommandDeck.cs:29-35 的
 * `if (!File.Exists(fullPath)) return;` —— 不会报错、不会阻塞点击。
 */
export type CueName =
  | "push" | "nav" | "card" | "hover" | "upgrade" | "launch" | "zoom" | "reward" | "error";

/** CommandDeck.cs:41-52 —— 三条从 slay_assets/sounds 取，其余从 Theme/Audio 取。 */
const CUE_FILES: Record<string, string> = {
  push: "assets/sounds/ui_pushbuttonselect.wav",
  nav: "assets/sounds/ui_navbuttonselect.wav",
  card: "assets/sounds/ui_commandcardbuttonselect.wav",
  hover_terran: "theme/Audio/hover_terran.wav",
  hover_protoss: "theme/Audio/hover_protoss.wav",
  hover_zerg: "theme/Audio/hover_zerg.wav",
  click_protoss: "theme/Audio/click_protoss.wav",
  click_zerg: "theme/Audio/click_zerg.wav",
  upgrade_terran: "theme/Audio/upgrade_terran.wav",
  upgrade_protoss: "theme/Audio/upgrade_protoss.wav",
  upgrade_zerg: "theme/Audio/upgrade_zerg.wav",
  launch_mission: "theme/Audio/launch_mission.wav",
  starmap_zoom: "theme/Audio/starmap_zoom.wav",
  reward_reveal: "theme/Audio/reward_reveal.wav",
  ui_error: "theme/Audio/ui_error.wav",
};

const players = new Map<string, HTMLAudioElement | null>();
let effects = true; // DisplayOptions.cs:16 Effects=true
let fxVolume = 32; // DisplayOptions.cs:15 Volume=32
let musicVolume = 20; // DisplayOptions.cs:15 Music=20
let race = "terran"; // CommandDeck.cs:24
let lastHoverTick = 0; // CommandDeck.cs:23

/** CommandDeck.cs:29-35 + 80 —— 取一条 cue 的播放器；文件缺失返回 null。 */
function player(key: string): HTMLAudioElement | null {
  if (players.has(key)) return players.get(key) ?? null;
  const src = CUE_FILES[key];
  if (!src) {
    players.set(key, null);
    return null;
  }
  // 与 Vite 的 base 对齐（paths.ts 的 pub() 是同一个理由）
  const element = new Audio(`${import.meta.env.BASE_URL}${src}`);
  element.preload = "auto";
  element.addEventListener("error", () => players.set(key, null), { once: true });
  applyVolume(key, element);
  players.set(key, element);
  return element;
}

/** CommandDeck.cs:79-80 —— hover 类只有其它音效的 28%。 */
function applyVolume(key: string, element: HTMLAudioElement): void {
  const level = effects ? fxVolume / 100 : 0;
  element.volume = Math.min(1, Math.max(0, key.startsWith("hover_") ? level * 0.28 : level));
}

/** CommandDeck.cs:135-146 —— ClickCue → cue 键。 */
function resolveKey(type: CueName): string {
  switch (type) {
    case "hover":
      return "hover_" + race;
    case "upgrade":
      return "upgrade_" + race;
    case "launch":
      return "launch_mission";
    case "zoom":
      return "starmap_zoom";
    case "reward":
      return "reward_reveal";
    case "error":
      return "ui_error";
    case "nav":
      return race === "protoss" ? "click_protoss" : race === "zerg" ? "click_zerg" : "nav";
    case "card":
      return race === "protoss" ? "click_protoss" : race === "zerg" ? "click_zerg" : "card";
    default:
      return "push";
  }
}

export const deck = {
  /** CommandDeck.cs:73-83 SetLevels。 */
  setLevels(enabled: boolean, volume: number, music: number): void {
    effects = enabled;
    fxVolume = Math.min(100, Math.max(0, volume));
    musicVolume = Math.min(100, Math.max(0, music));
    for (const [key, element] of players) if (element) applyVolume(key, element);
  },
  /** CommandDeck.cs:58-61 SetRace。 */
  setRace(value: string): void {
    race = value === "protoss" || value === "zerg" ? value : "terran";
  },
  /**
   * CommandDeck.cs:63-71 SetTheme：BGM 取 Theme/Music/<track>.mp3。
   * 本机没有 Theme/Music 目录，ambient 静默跳过（PORT-CONTRACT §7.2 的同一条判断）。
   */
  setTheme(_theme: string): void {
    // 没有 Music/<track>.mp3 就没有可播的 ambient；不建空元素，也不报错。
  },
  /** CommandDeck.cs:148-161 Click。 */
  click(type: CueName): void {
    if (!effects || fxVolume === 0) return;
    if (type === "hover") {
      const now = Date.now();
      if (now - lastHoverTick < 75) return; // CommandDeck.cs:153
      lastHoverTick = now;
    }
    const element = player(resolveKey(type)) ?? player("push");
    if (!element) return;
    element.currentTime = 0;
    void element.play().catch(() => undefined);
  },
  /** CommandDeck.cs:81 —— ambient 音量（这里没有 ambient，保留读数供设置页对齐）。 */
  get musicVolume(): number {
    return musicVolume;
  },
};
