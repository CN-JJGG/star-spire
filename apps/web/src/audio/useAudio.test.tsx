import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createDeck, deck as singleton } from "./deck";
import { AudioHost, setAudioDeck } from "./useAudio";

let audio: ReturnType<typeof createDeck>;
let root: Root;
let focused: boolean;
let hidden: boolean;
let playing: Set<HTMLMediaElement>;

beforeEach(() => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  vi.stubGlobal("chrome", undefined);
  localStorage.clear();
  focused = true;
  hidden = false;
  playing = new Set();
  vi.spyOn(document, "hasFocus").mockImplementation(() => focused);
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
  vi.spyOn(HTMLMediaElement.prototype, "paused", "get").mockImplementation(function (this: HTMLMediaElement) {
    return !playing.has(this);
  });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(async function (this: HTMLMediaElement) {
    playing.add(this);
  });
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(function (this: HTMLMediaElement) {
    playing.delete(this);
  });
  audio = createDeck();
  setAudioDeck(audio);
  root = createRoot(document.createElement("div"));
});

afterEach(() => {
  act(() => root.unmount());
  audio.dispose();
  setAudioDeck(singleton);
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const mount = () => act(() => root.render(<AudioHost />));
const effects = () => [...playing].filter((el) => !el.loop);

it("stops both voices on browser blur and drops hidden-page cues instead of replaying them", () => {
  mount();
  audio.click("Launch");
  audio.click("Launch");
  const voices = effects();
  expect(voices).toHaveLength(2);
  expect(voices[0].src).toMatch(/\/audio\/launch_mission\.wav$/);
  for (const voice of voices) voice.currentTime = 0.5;

  focused = false;
  window.dispatchEvent(new Event("blur"));
  expect(playing.size).toBe(0);
  expect(voices.map((el) => el.currentTime)).toEqual([0, 0]);
  window.dispatchEvent(new MouseEvent("mousedown"));
  audio.click("Reward");
  expect(playing.size).toBe(0);

  focused = true;
  window.dispatchEvent(new Event("focus"));
  expect(effects()).toHaveLength(0);
  audio.click("Reward");
  expect(effects()).toHaveLength(1);

  hidden = true;
  document.dispatchEvent(new Event("visibilitychange"));
  expect(playing.size).toBe(0);
  audio.click("Reward");
  expect(effects()).toHaveLength(0);
  hidden = false;
  document.dispatchEvent(new Event("visibilitychange"));
  audio.click("Reward");
  expect(effects()).toHaveLength(1);
});

it("honors WebView2 activation even when the DOM still reports focus", () => {
  const host = Object.assign(new EventTarget(), { postMessage: vi.fn() });
  vi.stubGlobal("chrome", { webview: host });
  const activate = (active: boolean) => host.dispatchEvent(new MessageEvent("message", { data: { type: "audio-focus", active } }));
  mount();
  expect(host.postMessage).toHaveBeenCalledWith("audio-focus-ready");
  audio.click("Launch");
  expect(effects()).toHaveLength(1);

  activate(false);
  window.dispatchEvent(new Event("focus"));
  audio.click("Reward");
  expect(playing.size).toBe(0);

  activate(true);
  expect(effects()).toHaveLength(0);
  audio.click("Reward");
  expect(effects()).toHaveLength(1);
});
