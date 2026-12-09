/**
 * CommandDeck 的 1:1 移植（基线源代码/Desktop/CommandDeck.cs）。
 *
 * 每个方法对应源码里的一个方法，Cue → 源码行号见 README.md 的表。差异只有平台决定的几处：
 * - RegisterCue（CommandDeck.cs:31-36）的 File.Exists：浏览器拿不到文件系统，先登记、404 后作废；
 *   作废之后 Click 照 CommandDeck.cs:158-159 退回 push。
 * - HTMLAudioElement 的 play() 先返回再异步开播，所以「播不出来」只会落进 catch（成功时不动任何状态）。
 */

/** CommandDeck.cs:7 —— 原样九个。 */
export type ClickCue = "Push" | "Navigation" | "CommandCard" | "Hover" | "Upgrade" | "Launch" | "Reward" | "Zoom" | "Error";

/** CommandDeck.cs:51 / 63 —— 不是 protoss/zerg 的一律 terran。 */
export type Race = "terran" | "protoss" | "zerg";
const pickRace = (race: string): Race => (race === "protoss" || race === "zerg" ? race : "terran");

/** CommandDeck.cs:20-22 的偏好；形状照 DisplayOptions.cs:14-16（theme/volume/music/sound/effects）。 */
const STORAGE = { muted: "slay-starcraft:desktop-muted", cfg: "slay-starcraft:desktop-audio" };

export interface AudioConfig {
  muted: boolean;
  theme: Race;
  sound: boolean;
  effects: boolean;
  volume: number;
  music: number;
}

export const DEFAULT_AUDIO: AudioConfig = { muted: false, theme: "terran", sound: true, effects: true, volume: 32, music: 20 };

/** CommandDeck.cs:76-77 的 Math.Clamp(x, 0, 100)。 */
const clamp = (n: number) => Math.min(100, Math.max(0, Math.round(n) || 0));

/** CommandDeck.cs:20-22 —— 原版读 %LOCALAPPDATA%/SlayTheStarCraft/desktop-muted（文件在即静音）。 */
function readConfig(): AudioConfig {
  try {
    const muted = localStorage.getItem(STORAGE.muted) !== null;
    const raw = JSON.parse(localStorage.getItem(STORAGE.cfg) ?? "null") as Partial<AudioConfig> | null;
    const c = { ...DEFAULT_AUDIO, ...(raw ?? {}), muted };
    return { ...c, theme: pickRace(c.theme), volume: clamp(c.volume), music: clamp(c.music) };
  } catch {
    return { ...DEFAULT_AUDIO };
  }
}

function writeConfig(c: AudioConfig) {
  try {
    if (c.muted) localStorage.setItem(STORAGE.muted, "1");
    else localStorage.removeItem(STORAGE.muted);
    localStorage.setItem(STORAGE.cfg, JSON.stringify({ ...c, muted: false }));
  } catch {
    /* 隐私模式 / 配额满：设置只在本次会话生效，不抛给界面 */
  }
}

/** 一条音效两个元素：A 播完换 B，连点不会自己打断自己（等价 MediaPlayer 播完再从头）。 */
interface Slot {
  a: HTMLAudioElement;
  b: HTMLAudioElement;
  turn: boolean;
  failed: boolean;
}

export class CommandDeck {
  /** CommandDeck.cs:9 ambience */
  private readonly ambience = new Audio();
  /** CommandDeck.cs:10 —— key → 槽位；没有这条就是源码里 File.Exists 没过。 */
  private readonly cues = new Map<string, Slot>();
  private cfg = readConfig();
  /** CommandDeck.cs:16-19 —— 默认全 false / 0，等 LoadAudio 来填。 */
  private active = false;
  private battle = false;
  private ready = false;
  private playing = false;
  private lastHoverTick = 0;
  private currentRace: Race = "terran";
  private currentTheme: Race | "" = "";

  /** 音源固定在 public/audio/（由 scripts/prepare-audio.py 预处理），循环由 CommandDeck.cs:42 负责。 */
  constructor() {
    this.ambience.preload = "auto";
    this.ambience.loop = true; // CommandDeck.cs:42 MediaEnded 归零再播 == loop
  }

