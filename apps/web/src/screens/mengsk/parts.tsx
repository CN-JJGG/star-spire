import type { Json } from "../../protocol/frames";

/**
 * 蒙斯克两屏（帝国账房 / 帝国法典）的共用件：帧的宽容读取器。
 *
 * 视觉一律走 ui/commander 的 ck-* 类与 --ck-* 令牌（styles/commander.css）+ 本目录的 mengsk.css，
 * 这里不写样式。帧字段照 Backend/slay_mengsk_statecraft.py:1547-1711 的 ui_snapshot()；
 * 缺字段当 0/""，避免半帧白屏 —— 与 BridgeWindow.xaml.cs 的 Field() 同义。
 */

export type Obj = { [key: string]: Json };

export const obj = (v: Json | undefined): Obj =>
  v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {};
export const arr = (v: Json | undefined): Json[] => (Array.isArray(v) ? v : []);
export const rows = (v: Json | undefined): Obj[] => arr(v).map(obj);
export const str = (o: Obj, k: string): string => (typeof o[k] === "string" ? (o[k] as string) : "");
export const num = (o: Obj, k: string): number => (typeof o[k] === "number" ? (o[k] as number) : 0);
export const bool = (o: Obj, k: string): boolean => o[k] === true;
export const has = (v: Json | undefined): boolean => Object.keys(obj(v)).length > 0;

/** MengskStatecraft.cs:16-34 —— HexBrush：6 位十六进制才认，其余回落到调用方给的令牌色。 */
export function hexColor(value: string, fallback: string): string {
  const clean = value.trim().replace(/^#/, "");
  return /^[0-9a-fA-F]{6}$/.test(clean) ? `#${clean}` : fallback;
}

/** 收支的语义色档：正 / 负 / 零。 */
export const toneOf = (n: number): "ok" | "danger" | "mute" => (n > 0 ? "ok" : n < 0 ? "danger" : "mute");
