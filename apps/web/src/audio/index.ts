/**
 * 音频层出口。屏幕统一 import { useAudio } from "../../audio"。
 * 行为权威：基线源代码/Desktop/CommandDeck.cs（每个 Cue 的源码行号见 README.md）。
 */
export { CommandDeck, createDeck, deck, DEFAULT_AUDIO } from "./deck";
export type { AudioConfig, ClickCue, Race } from "./deck";
export { AudioHost, getAudioDeck, setAudioDeck, useAudio, useAudioDeck } from "./useAudio";
export type { UseAudio } from "./useAudio";