  /** CommandDeck.cs:16 Muted：构造时就按偏好定死。 */
  get muted() {
    return this.cfg.muted;
  }
  get config(): AudioConfig {
    return { ...this.cfg };
  }
  get levels() {
    return {
      ready: this.ready,
      active: this.active,
      battle: this.battle,
      muted: this.cfg.muted,
      effects: this.cfg.effects,
      effectsVolume: this.cfg.effects ? this.cfg.volume / 100 : 0, // CommandDeck.cs:79
      musicVolume: this.cfg.music / 100,
      theme: this.currentTheme,
    };
  }

  /** CommandDeck.cs:31-36 RegisterCue：文件在才登记；404 之后从表里划掉。 */
  private registerCue(key: string, url: string) {
    const slot: Slot = { a: new Audio(url), b: new Audio(url), turn: false, failed: false };
    for (const el of [slot.a, slot.b]) {
      el.preload = "auto";
      el.addEventListener("error", () => (slot.failed = true), { once: true });
    }
    this.cues.set(key, slot);
  }

  /** CommandDeck.cs:38-58 LoadAudio */
  loadAudio(theme: string, effects: boolean, fxVolume: number, musicVolume: number) {
    this.setTheme(theme);
    // CommandDeck.cs:43-45 —— slay_assets/sounds/*.wav。
    // 运行时不碰原始 ADPCM：scripts/prepare-audio.py 预处理成 PCM s16le 放进 public/audio/。
    const assets = `${import.meta.env.BASE_URL}audio/`;
    this.registerCue("push", assets + "ui_pushbuttonselect.wav");
    this.registerCue("nav", assets + "ui_navbuttonselect.wav");
    this.registerCue("card", assets + "ui_commandcardbuttonselect.wav");
    // CommandDeck.cs:47-53 —— Theme/Audio 下的 12 个
    const names = [
      "hover_terran", "hover_protoss", "hover_zerg",
      "click_protoss", "click_zerg",
      "upgrade_terran", "upgrade_protoss", "upgrade_zerg",
      "launch_mission", "starmap_zoom", "reward_reveal", "ui_error",
    ];
    for (const name of names) this.registerCue(name, assets + name + ".wav");
    this.ready = true; // CommandDeck.cs:55
    this.setLevels(effects, fxVolume, musicVolume); // CommandDeck.cs:56
  }

  /** CommandDeck.cs:60-62 SetRace */
  setRace(race: string) {
    this.currentRace = pickRace(race);
  }

  /** CommandDeck.cs:64-72 SetTheme：只在 track 变了才 Open，playing 先归零再 SyncPlayback。 */
  setTheme(theme: string) {
    const track = pickRace(theme);
    if (this.currentTheme === track) return;
    this.currentTheme = track;
    this.ambience.src = `${import.meta.env.BASE_URL}audio/${track}.mp3`;
    this.playing = false;
    this.syncPlayback();
  }

  /** CommandDeck.cs:74-84 SetLevels */
  setLevels(effects: boolean, fxVolume: number, musicVolume: number) {
    this.cfg = { ...this.cfg, effects, volume: clamp(fxVolume), music: clamp(musicVolume) };
    const fxVol = effects ? this.cfg.volume / 100 : 0; // CommandDeck.cs:79
    for (const [key, slot] of this.cues) {
      const v = key.startsWith("hover_") ? fxVol * 0.28 : fxVol; // CommandDeck.cs:80 悬停 0.28x
      slot.a.volume = v;
      slot.b.volume = v;
    }
    this.ambience.volume = this.cfg.music / 100; // CommandDeck.cs:81
    this.syncPlayback();
    writeConfig(this.cfg);
  }

  /** CommandDeck.cs:96-99 SetActive */
  setActive(value: boolean) {
    this.active = value;
    this.syncPlayback();
  }

  /** CommandDeck.cs:101-104 SetBattle */
  setBattle(value: boolean) {
    this.battle = value;
    this.syncPlayback();
  }

  /** 设置页改一项（DisplayOptions.cs:83 deck.SetTheme(..); deck.SetLevels(..)）。 */
  setConfig(next: Partial<Omit<AudioConfig, "muted">>) {
    this.cfg = { ...this.cfg, ...next };
    if (next.theme !== undefined) this.setTheme(this.cfg.theme);
    if (next.effects !== undefined || next.volume !== undefined || next.music !== undefined) {
      this.setLevels(this.cfg.effects, this.cfg.volume, this.cfg.music);
    } else {
      writeConfig(this.cfg);
    }
  }

  /** CommandDeck.cs:105-116 SyncPlayback：audible = active && !battle && !Muted。 */
  private syncPlayback() {
    if (!this.ready) return;
    const audible = this.active && !this.battle && !this.cfg.muted;
    const wantMusic = audible && this.cfg.music > 0; // CommandDeck.cs:118
    if (this.playing !== wantMusic) {
      this.playing = wantMusic;
      if (this.playing) this.resume();
      else this.ambience.pause();
    }
    // CommandDeck.cs:124-127 —— 立刻停掉在播的音效
    if (!audible || !this.cfg.effects) for (const slot of this.cues.values()) this.stop(slot);
  }

  /** CommandDeck.cs:118-131 Toggle：翻偏好 → 落盘 → SetActive(active) 重跑 SyncPlayback。 */
  toggle() {
    this.cfg = { ...this.cfg, muted: !this.cfg.muted };
    writeConfig(this.cfg);
    this.setActive(this.active);
  }

  /** CommandDeck.cs:135-146 ResolveKey（switch 原样）。 */
  resolveKey(type: ClickCue): string {
    switch (type) {
      case "Hover":
        return "hover_" + this.currentRace;
      case "Upgrade":
        return "upgrade_" + this.currentRace;
      case "Launch":
        return "launch_mission";
      case "Zoom":
        return "starmap_zoom";
      case "Reward":
        return "reward_reveal";
      case "Error":
        return "ui_error";
      case "Navigation":
        return this.currentRace === "protoss" ? "click_protoss" : this.currentRace === "zerg" ? "click_zerg" : "nav";
      case "CommandCard":
        return this.currentRace === "protoss" ? "click_protoss" : this.currentRace === "zerg" ? "click_zerg" : "card";
      default:
        return "push";
    }
  }

  /** CommandDeck.cs:148-161 Click */
  click(type: ClickCue) {
    // CommandDeck.cs:150
    if (!this.ready || this.cfg.muted || !this.active || this.battle || !this.cfg.effects || this.cfg.volume === 0) return;
    // CommandDeck.cs:151-156 —— 75ms 节流
    if (type === "Hover") {
      const now = Date.now();
      if (now - this.lastHoverTick < hoverThrottle()) return;
      this.lastHoverTick = now;
    }
    // CommandDeck.cs:157-159 —— 没有这条 key 就退回 push；两条都没有（本机 slay_assets 缺）就什么都不播
    const slot = this.cues.get(this.resolveKey(type)) ?? this.cues.get("push");
    if (!slot || slot.failed) return;
    this.slice(slot);
  }

  /** CommandDeck.cs:159-160 Position = 0 再 Play —— 播不出来时源码什么都不做，这里也一样（静默）。 */
  private slice(slot: Slot) {
    const el = slot.turn ? slot.b : slot.a;
    slot.turn = !slot.turn;
    try {
      el.currentTime = 0;
    } catch {
      /* 尚未可寻址：赋值被忽略，接着 play() 仍从头放 */
    }
    el.play().catch(() => undefined);
  }

  private stop(slot: Slot) {
    for (const el of [slot.a, slot.b]) {
      if (el.paused) continue;
      el.pause();
      try {
        el.currentTime = 0;
      } catch {
        /* 同 slice */
      }
    }
  }

  /** 浏览器自动播放策略：第一次点击页面时把 BGM 续上（源码没有，平台必需）。 */
  resume() {
    if (this.playing && this.ambience.paused) this.ambience.play().catch(() => undefined);
  }

  /** CommandDeck.cs:163-171 Dispose。单例活到底，App 不主动调；留给测试与热更新。 */
  dispose() {
    this.ready = false;
    this.active = false;
    this.playing = false;
    this.ambience.pause();
    this.ambience.removeAttribute("src");
    for (const slot of this.cues.values()) {
      this.stop(slot);
      slot.a.removeAttribute("src");
      slot.b.removeAttribute("src");
    }
    this.cues.clear();
  }
}

/** CommandDeck.cs:155 的 75ms；开了「减少动态效果」时让悬停声退开（源码没有，无障碍补丁）。 */
function hoverThrottle() {
  return typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches ? 1200 : 75;
}

/** 单例：BridgeWindow.xaml.cs 全窗口一个 deck（HomeMenu.cs:31 LoadAudio）。 */
export const deck = new CommandDeck();

/** 另建实例（测试用；音源目录已固定在 public/audio/）。 */
export const createDeck = () => new CommandDeck();
